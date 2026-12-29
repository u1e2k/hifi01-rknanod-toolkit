"""Serverless tkinter GUI for HIFI-01 stock firmware Unicorn emulator.

Displays:
  - Live 320x180 top framebuffer (0x03005460, verified pair-swap LE RGB565)
  - Live 640 KiB Core 1 SRAM Read/Write/Exec heatmap (0x03000000..0x030a0000)
  - Run / Pause / Step / Reset controls and 7 verified physical buttons
  - Live PC, SP, step count, overlay load log, and SRAM usage counter

Closes cleanly when the window is closed (zero web servers / zombie processes).
Usage:
  uv run python tools/stock_emu_gui.py
"""

from __future__ import annotations

import pathlib
import sys
import tkinter as tk
from tkinter import scrolledtext, ttk

from PIL import Image, ImageTk
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from stock_emu import FW_PATH, PAGE_BUCKETS, SRAM_BASE, SRAM_SIZE, StockEmulator

FB_ADDR = 0x03005460
FB_W, FB_H = 320, 180
LCD_SCALE = 2
HEAT_COLS = 64  # 64 x 40 = 2,560 buckets (256 B each = 640 KiB)
HEAT_ROWS = (SRAM_SIZE // PAGE_BUCKETS) // HEAT_COLS
HEAT_SCALE = 5


class StockEmuGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("HIFI-01 Stock Firmware Emulator (Unicorn + SRAM Heatmap)")
        self.root.configure(bg="#18181f")

        self.fw = FW_PATH.read_bytes()
        self.emu = StockEmulator(self.fw, verbose=False)
        self.running = False
        self._started = False
        self._tick_count = 0
        self.after_id: str | None = None
        self.pending_key: int | None = None
        self._last_ovl_count = 0
        self._last_unmapped_count = 0
        self._last_uart_len = 0
        self._log_lines = 0

        self._build_ui()
        self._render_views()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")

        main = tk.Frame(self.root, bg="#18181f", padx=12, pady=10)
        main.pack(fill="both", expand=True)

        # Left column: 320x180 LCD + physical buttons
        left = tk.Frame(main, bg="#18181f")
        left.pack(side="left", anchor="n", padx=(0, 12))

        tk.Label(left, text="LCD Framebuffer (0x03005460, 320x180)", fg="#ddd", bg="#18181f", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.lcd_label = tk.Label(left, bg="#000", bd=2, relief="sunken")
        self.lcd_label.pack(pady=(4, 8))

        # Control buttons
        ctrl = tk.Frame(left, bg="#18181f")
        ctrl.pack(fill="x", pady=(0, 6))
        self.btn_run = tk.Button(ctrl, text="▶ Run", width=9, command=self._toggle_run, bg="#2d6a4f", fg="#fff")
        self.btn_run.pack(side="left", padx=2)
        tk.Button(ctrl, text="Step +200k", width=11, command=lambda: self._step(200_000), bg="#3a3a4a", fg="#fff").pack(side="left", padx=2)
        tk.Button(ctrl, text="Step +1M", width=10, command=lambda: self._step(1_000_000), bg="#3a3a4a", fg="#fff").pack(side="left", padx=2)
        tk.Button(ctrl, text="Reset", width=8, command=self._reset, bg="#6a2d2d", fg="#fff").pack(side="left", padx=2)

        # 7 verified hardware buttons
        tk.Label(left, text="Physical Buttons (verified keycodes)", fg="#aaa", bg="#18181f", font=("Segoe UI", 8)).pack(anchor="w", pady=(6, 2))
        btn_row = tk.Frame(left, bg="#18181f")
        btn_row.pack(fill="x")
        for label, code in [
            ("M (02)", 0x02), ("戻る(40)", 0x40), ("再生(80)", 0x80),
            ("前(08)", 0x08), ("次(04)", 0x04), ("UP(10)", 0x10), ("DN(20)", 0x20),
        ]:
            tk.Button(btn_row, text=label, width=7, font=("Segoe UI", 7),
                      command=lambda c=code: self._inject_key(c), bg="#2a2a38", fg="#eee").pack(side="left", padx=1)

        # Right column: live 640 KiB SRAM heatmap
        right = tk.Frame(main, bg="#18181f")
        right.pack(side="left", anchor="n")

        tk.Label(
            right,
            text="Core 1 SRAM Heatmap (0x03000000..0x030A0000 / 256B bucket)",
            fg="#ddd", bg="#18181f", font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w")
        self.heat_label = tk.Label(right, bg="#111", bd=2, relief="sunken")
        self.heat_label.pack(pady=(4, 4))

        legend = tk.Label(
            right,
            text="■ 未使用(#1e1e26)  ■ R(#3b82f6)  ■ W(#f97316)  ■ X(#22c55e)  ■ R+W(#ef4444)  ■ R+W+X(#facc15)",
            fg="#bbb", bg="#18181f", font=("Segoe UI", 7),
        )
        legend.pack(anchor="w")

        # Bottom status & overlay log
        self.status_var = tk.StringVar(value="Ready.")
        tk.Label(self.root, textvariable=self.status_var, fg="#8be9fd", bg="#111118",
                 anchor="w", padx=10, pady=4, font=("Consolas", 9)).pack(fill="x")

        self.log_var = tk.StringVar(value="Overlays loaded: (none)")
        tk.Label(self.root, textvariable=self.log_var, fg="#aaa", bg="#111118",
                 anchor="w", padx=10, pady=3, font=("Consolas", 8)).pack(fill="x")

        # Event log panel (overlays, unmapped accesses, errors, keys, UART)
        log_hdr = tk.Frame(self.root, bg="#18181f", padx=12)
        log_hdr.pack(fill="x", pady=(4, 0))
        tk.Label(log_hdr, text="Event Log", fg="#ddd", bg="#18181f", font=("Segoe UI", 8, "bold")).pack(side="left")
        tk.Button(log_hdr, text="Clear", width=6, font=("Segoe UI", 7), command=self._clear_log, bg="#3a3a4a", fg="#fff").pack(side="right", padx=2)
        tk.Button(log_hdr, text="Copy", width=6, font=("Segoe UI", 7), command=self._copy_log, bg="#3a3a4a", fg="#fff").pack(side="right", padx=2)

        self.log_text = scrolledtext.ScrolledText(
            self.root, height=8, bg="#0d0d12", fg="#c8d0e0", insertbackground="#fff",
            font=("Consolas", 8), state="disabled", wrap="word",
        )
        self.log_text.pack(fill="x", padx=12, pady=(2, 8))
        self._log("Ready. Click Run or Step to boot stock HIFI-01 firmware.")

    def _log(self, msg: str) -> None:
        self.log_text.config(state="normal")
        self.log_text.insert("end", msg + "\n")
        self._log_lines += 1
        if self._log_lines > 500:
            self.log_text.delete("1.0", "2.0")
            self._log_lines -= 1
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def _clear_log(self) -> None:
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self._log_lines = 0
        self.log_text.config(state="disabled")

    def _copy_log(self) -> None:
        txt = self.log_text.get("1.0", "end-1c")
        self.root.clipboard_clear()
        self.root.clipboard_append(txt)
        self.status_var.set("Log copied to clipboard.")

    def _toggle_run(self) -> None:
        self.running = not self.running
        self.btn_run.config(text="⏸ Pause" if self.running else "▶ Run", bg="#b5651d" if self.running else "#2d6a4f")
        if self.running:
            self._tick()

    def _tick(self) -> None:
        if not self.running:
            return
        self._step(500_000)
        self.after_id = self.root.after(16, self._tick)

    def _step(self, count: int) -> None:
        try:
            if not self._started:
                self.emu.mu.reg_write(UC_ARM_REG_SP, self.emu.sp_init)
                self.emu.mu.reg_write(UC_ARM_REG_LR, 0x03000005)
                pc = self.emu.reset_vec
                self._started = True
            else:
                pc = self.emu.mu.reg_read(UC_ARM_REG_PC)
            self.emu.mu.emu_start(pc | 1, 0x03000004, count=count)
            self._tick_count += count
        except Exception as exc:
            self.running = False
            self.btn_run.config(text="▶ Run", bg="#2d6a4f")
            end_pc = self.emu.mu.reg_read(UC_ARM_REG_PC)
            end_sp = self.emu.mu.reg_read(UC_ARM_REG_SP)
            msg = f"[STOPPED] ~{self._tick_count:,} steps PC=0x{end_pc:08x} SP=0x{end_sp:08x} err={exc}"
            self.status_var.set(msg)
            self._log(msg)
            # Dump top recent MMIO ops for quick diagnosis
            self._log(f"  hooks={dict(self.emu.hook_calls)}")
            self._log(f"  top_mmio_r={self.emu.mmio_reads.most_common(5)}")
        # Flush new overlay loads
        while self._last_ovl_count < len(self.emu.overlay_loads):
            o = self.emu.overlay_loads[self._last_ovl_count]
            self._log(f"[OVL] ~{self._tick_count:,} steps mod={o['mod_id']} flags={o['flags']}")
            self._last_ovl_count += 1
        # Flush new unmapped accesses
        while self._last_unmapped_count < len(self.emu.unmapped_events):
            ev = self.emu.unmapped_events[self._last_unmapped_count]
            self._log(f"[UNMAPPED] pc={ev['pc']} {ev['access']} {ev['addr']} ({ev['size']}B)")
            self._last_unmapped_count += 1
        # Flush new UART text
        if len(self.emu.uart_log) > self._last_uart_len:
            chunk = self.emu.uart_log[self._last_uart_len :].decode("ascii", errors="replace").strip()
            self._last_uart_len = len(self.emu.uart_log)
            if chunk:
                self._log(f"[UART] {chunk}")
        self._render_views()

    def _inject_key(self, code: int) -> None:
        self.emu.pending_keys.append(code)
        self.status_var.set(f"Queued key: 0x{code:02x} (pending={len(self.emu.pending_keys)})")
        self._log(f"[KEY] queued 0x{code:02x} (pending={len(self.emu.pending_keys)})")

    def _reset(self) -> None:
        self.running = False
        self.btn_run.config(text="▶ Run", bg="#2d6a4f")
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
            self.after_id = None
        self.emu = StockEmulator(self.fw, verbose=False)
        self._started = False
        self._tick_count = 0
        self._last_ovl_count = 0
        self._last_unmapped_count = 0
        self._last_uart_len = 0
        self._log("[RESET] Emulator reset to Reset_Handler.")
        self._render_views()

    def _render_views(self) -> None:
        # 1. Render 320x180 LCD (pair-swap LE RGB565)
        raw = bytes(self.emu.mu.mem_read(FB_ADDR, FB_W * FB_H * 2))
        rgb = bytearray(FB_W * FB_H * 3)
        j = 0
        for i in range(0, FB_W * FB_H * 2, 2):
            si = i ^ 2
            v = raw[si] | (raw[si + 1] << 8)
            rgb[j] = ((v >> 11) & 0x1F) * 255 // 31
            rgb[j + 1] = ((v >> 5) & 0x3F) * 255 // 63
            rgb[j + 2] = (v & 0x1F) * 255 // 31
            j += 3
        lcd_im = Image.frombytes("RGB", (FB_W, FB_H), bytes(rgb))
        lcd_im = lcd_im.resize((FB_W * LCD_SCALE, FB_H * LCD_SCALE), Image.Resampling.NEAREST)
        self.lcd_photo = ImageTk.PhotoImage(lcd_im)
        self.lcd_label.config(image=self.lcd_photo)

        # 2. Render 640 KiB SRAM heatmap
        palette = {
            0: (30, 30, 38),     # untouched
            1: (59, 130, 246),   # R
            2: (249, 115, 22),   # W
            3: (239, 68, 68),    # R+W
            4: (34, 197, 94),    # X
            5: (16, 185, 129),   # R+X
            6: (234, 179, 8),    # W+X
            7: (250, 204, 21),   # R+W+X
        }
        hm = Image.new("RGB", (HEAT_COLS, HEAT_ROWS))
        px = hm.load()
        touched = 0
        for b, flag in enumerate(self.emu.sram_heatmap):
            if flag:
                touched += 1
            r, c = divmod(b, HEAT_COLS)
            if r < HEAT_ROWS:
                px[c, r] = palette.get(flag & 7, (255, 255, 255))
        hm = hm.resize((HEAT_COLS * HEAT_SCALE, HEAT_ROWS * HEAT_SCALE), Image.Resampling.NEAREST)
        self.heat_photo = ImageTk.PhotoImage(hm)
        self.heat_label.config(image=self.heat_photo)

        pc = self.emu.mu.reg_read(UC_ARM_REG_PC) if self._started else self.emu.reset_vec
        sp = self.emu.mu.reg_read(UC_ARM_REG_SP) if self._started else self.emu.sp_init
        hm_note = f"{touched}/{len(self.emu.sram_heatmap)} ({touched * 256 / 1024:.1f} KiB)" if self.emu.heatmap else "OFF (fast mode)"
        self.status_var.set(
            f"Steps: ~{self._tick_count:,}  |  PC: 0x{pc:08x}  |  SP: 0x{sp:08x}  |  SRAM: {hm_note}"
        )
        ovls = ", ".join(f"Mod {o['mod_id']}" for o in self.emu.overlay_loads[-10:]) or "(none)"
        self.log_var.set(f"Overlays ({len(self.emu.overlay_loads)}): {ovls}")

    def _on_close(self) -> None:
        self.running = False
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
        self.root.destroy()


def main() -> int:
    root = tk.Tk()
    StockEmuGUI(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

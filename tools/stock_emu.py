"""Phase 1: Stock HIFI-01 (RKnanoD / C262) Core 1 Unicorn Emulator.

Boots the REAL unmodified stock Entry 0 from backups/hifi01_fw_full52mb.bin
(strictly read-only!), hooks MDRead/SDM_Read to serve firmware bytes directly,
logs every MMIO peripheral access, records a Core 1 SRAM Read/Write/Exec
heatmap, and dumps a JSON report under analysis/.

Usage:
  uv run python tools/stock_emu.py --steps 50000 --out analysis/stock_emu_boot.json
"""

from __future__ import annotations

import argparse
import collections
import json
import pathlib
import struct
import sys

from unicorn import (
    UC_ARCH_ARM,
    UC_HOOK_CODE,
    UC_HOOK_MEM_READ,
    UC_HOOK_MEM_READ_UNMAPPED,
    UC_HOOK_MEM_WRITE,
    UC_HOOK_MEM_WRITE_UNMAPPED,
    UC_MEM_READ,
    UC_MEM_WRITE,
    UC_MODE_THUMB,
    Uc,
    UcError,
)
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_R4,
    UC_ARM_REG_SP,
)

FW_PATH = pathlib.Path("backups/hifi01_fw_full52mb.bin")
BASE_ADJ = 0x0304FE00

SRAM_BASE = 0x03000000
SRAM_SIZE = 0x000A0000  # 640 KiB (0x03000000..0x0309ffff)
PAGE_BUCKETS = 0x100    # 256-byte heatmap resolution

# Verified RKnanoD MMIO peripheral names for clean trace output
MMIO_NAMES = [
    (0x40020000, 0x40021000, "I2S0"),
    (0x40030000, 0x40031000, "I2S1"),
    (0x40090000, 0x40091000, "ACODEC"),
    (0x400A0000, 0x400A1000, "GPIO3"),
    (0x400B0000, 0x400B1000, "UART0"),
    (0x400D0000, 0x400D1000, "SARADC"),
    (0x400E0000, 0x400E1000, "TIMER"),
    (0x400F0000, 0x400F1000, "PWM1"),
    (0x40100000, 0x40101000, "PWM0"),
    (0x40110000, 0x40111000, "MAILBOX"),
    (0x40120000, 0x40121000, "WDT"),
    (0x40160000, 0x40161000, "GPIO0"),
    (0x40170000, 0x40171000, "GPIO1"),
    (0x40180000, 0x40181000, "CRU"),
    (0x50010000, 0x50011000, "GRF"),
    (0x50020000, 0x50021000, "PMU"),
    (0x50030000, 0x50031000, "GPIO2"),
    (0x60030000, 0x60031000, "DW_MMC"),
    (0x60080000, 0x60084000, "DWC2_USB"),
    (0x60090000, 0x60091000, "LCDC"),
    (0xE000E000, 0xE000F000, "NVIC_SCB"),
]

# Known Core 1 stock function hooks for Phase 1
FN_MD_READ = 0x030660FA
FN_SDM_READ = 0x0305D5AE
FN_MD_GET_DEV = 0x030660E0
FN_UART_PUTC = 0x03064C22
FN_DEBUG_PRINTF = 0x0306B5A8
FN_FW_LOG = 0x03054076
FN_DELAY_US = 0x030583A0
FN_DELAY_MS = 0x030583A8
FN_DELAY_MS2 = 0x0306381C
FN_DELAY_MS3 = 0x03063840
FN_DELAY_SPIN = 0x03063810
FN_SDC_WAIT_EVT = 0x0305E064
FN_GET_KEY_VAL = 0x030610AE
FN_WFI = 0x0305756C


def mmio_label(addr: int) -> str:
    for lo, hi, name in MMIO_NAMES:
        if lo <= addr < hi:
            return f"{name}+0x{addr - lo:x}"
    return f"0x{addr:08x}"


class StockEmulator:
    def __init__(self, fw: bytes, verbose: bool = False, heatmap: bool = False) -> None:
        self.fw = fw
        self.verbose = verbose
        self.heatmap = heatmap
        self.mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)

        # Map Core 1 SRAM (640 KiB) + Core 2 alias (256 KiB) + MMIO + NVIC/SCB
        self.mu.mem_map(SRAM_BASE, SRAM_SIZE)
        self.mu.mem_map(0x01000000, 0x00040000)
        self.mu.mem_map(0x40000000, 0x00200000)
        self.mu.mem_map(0x50000000, 0x00100000)
        self.mu.mem_map(0x60000000, 0x00100000)
        self.mu.mem_map(0xE0000000, 0x00010000)

        # Load Entry 0 exactly as header @ 0x208 describes
        c_load, c_exec, c_size, d_load, d_exec, d_size, b_exec, b_size = struct.unpack_from("<8I", fw, 0x208)
        self.mu.mem_write(c_exec, fw[c_load - BASE_ADJ : c_load - BASE_ADJ + c_size])
        self.mu.mem_write(d_exec, fw[d_load - BASE_ADJ : d_load - BASE_ADJ + d_size])
        # Preload Mod 01 (LcdImage / boot init @ 0x0307cfe8), since Reset_Handler calls 0x0307d2d0/0x0307d1fe directly
        m1_cl, m1_ce, m1_cs, m1_dl, m1_de, m1_ds, _, _ = struct.unpack_from("<8I", fw, 0x208 + 0x20)
        self.mu.mem_write(m1_ce, fw[m1_cl - BASE_ADJ : m1_cl - BASE_ADJ + m1_cs])
        if m1_ds > 0:
            self.mu.mem_write(m1_de, fw[m1_dl - BASE_ADJ : m1_dl - BASE_ADJ + m1_ds])
        # BSS already zeroed by mem_map; also set fw_base (0x03021f5c) = 0 (Slot A)
        self.mu.mem_write(0x03021F5C, struct.pack("<I", 0))
        # Seed minimal MMIO ready bits: CRU+0x04 bit 10 (0x400) = PLL locked
        self.mu.mem_write(0x40180004, struct.pack("<I", 0x400))

        self.sp_init, self.reset_vec = struct.unpack_from("<II", fw, c_load - BASE_ADJ)

        # Telemetry
        self.mmio_reads: collections.Counter[str] = collections.Counter()
        self.mmio_writes: collections.Counter[str] = collections.Counter()
        self.mmio_last_write: dict[str, int] = {}
        self.hook_calls: collections.Counter[str] = collections.Counter()
        self.overlay_loads: list[dict] = []
        self.uart_log = bytearray()
        self.unmapped_events: list[dict] = []
        self.pending_keys: list[int] = []
        self.steps = 0

        # 256-byte bucket SRAM heatmap (bit0=R, bit1=W, bit2=X)
        num_buckets = SRAM_SIZE // PAGE_BUCKETS
        self.sram_heatmap = bytearray(num_buckets)
        self.sram_r_min, self.sram_r_max = SRAM_BASE + SRAM_SIZE, 0
        self.sram_w_min, self.sram_w_max = SRAM_BASE + SRAM_SIZE, 0

        self._install_hooks()

    def _ret(self, uc: Uc, r0: int | None = None) -> None:
        if r0 is not None:
            uc.reg_write(UC_ARM_REG_R0, r0 & 0xFFFFFFFF)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR) | 1)

    def _read_cstr(self, uc: Uc, addr: int, max_len: int = 96) -> str:
        try:
            raw = bytes(uc.mem_read(addr, max_len))
            end = raw.find(b"\x00")
            if end != -1:
                raw = raw[:end]
            return raw.decode("ascii", errors="replace")
        except UcError:
            return ""

    def _install_hooks(self) -> None:
        def make_fn_hook(fn):
            def _cb(uc: Uc, addr: int, size: int, _data: object) -> None:
                fn(uc, addr)
            return _cb

        def on_ovl(uc: Uc, _addr: int) -> None:
            mid = uc.reg_read(UC_ARM_REG_R0)
            flg = uc.reg_read(UC_ARM_REG_R1)
            self.overlay_loads.append({"step": self.steps, "mod_id": mid, "flags": flg})
            self.hook_calls["ModuleOverlayLoad"] += 1
            if self.verbose:
                print(f"  [OVL] step={self.steps} mod={mid} flags={flg}")

        def on_read(uc: Uc, addr: int) -> None:
            dev = uc.reg_read(UC_ARM_REG_R0)
            lba = uc.reg_read(UC_ARM_REG_R1)
            nsec = uc.reg_read(UC_ARM_REG_R2)
            buf = uc.reg_read(UC_ARM_REG_R3)
            tag = "MDRead" if addr == FN_MD_READ else "SDM_Read"
            self.hook_calls[tag] += 1
            byte_off = lba * 512
            byte_len = nsec * 512
            if byte_off + byte_len <= len(self.fw):
                uc.mem_write(buf, self.fw[byte_off : byte_off + byte_len])
                rc = 0
            else:
                rc = 0xFFFFFFFF
            if self.verbose:
                print(f"  [{tag}] dev=0x{dev:x} lba={lba} nsec={nsec} buf=0x{buf:08x} -> rc={rc}")
            self._ret(uc, rc)

        def on_uart(uc: Uc, _addr: int) -> None:
            self.uart_log.append(uc.reg_read(UC_ARM_REG_R0) & 0xFF)
            self.hook_calls["uart_putc"] += 1
            self._ret(uc, 0)

        def on_log(uc: Uc, addr: int) -> None:
            self.hook_calls["printf" if addr == FN_DEBUG_PRINTF else "fw_log"] += 1
            self._ret(uc, 0)

        def on_delay(uc: Uc, _addr: int) -> None:
            self.hook_calls["delay"] += 1
            self._ret(uc, 0)

        def on_sd0_null(uc: Uc, _addr: int) -> None:
            if uc.reg_read(UC_ARM_REG_R2) == 0:
                self._ret(uc, 0)

        def on_wfi(uc: Uc, _addr: int) -> None:
            self.hook_calls["WFI"] += 1
            self._ret(uc, None)

        def on_lcd_dma_done(uc: Uc, _addr: int) -> None:
            self.hook_calls["lcd_dma_done"] += 1
            uc.mem_write(uc.reg_read(UC_ARM_REG_R4), b"\x01\x00")

        def on_sdc_wait(uc: Uc, _addr: int) -> None:
            self.hook_calls["sdc_wait_evt"] += 1
            self._ret(uc, 0)

        def on_get_key(uc: Uc, _addr: int) -> None:
            self.hook_calls["GetKeyVal"] += 1
            out_ptr = uc.reg_read(UC_ARM_REG_R0)
            if self.pending_keys:
                code = self.pending_keys.pop(0)
                uc.mem_write(out_ptr, struct.pack("<I", code))
                self._ret(uc, 0)
            else:
                uc.mem_write(out_ptr, b"\x00\x00\x00\x00")
                self._ret(uc, 1)

        # Fast targeted address hooks (no per-instruction Python overhead)
        for target, handler in [
            (0x030660A0, on_ovl),
            (FN_MD_READ, on_read),
            (FN_SDM_READ, on_read),
            (FN_UART_PUTC, on_uart),
            (FN_DEBUG_PRINTF, on_log),
            (FN_FW_LOG, on_log),
            (FN_DELAY_US, on_delay),
            (FN_DELAY_MS, on_delay),
            (FN_DELAY_MS2, on_delay),
            (FN_DELAY_MS3, on_delay),
            (FN_DELAY_SPIN, on_delay),
            (0x0305E216, on_sd0_null),
            (FN_WFI, on_wfi),
            (0x0307CCE8, on_lcd_dma_done),
            (FN_SDC_WAIT_EVT, on_sdc_wait),
            (FN_GET_KEY_VAL, on_get_key),
        ]:
            self.mu.hook_add(UC_HOOK_CODE, make_fn_hook(handler), begin=target, end=target)

        def on_mmio_rw(uc: Uc, access: int, addr: int, size: int, value: int, _data: object) -> None:
            lbl = mmio_label(addr)
            if access == UC_MEM_READ:
                self.mmio_reads[lbl] += 1
                if addr == 0x40180004:
                    uc.mem_write(0x40180004, struct.pack("<I", 0x400))
                elif addr == 0x40090054:
                    uc.mem_write(0x40090054, b"\x00\x00\x00\x00")
                elif addr in (0x60030000, 0x6003002C):
                    uc.mem_write(addr, b"\x00\x00\x00\x00")
                elif addr == 0x400D0000:
                    uc.mem_write(0x400D0000, struct.pack("<I", 0x380))
                elif addr == 0x400D0004:
                    uc.mem_write(0x400D0004, struct.pack("<I", 0x0))
            elif access == UC_MEM_WRITE:
                self.mmio_writes[lbl] += 1
                self.mmio_last_write[lbl] = value

        # Hook MMIO ranges ONLY so SRAM runs at full native C JIT speed
        self.mu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, on_mmio_rw, begin=0x40000000, end=0x60100000)
        self.mu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, on_mmio_rw, begin=0xE000E000, end=0xE000FFFF)

        if self.heatmap:
            def on_sram_x(uc: Uc, addr: int, size: int, _data: object) -> None:
                self.steps += 1
                self.sram_heatmap[(addr - SRAM_BASE) // PAGE_BUCKETS] |= 4

            def on_sram_rw(uc: Uc, access: int, addr: int, size: int, value: int, _data: object) -> None:
                b_idx = (addr - SRAM_BASE) // PAGE_BUCKETS
                if access == UC_MEM_READ:
                    self.sram_heatmap[b_idx] |= 1
                elif access == UC_MEM_WRITE:
                    self.sram_heatmap[b_idx] |= 2

            self.mu.hook_add(UC_HOOK_CODE, on_sram_x, begin=SRAM_BASE, end=SRAM_BASE + SRAM_SIZE)
            self.mu.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, on_sram_rw, begin=SRAM_BASE, end=SRAM_BASE + SRAM_SIZE)

        def on_unmapped(uc: Uc, access: int, addr: int, size: int, value: int, _data: object) -> bool:
            pc = uc.reg_read(UC_ARM_REG_PC)
            self.unmapped_events.append({
                "step": self.steps,
                "pc": f"0x{pc:08x}",
                "addr": f"0x{addr:08x}",
                "size": size,
                "access": "write" if access == UC_MEM_WRITE_UNMAPPED else "read",
            })
            print(f"  [UNMAPPED] step={self.steps} pc=0x{pc:08x} {'W' if access == UC_MEM_WRITE_UNMAPPED else 'R'} 0x{addr:08x} ({size}B)")
            return False

        self.mu.hook_add(UC_HOOK_MEM_READ_UNMAPPED | UC_HOOK_MEM_WRITE_UNMAPPED, on_unmapped)
        self._unmapped_cb = on_unmapped

    def run(self, max_steps: int) -> dict:
        self.mu.reg_write(UC_ARM_REG_SP, self.sp_init)
        self.mu.reg_write(UC_ARM_REG_LR, 0x03000005)
        stop_reason = "max_steps"
        try:
            self.mu.emu_start(self.reset_vec | 1, 0x03000004, count=max_steps)
        except UcError as exc:
            pc = self.mu.reg_read(UC_ARM_REG_PC)
            stop_reason = f"UcError: {exc} @ PC=0x{pc:08x}"

        # Summarize touched vs untouched SRAM ranges (256 B granularity)
        touched_ranges = []
        untouched_ranges = []
        cur_t = self.sram_heatmap[0] != 0
        start_b = 0
        for b in range(1, len(self.sram_heatmap)):
            t = self.sram_heatmap[b] != 0
            if t != cur_t:
                rng = (SRAM_BASE + start_b * PAGE_BUCKETS, SRAM_BASE + b * PAGE_BUCKETS)
                (touched_ranges if cur_t else untouched_ranges).append(rng)
                cur_t = t
                start_b = b
        rng = (SRAM_BASE + start_b * PAGE_BUCKETS, SRAM_BASE + len(self.sram_heatmap) * PAGE_BUCKETS)
        (touched_ranges if cur_t else untouched_ranges).append(rng)

        pc_end = self.mu.reg_read(UC_ARM_REG_PC)
        sp_end = self.mu.reg_read(UC_ARM_REG_SP)

        return {
            "schema": "hifi01-stock-emu-phase1",
            "entry": {
                "sp_init": f"0x{self.sp_init:08x}",
                "reset_vec": f"0x{self.reset_vec:08x}",
            },
            "steps_executed": self.steps,
            "stop_reason": stop_reason,
            "pc_end": f"0x{pc_end:08x}",
            "sp_end": f"0x{sp_end:08x}",
            "hook_calls": dict(self.hook_calls),
            "overlay_loads": self.overlay_loads,
            "mmio_reads_top": self.mmio_reads.most_common(30),
            "mmio_writes_top": self.mmio_writes.most_common(30),
            "unmapped_events": self.unmapped_events[:20],
            "sram_buckets_touched": sum(1 for b in self.sram_heatmap if b != 0),
            "sram_buckets_total": len(self.sram_heatmap),
            "sram_untouched_ranges_top": [
                {"start": f"0x{s:08x}", "end": f"0x{e:08x}", "size": e - s}
                for s, e in sorted(untouched_ranges, key=lambda x: -(x[1] - x[0]))[:15]
            ],
            "uart_preview": self.uart_log.decode("ascii", errors="replace")[:500],
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Phase 1 stock HIFI-01 Core 1 Unicorn emulator.")
    parser.add_argument("--steps", type=int, default=50000, help="Max ARM instructions to execute.")
    parser.add_argument("--out", type=pathlib.Path, default=pathlib.Path("analysis/stock_emu_boot.json"))
    parser.add_argument("--dump-fb", type=pathlib.Path, default=None, help="Dump 320x180 top FB (0x03005460) to PNG.")
    parser.add_argument("--heatmap", action="store_true", help="Enable per-instruction SRAM heatmap (slower).")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    fw = FW_PATH.read_bytes()
    emu = StockEmulator(fw, verbose=args.verbose, heatmap=args.heatmap)
    report = emu.run(args.steps)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.dump_fb is not None:
        from PIL import Image
        w, h = 320, 180
        raw = bytes(emu.mu.mem_read(0x03005460, w * h * 2))
        rgb = bytearray(w * h * 3)
        j = 0
        for i in range(0, w * h * 2, 2):
            src_i = i ^ 2  # verified real-hardware uint16 pair-swap LE RGB565
            v = raw[src_i] | (raw[src_i + 1] << 8)
            rgb[j] = ((v >> 11) & 0x1F) * 255 // 31
            rgb[j + 1] = ((v >> 5) & 0x3F) * 255 // 63
            rgb[j + 2] = (v & 0x1F) * 255 // 31
            j += 3
        args.dump_fb.parent.mkdir(parents=True, exist_ok=True)
        Image.frombytes("RGB", (w, h), bytes(rgb)).save(args.dump_fb)
        print(f"Saved emulated FB (320x180) -> {args.dump_fb}")

    print(f"Executed {report['steps_executed']:,} steps -> {report['stop_reason']}")
    print(f"End PC={report['pc_end']} SP={report['sp_end']}")
    print(f"Hooks: {report['hook_calls']}")
    print(f"Overlay loads ({len(report['overlay_loads'])}): {report['overlay_loads'][:10]}")
    print(f"MMIO reads top 10 : {report['mmio_reads_top'][:10]}")
    print(f"MMIO writes top 10: {report['mmio_writes_top'][:10]}")
    if report["unmapped_events"]:
        print(f"Unmapped events ({len(report['unmapped_events'])}): {report['unmapped_events'][:3]}")
    print(f"SRAM touched: {report['sram_buckets_touched']}/{report['sram_buckets_total']} (256B buckets)")
    print(f"Report saved -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

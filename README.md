# HIFI-01 (Rockchip RKnanoD / C262) Reverse-Engineering Toolkit

Reverse-engineering tools, documentation, Unicorn-based stock firmware emulator, SRAM coexistence analyzer, and resource utilities for the **HIFI-01** DAP (Rockchip `RKnanoD` / `C262`, Dodocool DA106 clone, Realtek `ALC5633`, 1 MB SRAM, 14.56 GiB eMMC, 2.4" 320×240 LCD).

> **日本語概要**: Rockchip `RKnanoD` / `C262` 搭載 DAP（**HIFI-01** / Dodocool DA106 系）向けの解析ドキュメント、Unicorn 純正ファームウェアエミュレータ（GUI 付）、全 81 モジュールの SRAM 共存解析、RockUSB / SCSI ベンダーコマンド操作、リソース抽出・編集ツール群をまとめたリポジトリです。

> [!WARNING]
> **No firmware dumps or copyrighted vendor assets are included in this repository.**
> You must dump your own device's firmware and keep a read-only full backup before flashing anything. Modifying firmware carries a brick risk — use at your own risk.
>
> なお、このリポジトリには純正ファームウェアダンプや純正画像・UI アセットは一切含まれていません。必ずご自身の実機からフルバックアップを取得した上で自己責任でご利用ください。

## Key Findings (Summary)

- **Dual-slot firmware layout (real-hardware verified)**:
  - `Slot A` (`0x00000000`): `Sector 0`, `Mod 11` (USB), `Font`, `StrTbl`, `ROCK26IMAGERES`
  - `Slot B` (`0x01900000`): Active `Entry 0` (`0x03050000..0x0307bb78`)
- **81-module table (`0x00000208`, stride `0x20`)**: `core1 = 48`, `core2 = 10`, `rom_table = 7`, `empty = 16`. Heaviest Core 1 mode (`library_build`: `Mod 00 + 05 + 38`) uses ~581.5 KiB total code + data/BSS.
- **Fast Unicorn stock firmware emulator**: Targeted hooks run **22M steps in ~1.26 s** (vs ~45 s with global per-instruction hooks) and boot unmodified firmware through `WELCOME` → `MainMenu` → `MDBBuildWin`.

## Repository Layout

```text
tools/
  stock_emu.py                 # Fast Unicorn stock firmware emulator (CLI)
  stock_emu_gui.py             # Serverless tkinter GUI with LCD preview & event log
  analyze_sram_coexistence.py  # 81-module SRAM layout & mode coexistence analyzer
  analyze_firmware.py          # Firmware header & module table inspector
  disasm_info.py               # ARM/Thumb disassembly helper (Capstone)
  ghidra_import_overlays.py    # Ghidra overlay import script
  rockusb_probe.py             # RockUSB loader probe
  rockusb_write_range.py       # Targeted RockUSB sector range writer
  scsi_vendor_probe.py         # SCSI vendor command probe (USBSTOR / PEEK / FBDUMP)
  extract_rock26.py            # Extract ROCK26IMAGERES images
  patch_rock26.py              # Patch ROCK26IMAGERES images
  compact_rock26.py            # Repack/compact ROCK26IMAGERES
  extract_strtbl.py            # Extract UTF-16LE StrTbl strings
  patch_strtbl.py              # Patch UTF-16LE StrTbl strings
  patch_shinonome.py           # Update 12x12/16x16 bitmap fonts with Shinonome font
docs/
  01_device_profile.md         # Hardware profile
  02_firmware_and_hacking.md   # Flashing & recovery notes
  03_related_devices.md        # Related RKnanoD / C262 devices
  04_research_log.md           # Chronological research log
  05_firmware_dump_analysis.md # Dump structure
  06_code_analysis.md          # Code & control-flow notes
  07_firmware_architecture.md  # Overall architecture
  08_module_table.md           # 81-module table reference
  09_subsystems.md             # Subsystems (USB, SD/eMMC, UI, DB)
  10_resource_formats.md       # ROCK26IMAGERES, StrTbl, bitmap fonts
  11_cfw_roadmap_and_spec.md   # CFW design notes
  12_boot_and_system_regs.md   # Boot flow & RKnanoD registers
  13_display_and_input_hal.md  # LCD & button/wheel HAL
  14_audio_ipc_and_usb_adb.md  # Core2 IPC, audio, SCSI vendor commands
  15_sram_memory_map.md        # Exact 81-module SRAM memory map
analysis/
  modules.json                 # Parsed module metadata (no binary payloads)
  sram_coexistence.json        # SRAM coexistence matrix
  callgraph.json               # Static callgraph metadata
  hotspots.md                  # Hot function notes
  stock_emu_boot.json          # Sample emulator boot report
```

## Quick Start

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+ (Tkinter required for GUI).

```bash
uv sync
```

Place your own unmodified firmware dump at `backups/hifi01_fw_full52mb.bin` (gitignored), then:

```bash
# Run the stock firmware emulator GUI
uv run python tools/stock_emu_gui.py

# Run headless emulator benchmark (fast mode)
uv run python tools/stock_emu.py --steps 22000000

# Enable SRAM access heatmap tracking
uv run python tools/stock_emu.py --steps 500000 --heatmap

# Analyze 81-module SRAM coexistence
uv run python tools/analyze_sram_coexistence.py --verify
```

## Documentation

Most documents in `docs/` are currently written in **Japanese** (with English technical terms, addresses, and struct definitions).

## Questions & Contributions

If you have any questions about the HIFI-01 (`RKnanoD` / `C262`) hardware, firmware layout, or these tools, feel free to open an Issue — I'm happy to answer whatever I can!

> わからないことや気になる点があれば、Issue などで気軽に聞いてください。わかる範囲でお答えします！

## License

MIT License — see [LICENSE](LICENSE).

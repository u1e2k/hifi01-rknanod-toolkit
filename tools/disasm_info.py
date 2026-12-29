"""Static analysis helper for HIFI-01 (Rockchip RKnanoD / C262) ARM Cortex-M3 firmware."""

from __future__ import annotations

import pathlib
import re
import struct

from capstone import CS_ARCH_ARM, CS_MODE_MCLASS, CS_MODE_THUMB, Cs

FW_PATH = pathlib.Path("backups/hifi01_fw_full52mb.bin")
CODE_BASE_OFFSET = 0x00000200
CODE_END_OFFSET = 0x00179208


def dump_overlay_table(data: bytes) -> None:
    print("=== ModuleOverlay Table (starting at 0x00000200) ===")
    # Entry 0 @ 0x200: 0x03050000 (SP), 0x00000051 (Reset), 0x0307948c, 0x03050000, 0x0002bb78, 0x030a9004
    sp, rst = struct.unpack_from("<II", data, 0x200)
    print(f"BootHeader: SP=0x{sp:08x}, Reset=0x{rst:08x}")

    print("\nScanning non-zero 24-byte overlay records (0x00000218..0x00000740):")
    shown = 0
    for idx, off in enumerate(range(0x00000218, 0x00000740, 24)):
        a, b, c, d, e, f = struct.unpack_from("<IIIIII", data, off)
        if any((a, b, c, d, e, f)):
            # Typical RKnanoD overlay record:
            # load_addr (SRAM), code_size, file_off_? (0x030xxxxx), bss/data_addr, data_size, ...
            if (0x03000000 <= a <= 0x03200000) or (0x03000000 <= c <= 0x03200000):
                print(
                    f"  [{idx:02d}] @0x{off:04x}: "
                    f"0x{a:08x} 0x{b:08x} 0x{c:08x} 0x{d:08x} 0x{e:08x} 0x{f:08x}"
                )
                shown += 1
                if shown >= 20:
                    print("  ... (truncated)")
                    break


def disasm_sample(data: bytes, file_off: int, virt_addr: int, length: int = 48) -> None:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
    chunk = data[file_off : file_off + length]
    print(f"\n=== Disassembly @ file 0x{file_off:06x} (VA 0x{virt_addr:08x}) ===")
    for insn in md.disasm(chunk, virt_addr):
        raw = " ".join(f"{b:02x}" for b in insn.bytes)
        print(f"  0x{insn.address:08x}:  {raw:<14s}  {insn.mnemonic:<8s} {insn.op_str}")


def list_key_strings(data: bytes) -> None:
    code = data[:CODE_END_OFFSET]
    print("\n=== Interesting Debug / UI / Hardware Strings ===")
    keywords = [
        b"ALC5633",
        b"rockcodec",
        b"PowerManager",
        b"battery",
        b"UsbAdapterProbe",
        b"FwUpdate",
        b"MainMenu",
        b"MusicWin",
        b"SetCommon",
        b"LcdImage",
        b"LcdInterface",
        b"KEY",
        b"Key",
        b"Wheel",
        b"WHEEL",
        b"ADC",
        b"BL_",
        b"BackLight",
        b"Bright",
        b"DSD",
        b"FLAC",
        b"OPUS",
        b"M3U",
        b"EQ",
    ]
    for kw in keywords:
        hits = []
        for m in re.finditer(re.escape(kw), code):
            s = code[max(0, m.start() - 12) : min(len(code), m.start() + 48)]
            txt = "".join(chr(b) if 32 <= b < 127 else "." for b in s)
            hits.append((m.start(), txt))
        if hits:
            print(f"\n[{kw.decode()}] ({len(hits)} hits)")
            for off, txt in hits[:4]:
                print(f"  0x{off:06x}: {txt}")


def main() -> int:
    data = FW_PATH.read_bytes()
    dump_overlay_table(data)
    # RKnanoFW module 0 starts near 0x00000200 + 0x2000 or 0x00004000; check Reset offset 0x00000250
    disasm_sample(data, 0x00004050, 0x03004050, 48)
    list_key_strings(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

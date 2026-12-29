"""Patch UTF-16LE entries inside StrTbl (default: lang_04 Japanese) offline.

- Never overwrites the input firmware backup.
- Each StrTbl record is 258 bytes:
    [0..199]   : UTF-16LE null-padded text (max 99 chars + null terminator)
    [200..257] : 58-byte menu tree node metadata (MUST be preserved byte-for-byte!)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import struct

STRTBL_OFFSET = 0x0074CA14
BLOCK_HEADER_SKIP = 0x3A
ENTRY_SIZE = 258
TEXT_FIELD_SIZE = 200  # bytes 0..199 are text; bytes 200..257 are menu tree metadata!
MAX_CHARS = (TEXT_FIELD_SIZE - 2) // 2  # keep at least one UTF-16LE null terminator
SLOT_B_OFFSET = 0x01900000


def main() -> int:
    parser = argparse.ArgumentParser(description="Patch StrTbl UTF-16LE strings offline.")
    parser.add_argument("--fw", type=pathlib.Path, required=True)
    parser.add_argument("--out", type=pathlib.Path, required=True)
    parser.add_argument("--lang", type=int, default=4, help="Language index (4 = Japanese)")
    parser.add_argument("--overrides", type=pathlib.Path, required=True, help="JSON dict of index -> string")
    parser.add_argument("--mirror-slot-b", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.fw.resolve() == args.out.resolve():
        raise SystemExit("Refusing to overwrite input firmware file!")

    buf = bytearray(args.fw.read_bytes())
    lang_count = struct.unpack_from("<H", buf, STRTBL_OFFSET)[0]
    if not (0 <= args.lang < lang_count):
        raise ValueError(f"lang index {args.lang} out of range (0..{lang_count - 1})")

    lang_rel = struct.unpack_from("<I", buf, STRTBL_OFFSET + 2 + args.lang * 4)[0]
    lang_base = STRTBL_OFFSET + lang_rel + BLOCK_HEADER_SKIP

    overrides: dict[str, str] = json.loads(args.overrides.read_text(encoding="utf-8"))
    changed = 0
    for idx_str, new_text in sorted(overrides.items(), key=lambda kv: int(kv[0])):
        idx = int(idx_str)
        if len(new_text) > MAX_CHARS:
            raise ValueError(f"String [{idx}] too long ({len(new_text)} > {MAX_CHARS}): {new_text!r}")
        entry_off = lang_base + idx * ENTRY_SIZE
        # STRICTLY touch only bytes 0..199; preserve metadata bytes 200..257!
        old_raw = bytes(buf[entry_off : entry_off + TEXT_FIELD_SIZE])
        old_text = old_raw.decode("utf-16le", errors="replace").split("\x00", 1)[0]
        encoded = new_text.encode("utf-16le")
        new_raw = encoded + b"\x00" * (TEXT_FIELD_SIZE - len(encoded))
        if old_raw != new_raw:
            buf[entry_off : entry_off + TEXT_FIELD_SIZE] = new_raw
            if args.mirror_slot_b:
                buf[SLOT_B_OFFSET + entry_off : SLOT_B_OFFSET + entry_off + TEXT_FIELD_SIZE] = new_raw
            changed += 1
            print(f"  [{idx:03d}] {old_text!r} -> {new_text!r}")

    print(f"Total changed entries in lang_{args.lang:02d}: {changed}")
    if args.dry_run:
        print("Dry-run complete (no file written).")
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(buf)
    print(f"Wrote {args.out} ({len(buf):,} bytes, SHA-256={hashlib.sha256(buf).hexdigest()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

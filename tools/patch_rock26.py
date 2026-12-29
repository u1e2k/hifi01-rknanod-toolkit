"""Patch ROCK26IMAGERES RGB565 images inside a HIFI-01 firmware image (offline, non-destructive).

- Never overwrites the input firmware backup.
- Strictly verifies exact width x height match so no offsets shift.
- Updates Slot A (0x00000000) and optionally mirrors into Slot B (0x01900000).
"""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import struct

from PIL import Image

ROCK26_MAGIC = b"ROCK26IMAGERES  "
SLOT_B_OFFSET = 0x01900000


def rgb888_to_rgb565_be(img: Image.Image) -> bytes:
    rgb = img.convert("RGB")
    raw = rgb.tobytes()
    out = bytearray((len(raw) // 3) * 2)
    j = 0
    for i in range(0, len(raw), 3):
        r, g, b = raw[i], raw[i + 1], raw[i + 2]
        val = ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
        out[j] = (val >> 8) & 0xFF
        out[j + 1] = val & 0xFF
        j += 2
    return bytes(out)


def find_entry(data: bytes, base_offset: int, index: int) -> tuple[int, int, int, int, int]:
    count = struct.unpack_from("<I", data, base_offset + 16)[0]
    if not (0 <= index < count):
        raise ValueError(f"Image index {index} out of range (0..{count - 1})")
    w, h, flag, size, rel = struct.unpack_from("<HHIII", data, base_offset + 32 + index * 16)
    return w, h, flag, size, base_offset + rel


def main() -> int:
    parser = argparse.ArgumentParser(description="Patch an image inside ROCK26IMAGERES (offline).")
    parser.add_argument("--fw", type=pathlib.Path, required=True, help="Source firmware dump (read-only)")
    parser.add_argument("--out", type=pathlib.Path, required=True, help="Output patched firmware file")
    parser.add_argument(
        "--replace",
        action="append",
        required=True,
        metavar="INDEX=PNG_PATH",
        help="Image index and replacement PNG path (exact same width x height)",
    )
    parser.add_argument("--mirror-slot-b", action="store_true", help="Also patch Slot B at +0x01900000")
    parser.add_argument("--dry-run", action="store_true", help="Validate without writing output file")
    args = parser.parse_args()

    if args.fw.resolve() == args.out.resolve():
        raise SystemExit("Refusing to overwrite input firmware file! Specify a separate --out path.")

    buf = bytearray(args.fw.read_bytes())
    base_a = bytes(buf).find(ROCK26_MAGIC)
    if base_a < 0:
        raise RuntimeError("ROCK26IMAGERES magic not found in Slot A.")

    has_slot_b = len(buf) >= SLOT_B_OFFSET + base_a + 32 and buf[SLOT_B_OFFSET + base_a : SLOT_B_OFFSET + base_a + 16] == ROCK26_MAGIC

    total_changed_bytes = 0
    for spec in args.replace:
        idx_str, png_str = spec.split("=", 1)
        idx = int(idx_str)
        png_path = pathlib.Path(png_str)
        w, h, flag, size, abs_a = find_entry(buf, base_a, idx)
        expected = w * h * 2
        if size < expected:
            raise ValueError(f"Entry {idx} size {size} < expected {expected}")

        img = Image.open(png_path)
        if img.size != (w, h):
            raise ValueError(f"Image size mismatch for index {idx}: got {img.size}, expected ({w}, {h})")

        new_bytes = rgb888_to_rgb565_be(img)
        old_bytes = bytes(buf[abs_a : abs_a + expected])
        diff = sum(1 for a, b in zip(old_bytes, new_bytes) if a != b)
        total_changed_bytes += diff
        print(f"[Slot A] index={idx:3d} ({w}x{h}) @ 0x{abs_a:08x}: changed {diff:,}/{expected:,} bytes")
        buf[abs_a : abs_a + expected] = new_bytes

        if args.mirror_slot_b:
            if not has_slot_b:
                raise RuntimeError("Slot B ROCK26IMAGERES not found in firmware image.")
            abs_b = SLOT_B_OFFSET + abs_a
            buf[abs_b : abs_b + expected] = new_bytes
            print(f"[Slot B] index={idx:3d} ({w}x{h}) @ 0x{abs_b:08x}: mirrored {expected:,} bytes")

    print(f"Total Slot A changed bytes: {total_changed_bytes:,}")
    if args.dry_run:
        print("Dry-run complete (no file written).")
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(buf)
    print(f"Wrote {args.out} ({len(buf):,} bytes, SHA-256={hashlib.sha256(buf).hexdigest()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

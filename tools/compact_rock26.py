"""Compact ROCK26IMAGERES in-place by deduplicating exact blobs and (optionally)
quantizing the 101-frame volume gauge (indices 336..436, 9.86 MiB raw).

Zero ARM code changes:
- Keeps the exact ROCK26IMAGERES region bounds (0x008c5a2c .. 0x018de4d0).
- Rewrites each 16-byte entry's rel_offset to share identical pixel blobs.
- Zero-fills the newly reclaimed free tail at the end of ROCK26IMAGERES.
- Reports exact reclaimed bytes & equivalent count of 320x240 images.
- Strictly refuses to overwrite the input firmware file.
"""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import struct

ROCK26_MAGIC = b"ROCK26IMAGERES  "
ROCK26_REGION_SIZE = 0x01018AA4  # Entry 3 size in Slot A header
SLOT_B_OFFSET = 0x01900000
VOL_START = 336
VOL_END = 436  # inclusive (101 frames: 0..100)


def compact_rock26(buf: bytearray, base_off: int, vol_step: int) -> tuple[int, int, int, int]:
    magic = bytes(buf[base_off : base_off + 16])
    if magic != ROCK26_MAGIC:
        raise RuntimeError(f"Unexpected ROCK26 magic at 0x{base_off:08x}: {magic!r}")

    count = struct.unpack_from("<I", buf, base_off + 16)[0]
    table_off = base_off + 32

    entries: list[tuple[int, int, int, int, int]] = []
    orig_blobs: list[bytes] = []
    for i in range(count):
        w, h, fl, sz, rel = struct.unpack_from("<HHIII", buf, table_off + i * 16)
        entries.append((w, h, fl, sz, rel))
        orig_blobs.append(bytes(buf[base_off + rel : base_off + rel + sz]) if sz > 0 else b"")

    # Find first pixel data offset (preserve header/table padding exactly)
    data_start_rel = min((e[4] for e in entries if e[3] > 0), default=32 + count * 16)
    orig_end_rel = max((e[4] + e[3] for e in entries if e[3] > 0), default=data_start_rel)

    # Optionally remap volume gauge frames 336..436 to nearest multiple of vol_step
    blob_for_idx: list[bytes] = []
    for i in range(count):
        if vol_step > 1 and VOL_START <= i <= VOL_END:
            v = i - VOL_START
            snapped = min(100, round(v / vol_step) * vol_step)
            blob_for_idx.append(orig_blobs[VOL_START + snapped])
        else:
            blob_for_idx.append(orig_blobs[i])

    # Deduplicate by exact blob content
    blob_to_rel: dict[bytes, int] = {}
    new_region = bytearray(ROCK26_REGION_SIZE)
    new_region[:data_start_rel] = buf[base_off : base_off + data_start_rel]
    write_rel = data_start_rel
    unique_count = 0

    for i, (w, h, fl, sz, old_rel) in enumerate(entries):
        if sz == 0:
            new_rel = old_rel
        else:
            blob = blob_for_idx[i]
            if len(blob) != sz:
                raise RuntimeError(f"Blob size mismatch at index {i}: {len(blob)} != {sz}")
            if blob in blob_to_rel:
                new_rel = blob_to_rel[blob]
            else:
                # Keep 4-byte alignment
                if write_rel % 4 != 0:
                    write_rel += 4 - (write_rel % 4)
                if write_rel + sz > ROCK26_REGION_SIZE:
                    raise RuntimeError("Compacted ROCK26 overflowed region bounds!")
                new_region[write_rel : write_rel + sz] = blob
                new_rel = write_rel
                blob_to_rel[blob] = new_rel
                write_rel += sz
                unique_count += 1
        struct.pack_into("<HHIII", new_region, 32 + i * 16, w, h, fl, sz, new_rel)

    buf[base_off : base_off + ROCK26_REGION_SIZE] = new_region
    reclaimed = orig_end_rel - write_rel
    return count, unique_count, write_rel, reclaimed


def main() -> int:
    parser = argparse.ArgumentParser(description="Compact ROCK26IMAGERES via dedup + optional volume-gauge step.")
    parser.add_argument("--fw", type=pathlib.Path, required=True)
    parser.add_argument("--out", type=pathlib.Path, required=True)
    parser.add_argument("--vol-step", type=int, default=5, help="1=lossless dedup only, 5=21 vol frames, 10=11 vol frames")
    parser.add_argument("--mirror-slot-b", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.fw.resolve() == args.out.resolve():
        raise SystemExit("Refusing to overwrite input firmware file!")
    if args.vol_step < 1:
        raise SystemExit("--vol-step must be >= 1")

    buf = bytearray(args.fw.read_bytes())
    base_a = bytes(buf).find(ROCK26_MAGIC)
    if base_a < 0:
        raise RuntimeError("ROCK26IMAGERES not found in Slot A.")

    count, uniq, new_end_rel, reclaimed = compact_rock26(buf, base_a, args.vol_step)
    free_total = ROCK26_REGION_SIZE - new_end_rel
    eq_screens = free_total // (320 * 240 * 2)
    print(f"=== ROCK26IMAGERES Compaction (vol_step={args.vol_step}) ===")
    print(f"  Entries          : {count} (unique blobs: {uniq})")
    print(f"  New used end     : 0x{new_end_rel:08x} / 0x{ROCK26_REGION_SIZE:08x} ({new_end_rel / 1024 / 1024:.2f} MiB)")
    print(f"  Reclaimed bytes  : {reclaimed:,} B ({reclaimed / 1024 / 1024:.2f} MiB)")
    print(f"  Total free tail  : {free_total:,} B ({free_total / 1024 / 1024:.2f} MiB ~= {eq_screens} x 320x240 screens!)")

    if args.mirror_slot_b:
        base_b = SLOT_B_OFFSET + base_a
        buf[base_b : base_b + ROCK26_REGION_SIZE] = buf[base_a : base_a + ROCK26_REGION_SIZE]
        print(f"  Mirrored Slot B  : 0x{base_b:08x}")

    if args.dry_run:
        print("Dry-run complete (no file written).")
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(buf)
    print(f"Wrote {args.out} ({len(buf):,} bytes, SHA-256={hashlib.sha256(buf).hexdigest()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Extract ROCK26IMAGERES RGB565 images from a HIFI-01 firmware dump to PNG files."""

from __future__ import annotations

import argparse
import json
import pathlib
import struct

from PIL import Image

DEFAULT_FW = pathlib.Path("backups/hifi01_fw_first32mb.bin")
DEFAULT_OUT = pathlib.Path("extracted/images")
ROCK26_MAGIC = b"ROCK26IMAGERES  "


def rgb565_to_rgb888(raw: bytes, width: int, height: int) -> Image.Image:
    expected = width * height * 2
    if len(raw) < expected:
        raise ValueError(f"Pixel data too short: got {len(raw)}, expected {expected}")
    # Pillow supports BGR;16 / RGB;16 raw mode; decode explicitly for exact R/G/B bit expansion
    out = bytearray(width * height * 3)
    mv = memoryview(raw)
    j = 0
    for i in range(0, expected, 2):
        # ROCK26IMAGERES on HIFI-01 stores big-endian RGB565 (>H)
        val = (mv[i] << 8) | mv[i + 1]
        r = ((val >> 11) & 0x1F) * 255 // 31
        g = ((val >> 5) & 0x3F) * 255 // 63
        b = (val & 0x1F) * 255 // 31
        out[j] = r
        out[j + 1] = g
        out[j + 2] = b
        j += 3
    return Image.frombytes("RGB", (width, height), bytes(out))


def extract_all(fw_path: pathlib.Path, out_dir: pathlib.Path, base_offset: int | None = None) -> list[dict]:
    data = fw_path.read_bytes()
    if base_offset is None:
        base_offset = data.find(ROCK26_MAGIC)
        if base_offset < 0:
            raise RuntimeError("ROCK26IMAGERES magic not found in firmware image.")

    magic = data[base_offset : base_offset + 16]
    if magic != ROCK26_MAGIC:
        raise RuntimeError(f"Unexpected magic at 0x{base_offset:x}: {magic!r}")

    count = struct.unpack_from("<I", data, base_offset + 16)[0]
    print(f"Found ROCK26IMAGERES at 0x{base_offset:08x}: {count} images")

    out_dir.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []
    entry_table = base_offset + 32

    for idx in range(count):
        width, height, flag, size, rel_offset = struct.unpack_from("<HHIII", data, entry_table + idx * 16)
        abs_offset = base_offset + rel_offset
        if width == 0 or height == 0 or size == 0:
            manifest.append(
                {
                    "index": idx,
                    "width": width,
                    "height": height,
                    "flag": flag,
                    "size": size,
                    "rel_offset": f"0x{rel_offset:08x}",
                    "abs_offset": f"0x{abs_offset:08x}",
                    "file": None,
                    "note": "empty",
                }
            )
            continue

        expected_rgb565 = width * height * 2
        if size < expected_rgb565:
            manifest.append(
                {
                    "index": idx,
                    "width": width,
                    "height": height,
                    "flag": flag,
                    "size": size,
                    "rel_offset": f"0x{rel_offset:08x}",
                    "abs_offset": f"0x{abs_offset:08x}",
                    "file": None,
                    "note": f"size mismatch (expected >= {expected_rgb565})",
                }
            )
            continue

        img = rgb565_to_rgb888(data[abs_offset : abs_offset + expected_rgb565], width, height)
        filename = f"{idx:03d}_{width}x{height}.png"
        img.save(out_dir / filename)
        manifest.append(
            {
                "index": idx,
                "width": width,
                "height": height,
                "flag": flag,
                "size": size,
                "rel_offset": f"0x{rel_offset:08x}",
                "abs_offset": f"0x{abs_offset:08x}",
                "file": filename,
                "note": "ok" if size == expected_rgb565 else f"extra_bytes={size - expected_rgb565}",
            }
        )

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    ok_count = sum(1 for m in manifest if m["file"] is not None)
    print(f"Extracted {ok_count}/{count} images to {out_dir}")
    print(f"Manifest written to {manifest_path}")
    return manifest


def build_contact_sheet(out_dir: pathlib.Path, manifest: list[dict], cols: int = 12, cell: int = 96) -> None:
    items = [m for m in manifest if m["file"] is not None]
    if not items:
        return
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell, rows * cell), (32, 32, 36))
    for i, item in enumerate(items):
        r, c = divmod(i, cols)
        img = Image.open(out_dir / item["file"])
        img.thumbnail((cell - 6, cell - 6))
        ox = c * cell + (cell - img.width) // 2
        oy = r * cell + (cell - img.height) // 2
        sheet.paste(img, (ox, oy))
    sheet_path = out_dir / "_contact_sheet.png"
    sheet.save(sheet_path)
    print(f"Contact sheet written to {sheet_path} ({sheet.width}x{sheet.height})")


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract ROCK26IMAGERES RGB565 images from HIFI-01 firmware")
    parser.add_argument("--fw", type=pathlib.Path, default=DEFAULT_FW)
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    parser.add_argument("--offset", type=lambda s: int(s, 0), default=None)
    args = parser.parse_args()

    manifest = extract_all(args.fw, args.out, args.offset)
    build_contact_sheet(args.out, manifest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Inject Public Domain Shinonome 12x12 and 16x16 bitmap fonts into HIFI-01 firmware (offline).

- Reads raw .bit source files from assets/fonts/shinonome/.
- Updates Font 1 (12x12 @ 0x00179208, stride 32) and Font 2 (16x16 @ 0x0037ae0e, stride 33).
- Generates a side-by-side BEFORE vs AFTER preview PNG (extracted/font_compare_shinonome.png).
- Never overwrites the input firmware file.
"""

from __future__ import annotations

import argparse
import hashlib
import pathlib

from PIL import Image, ImageDraw

FONT1_OFFSET = 0x00179208
FONT1_STRIDE = 32
FONT2_OFFSET = 0x0037AE0E
FONT2_STRIDE = 33
SLOT_B_OFFSET = 0x01900000

SHINONOME_DIR = pathlib.Path("assets/fonts/shinonome")


def parse_bit_file(path: pathlib.Path, mode: str) -> dict[int, list[str]]:
    """Parse Shinonome .bit file -> {unicode_codepoint: [row_str, ...]}."""
    glyphs: dict[int, list[str]] = {}
    lines = path.read_text(encoding="ascii", errors="ignore").splitlines()
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        if line.startswith("STARTCHAR "):
            char_tag = line.split(" ", 1)[1].strip()
            encoding = None
            bitmap: list[str] = []
            i += 1
            while i < n and not lines[i].startswith("ENDCHAR"):
                if lines[i].startswith("ENCODING "):
                    encoding = int(lines[i].split(" ", 1)[1].strip())
                elif lines[i] == "BITMAP":
                    i += 1
                    while i < n and not lines[i].startswith("ENDCHAR"):
                        bitmap.append(lines[i].strip())
                        i += 1
                    break
                i += 1

            cp: int | None = None
            if mode == "latin1":
                if encoding is not None and 0x20 <= encoding <= 0xFF:
                    cp = encoding
            elif mode == "jisx0208":
                if len(char_tag) == 4:
                    try:
                        hi = int(char_tag[:2], 16)
                        lo = int(char_tag[2:], 16)
                        ch = (b"\x1b$B" + bytes([hi, lo]) + b"\x1b(B").decode("iso2022_jp")
                        if len(ch) == 1:
                            cp = ord(ch)
                    except (ValueError, UnicodeDecodeError):
                        cp = None

            if cp is not None and bitmap:
                glyphs[cp] = bitmap
        i += 1
    return glyphs


def encode_glyph(rows: list[str], height: int, stride: int, is_latin: bool) -> bytes:
    """Convert Shinonome ASCII bitmap rows ('.' / '@') to HIFI-01 BE 1bpp glyph record."""
    rec = bytearray(stride)
    max_used_x = -1
    min_used_x = 16
    for ry in range(min(height, len(rows))):
        for rx, ch in enumerate(rows[ry][:16]):
            if ch != ".":
                if rx < min_used_x:
                    min_used_x = rx
                if rx > max_used_x:
                    max_used_x = rx

    if max_used_x < 0:
        # Blank glyph (e.g., space)
        rec[height * 2] = 0x80
        return bytes(rec)

    # Shift tight to left edge for Latin proportional look, keep CJK anchored
    shift = min_used_x if is_latin else 0
    for ry in range(min(height, len(rows))):
        word = 0
        for rx, ch in enumerate(rows[ry][:16]):
            if ch != ".":
                nx = rx - shift
                if 0 <= nx < 16:
                    word |= 1 << (15 - nx)
        rec[ry * 2] = (word >> 8) & 0xFF
        rec[ry * 2 + 1] = word & 0xFF

    # Keep Shinonome's crisp native horizontal spacing for Latin/digits by adding right-side padding
    latin_pad = 1 if height == 12 else 2
    width = (max_used_x - shift + 1 + latin_pad) if is_latin else min(height, max_used_x + 1)
    width = max(1, min(height, width))
    rec[height * 2] = 0x80 | width
    return bytes(rec)


def render_comparison(orig: bytes, patched: bytes, out_png: pathlib.Path) -> None:
    sample = "HIFI-01 音楽再生 設定 本体情報 初期化 あいうえお 漢字表示"
    scale = 3
    cell_w, cell_h = 16, 16
    pad = 4
    rows_spec = [
        ("Stock Font1 (12x12)", orig, FONT1_OFFSET, FONT1_STRIDE, 12, (190, 195, 205)),
        ("Shinonome12 (12x12)", patched, FONT1_OFFSET, FONT1_STRIDE, 12, (255, 196, 120)),
        ("Stock Font2 (16x16)", orig, FONT2_OFFSET, FONT2_STRIDE, 16, (190, 195, 205)),
        ("Shinonome16 (16x16)", patched, FONT2_OFFSET, FONT2_STRIDE, 16, (125, 218, 255)),
    ]

    w = len(sample) * (cell_w * scale + pad) + 20
    h = len(rows_spec) * (cell_h * scale + 26) + 20
    img = Image.new("RGB", (w, h), (18, 20, 26))
    draw = ImageDraw.Draw(img)

    for r_idx, (label, buf, base, stride, gh, color) in enumerate(rows_spec):
        y0 = 14 + r_idx * (cell_h * scale + 26)
        for c_idx, ch in enumerate(sample):
            cp = ord(ch)
            g = buf[base + cp * stride : base + cp * stride + stride]
            x0 = 10 + c_idx * (cell_w * scale + pad)
            draw.rectangle([x0 - 1, y0 - 1, x0 + cell_w * scale, y0 + cell_h * scale], outline=(42, 46, 56))
            for ry in range(gh):
                word = (g[ry * 2] << 8) | g[ry * 2 + 1]
                for rx in range(16):
                    if (word >> (15 - rx)) & 1:
                        draw.rectangle(
                            [x0 + rx * scale, y0 + ry * scale, x0 + rx * scale + scale - 1, y0 + ry * scale + scale - 1],
                            fill=color,
                        )

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)
    print(f"Saved comparison preview: {out_png}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Inject Shinonome 12x12 and 16x16 fonts offline.")
    parser.add_argument("--fw", type=pathlib.Path, required=True)
    parser.add_argument("--out", type=pathlib.Path, required=True)
    parser.add_argument("--preview", type=pathlib.Path, default=pathlib.Path("extracted/font_compare_shinonome.png"))
    parser.add_argument("--mirror-slot-b", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.fw.resolve() == args.out.resolve():
        raise SystemExit("Refusing to overwrite input firmware file!")

    orig = args.fw.read_bytes()
    buf = bytearray(orig)

    sets = [
        ("Font1 (12x12)", FONT1_OFFSET, FONT1_STRIDE, 12, SHINONOME_DIR / "12/latin1/font_src.bit", SHINONOME_DIR / "12/kanjic/font_src.bit"),
        ("Font2 (16x16)", FONT2_OFFSET, FONT2_STRIDE, 16, SHINONOME_DIR / "16/latin1/font_src.bit", SHINONOME_DIR / "16/kanjic/font_src.bit"),
    ]

    for label, base, stride, gh, latin_path, kanji_path in sets:
        latin = parse_bit_file(latin_path, "latin1")
        kanji = parse_bit_file(kanji_path, "jisx0208")
        # Keep space clean, inject Latin-1 + JIS X 0208
        for cp, rows in latin.items():
            if cp == 0x20:
                continue
            rec = encode_glyph(rows, gh, stride, is_latin=True)
            off = base + cp * stride
            buf[off : off + stride] = rec
            if args.mirror_slot_b:
                buf[SLOT_B_OFFSET + off : SLOT_B_OFFSET + off + stride] = rec
        for cp, rows in kanji.items():
            rec = encode_glyph(rows, gh, stride, is_latin=False)
            off = base + cp * stride
            buf[off : off + stride] = rec
            if args.mirror_slot_b:
                buf[SLOT_B_OFFSET + off : SLOT_B_OFFSET + off + stride] = rec
        print(f"{label}: injected {len(latin) - 1} Latin-1 + {len(kanji)} JIS X 0208 glyphs")

    render_comparison(orig, bytes(buf), args.preview)

    if args.dry_run:
        print("Dry-run complete (no firmware written).")
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(buf)
    print(f"Wrote {args.out} ({len(buf):,} bytes, SHA-256={hashlib.sha256(buf).hexdigest()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

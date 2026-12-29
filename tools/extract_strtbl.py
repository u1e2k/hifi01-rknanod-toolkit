"""Extract UTF-16LE multi-language string table (StrTbl) from HIFI-01 firmware dump."""

from __future__ import annotations

import argparse
import json
import pathlib
import struct

DEFAULT_FW = pathlib.Path("backups/hifi01_fw_full52mb.bin")
DEFAULT_OUT = pathlib.Path("extracted/strings")
STRTBL_OFFSET = 0x0074CA14
STRTBL_SIZE = 0x00179018
ENTRY_SIZE = 258  # 129 UTF-16LE chars (285 * 258 = 73,530 = 0x11f3a)
# Relative offset of the first string entry inside each 0x11f3a-byte block
# Verified against 'Direction Setting': (0x324cc - 0x56) % 0x11f3a = 0xe602; 0xe602 - 0x3a = 0xe5c8 = 228 * 258
BLOCK_HEADER_SKIP = 0x3A


def extract_strings(fw_path: pathlib.Path, out_dir: pathlib.Path, offset: int = STRTBL_OFFSET) -> dict:
    data = fw_path.read_bytes()
    blob = data[offset : offset + STRTBL_SIZE]

    lang_count = struct.unpack_from("<H", blob, 0)[0]
    offsets = [struct.unpack_from("<I", blob, 2 + i * 4)[0] for i in range(lang_count)]
    print(f"StrTbl at 0x{offset:08x}: lang_count={lang_count}, first_off=0x{offsets[0]:x}")

    out_dir.mkdir(parents=True, exist_ok=True)
    all_langs: dict[str, list[str]] = {}
    summary_lines = [
        "# HIFI-01 StrTbl 抽出サマリー",
        "",
        f"- 開始オフセット: `0x{offset:08x}`",
        f"- テーブルサイズ: `0x{STRTBL_SIZE:x}` ({STRTBL_SIZE:,} bytes)",
        f"- 言語数: **{lang_count}**",
        f"- 1言語ブロック長: `0x{offsets[1] - offsets[0]:x}` ({offsets[1] - offsets[0]:,} bytes = {(offsets[1] - offsets[0]) // ENTRY_SIZE} エントリ × {ENTRY_SIZE} bytes)",
        "",
        "| Lang | Offset | Non-empty | Sample [0] | Sample [228] (Direction Setting) |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]

    for idx, block_start in enumerate(offsets):
        block_end = offsets[idx + 1] if idx + 1 < len(offsets) else STRTBL_SIZE
        block = blob[block_start:block_end]

        entries: list[str] = []
        pos = BLOCK_HEADER_SKIP
        while pos + ENTRY_SIZE <= len(block):
            raw = block[pos : pos + ENTRY_SIZE]
            text = raw.decode("utf-16le", errors="replace").split("\x00", 1)[0].strip("\x00")
            entries.append(text)
            pos += ENTRY_SIZE

        non_empty = [s for s in entries if s.strip()]
        lang_key = f"lang_{idx:02d}"
        all_langs[lang_key] = entries

        txt_path = out_dir / f"{lang_key}.txt"
        lines = [f"[{i:03d}] {s}" for i, s in enumerate(entries) if s.strip()]
        txt_path.write_text("\n".join(lines), encoding="utf-8")

        s0 = (entries[0] if entries else "").replace("|", "\\|")
        s228 = (entries[228] if len(entries) > 228 else "").replace("|", "\\|")
        summary_lines.append(f"| `{lang_key}` | `0x{block_start:06x}` | {len(non_empty)} | `{s0}` | `{s228}` |")

    json_path = out_dir / "strings_all.json"
    json_path.write_text(json.dumps(all_langs, indent=2, ensure_ascii=False), encoding="utf-8")

    summary_path = out_dir / "_summary.md"
    summary_path.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

    print(f"Extracted {lang_count} languages to {out_dir}")
    print(f"Summary: {summary_path}")
    return all_langs


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract UTF-16LE StrTbl from HIFI-01 firmware dump")
    parser.add_argument("--fw", type=pathlib.Path, default=DEFAULT_FW)
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    parser.add_argument("--offset", type=lambda s: int(s, 0), default=STRTBL_OFFSET)
    args = parser.parse_args()

    extract_strings(args.fw, args.out, args.offset)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

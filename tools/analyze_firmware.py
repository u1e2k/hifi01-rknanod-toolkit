"""Overlay-aware static analyzer for HIFI-01 (Rockchip RKnanoD / C262) firmware.

Parses all 81 ModuleOverlay records at 0x00000208, maps each module to its exact
SRAM execution address, disassembles Thumb-2 code via Capstone (with skipdata for
inline literal pools), builds the function call graph, resolves PC-relative string
XREFs, and writes structured reports under analysis/.

Read-only with respect to backups/hifi01_fw_full52mb.bin.
"""

from __future__ import annotations

import bisect
import json
import pathlib
import re
import struct
from dataclasses import dataclass, field

from capstone import CS_ARCH_ARM, CS_MODE_MCLASS, CS_MODE_THUMB, Cs

FW_PATH = pathlib.Path("backups/hifi01_fw_full52mb.bin")
OUT_DIR = pathlib.Path("analysis")

CODE_SEC_START = 0x00000200
CODE_SEC_END = 0x00179208
OVERLAY_HDR_OFF = 0x00000200
OVERLAY_TBL_OFF = 0x00000208
BASE_ADJ = 0x0304FE00  # file_offset = load_addr - BASE_ADJ

SRC_PATH_RE = re.compile(rb"[A-Za-z0-9_.\\/-]{3,80}\.c\b")
ASCII_STR_RE = re.compile(rb"[\x20-\x7e]{4,}")
BL_IMM_RE = re.compile(r"^#?(0x[0-9a-fA-F]+|\d+)$")
PC_LDR_RE = re.compile(r"\[pc,\s*#(-?0x[0-9a-fA-F]+|-?\d+)\]")

HOTSPOT_KEYWORDS = (
    "FwUpdate",
    "MainMenu",
    "MusicWin",
    "MusicLrc",
    "SetCommon",
    "ALC5633",
    "rockcodec",
    "LcdImage",
    "LcdInterface",
    "PowerManager",
    "battery",
    "UsbAdapterProbe",
    "KeyDevice",
)


@dataclass
class ModuleInfo:
    index: int
    code_load_addr: int
    code_exec_addr: int
    code_size: int
    data_load_addr: int
    data_exec_addr: int
    data_size: int
    bss_exec_addr: int
    bss_size: int
    code_file_off: int
    data_file_off: int
    src_paths: list[str] = field(default_factory=list)
    strings: list[str] = field(default_factory=list)
    inferred_name: str = ""
    code_bytes: bytes = b""
    data_bytes: bytes = b""
    decode_total_bytes: int = 0
    decode_skip_bytes: int = 0


def read_c_string(buf: bytes, rel_off: int, max_len: int = 128) -> str | None:
    if rel_off < 0 or rel_off >= len(buf):
        return None
    end = buf.find(b"\x00", rel_off, min(len(buf), rel_off + max_len))
    if end == -1:
        end = min(len(buf), rel_off + max_len)
    raw = buf[rel_off:end]
    if len(raw) < 4:
        return None
    # Require mostly printable ASCII
    printable = sum(1 for b in raw if 0x20 <= b <= 0x7E or b in (0x09, 0x0A, 0x0D))
    if printable < len(raw) or printable < 4:
        return None
    return raw.decode("ascii", errors="ignore").strip()


def clean_src_path(raw: str) -> str:
    # Strip garbage leading prefixes before '..\' if present
    idx = raw.find("..\\")
    if idx > 0:
        return raw[idx:]
    return raw


def infer_module_name(mod: ModuleInfo) -> str:
    if mod.index == 0:
        return "kernel_resident"
    if mod.src_paths:
        stem = pathlib.PureWindowsPath(mod.src_paths[0]).stem
        return stem
    # Fallback heuristics from notable strings
    joined = " ".join(mod.strings[:40])
    for kw in (
        "DSDIFF",
        "DSF",
        "FLAC",
        "ALAC",
        "APE",
        "OGG",
        "AAC",
        "WMA",
        "MP3",
        "WAV",
        "Bluetooth",
        "USB",
        "JPEG",
        "BMP",
        "Thumbnail",
        "ID3",
        "CUE",
        "Record",
        "EBook",
        "Game",
    ):
        if kw.lower() in joined.lower():
            return f"mod_{kw.lower()}"
    if "U:\\RECORD" in joined and "FM" in joined:
        return "mod_fm_record"
    if "totalFmfile" in joined or "_FM_RECORD_" in joined:
        return "mod_fm_ui"
    if "HifiFileOpen" in joined:
        return f"hifi_decoder_{mod.index:02d}"
    if mod.code_size == 0 and mod.data_size == 0 and mod.bss_size == 0:
        return "empty"
    if mod.code_size == 0:
        return "data_only"
    return f"overlay_{mod.index:02d}"


def parse_modules(fw: bytes) -> tuple[int, list[ModuleInfo]]:
    base_va, mod_count = struct.unpack_from("<II", fw, OVERLAY_HDR_OFF)
    print(f"Overlay table: base_va=0x{base_va:08x}, mod_count={mod_count}")
    modules: list[ModuleInfo] = []
    oob_errors: list[str] = []

    for i in range(mod_count):
        vals = struct.unpack_from("<8I", fw, OVERLAY_TBL_OFF + i * 32)
        c_load, c_exec, c_size, d_load, d_exec, d_size, b_exec, b_size = vals
        c_foff = c_load - BASE_ADJ if c_size > 0 else 0
        d_foff = d_load - BASE_ADJ if d_size > 0 else 0

        if c_size > 0 and not (CODE_SEC_START <= c_foff and c_foff + c_size <= CODE_SEC_END):
            oob_errors.append(
                f"mod {i} code OOB: load=0x{c_load:08x} foff=0x{c_foff:08x} size=0x{c_size:x}"
            )
        if d_size > 0 and not (CODE_SEC_START <= d_foff and d_foff + d_size <= CODE_SEC_END):
            oob_errors.append(
                f"mod {i} data OOB: load=0x{d_load:08x} foff=0x{d_foff:08x} size=0x{d_size:x}"
            )

        c_bytes = fw[c_foff : c_foff + c_size] if c_size > 0 and CODE_SEC_START <= c_foff else b""
        d_bytes = fw[d_foff : d_foff + d_size] if d_size > 0 and CODE_SEC_START <= d_foff else b""

        combined = c_bytes + b"\x00" + d_bytes
        raw_paths = sorted(set(clean_src_path(m.group().decode("ascii", "ignore")) for m in SRC_PATH_RE.finditer(combined)))
        # Keep unique strings (length >= 4) up to a generous cap for summary
        seen_s: set[str] = set()
        strings: list[str] = []
        for m in ASCII_STR_RE.finditer(combined):
            s = m.group().decode("ascii", "ignore").strip()
            if len(s) >= 4 and s not in seen_s:
                seen_s.add(s)
                strings.append(s)

        mod = ModuleInfo(
            index=i,
            code_load_addr=c_load,
            code_exec_addr=c_exec,
            code_size=c_size,
            data_load_addr=d_load,
            data_exec_addr=d_exec,
            data_size=d_size,
            bss_exec_addr=b_exec,
            bss_size=b_size,
            code_file_off=c_foff,
            data_file_off=d_foff,
            src_paths=raw_paths,
            strings=strings,
            code_bytes=c_bytes,
            data_bytes=d_bytes,
        )
        mod.inferred_name = infer_module_name(mod)
        modules.append(mod)

    if oob_errors:
        print("WARNING: Out-of-bounds module offsets detected:")
        for err in oob_errors:
            print("  " + err)
        raise RuntimeError(f"{len(oob_errors)} module offset(s) fell outside [0x{CODE_SEC_START:x}, 0x{CODE_SEC_END:x}]")

    return base_va, modules


def resolve_ptr_string(ptr: int, mod: ModuleInfo, mod0: ModuleInfo) -> str | None:
    regions = [
        (mod.code_exec_addr, mod.code_bytes),
        (mod.data_exec_addr, mod.data_bytes),
    ]
    if mod.index != 0:
        regions.append((mod0.code_exec_addr, mod0.code_bytes))
        regions.append((mod0.data_exec_addr, mod0.data_bytes))

    for base, buf in regions:
        if buf and base <= ptr < base + len(buf):
            s = read_c_string(buf, ptr - base)
            if s is not None:
                return s
    return None


def analyze_module_code(
    mod: ModuleInfo,
    mod0: ModuleInfo,
    md: Cs,
) -> tuple[dict[int, dict], set[int]]:
    """Disassemble a module and return (functions_dict, kernel_targets_seen)."""
    if not mod.code_bytes:
        return {}, set()

    exec_start = mod.code_exec_addr
    exec_end = exec_start + mod.code_size
    k_start = mod0.code_exec_addr
    k_end = k_start + mod0.code_size

    insns = list(md.disasm(mod.code_bytes, exec_start))
    skip_bytes = sum(ins.size for ins in insns if ins.mnemonic == ".byte")
    mod.decode_total_bytes = mod.code_size
    mod.decode_skip_bytes = skip_bytes

    func_entries: set[int] = set()
    bl_sites: list[tuple[int, int]] = []  # (site_addr, target_addr)
    str_sites: list[tuple[int, str]] = []  # (site_addr, resolved_str)
    kernel_targets: set[int] = set()

    # Pass 1: find prologues, BL targets, and PC-relative literal pool string XREFs
    for insn in insns:
        mnem = insn.mnemonic
        if mnem == ".byte":
            continue

        if mnem in ("push", "push.w") and "lr" in insn.op_str:
            func_entries.add(insn.address)
        elif mnem == "bl":
            m = BL_IMM_RE.match(insn.op_str.strip())
            if m:
                tgt = int(m.group(1), 0) & ~1
                bl_sites.append((insn.address, tgt))
                if exec_start <= tgt < exec_end:
                    func_entries.add(tgt)
                elif k_start <= tgt < k_end:
                    kernel_targets.add(tgt)
        elif mnem in ("adr", "adr.w"):
            # Capstone emits: adr r0, #0x4c (PC-relative offset from Align(PC, 4))
            parts = insn.op_str.split(",")
            if len(parts) == 2:
                imm_str = parts[1].strip().lstrip("#")
                try:
                    imm = int(imm_str, 0)
                    target_addr = ((insn.address + 4) & ~3) + imm
                    s = resolve_ptr_string(target_addr, mod, mod0)
                    if s is not None:
                        str_sites.append((insn.address, s))
                except ValueError:
                    pass
        elif mnem in ("ldr", "ldr.w") and "[pc," in insn.op_str:
            m = PC_LDR_RE.search(insn.op_str)
            if m:
                imm = int(m.group(1), 0)
                pool_addr = ((insn.address + 4) & ~3) + imm
                pool_off = pool_addr - exec_start
                if 0 <= pool_off and pool_off + 4 <= len(mod.code_bytes):
                    ptr = struct.unpack_from("<I", mod.code_bytes, pool_off)[0]
                    s = resolve_ptr_string(ptr, mod, mod0)
                    if s is not None:
                        str_sites.append((insn.address, s))

    if not func_entries:
        # Ensure at least module start if executable code exists
        func_entries.add(exec_start)

    sorted_entries = sorted(func_entries)
    functions: dict[int, dict] = {}
    for idx, addr in enumerate(sorted_entries):
        end = sorted_entries[idx + 1] if idx + 1 < len(sorted_entries) else exec_end
        functions[addr] = {
            "addr": f"0x{addr:08x}",
            "end": f"0x{end:08x}",
            "size": end - addr,
            "calls": [],
            "callers": [],
            "strings": [],
            "_call_set": set(),
            "_str_set": set(),
        }

    # Map BL calls to enclosing function
    for site, tgt in bl_sites:
        pos = bisect.bisect_right(sorted_entries, site) - 1
        if pos < 0:
            continue
        caller_addr = sorted_entries[pos]
        if tgt in functions:
            kind = "internal"
        elif k_start <= tgt < k_end:
            kind = "kernel"
        else:
            kind = "external"

        key = (tgt, kind)
        if key not in functions[caller_addr]["_call_set"]:
            functions[caller_addr]["_call_set"].add(key)
            functions[caller_addr]["calls"].append(
                {
                    "target": f"0x{tgt:08x}",
                    "kind": kind,
                    "target_label": "",
                }
            )
        if kind == "internal":
            caller_hex = f"0x{caller_addr:08x}"
            if caller_hex not in functions[tgt]["callers"]:
                functions[tgt]["callers"].append(caller_hex)

    # Map string XREFs to enclosing function
    for site, s in str_sites:
        pos = bisect.bisect_right(sorted_entries, site) - 1
        if pos < 0:
            continue
        owner_addr = sorted_entries[pos]
        if s not in functions[owner_addr]["_str_set"]:
            functions[owner_addr]["_str_set"].add(s)
            functions[owner_addr]["strings"].append(s)

    return functions, kernel_targets


def label_functions(mod: ModuleInfo, functions: dict[int, dict]) -> dict[int, str]:
    labels: dict[int, str] = {}
    for addr, f in functions.items():
        # Prefer descriptive debug string (skip bare format/file paths if better one exists)
        chosen = ""
        for s in f["strings"]:
            if "FILE: %s" in s:
                m = re.search(r"LINE:\s*%d:\s*(.+)", s)
                if m:
                    chosen = m.group(1).strip()[:48]
                    break
            elif not s.endswith(".c") and len(s) >= 4:
                chosen = s[:48]
                break
        if chosen:
            labels[addr] = chosen
        else:
            labels[addr] = f"sub_{addr:08x}"
    return labels


def write_hotspots_md(
    modules: list[ModuleInfo],
    callgraph: dict[str, dict],
    out_path: pathlib.Path,
) -> None:
    lines = [
        "# HIFI-01 ファームウェア主要モジュール解析（関数コールグラフ & XREF）",
        "",
        "`tools/analyze_firmware.py` によるオーバーレイ認識型 Thumb-2 静的解析結果。",
        "",
    ]

    targets: list[ModuleInfo] = [modules[0]]
    seen_idx = {0}
    for mod in modules[1:]:
        haystack = " ".join(mod.src_paths) + " " + " ".join(mod.strings[:60]) + " " + mod.inferred_name
        if any(kw.lower() in haystack.lower() for kw in HOTSPOT_KEYWORDS):
            if mod.index not in seen_idx and mod.code_size > 0:
                targets.append(mod)
                seen_idx.add(mod.index)

    for mod in targets:
        mkey = f"mod_{mod.index:02d}"
        mdata = callgraph.get(mkey, {})
        funcs = mdata.get("functions", [])
        lines.extend(
            [
                f"## Module {mod.index:02d}: `{mod.inferred_name}`",
                "",
                f"- **ソースファイル**: {', '.join(f'`{p}`' for p in mod.src_paths) if mod.src_paths else '(なし)'}",
                f"- **Code**: file `0x{mod.code_file_off:06x}` -> SRAM `0x{mod.code_exec_addr:08x}` (`0x{mod.code_size:x}` bytes)",
                f"- **Data**: file `0x{mod.data_file_off:06x}` -> SRAM `0x{mod.data_exec_addr:08x}` (`0x{mod.data_size:x}` bytes)",
                f"- **BSS**: SRAM `0x{mod.bss_exec_addr:08x}` (`0x{mod.bss_size:x}` bytes)",
                f"- **検出関数数**: {len(funcs)}",
                "",
            ]
        )

        # Rank interesting functions: those with string XREFs first, then most calls
        interesting = sorted(
            funcs,
            key=lambda fn: (len(fn["strings"]) > 0, len(fn["strings"]), len(fn["calls"])),
            reverse=True,
        )[:15]
        if interesting:
            lines.append("| 関数アドレス | サイズ | 呼び出し数 | 解決された文字列 XREF（抜粋） |")
            lines.append("| :--- | :--- | :--- | :--- |")
            for fn in interesting:
                s_preview = " / ".join(s.replace("|", "\\|").replace("`", "'")[:60] for s in fn["strings"][:3])
                if not s_preview:
                    s_preview = "—"
                call_summary = f"{len(fn['calls'])} (called by {len(fn['callers'])})"
                lines.append(f"| `{fn['addr']}` | {fn['size']} B | {call_summary} | {s_preview} |")
            lines.append("")

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    fw = FW_PATH.read_bytes()
    base_va, modules = parse_modules(fw)
    mod0 = modules[0]

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
    md.skipdata = True

    all_funcs: dict[int, dict[int, dict]] = {}
    all_kernel_refs: set[int] = set()

    # First analyze non-kernel modules to collect cross-module BL targets into kernel
    for mod in modules:
        funcs, k_refs = analyze_module_code(mod, mod0, md)
        all_funcs[mod.index] = funcs
        all_kernel_refs.update(k_refs)

    # Report any kernel BL targets that weren't already function starts in mod0
    k_missing = [t for t in sorted(all_kernel_refs) if t not in all_funcs[0]]
    print(f"Module 0 direct functions: {len(all_funcs[0])}, cross-module kernel targets not at prologue: {len(k_missing)}")

    # Compute labels across all modules
    all_labels: dict[int, dict[int, str]] = {}
    kernel_labels = label_functions(mod0, all_funcs[0])
    all_labels[0] = kernel_labels
    for mod in modules[1:]:
        all_labels[mod.index] = label_functions(mod, all_funcs[mod.index])

    # Build serializable outputs
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    modules_out: list[dict] = []
    callgraph_out: dict[str, dict] = {}
    total_funcs = 0
    total_edges = 0
    total_xrefs = 0

    for mod in modules:
        funcs_map = all_funcs[mod.index]
        local_labels = all_labels[mod.index]
        func_list: list[dict] = []
        for addr in sorted(funcs_map):
            fn = funcs_map[addr]
            cleaned_calls = []
            for c in fn["calls"]:
                t_int = int(c["target"], 16)
                if c["kind"] == "internal":
                    lbl = local_labels.get(t_int, "")
                elif c["kind"] == "kernel":
                    lbl = kernel_labels.get(t_int, "")
                else:
                    lbl = ""
                cleaned_calls.append({"target": c["target"], "kind": c["kind"], "target_label": lbl})
            total_edges += len(cleaned_calls)
            total_xrefs += len(fn["strings"])
            func_list.append(
                {
                    "addr": fn["addr"],
                    "end": fn["end"],
                    "size": fn["size"],
                    "label": local_labels.get(addr, f"sub_{addr:08x}"),
                    "calls": cleaned_calls,
                    "callers": fn["callers"],
                    "strings": fn["strings"],
                }
            )
        total_funcs += len(func_list)
        skip_pct = (mod.decode_skip_bytes / mod.decode_total_bytes * 100.0) if mod.decode_total_bytes else 0.0
        modules_out.append(
            {
                "index": mod.index,
                "name": mod.inferred_name,
                "src_paths": mod.src_paths,
                "code_load_addr": f"0x{mod.code_load_addr:08x}",
                "code_exec_addr": f"0x{mod.code_exec_addr:08x}",
                "code_file_off": f"0x{mod.code_file_off:06x}",
                "code_size": mod.code_size,
                "data_load_addr": f"0x{mod.data_load_addr:08x}",
                "data_exec_addr": f"0x{mod.data_exec_addr:08x}",
                "data_file_off": f"0x{mod.data_file_off:06x}",
                "data_size": mod.data_size,
                "bss_exec_addr": f"0x{mod.bss_exec_addr:08x}",
                "bss_size": mod.bss_size,
                "func_count": len(func_list),
                "skipdata_pct": round(skip_pct, 2),
                "top_strings": mod.strings[:25],
            }
        )
        callgraph_out[f"mod_{mod.index:02d}"] = {
            "index": mod.index,
            "name": mod.inferred_name,
            "src_paths": mod.src_paths,
            "functions": func_list,
        }

    (OUT_DIR / "modules.json").write_text(
        json.dumps({"base_va": f"0x{base_va:08x}", "base_adj": f"0x{BASE_ADJ:08x}", "modules": modules_out}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (OUT_DIR / "callgraph.json").write_text(
        json.dumps(callgraph_out, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    write_hotspots_md(modules, callgraph_out, OUT_DIR / "hotspots.md")

    print(f"Analyzed {len(modules)} modules: {total_funcs} functions, {total_edges} call edges, {total_xrefs} string XREFs")
    print(f"Wrote {OUT_DIR / 'modules.json'}, {OUT_DIR / 'callgraph.json'}, {OUT_DIR / 'hotspots.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

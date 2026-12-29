"""Static SRAM & 81-module coexistence / exclusion analyzer for HIFI-01 (RKnanoD).

Strictly read-only with respect to backups/hifi01_fw_full52mb.bin.
Uses:
  - backups/hifi01_fw_full52mb.bin (overlay table at 0x00000208, stride 0x20, count 81)
  - analysis/modules.json
  - analysis/callgraph.json

Writes:
  - analysis/sram_coexistence.json

Run with --verify to enforce all structural, overlap, and known-conflict assertions.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import struct
import sys
from dataclasses import dataclass

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs

FW_PATH = pathlib.Path("backups/hifi01_fw_full52mb.bin")
MODS_JSON = pathlib.Path("analysis/modules.json")
CALLGRAPH_JSON = pathlib.Path("analysis/callgraph.json")
OUT_JSON = pathlib.Path("analysis/sram_coexistence.json")

OVERLAY_HDR_OFF = 0x00000200
OVERLAY_TBL_OFF = 0x00000208
OVERLAY_STRIDE = 0x20
EXPECTED_BASE_VA = 0x03050000
EXPECTED_MOD_COUNT = 81
BASE_ADJ = 0x0304FE00  # file_off = load_addr - BASE_ADJ

TASK_STRUCT_VA = 0x030046A0
TASK_STRUCT_DATA_OFF = 0x030046A0 - 0x03004000
TASK_SWITCH_VA = 0x03065C92
MODULE_LOAD_VA = 0x030660A0
MODULE_LOAD_BODY_VA = 0x03065F9A
MDREAD_VA = 0x030660FA
GATE_CLK_VA = 0x03053106
SDM_READ_VA = 0x0305D5AE

C1_DATA_BASE = 0x03000000
C1_DATA_END = 0x03050000
C1_CODE_BASE = 0x03050000
C1_CODE_END = 0x030A0000  # upper bound pointer 0x0309fff0 observed in Mod 00 @ 0x0305489c
C2_BASE = 0x01000000
C2_END = 0x01040000

# Grounded runtime simultaneous mode sets (derived from Task table + ModuleOverlayLoad callers)
# Note: Mod 00 (kernel_resident) is always resident on Core 1.
MODE_SETS: dict[str, dict] = {
    "boot": {
        "label": "起動・FWチェック",
        "task_id": None,
        "core1_mods": [0, 1],
        "core2_mods": [],
        "notes": "Mod 01 (LcdImage / FW1-FW2検証) が完了後にタスク遷移",
    },
    "main_menu": {
        "label": "ホーム画面 (MainMenu)",
        "task_id": 0,
        "core1_mods": [0, 20],
        "core2_mods": [],
        "notes": "task[0] -> Mod 20 (0x0307cfe8)",
    },
    "music_mp3": {
        "label": "音楽再生 (MP3)",
        "task_id": 3,
        "core1_mods": [0, 26, 32, 40],
        "core2_mods": [70],
        "notes": "task[3] -> Mod 26 + Mod 32 AudioControl + Mod 40 pMP3 + Core 2 Mod 70 mp3_decinternal",
    },
    "music_flac": {
        "label": "音楽再生 (FLAC)",
        "task_id": 3,
        "core1_mods": [0, 26, 32, 52],
        "core2_mods": [75],
        "notes": "task[3] -> Mod 26 + Mod 32 AudioControl + Mod 52 p_hifi_flac + Core 2 Mod 75 hifi_flacdec",
    },
    "music_ape": {
        "label": "音楽再生 (APE)",
        "task_id": 3,
        "core1_mods": [0, 26, 32, 54],
        "core2_mods": [76],
        "notes": "task[3] -> Mod 26 + Mod 32 + Mod 54 p_hifi_Ape + Core 2 Mod 76 (推定)",
    },
    "music_with_dsp_eq": {
        "label": "音楽再生 + EQ (AudioControl + Mod 33)",
        "task_id": 3,
        "core1_mods": [0, 26, 32, 33, 52],
        "core2_mods": [75],
        "notes": "Mod 32 が 0x03087f40 で Mod 33 を追加ロード",
    },
    "library_build": {
        "label": "メディアライブラリ構築 (MDBBuildWin + Mod 38)",
        "task_id": 13,
        "core1_mods": [0, 5, 38],
        "core2_mods": [],
        "notes": "task[13] -> Mod 05 が Mod 38 (0x0307d49c..0x0309f338) をロード。0x03080000 と衝突する真因",
    },
    "library_cue_scan": {
        "label": "ライブラリ構築 (CUE / 拡張子スキャン)",
        "task_id": 13,
        "core1_mods": [0, 5, 36, 37],
        "core2_mods": [],
        "notes": "Mod 05 が Mod 37 をロードし、Mod 37 が Mod 36 (mod_cue) をロード",
    },
    "usb_msc": {
        "label": "USB 接続中 (FunUSB + USBControl + mod_usb)",
        "task_id": 11,
        "core1_mods": [0, 9, 10, 11],
        "core2_mods": [],
        "notes": "task[11] -> Mod 09 が Mod 10 をロード、Mod 10 が Mod 11 をロード",
    },
    "settings": {
        "label": "設定 (SetCommon)",
        "task_id": 10,
        "core1_mods": [0, 31],
        "core2_mods": [],
        "notes": "task[10] -> Mod 31 (0x0307cfe8)",
    },
    "browser": {
        "label": "ファイルブラウザ (BrowserUI)",
        "task_id": 9,
        "core1_mods": [0, 30],
        "core2_mods": [],
        "notes": "task[9] -> Mod 30 (0x0307cfe8)",
    },
    "pic_viewer": {
        "label": "画像表示 (PicWin + Thumbnail_Read_Task)",
        "task_id": 6,
        "core1_mods": [0, 16, 17],
        "core2_mods": [],
        "notes": "task[6] -> Mod 16 が Mod 17 (0x0307fa24) をロード",
    },
    "record": {
        "label": "録音 (RecordWin + RecordControl)",
        "task_id": 7,
        "core1_mods": [0, 28, 60],
        "core2_mods": [],
        "notes": "task[7] -> Mod 28 が Mod 60 (0x0307fa24) をロード",
    },
    "fm_radio": {
        "label": "FM ラジオ (mod_record/FM UI + FmControl)",
        "task_id": 5,
        "core1_mods": [0, 27, 57],
        "core2_mods": [],
        "notes": "task[5] -> Mod 27 が Mod 57 FmControl (0x03093b30) をロード",
    },
}


@dataclass(frozen=True)
class Region:
    mod_idx: int
    kind: str  # "code", "data", "bss"
    start: int
    size: int

    @property
    def end(self) -> int:
        return self.start + self.size


def overlaps(a: Region, b: Region) -> bool:
    return a.size > 0 and b.size > 0 and a.start < b.end and b.start < a.end


def parse_raw_modules(fw: bytes) -> tuple[int, list[dict]]:
    base_va, count = struct.unpack_from("<II", fw, OVERLAY_HDR_OFF)
    if base_va != EXPECTED_BASE_VA or count != EXPECTED_MOD_COUNT:
        raise RuntimeError(f"Unexpected header: base_va=0x{base_va:08x}, count={count}")
    out = []
    for i in range(count):
        off = OVERLAY_TBL_OFF + i * OVERLAY_STRIDE
        c_load, c_exec, c_size, d_load, d_exec, d_size, b_exec, b_size = struct.unpack_from("<8I", fw, off)
        out.append({
            "index": i,
            "code_load_addr": c_load,
            "code_exec_addr": c_exec,
            "code_size": c_size,
            "data_load_addr": d_load,
            "data_exec_addr": d_exec,
            "data_size": d_size,
            "bss_exec_addr": b_exec,
            "bss_size": b_size,
            "code_file_off": c_load - BASE_ADJ if c_size > 0 else 0,
            "data_file_off": d_load - BASE_ADJ if d_size > 0 else 0,
        })
    return base_va, out


def classify_bank(mod: dict) -> str:
    c_va = mod["code_exec_addr"]
    c_sz = mod["code_size"]
    d_va = mod["data_exec_addr"]
    d_sz = mod["data_size"]
    b_sz = mod["bss_size"]
    if c_sz == 0 and d_sz == 0 and b_sz == 0:
        return "empty"
    if c_va >= 0x03000000 or d_va >= 0x03000000:
        return "core1"
    if c_va >= C2_BASE:
        return "core2"
    return "rom_table"


def mod_regions(mod: dict, include_kinds: tuple[str, ...] = ("code", "data", "bss")) -> list[Region]:
    regs: list[Region] = []
    if "code" in include_kinds and mod["code_size"] > 0:
        regs.append(Region(mod["index"], "code", mod["code_exec_addr"], mod["code_size"]))
    if "data" in include_kinds and mod["data_size"] > 0:
        regs.append(Region(mod["index"], "data", mod["data_exec_addr"], mod["data_size"]))
    if "bss" in include_kinds and mod["bss_size"] > 0:
        regs.append(Region(mod["index"], "bss", mod["bss_exec_addr"], mod["bss_size"]))
    return regs


def merge_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not intervals:
        return []
    ivs = sorted(intervals)
    merged = [ivs[0]]
    for s, e in ivs[1:]:
        ps, pe = merged[-1]
        if s <= pe:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))
    return merged


def total_bytes(intervals: list[tuple[int, int]]) -> int:
    return sum(e - s for s, e in merge_intervals(intervals))


def decode_bl_target(va: int, hw1: int, hw2: int) -> int | None:
    if (hw1 & 0xF800) == 0xF000 and (hw2 & 0xD000) == 0xD000:
        s = (hw1 >> 10) & 1
        imm10 = hw1 & 0x3FF
        j1 = (hw2 >> 13) & 1
        j2 = (hw2 >> 11) & 1
        imm11 = hw2 & 0x7FF
        i1 = (~(j1 ^ s)) & 1
        i2 = (~(j2 ^ s)) & 1
        imm = (s << 24) | (i1 << 23) | (i2 << 22) | (imm10 << 12) | (imm11 << 1)
        if s:
            imm -= 1 << 25
        return (va + 4 + imm) & 0xFFFFFFFF
    return None


def scan_bl_callers(fw: bytes, json_mods: list[dict], target_va: int, md: Cs) -> list[dict]:
    results = []
    for m in json_mods:
        if m["code_size"] == 0 or int(m["code_exec_addr"], 16) < 0x03000000:
            continue
        off = int(m["code_file_off"], 16)
        va = int(m["code_exec_addr"], 16)
        sz = m["code_size"]
        for p in range(off, off + sz - 4, 2):
            cur_va = va + (p - off)
            hw1, hw2 = struct.unpack_from("<HH", fw, p)
            if decode_bl_target(cur_va, hw1, hw2) == target_va:
                r0_val = None
                r1_val = None
                back = max(off, p - 12)
                for ins in md.disasm(fw[back:p], va + (back - off)):
                    if ins.mnemonic in ("movs", "mov", "mov.w", "movw"):
                        if ins.op_str.startswith("r0, #"):
                            try:
                                r0_val = int(ins.op_str.split("#")[1], 0)
                            except ValueError:
                                pass
                        elif ins.op_str.startswith("r1, #"):
                            try:
                                r1_val = int(ins.op_str.split("#")[1], 0)
                            except ValueError:
                                pass
                results.append({
                    "mod_index": m["index"],
                    "mod_name": m["name"],
                    "site": f"0x{cur_va:08x}",
                    "r0": r0_val,
                    "r1": r1_val,
                })
    return results


def parse_task_table(fw: bytes, json_mods: list[dict]) -> list[dict]:
    mod0_data_off = int(json_mods[0]["data_file_off"], 16)
    base = mod0_data_off + TASK_STRUCT_DATA_OFF
    tasks = []
    for tid in range(15):
        fn = struct.unpack_from("<I", fw, base + 4 + tid * 4)[0]
        mid = struct.unpack_from("<I", fw, base + 0x40 + tid * 4)[0]
        tasks.append({
            "task_id": tid,
            "data_ptr": f"0x{fn:08x}",
            "mod_id": mid,
            "mod_name": json_mods[mid]["name"] if mid < len(json_mods) else "unknown",
        })
    return tasks


def main() -> int:
    parser = argparse.ArgumentParser(description="HIFI-01 81-module SRAM coexistence static analyzer.")
    parser.add_argument("--verify", action="store_true", help="Run strict verification assertions.")
    args = parser.parse_args()

    fw = FW_PATH.read_bytes()
    mods_doc = json.loads(MODS_JSON.read_text(encoding="utf-8"))
    json_mods = mods_doc["modules"]
    cg_doc = json.loads(CALLGRAPH_JSON.read_text(encoding="utf-8")) if CALLGRAPH_JSON.exists() else {}

    base_va, raw_mods = parse_raw_modules(fw)
    assert len(raw_mods) == len(json_mods) == EXPECTED_MOD_COUNT

    # 1. Verify strict binary-vs-modules.json match for all 81 entries
    mismatches = []
    for r, j in zip(raw_mods, json_mods):
        checks = [
            ("index", r["index"], j["index"]),
            ("code_load_addr", r["code_load_addr"], int(j["code_load_addr"], 16)),
            ("code_exec_addr", r["code_exec_addr"], int(j["code_exec_addr"], 16)),
            ("code_size", r["code_size"], j["code_size"]),
            ("data_load_addr", r["data_load_addr"], int(j["data_load_addr"], 16)),
            ("data_exec_addr", r["data_exec_addr"], int(j["data_exec_addr"], 16)),
            ("data_size", r["data_size"], j["data_size"]),
            ("bss_exec_addr", r["bss_exec_addr"], int(j["bss_exec_addr"], 16)),
            ("bss_size", r["bss_size"], j["bss_size"]),
        ]
        for field, rv, jv in checks:
            if rv != jv:
                mismatches.append((r["index"], field, hex(rv), hex(jv)))
    if mismatches:
        raise RuntimeError(f"modules.json mismatch ({len(mismatches)}): {mismatches[:5]}")

    # 2. Classify into banks
    banks: dict[str, list[dict]] = {"core1": [], "core2": [], "rom_table": [], "empty": []}
    for r, j in zip(raw_mods, json_mods):
        bank = classify_bank(r)
        entry = {
            **r,
            "name": j["name"],
            "bank": bank,
            "func_count": j.get("func_count", 0),
        }
        banks[bank].append(entry)

    # 3. Pairwise overlap graph for active Core 1 modules (excluding Mod 00 which is always resident)
    c1_mods = banks["core1"]
    all_overlaps = []
    slot_groups: dict[str, list[int]] = {}
    for m in c1_mods:
        if m["index"] != 0 and m["code_size"] > 0:
            key = f"0x{m['code_exec_addr']:08x}"
            slot_groups.setdefault(key, []).append(m["index"])

    for i in range(len(c1_mods)):
        ra = mod_regions(c1_mods[i])
        for k in range(i + 1, len(c1_mods)):
            rb = mod_regions(c1_mods[k])
            hits = []
            for a in ra:
                for b in rb:
                    if overlaps(a, b):
                        hits.append({
                            "a_kind": a.kind,
                            "b_kind": b.kind,
                            "start": f"0x{max(a.start, b.start):08x}",
                            "end": f"0x{min(a.end, b.end):08x}",
                        })
            if hits:
                all_overlaps.append({
                    "mod_a": c1_mods[i]["index"],
                    "name_a": c1_mods[i]["name"],
                    "mod_b": c1_mods[k]["index"],
                    "name_b": c1_mods[k]["name"],
                    "hits": hits,
                })

    # 4. Evaluate each grounded simultaneous runtime mode
    mod_by_idx = {m["index"]: m for m in (banks["core1"] + banks["core2"] + banks["rom_table"] + banks["empty"])}
    mode_reports = {}
    for mode_key, spec in MODE_SETS.items():
        c1_list = [mod_by_idx[idx] for idx in spec["core1_mods"]]
        c2_list = [mod_by_idx[idx] for idx in spec["core2_mods"]]
        # Check pairwise overlaps within this simultaneous Core 1 set
        mode_conflicts = []
        for i in range(len(c1_list)):
            for k in range(i + 1, len(c1_list)):
                for a in mod_regions(c1_list[i]):
                    for b in mod_regions(c1_list[k]):
                        if overlaps(a, b):
                            mode_conflicts.append({
                                "mod_a": c1_list[i]["index"],
                                "kind_a": a.kind,
                                "mod_b": c1_list[k]["index"],
                                "kind_b": b.kind,
                                "start": f"0x{max(a.start, b.start):08x}",
                                "end": f"0x{min(a.end, b.end):08x}",
                            })

        c1_code_ivs = [(r.start, r.end) for m in c1_list for r in mod_regions(m, ("code",))]
        c1_data_ivs = [(r.start, r.end) for m in c1_list for r in mod_regions(m, ("data", "bss"))]
        c2_all_ivs = [(r.start, r.end) for m in c2_list for r in mod_regions(m)]

        code_max = max((e for _, e in c1_code_ivs), default=C1_CODE_BASE)
        data_max = max((e for _, e in c1_data_ivs), default=C1_DATA_BASE)
        c2_max = max((e for _, e in c2_all_ivs), default=C2_BASE)

        # Compute unallocated gaps inside Core 1 Code RAM [0x03050000, 0x030a0000)
        merged_code = merge_intervals(c1_code_ivs)
        code_gaps = []
        cur = C1_CODE_BASE
        for s, e in merged_code:
            if s > cur:
                code_gaps.append((cur, s))
            cur = max(cur, e)
        if cur < C1_CODE_END:
            code_gaps.append((cur, C1_CODE_END))

        mode_reports[mode_key] = {
            "label": spec["label"],
            "task_id": spec["task_id"],
            "core1_mods": spec["core1_mods"],
            "core2_mods": spec["core2_mods"],
            "notes": spec["notes"],
            "core1_code_bytes": total_bytes(c1_code_ivs),
            "core1_code_max": f"0x{code_max:08x}",
            "core1_data_bss_bytes": total_bytes(c1_data_ivs),
            "core1_data_bss_max": f"0x{data_max:08x}",
            "core2_total_bytes": total_bytes(c2_all_ivs),
            "core2_max": f"0x{c2_max:08x}" if c2_list else None,
            "core1_code_gaps": [
                {"start": f"0x{s:08x}", "end": f"0x{e:08x}", "size": e - s}
                for s, e in code_gaps if e - s >= 512
            ],
            "conflicts": mode_conflicts,
        }

    # 5. Scan Task table, TaskSwitch callers, and ModuleOverlayLoad callers
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    tasks = parse_task_table(fw, json_mods)
    task_switch_callers = scan_bl_callers(fw, json_mods, TASK_SWITCH_VA, md)
    module_load_callers = scan_bl_callers(fw, json_mods, MODULE_LOAD_VA, md)

    # 6. Check Entry 0 literal pool refs into 0x0307bb78..0x0307cb37 and 0x0309f338..0x030a0000
    e0_off = int(json_mods[0]["code_file_off"], 16)
    e0_end = e0_off + json_mods[0]["code_size"]
    e0_delta = EXPECTED_BASE_VA - e0_off
    gap_bb78_refs: dict[str, list[str]] = {}
    gap_f338_refs: dict[str, list[str]] = {}
    for p in range(e0_off, e0_end - 4, 4):
        v = struct.unpack_from("<I", fw, p)[0]
        if 0x0307BB78 <= v < 0x0307CB38:
            gap_bb78_refs.setdefault(f"0x{v:08x}", []).append(f"0x{p + e0_delta:08x}")
        elif 0x0309F338 <= v <= 0x030A0000:
            gap_f338_refs.setdefault(f"0x{v:08x}", []).append(f"0x{p + e0_delta:08x}")

    # 7. Check known collision: Mod 38 vs test address 0x03080000 (1,800 B)
    test_region = Region(999, "resident_usb_test", 0x03080000, 1800)
    mod38 = mod_by_idx[38]
    mod38_hits_03080000 = any(overlaps(r, test_region) for r in mod_regions(mod38))
    mod38_hits_0309f400 = any(
        overlaps(r, Region(999, "resident_usb_cand", 0x0309F400, 1800))
        for r in mod_regions(mod38)
    )

    # Check if 0x0309f400 (+1,800 B) collides with ANY of the 81 modules
    cand_0309f400 = Region(999, "resident_usb_cand", 0x0309F400, 1800)
    cand_conflicts = []
    for m in c1_mods + banks["core2"]:
        for r in mod_regions(m):
            if overlaps(r, cand_0309f400):
                cand_conflicts.append({"mod": m["index"], "name": m["name"], "kind": r.kind, "start": f"0x{r.start:08x}", "end": f"0x{r.end:08x}"})

    # Global bank peaks
    c1_max_code_end = max(m["code_exec_addr"] + m["code_size"] for m in c1_mods if m["code_size"] > 0)
    c1_max_data_end = max(
        max(
            m["data_exec_addr"] + m["data_size"] if m["data_size"] > 0 else 0,
            m["bss_exec_addr"] + m["bss_size"] if m["bss_size"] > 0 else 0,
        )
        for m in c1_mods
    )
    c2_max_end = max(
        max(
            m["code_exec_addr"] + m["code_size"] if m["code_size"] > 0 else 0,
            m["data_exec_addr"] + m["data_size"] if m["data_size"] > 0 else 0,
            m["bss_exec_addr"] + m["bss_size"] if m["bss_size"] > 0 else 0,
        )
        for m in banks["core2"]
    )

    report = {
        "schema": "hifi01-sram-coexistence-v1",
        "source_fw": str(FW_PATH).replace("\\", "/"),
        "overlay_table": {
            "header_off": f"0x{OVERLAY_HDR_OFF:08x}",
            "table_off": f"0x{OVERLAY_TBL_OFF:08x}",
            "stride": OVERLAY_STRIDE,
            "base_va": f"0x{base_va:08x}",
            "mod_count": len(raw_mods),
            "base_adj": f"0x{BASE_ADJ:08x}",
        },
        "bank_summary": {
            "core1_active_count": len(banks["core1"]),
            "core2_decoder_count": len(banks["core2"]),
            "rom_table_count": len(banks["rom_table"]),
            "empty_count": len(banks["empty"]),
            "core1_max_code_end": f"0x{c1_max_code_end:08x}",
            "core1_max_data_bss_end": f"0x{c1_max_data_end:08x}",
            "core2_max_end": f"0x{c2_max_end:08x}",
        },
        "code_slot_groups": slot_groups,
        "tasks": tasks,
        "mode_sets": mode_reports,
        "global_gap_audit": {
            "0x0307bb78_0x0307cb37_literal_refs": gap_bb78_refs,
            "0x0309f338_0x030a0000_literal_refs": gap_f338_refs,
            "mod38_collides_0x03080000": mod38_hits_03080000,
            "mod38_collides_0x0309f400": mod38_hits_0309f400,
            "candidate_0x0309f400_1800b_conflicts_all_81": cand_conflicts,
            "mod34_note": "Mod 34 (0x030480f8..0x0305492c, 51,252 B) is referenced by Mod 35 (31-band EQ filter coefficients) and crosses 0x03050000 in header metadata.",
        },
        "key_functions": {
            "TaskSwitch": f"0x{TASK_SWITCH_VA:08x}",
            "ModuleOverlayLoad": f"0x{MODULE_LOAD_VA:08x}",
            "ModuleOverlayLoad_body": f"0x{MODULE_LOAD_BODY_VA:08x}",
            "MDRead": f"0x{MDREAD_VA:08x}",
            "SDM_Read": f"0x{SDM_READ_VA:08x}",
            "gate_clk": f"0x{GATE_CLK_VA:08x}",
        },
        "task_switch_caller_count": len(task_switch_callers),
        "module_load_caller_count": len(module_load_callers),
        "module_load_callers": module_load_callers,
        "pairwise_overlap_count_core1": len(all_overlaps),
        "callgraph_funcs_loaded": len(cg_doc.get("functions", {})) if isinstance(cg_doc, dict) else 0,
    }

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    # Summary print
    print(f"Parsed {len(raw_mods)} modules from 0x{OVERLAY_TBL_OFF:06x} (stride 0x{OVERLAY_STRIDE:x}) -> 100% match with {MODS_JSON}")
    print(f"Banks: core1={len(banks['core1'])}, core2={len(banks['core2'])}, rom={len(banks['rom_table'])}, empty={len(banks['empty'])}")
    print(f"Peaks: C1 Code end=0x{c1_max_code_end:08x}, C1 Data/BSS end=0x{c1_max_data_end:08x}, C2 end=0x{c2_max_end:08x}")
    print(f"TaskSwitch callers={len(task_switch_callers)}, ModuleOverlayLoad callers={len(module_load_callers)}")
    print(f"Mod 38 vs 0x03080000 collision: {mod38_hits_03080000} | Mod 38 vs 0x0309f400 collision: {mod38_hits_0309f400}")
    print(f"0x0307bb78..0x0307cb37 unique Entry 0 literal refs: {len(gap_bb78_refs)}")
    print(f"0x0309f338..0x030a0000 unique Entry 0 literal refs: {len(gap_f338_refs)}")
    print(f"0x0309f400 (+1,800 B) conflicts across all 81 mods: {len(cand_conflicts)}")
    print(f"Wrote {OUT_JSON} ({OUT_JSON.stat().st_size:,} B)")

    if args.verify:
        # Assert zero unintended overlaps inside every grounded mode set
        bad_modes = {k: v["conflicts"] for k, v in mode_reports.items() if v["conflicts"]}
        if bad_modes:
            print("FAIL: Mode conflicts detected:")
            for k, cs in bad_modes.items():
                print(f"  {k}: {cs}")
            return 1
        assert mod38_hits_03080000, "Expected Mod 38 to collide with 0x03080000!"
        assert not cand_conflicts, f"Unexpected conflicts at 0x0309f400: {cand_conflicts}"
        assert OUT_JSON.stat().st_size > 1000
        assert len(raw_mods) == 81
        print("\n[VERIFY PASS] All assertions passed!")
        print("  - 81/81 module structs match analysis/modules.json")
        print(f"  - {len(mode_reports)}/{len(mode_reports)} simultaneous runtime mode sets have 0 Code/Data/BSS conflicts")
        print("  - Known collision (Mod 38 vs 0x03080000) confirmed")
        print("  - Candidate 0x0309f400 (+1,800 B) has 0 static conflicts across all 81 modules")
    return 0


if __name__ == "__main__":
    sys.exit(main())

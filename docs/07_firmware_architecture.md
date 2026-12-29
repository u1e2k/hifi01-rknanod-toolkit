# 07. ファームウェア全体アーキテクチャ & 安全指針

`backups/hifi01_fw_full52mb.bin`（`RKnanoD` / `C262`, ビルド日付 `2025-02-27`）に対し、[tools/analyze_firmware.py](../tools/analyze_firmware.py) でオーバーレイ認識型 Thumb-2 静的解析を実施した全体設計書。

- **関連分割ドキュメント**:
  - [08_module_table.md](08_module_table.md) — 全 81 モジュール一覧表（オフセット / SRAM / サイズ / 関数数）
  - [09_subsystems.md](09_subsystems.md) — 主要サブシステム詳細仕様（`Mod 00`, `01`, `08`, `20`, `26`, `31`）
  - [10_resource_formats.md](10_resource_formats.md) — `ROCK26IMAGERES` / `StrTbl` / `Font 1, 2` フォーマット仕様
- **機械可読データ**: [analysis/modules.json](../analysis/modules.json) / [analysis/callgraph.json](../analysis/callgraph.json) / [analysis/hotspots.md](../analysis/hotspots.md)
- **Ghidra 用インポートスクリプト**: [tools/ghidra_import_overlays.py](../tools/ghidra_import_overlays.py)

---

## 1. エグゼクティブサマリー・メモリ構成

| 項目 | 仕様・実測値 |
| :--- | :--- |
| **SoC / CPU** | Rockchip `RKnanoD`（`C262`） / デュアルコア ARM Cortex-M3（Thumb-2） |
| **内蔵 RAM** | SRAM 合計 **1 MB**（外部 DRAM なし） |
| **内蔵ストレージ** | eMMC `30,535,680` セクタ（約 **14.56 GiB**） |
| **オーディオ DAC / Codec** | **Realtek `ALC5633`**（`Hw_alc5633.c`）＋内蔵 `rockcodec.c` |
| **FW スロット構成** | デュアルスロット（Slot A: `0x00000000` / Slot B ミラー: `0x01900000`, 各 `0x018e0000` B） |
| **オーバーレイテーブル** | `0x00000200`: `base_va = 0x03050000`, `mod_count = 81 (0x51)`（エントリは `0x00000208`〜`0x00000c28`、各 32 B） |
| **ファイルオフセット変換式** | **`file_offset = load_addr - 0x0304FE00`**（全 81 モジュール境界エラー 0 件で検証済み） |
| **解析規模** | **81 モジュール** / **3,635 関数** / **7,592 コールエッジ** / **1,223 文字列 XREF** |

### Core 1 / Core 2 SRAM 配置マップ

- **Core 1（AP / UI コア）常駐領域**: `0x03004000` (`data`, `0x862` B) / `0x03004864` (`bss`, `0x1e990` B) / `0x03050000` (`code`, `0x2bb78` B, 713 関数)
- **Core 1 動的オーバーレイスロット**:
  - `0x0307cfe8` — **UI ウィンドウ共有スロット**（`LcdImage`, `MDBBuildWin`, `USBControl`, `PicWin`, `MainMenu`, `MusicWin/Lrc`, `RecordWin`, `BrowserUI`, `SetCommon`）
  - `0x0307db78` — `FwUpdate`（`RKNANOFW.IMG` 更新・Slot B 復旧）
  - `0x0307fa24` — 大型タスクスロット（`Thumbnail_Read_Task`, `RecordControl`）
  - `0x0308b720` — **AP 側コーデックプラグイン共有スロット**（全 10 形式）
- **Core 2（BB / オーディオ DSP コア）**: **`0x01000000`**（デコーダ本体 10 種 `Mod 70`〜`79`）
- **ROM ルックアップテーブル**: `Mod 62`〜`68`（`exec = 0x00000000`、ファイル `0x000e4c`〜`0x02968c`）

---

## 2. アーキテクチャ & コールフロー図

```mermaid
flowchart TD
    BOOT["BootROM / Maskrom (2207:262D)"] --> MOD0["Module 00: kernel_resident (0x03050000, 713 fn)"]
    MOD0 --> BOOTCHK["Module 01: main / LcdImage / FwUpdate比較 (0x0307cfe8)"]
    BOOTCHK -->|"FW2Valid確認 / Slot B比較"| FWUPD["Module 08: FwUpdate (0x0307db78, 4 fn)"]
    MOD0 --> OVL["ModuleOverlay Loader (0x03050000 -> SRAM切替)"]

    OVL --> UI_SLOT["UI共有スロット (0x0307cfe8)"]
    UI_SLOT --> MAINMENU["Mod 20: MainMenu (11 fn)"]
    UI_SLOT --> MUSICWIN["Mod 26: MusicWin / MusicLrc (27 fn)"]
    UI_SLOT --> SETCOMMON["Mod 31: SetCommon (51 fn)"]
    UI_SLOT --> BROWSER["Mod 30: BrowserUI (29 fn)"]
    UI_SLOT --> RECORDWIN["Mod 28: RecordWin (14 fn)"]
    UI_SLOT --> PICWIN["Mod 16: PicWin (10 fn)"]
    UI_SLOT --> USBCTRL["Mod 10: USBControl (21 fn)"]

    OVL --> CODEC_AP["APコーデック共有スロット (0x0308b720)"]
    CODEC_AP --> PLUGINS["Mod 40-56: pMP3/pWMA/pWAV/pAAC/pOGG/FLAC/ALAC/APE/DSD"]

    PLUGINS -->|"IPC / MailBox"| CORE2["Core 2 オーディオDSP (0x01000000)"]
    CORE2 --> DECODERS["Mod 70-79: 各形式デコーダ本体 (149-302 fn)"]

    MOD0 --> DAC["Realtek ALC5633 / rockcodec (0x03053814 / 0x030539ee)"]
    MOD0 --> LCD["LcdInterface / ROCK26IMAGERES (0x008c5a2c)"]
    MOD0 --> STR["StrTbl UTF-16LE (0x0074ca14) / Fonts (0x00179208)"]
    MOD0 --> SYS["PowerManager / battery / UsbAdapterProbe / FAT / SD"]
```

---

## 3. カスタマイズ安全性指針

| 対象 | 安全性 | 備考 |
| :--- | :--- | :--- |
| **`ROCK26IMAGERES`（`0x008c5a2c`）** | ◎ 非常に安全（実証済み） | BE `RGB565` (`>H`)、同サイズ上書き |
| **`StrTbl`（`0x0074ca14`）** | ◎ 安全（実証済み） | `[0..199]` のみ変更し、`[200..257]`（58B メタデータ）厳守 |
| **`Font 1 / 2`（`0x00179208` / `0x0037ae0e`）** | ◎ 安全（実証済み） | 東雲 `.bit` 注入＋英数字 `+1px` / `+2px` 余白 |
| **UI オーバーレイ（`Mod 20/26/31`）** | △ 中〜高リスク | `MusicWin` 配色・レイアウト変更、`SetCommon` 項目調整など。Slot B 純正温存＆事前ドライラン必須 |
| **常駐カーネル（`Mod 00`）・`FwUpdate`（`Mod 08`）** | × 高リスク | 音量テーブル・`ALC5633` 制御・UTF-8 4B 対応など可能だが、Ghidra 等で厳密検証必須 |

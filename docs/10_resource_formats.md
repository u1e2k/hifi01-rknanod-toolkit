# 10. リソースフォーマット仕様（画像・文字列・フォント）

実機検証済みの 3 つの非暗号化リソース領域の構造とカスタマイズ不変条件。

---

## 1. 画像リソース（`ROCK26IMAGERES`）

- **オフセット**: `0x008c5a2c`（サイズ `0x01018aa4` = 16.10 MiB）
- **マジック**: `ROCK26IMAGERES  `
- **画像数**: `0x01c3` = **451 枚**
- **ピクセル形式**: **ビッグエンディアン `RGB565`（`>H`）**
  - ※ リトルエンディアン `<H` だと緑／マゼンタに化ける。実機の赤 `WELCOME`/`GOODBYE` と一致確認済み。
- **不変条件**: 同サイズ（`width × height × 2` bytes）で上書きすればオフセットずれゼロ。
- **抽出 / パッチツール**:
  - [tools/extract_rock26.py](../tools/extract_rock26.py) → `extracted/images/`（全 451 枚 PNG + `manifest.json` + `_contact_sheet.png`）
  - [tools/patch_rock26.py](../tools/patch_rock26.py)（ラウンドトリップ検証 `changed 0/153,600 bytes`）
  - [tools/make_logo.py](../tools/make_logo.py) → `assets/welcome_custom.png` (`index=0`) / `assets/goodbye_custom.png` (`index=2`)
- **容量内訳・重複棚卸し（2026-12-29 実測）**:
  - `ROCK26IMAGERES` 合計: **`16,821,242` B（16.04 MiB / 451 枚）**
  - **最大の無駄**: `336`〜`436` の **101 枚（`320×160`）= `9.86 MiB`（全体の 61.5% / FW 全体の約 40%！）** は **音量 `0`〜`100` の円形ゲージ** を 1 枚ずつ生ビットマップで持ったもの（背景の純赤 `0xF800` が透過カラーキー！）。
  - `320×240` フルスクリーン枠: 31 枚（`4.54 MiB`, 28.3%）
  - 残り全 319 枚の UI アイコン: 合計わずか **`1.64 MiB`（10.2%）**
  - 完全重複画像: 20 グループ（テーブル参照の重複排除だけで **`456,122` B = 0.43 MiB** 節約可能。例: `[26, 27]`, `[7, 8]` 各 153,600 B）
- **軽量化リパッカー**: [tools/compact_rock26.py](../tools/compact_rock26.py)（コード改造ゼロ・テーブル参照共有のみ）
  - `--vol-step 1`（完全ロスレス）: ユニーク **418 枚** / 使用 `15.61 MiB` / 空き **`0.48 MiB`**（451/451 枚ビット完全一致検証済み）
  - `--vol-step 5`（音量 5% 刻み 21 枚）: ユニーク **338 枚** / 使用 `7.80 MiB` / 空き **`8.29 MiB`（320×240 約 56 枚分！）** — **2026-12-29 実機適用・動作確認済み**（Slot A のみ、ロゴ・メインメニュー・日本語/Shinonome・音量ゲージ 4 点すべて正常）
  - `--vol-step 10`（音量 10% 刻み 11 枚）: ユニーク **328 枚** / 使用 `6.83 MiB` / 空き **`9.27 MiB`（320×240 約 63 枚分！）**

---

## 2. 多言語文字列テーブル（`StrTbl`）

- **オフセット**: `0x0074ca14` – `0x008c5a2c`（`0x179018` = 1,544,216 bytes）
- **ヘッダ**: `uint16 lang_count = 21` + `uint32 offsets[21]`
- **1 言語ブロック**: `0x11f3a` = 73,530 bytes（先頭 `0x3a` B メニューツリーヘッダ + **285 レコード × 258 bytes**）
- **⚠️ 重要（実機フリーズ防止不変条件）**:
  - **`[0..199]`（200 bytes）**: UTF-16LE 文字列（最大 99 文字 + null 終端）
  - **`[200..257]`（58 bytes）**: **メニューツリーノードのメタデータ**（絶対に `0x00` 埋め・変更しないこと！）
- **日本語ロケール**: `lang_04`（`[000] 音楽再生`）
- **抽出 / パッチツール**:
  - [tools/extract_strtbl.py](../tools/extract_strtbl.py) → `extracted/strings/`
  - [tools/patch_strtbl.py](../tools/patch_strtbl.py) + [assets/ja_overrides.json](../assets/ja_overrides.json)（200 エントリ実機適用・動作確認済み）

---

## 3. ビットマップフォント（`Font 1` / `Font 2`）

いずれも **Unicode BMP 全 65,536 文字のフラット配列**（`offset + codepoint * stride`）。

| フォント | オフセット | サイズ | `stride` | レコード内訳 |
| :--- | :--- | :--- | :--- | :--- |
| **`Font 1` (12×12)** | `0x00179208` | `0x00201c06` | `32` bytes | `[0..23]` 12行×2B BE 1bpp / `[24]` = `0x80 \| width` |
| **`Font 2` (16×16)** | `0x0037ae0e` | `0x00211c06` | `33` bytes | `[0..31]` 16行×2B BE 1bpp / `[32]` = `0x80 \| width` |

- **プレビュー画像**: [extracted/font_preview.png](../extracted/font_preview.png) / [extracted/font_compare_shinonome.png](../extracted/font_compare_shinonome.png)
- **東雲（Shinonome）フォント注入ツール**: [tools/patch_shinonome.py](../tools/patch_shinonome.py)
  - 取得元: `code4fukui/shinonome-font`（実質的 Public Domain、`assets/fonts/shinonome/`）
  - 漢字・かな: JIS X 0208 **6,879 文字**
  - 英数字の右側余白（重要）: **`+1 px`（12×12）/ `+2 px`（16×16）**（`0 px` だと窮屈になる）

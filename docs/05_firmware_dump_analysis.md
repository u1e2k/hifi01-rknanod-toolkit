# 05. ファームウェアダンプ・レイアウト解析

`音量UP` 押下＋USB 接続による Maskrom / Loader モード（`VID_2207&PID_262D`）から、読み取り専用プローブ [tools/rockusb_probe.py](../tools/rockusb_probe.py) で取得したバックアップとフラッシュレイアウトの記録。

> 画像・文字列・フォントの詳細は [10_resource_formats.md](10_resource_formats.md) を参照。

---

## 1. 実機プローブ結果（`VID_2207&PID_262D`）

| 項目 | 取得値 | 解釈 |
| :--- | :--- | :--- |
| **USB VID:PID** | `2207:262d` (`bcdUSB=0201`, `bcdDevice=0100`) | RockUSB（Snowsky ECHO MINI と完全一致） |
| **Interface / Endpoints** | Class `0xFF`, Sub `0x06`, Prot `0x05`<br>EP `0x81` IN (Bulk, 512B), EP `0x01` OUT (Bulk, 512B) | 標準 RockUSB Bulk 転送 |
| **`TEST_UNIT_READY (0x00)`** | `status=0` | 通信可能 |
| **`READ_FLASH_ID (0x01)`** | `45 4d 4d 43 00` | ASCII **`EMMC`**（内蔵 eMMC） |
| **`READ_FLASH_INFO (0xAA)`** | `00 f0 d1 01 00 04 10 00 32 00 01` | `0x01D1F000` = **30,535,680 sectors**（約 **14.56 GiB** / 16GB クラス）<br>Block: 1024 sectors (512 KiB) / Page: 16 sectors / ECC: 0 |
| **`READ_CHIP_INFO (0x1B)`** | `43 32 36 32 00 00 00 00 55 53 42 43 00 00 00 00` | ASCII **`C262`**（Rockchip **`RKnanoD`** 系） |

---

## 2. バックアップファイル情報

| 項目 | 32 MiB 初回ダンプ | **52 MiB 完全 A+B ダンプ** |
| :--- | :--- | :--- |
| **ファイル** | `backups/hifi01_fw_first32mb.bin`（65,536 セクタ） | **`backups/hifi01_fw_full52mb.bin`**（106,496 セクタ） |
| **サイズ** | `33,554,432` bytes（32.00 MiB） | `54,525,952` bytes（**52.00 MiB**） |
| **SHA-256** | `77454014702a6b413071d6b63437e99d117969e6caca23d4a3734281b00ebf86` | `df223b75508f318718516ef939cda83d2e8ad1ed26b709ed96612586eb873ffc` |
| **Slot A / B 一致検証** | — | **完全一致（ビット単位で同一）**<br>`aed6307639563fcb6eb61ab81e31fb3a39539d0aa588d899c47f132f8d4f15f1` |
| **状態** | 100% 読み取り専用で取得 | 100% 読み取り専用で取得（読み取りエラーゼロ実証） |

---

## 3. フラッシュ先頭レイアウト（デュアルスロット構造）

- **Slot A（Primary）**: `0x00000000` – `0x018de4d0`（約 **24.87 MiB**）
  - `0x00000010`: `Rockchip` / `0x00000030`: `RKnano SDK 1.0` / `0x000001f8`: `RKnanoFW`
- **Slot B（Backup / Mirror）**: **`0x01900000`** 開始（オフセットが正確に `+0x01900000` シフト）

### Slot A 内部セクション

| セクション | 開始オフセット | サイズ | 終了オフセット | 内容 |
| :--- | :--- | :--- | :--- | :--- |
| **Boot / Code** | `0x00000200` | `0x00179008` (1.47 MiB) | `0x00179208` | `RKnanoFW` ARM コード（詳細は [07_firmware_architecture.md](07_firmware_architecture.md)） |
| **Font 1 (12×12)** | `0x00179208` | `0x00201c06` (2.01 MiB) | `0x0037ae0e` | 1bpp 12×12 フォント（`65,536 × 32 + 0x1c06`） |
| **Font 2 (16×16)** | `0x0037ae0e` | `0x00211c06` (2.07 MiB) | `0x0058ca14` | 1bpp 16×16 フォント（`65,536 × 33 + 0x1c06`） |
| **Entry 1 (Codepage Map)** | `0x0058ca14` | `0x001c0000` (1.75 MiB) | `0x0074ca14` | 文字コード変換テーブル × 14 面（各 128 KiB） |
| **Entry 2 (StrTbl)** | `0x0074ca14` | `0x00179018` (1.47 MiB) | `0x008c5a2c` | 多言語文字列テーブル（UTF-16LE） |
| **Entry 3 (ROCK26)** | `0x008c5a2c` | `0x01018aa4` (16.10 MiB) | `0x018de4d0` | `ROCK26IMAGERES  ` 画像リソース（451 枚） |

---

## 4. ヘッダ構造・CRC・更新機構

- `0x0000`–`0x0003`: `25 20 27 02`（BCD で **`2025-02-27`**）
- `0x0004`–`0x0007`: `0x00020000`
- `0x000c`–`0x000f`: `0x76543210`（Rockchip タグ）
- `0x01f4`–`0x01f7`: `0x018e0000`（26,083,328 bytes = Slot A パディング込みサイズ）
- `0x01f8`–`0x01ff`: `RKnanoFW`
- コード領域の `crc` / `CRC` / `Check` 精査:
  - `sConfig.crc` / `SAVEINFO` は設定データ用、`CRC check failed` は MP3 デコーダ用、`CheckMbr Error` 等は FS/ID3 用。
  - **`ROCK26IMAGERES` に対する起動時 CRC 検証なし**（実機ロゴ変更で実証済み）。
- 自動更新機構（`0x00083ec0` 付近）: `Delete fwfile!..RKNANOFWIMG.\...`（ルート直下の `RKNANOFW.IMG` で自己更新）。
- **Maskrom モード画面表示**: `2207:262D` は BootROM 状態のため LCD 初期化が行われず、画面への「セーフモード」表示は困難（PC 側ツールで判別する運用が安全）。

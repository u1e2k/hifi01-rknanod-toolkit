# 12. ブートヘッダ・システム MMIO・eMMC / 復旧仕様

Rockchip `RKnanoD`（`C262`）の Slot A 起動構造、ベクタテーブル、システム系ペリフェラル、安全復旧チェックリスト。

- ディスプレイ & 入力（GPIO / `SARADC` / ホイール）→ [13_display_and_input_hal.md](13_display_and_input_hal.md)
- オーディオ（`ALC5633`）・Core 2 IPC・USB OTG・`hifi_adb` → [14_audio_ipc_and_usb_adb.md](14_audio_ipc_and_usb_adb.md)

---

## 1. Slot A 先頭ヘッダ（`0x00000000`–`0x00000200`）

実機ダンプ `backups/hifi01_fw_full52mb.bin` 先頭から確認済み：

| オフセット | 内容 |
| :--- | :--- |
| `0x0000..0x0003` | BCD ビルド日付: `25 20 27 02`（`2025-02-27`） |
| `0x0004..0x0007` | `00 00 02 00`（`0x00020000`） |
| `0x000C..0x000F` | マジック: `10 32 54 76`（LE **`0x76543210`**） |
| `0x0010..0x0017` | `"Rockchip"` |
| `0x0030..0x003D` | `"RKnano SDK 1.0"` |
| `0x0050..0x005F` | `04 00 00 00  00 02 00 00  00 00 00 00  00 02 00 00`（オーバーレイ表オフセット `0x0200`） |
| `0x0200..` | モジュールオーバーレイテーブル（81 エントリ、`base_va = 0x03050000`、`file_offset = load_addr - 0x0304FE00`） |

---

## 2. `Mod 00` ベクタテーブル（file `0x02968c` → SRAM `0x03050000`）

| エントリ | オフセット | 純正値 | 意味 |
| :--- | :--- | :--- | :--- |
| `vec[0]` | `+0x00` | **`0x03004000`** | 初期 MSP（Stack Pointer） |
| `vec[1]` | `+0x04` | **`0x030616eb`** | `Reset_Handler`（Thumb） |
| `vec[2..15]` | `+0x08..+0x3c` | `0x0305f581` | 共通例外ハンドラ |

> **✅ MSP 整合完了（2026-12-29）**: `cfw/linker.ld` に `SYSRAM_STACK` (`0x03000000`, `16K`) を分離し、`_estack = 0x03004000` を純正 `Mod 00` の `vec[0]` と完全一致させた。
>
> **⚠️ スタンドアロン版 vs ハイブリッド版の重要な区別**:
> - `cfw_hifi01_hw_usb.bin`（`-HwTarget -UsbCdc`）は **純正 `Mod 00` に依存しない純 MMIO 構成**（`LCDC` / `GPIO` / `SARADC` / `MailBox` / `dwc2` / `dw_wdt`）。
> - `cfw_hifi01_hw_full.bin`（`+ -StockAudio -StockMdWrite`）は純正 `Mod 00` の `0x03053814` / `0x0305389c` / `0x030539ee` / `0x03066142` を呼び出す **ハイブリッド・サンク構成** のため、実機でそのまま単独 `Mod 00` を丸ごと置き換えるのではなく、Unicorn 検証用または純正常駐コード温存時のみ使用すること。

## 2.5 Overlay Table Entry 0（8 ワード / `0x0208..0x0228`）& オフラインパッカー

| ワード | オフセット | 純正値 | 意味 |
| :--- | :--- | :--- | :--- |
| `[0]` | `0x0208` | `0x0307948c` | `code_load`（`file_offset = 0x02968c`） |
| `[1]` | `0x020c` | `0x03050000` | `code_va` |
| `[2]` | `0x0210` | `0x0002bb78` | `code_len` |
| `[3]` | `0x0214` | `0x030a9004` | `data_load` |
| `[4]` | `0x0218` | `0x03004000` | `data_va` |
| `[5]` | `0x021c` | `0x00000862` | `data_len` |
| `[6]` | `0x0220` | `0x03004864` | `bss_va` |
| `[7]` | `0x0224` | `0x0001e990` | `bss_len` |

- オフライン Slot-A パッカー: [tools/pack_cfw_slot_a.py](../tools/pack_cfw_slot_a.py)（実機には絶対に書き込まない）
  - `Sector 0` ヘッダ（`0x0000..0x0200`）および **`Slot B`（`0x01900000..`）を 100% ビット完全保持** 検証済み。

---

## 3. システム系 MMIO ベースアドレス一覧（`Mod 00` 実測）

| MMIO ベース | 参照数 | ペリフェラル | 主な確認レジスタ / 挙動 |
| :--- | ---: | :--- | :--- |
| **`0x40180000`** | 30 | **`CRU`**（Clock & Reset Unit） | `cru.c`（`0x030529c3`）近傍 |
| **`0x50020000`** | 20 | **`PMU`**（Power Management Unit） | `+0x50`, `+0x54`, `+0x58`（電源・割込マスク制御） |
| **`0x50010000`** | 48 | **`GRF`（IOMUX / Pinmux）** | Port 0/1/2 = `+0x00` / `+0x20` / `+0x40`、hi-16 write-enable マスク `0x30000` |
| **`0x40120000`** | 10 | **`dw_wdt`**（Watchdog Timer） | `+0x0c` (`WDT_CRR`) に **`0x76`** 書込（リスタートマジック値！） |
| **`0x400E0000`** | 2 | **`Timer`** | ch0 `+0x00`, ch1 `+0x20`（`+0x10` load/ctrl） |
| **`0x40100000`** / **`0x400F0000`** | 5 | **`PWM0` / `PWM1`** | `0x03060b3a` / `0x03060b5a`（`+0x0c` + ch stride `0x10`） |
| **`0x400B0000`** | 1 | **`UART0`** | `+0x00` `RBR`/`THR`, `+0x14` `LSR` (bit 0 = `DR`), `+0x7c` `USR` (bit 1 = `TFNF`), `uart_putc = 0x03064c22` |
| **`0x60030000`** | 1+ | **`dw_mmc`（eMMC / SD）** | `+0x04` `PWREN`, `+0x10` `CLKENA` (`0x10001`), `+0x2c` `CMD` (`0x80202000`) |

---

## 4. eMMC 読み書き & `SysReservedOperation`

| 項目 | アドレス / 値 | 役割 |
| :--- | :--- | :--- |
| `SDCtrl` 電源初期化 / クロック | `0x0305de96` / `0x0305deb4` | `dw_mmc` (`0x60030000`) 制御 |
| `MDRead` / `MDWrite` | **`0x030660fa`** / **`0x03066142`** | 512B セクタ読み書き（`g_md_devs` = `0x0306c6d0`, `major=3`, `g_emmc_dev_id` @ `0x0307bd84` = **`0x00030002`** FAT32 / `0x00030000` FW 領域 `+0x2000`） |
| `SDM_Read`（生 eMMC） | **`0x0305d5ae`** | `(card_id=1, raw_lba, nsec, buf)`。**全呼出元で `gate_clk(0x6c, 1)` (`0x03053106`) → `SDM_Read` → `gate_clk(0x6c, 0)` が必須** |
| `EmmcReadBoot` / `EmmcReadArea` | `0x0305d174` / `0x0305d1ee` | `0x0040..0x17FF` (`lba + 0x40`) / `0x1800..0x1BFF` (`lba + 0x1800`) |
| `SysReservedOperation` CRC-8 | `0x0306ab1e` | `poly = 0x1d`, `init = 0x0f`（`gSysConfig.crc` 用） |
| `HFLG` デバッグログ予約 LBA | `DBG_LOG_EMMC_LBA = 0x08` | `gSysConfig`（block 0）との衝突を回避 |

---

## 5. 実機ブリングアップ & 安全復旧チェックリスト

- **絶対ルール**: `backups/hifi01_fw_full52mb.bin`（PC 上の純正 52 MB フルバックアップ）は読み取り専用。
- **⚠️ 重要（2026-12-29 実機確認 — Slot A / Slot B の役割）**:
  - **`Slot A` (`0x00000000`)**: `Sector 0`（日付）、`Mod 11`（`CFW1`・`PEEK`/`FBDUMP`）、`Font`、`StrTbl`、`ROCK26IMAGERES` のロード元。
  - **`Slot B` (`0x01900000`)**: **パッシブバックアップではなく、`Entry 0` (`0x03050000..0x0307bb78`) のアクティブ領域**（`DCBA` マーカー @ `0x0306c720` で実機証明済み）。
- **Code RAM 安全監査（全 36 モジュール）**:
  - 最大オーバーレイ終端: **`0x0309f338`**（`@0x6cc: 0x0307d49c..0x0309f338`, 135.7 KiB）
  - 上限ポインタ: **`0x0309fff0`**（`Entry 0` @ `0x0305489c`）
  - 安全空き候補: **`0x0309f338..0x0309ffef`（`3,256 B` / 実機 `PEEK 0x0309f400` で電源投入ノイズ確認済み）**
- **復旧経路**: `音量UP` 押下＋USB 接続 → **`VID_2207&PID_262D`**（WinUSB）で [tools/rockusb_write_range.py](../tools/rockusb_write_range.py) から即書き戻し可能。
- **`dw_wdt` 必須**: 起動直後・フレーム描画前・メインループ先頭で `*(volatile uint32_t *)0x4012000C = 0x76U;` を実行。
- **⚠️ リブート注意（2026-12-29 実機確認）**: `SCB_AIRCR = 0x05FA0004U;`（`SYSRESETREQ`）は `RKnanoD` 実機で **フリーズする**。ソフトリブートには `dw_wdt`（`0x40120000`）タイムアウトによる SoC 全体リセット、または純正 `SysReboot` を使用すること。
- **実機ビルド検証コマンド（全 4 段階・警告ゼロ）**:
  - Stage 1（Unicorn / `hifi_adb`）: `powershell -ExecutionPolicy Bypass -File cfw\build.ps1` → `build/cfw/cfw_hifi01.bin`（**`6,484 B`**）
  - Stage 2（UART0 実機 HAL）: `powershell -ExecutionPolicy Bypass -File cfw\build.ps1 -HwTarget` → `build/cfw/cfw_hifi01_hw.bin`（**`6,972 B`**）
  - Stage 3（`dwc2` USB-CDC スタンドアロン）: `powershell -ExecutionPolicy Bypass -File cfw\build.ps1 -HwTarget -UsbCdc` → `build/cfw/cfw_hifi01_hw_usb.bin`（**`7,972 B`**）
  - Stage 4（ハイブリッド検証用）: `powershell -ExecutionPolicy Bypass -File cfw\build.ps1 -HwTarget -UsbCdc -StockAudio -StockMdWrite` → `build/cfw/cfw_hifi01_hw_full.bin`（**`8,056 B`**）
  - 総合 Unicorn 検証: `uv run python tools\test_cfw_stages.py`
  - オフライン Slot-A 生成: `uv run python tools\pack_cfw_slot_a.py --base backups\hifi01_fw_full52mb.bin --cfw build\cfw\cfw_hifi01_hw_usb.bin --map build\cfw\cfw_hifi01_hw_usb.map --out build\cfw\hifi01_cfw_slot_a.bin`

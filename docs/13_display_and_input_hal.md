# 13. ディスプレイ（`LCDC`）& 入力（GPIO / `SARADC` / ホイール）HAL 仕様

`Mod 00` 逆アセンブルで確定した画面出力・物理ボタン・機械式スクロールホイールの完全仕様。

- ブート / システム MMIO / eMMC → [12_boot_and_system_regs.md](12_boot_and_system_regs.md)
- オーディオ（`ALC5633`）・Core 2 IPC・USB OTG・`hifi_adb` → [14_audio_ipc_and_usb_adb.md](14_audio_ipc_and_usb_adb.md)

---

## 1. ディスプレイパイプライン（`LCDC` @ `0x60090000`）

- **レジスタ**: `0x60090004` = `LCDC_CMD` (`0x0e` 開始 / `0x02` 完了)、`0x6009000c` = `LCDC_DATA`（DMA 転送先）
- **ピクセル形式（実機検証済み・重要）**:
  - `ROCK26IMAGERES`（eMMC 上）: **ビッグエンディアン `RGB565`（`>H`）**
  - **`g_lcd_ops->dma_transfer`（RAM DMA バッファ上）**: **リトルエンディアン `RGB565`（バイトスワップなし）＋隣接 `uint16_t` ペア入れ替え（`fb[i] <-> fb[i + 1]`）**（`Lcd_WritePixel` `0x03062e26` / `0x03062e48` と実機 `chainload_mod20` v3 で確認済み！）
- **純正フレームバッファは 180 行目（`0xb4`）で 2 分割**:
  - 上段 `0..179` 行（`180 × 320 × 2 = 0x1c200` B）: **`0x03005460`**
  - 下段 `180..239` 行（`60 × 320 × 2 = 0x9600` B）: **`0x0300461a`**
- **物理パネル向き**: **縦長 240×320** を `Lcd_SetWindow` (`0x03062edc`) 内で `319 - y` 変換し横長 320×240 運用。
- **vtable**: `0x0306d32c` = `g_lcd_ops`（`[+0x14]` = `dma_transfer(x0, y0, x1, y1, buf)`）

| 関数 | アドレス | 役割 |
| :--- | :--- | :--- |
| `Lcd_SetWindow` | `0x03062edc` | `(x0, y0, x1, y1)` 回転・ウィンドウ設定 |
| `Lcd_WritePixel` | `0x03062dfc` | 分割 SRAM FB への 1px 書込 |
| `Lcd_FillScreen` | `0x03062f5e` | 全画面 `320×240` 単色塗り |
| `Lcd_DMATranfer` / `#2` | `0x03062fa4` / `0x03063008` | DMA 転送（cfg `0x0306bd88` / `0x0306bd98` → `0x6009000c`） |
| `Lcd_DMADoneIsr` | `0x03062f96` | `0x60090004 = 0x02`、完了フラグ `0x03004164 = 0xff` |
| `Lcd_Refresh` | `0x03063318` | dirty 領域を `g_lcd_ops->dma_transfer` へ送出 |

---

## 2. `GPIO0..3` バンク表（`0x0306ba40`）

| バンク | ベースアドレス | 備考 |
| :--- | :--- | :--- |
| **`GPIO0`** | `0x40160000` | DesignWare GPIO、`EXT_PORT = +0x50` |
| **`GPIO1`** | `0x40170000` | DesignWare GPIO、`EXT_PORT = +0x50` |
| **`GPIO2`** | `0x50030000` | DesignWare GPIO、`EXT_PORT = +0x50` |
| **`GPIO3`** | `0x400A0000` | DesignWare GPIO、`EXT_PORT = +0x50` |

- ヘルパ: `Gpio_GetPinLevel` = `0x030578c6`（`cfw/include/rknanod_regs.h` の `rknanod_gpio_read_pin()`）。

---

## 3. 確定 物理ボタンマトリクス（実機 `chainload_mod20` v3 ライブ読取で完全確定！）

**`GPIO 6 ピン + SARADC ch1`** のハイブリッド構成（2026-12-29 実機確認済み）：

| 優先順 | 入力ソース | 極性 / 閾値 | 純正 bit | 実機ボタン |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `GPIO2[5]` (`0x50030050` bit 5) | **active-HIGH** (`!= 0`) | `0x01` | 電源 / 補助 |
| 2 | `GPIO2[12]` (`0x50030050` bit 12) | active-LOW (`== 0`) | **`0x04`** | **次の曲へ (`KEY_NEXT`)** |
| 3 | `GPIO0[13]` (`0x40160050` bit 13) | active-LOW (`== 0`) | **`0x02`** | **`M` (`KEY_MENU`)** |
| 4 | `GPIO2[9]` (`0x50030050` bit 9) | active-LOW (`== 0`) | **`0x40`** | **戻る (`KEY_BACK`)** |
| 5 | `GPIO0[12]` (`0x40160050` bit 12) | active-LOW (`== 0`) | **`0x08`** | **一曲前に (`KEY_PREV`)** |
| 6 | `GPIO2[8]` (`0x50030050` bit 8) | active-LOW (`== 0`) | **`0x80`** | **再生 (`KEY_PLAY`)** |
| 7 | `SARADC` **ch1** (`0x400D0000`) | `< 70` (`0x46`) | **`0x10`** | **音量 UP (`KEY_VOL_UP`)** |
| 8 | `SARADC` **ch1** (`0x400D0000`) | `100..183` (`0x64..0xB7`) | **`0x20`** | **音量 DOWN (`KEY_VOL_DOWN`)** |

- `SARADC`（`0x400D0000`）: `+0x00 DATA` (10bit), `+0x04 STAS`, `+0x08 CTRL`（`ch[2:0]`, `bit 3 = 0x08 PWR_EN`, `bit 4 = 0x10 START`）
- 開始手順（`0x0305f6ae` / `0x0305f66c`）: `CTRL &= ~0x10` → `CTRL = (CTRL & ~0x07) | 1 | 0x08 | 0x10`
- `GetAdcData` = `0x0305f7e2` / `g_adc_data` = `0x03004864`

---

## 4. 機械式スクロールホイール（`0x030612d8`）

- **Phase A**: `GPIO2[0]`（`0x50030050` bit 0） / **Phase B**: `GPIO2[1]`（`0x50030050` bit 1）
- `state = (A << 1) | B`、デテント安定状態 = **`3` (`11`)**
- Gray-code 1 クリック周期：
  - **CW (`KEY_DOWN`)**: `3 → 2 → 0 → 1 → 3`（各エッジ `+1`、安定時に `accum >= 2` で確定）
  - **CCW (`KEY_UP`)**: `3 → 1 → 0 → 2 → 3`（各エッジ `-1`、安定時に `accum <= -2` で確定）
- [cfw/src/hal_hw_rknanod.c](../cfw/src/hal_hw_rknanod.c) の `poll_scroll_wheel()` に 16 エントリ `QEM_LUT` の 4 ステップ直交デコーダとして実装済み。

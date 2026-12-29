# 11. フルスクラッチ CFW（`cfw/`）設計・ビルド・エミュレーション仕様書

Rockchip `RKnanoD`（`C262`）向けに C99 + ARM Cortex-M3（Thumb-2）でゼロから実装した超軽量 iPod Classic 風 CFW プロトタイプと、実バイナリを `unicorn` 上で動かすデスクトップエミュレータの仕様書。

---

## 1. サイズ比較（純正 vs フルスクラッチ CFW）

| 項目 | 純正 FW（Slot A） | **フルスクラッチ CFW（`cfw_hifi01.bin`）** |
| :--- | :--- | :--- |
| **全体サイズ** | `26,083,328` B（`24.87 MiB`） | **`6,484` B**（標準） / **`6,972` B**（UART0） / **`7,972` B**（USB-CDC） / **`8,056` B**（Full 検証） |
| **ポストモーテムログ** | シリアル文字列のみ | **`HFLG` 512B リングバッファ**（`+316 B` / Fault 時 `PC/LR/SP/CFSR/HFSR/BFAR` 保存） |
| **音量ゲージ（0〜100%）** | `10,342,400` B（`9.86 MiB`, 101 枚生画像） | **コード描画（整数演算、`0 B` ビットマップ）** |
| **RAM（`.data` + `.bss`）** | `~124 KiB` + オーバーレイ | `8 B` `.data` + `153,604 B` `.bss`（ほぼ `320×240` FB のみ） |
| **ターゲット** | ARM Cortex-M3 Thumb-2 | ARM Cortex-M3 Thumb-2 (`-Os -ffreestanding -nostdlib`) |

---

## 2. ディレクトリ構成

```text
cfw/
├── linker.ld                 # SYSRAM_CODE (0x03050000), SYSRAM_DATA (0x03004000), SYSRAM_FB (0x03080000)
├── startup.c                 # Cortex-M3 ベクタテーブル (SP=0x03050000, Reset_Handler)
├── build.ps1                 # GNU Arm Embedded Toolchain 16.2.Rel1 ビルドスクリプト
├── include/
│   ├── dbg_log.h             # HFLG 512B ポストモーテムログ構造体
│   ├── rknanod_regs.h        # RKnanoD MMIO / 純正 Mod 00 エントリ / WDT / UART0 / MailBox ヘルパ
│   ├── hifi_adb.h            # ADB 風 PC リモート制御ブリッジ
│   ├── hal_lcd.h             # 320x240 BE RGB565 描画 API
│   ├── hal_input.h           # ボタン / ホイールイベント
│   ├── hal_audio.h           # ALC5633 / Core 2 IPC 定数・API
│   ├── audio_engine.h        # 再生ステートマシン
│   └── ui_ipod.h             # iPod Classic 風 UI
└── src/
    ├── dbg_log.c             # HFLG リングバッファ & Cortex-M3 Fault ハンドラ
    ├── hifi_adb.c            # PING/INFO/KEY/VOL/LOG/FBCRC/PEEK/HELP プロトコル
    ├── hal_lcd.c             # グラデ・角丸矩形・整数リングゲージ・5x7 フォント
    ├── hal_audio_rknanod.c   # ALC5633 / Core 2 弱シンボルフック
    ├── hal_hw_rknanod.c      # -HwTarget 用実機 LCDC / GPIO+SARADC / ホイール / ALC5633 / MailBox / UART0
    ├── audio_engine.c        # 再生/一時停止/曲送り/音量オーバーレイ管理
    ├── ui_ipod.c             # MainMenu / Library / NowPlaying / Settings / About / VolOverlay
    └── main.c                # ベアメタルエントリ & WDT キック・hifi_adb 付きイベントループ
```

---

## 3. 実機ドライバ流用ポイント（`Module 00` / `Module 01` 抽出済み）

| 機能 | 純正アドレス（VRAM） | 備考 |
| :--- | :--- | :--- |
| **`ALC5633` レジスタ書込** | `0x03053814` | I2C bus 1、2B ビッグエンディアン書込 |
| **`ALC5633` サンプリングレート設定** | `0x030539ee` | `44.1KHZ` 等 |
| **`LcdInterface` 初期化** | `0x0307d6b4` | セクタ 0（`0x30000`）から `LcdDriverIndex` を読込 |
| **`LcdImage` アドレス解決** | `0x0307d610` | セクタ 0 の `0x14c` から `ROCK26IMAGERES` オフセット取得 |
| **Core 2 デコーダ実行ベース** | `0x01000000` | `Mod 70`〜`79`（MP3/FLAC/WAV/AAC/OGG/APE/ALAC/DSD） |

---

## 4. ビルド & `unicorn` ARM エミュレーション手順

```powershell
# 1. ARM Cortex-M3 Thumb-2 実バイナリをビルド (build/cfw/cfw_hifi01.elf / .bin)
powershell -ExecutionPolicy Bypass -File cfw\build.ps1

# 1b. 実機 HAL 配線版をビルド (build/cfw/cfw_hifi01_hw.elf / .bin)
powershell -ExecutionPolicy Bypass -File cfw\build.ps1 -HwTarget

# 2. ヘッドレスで全 6 画面キャプチャ + WDT キック検証 (extracted/cfw_arm_emulated_screens.png)
uv run python tools\cfw_emu_arm.py --headless

# 2b. hifi_adb PC リモート制御セルフテスト（実 ARM バイナリ実行）
uv run python tools\hifi_adb.py --emu selftest

# 3. サーバーレス tkinter ウィンドウで対話実行（矢印 / Enter / Esc / +/-）
uv run python tools\cfw_emu_arm.py
```

### 確認済みスクリーンショット
- [extracted/cfw_arm_emulated_screens.png](../extracted/cfw_arm_emulated_screens.png)（`MainMenu` / `Library` / `NowPlaying` / `VolOverlay 70%` / `Settings` / `About`）

---

## 5. 実機書き込み前に残っている作業（安全のため未フラッシュ）

1. **`hal_lcd_present()`** を HIFI-01 の実機 LCD コントローラレジスタ／純正ドライバサンクに接続
2. **`hal_input_poll()`** を実機 `KeyDevice` / `ADCDevice`（スクロールホイール含む）に接続
3. **`hal_audio_*()`** を `0x03053814`（`ALC5633`）および Core 2 `MailBox` IPC に接続
4. **FAT32 ファイル列挙（eMMC / microSD）** を接続し、デモトラック配列を実データに置換
5. 東雲 12×12 / 16×16 フォントを `cfw/` に組み込み、曲名・メニューを日本語描画
6. 実機テストは **`Slot B` 純正温存 + `2207:262D` 復旧確認済み** の上で実施する（現時点の実機は `Slot A` 検証済みカスタム版 `iPod風` + 東雲フォントのまま無変更）。

# 06. ファームウェア内部コード解析（ARM Cortex-M3 / Thumb-2）

`capstone` および静的解析スクリプト [tools/disasm_info.py](../tools/disasm_info.py) で、Slot A のコード領域（`0x00000200`–`0x00179208` / 1.47 MiB）を解析した記録。

---

## 1. メモリ・ブート構成（`RKnanoD` / `C262`）

- **アーキテクチャ**: ARM Cortex-M3（Thumb-2、`RKnanoD` デュアルコア）
- **内蔵 RAM**: **SRAM 合計 `1 MB`**（外部 DDR/SDRAM なし）
- **ブートヘッダ（`0x00000200`）**:
  - 初期スタックポインタ (`SP`): **`0x03050000`**
  - リセットハンドラ (`Reset`): **`0x00000051`**（Thumb モード）
- **オーバーレイ構成（`ModuleOverlay` テーブル `0x00000218`〜）**:
  - 常駐コード領域: `0x03004000`〜`0x030231f8` 付近
  - 動的スワップ（オーバーレイ）スロット: **`0x0307cb38` / `0x0307cfe8` / `0x0307d49c` / `0x0307e318`** など
  - UI ウィンドウ（`MainMenu`, `MusicWin`, `SetCommon` 等）や各種オーディオコーデックを必要に応じて eMMC から SRAM に読み込み実行する構造

---

## 2. 検出された全 `.c` ソースパス（58 ファイル）

Rockchip `RKnano SDK` のデバッグ文字列がそのまま残っているため、ファームウェア全体の構成が一目で把握できる。

### ハードウェア・ドライバ層
- **オーディオコーデック / DAC**:
  - `..\..\Common\Driver\DAC\ALC5633\Hw_alc5633.c`（**Realtek `ALC5633`!**）
  - `..\..\Common\Driver\DAC\rockcodec\rockcodec.c`（内蔵コーデック）
- **LCD 表示**:
  - `..\..\Common\Display\LcdImage.c`
  - `..\..\Common\Display\LcdInterface.c`
- **ストレージ / USB / 電源 / クロック**:
  - `..\..\Common\Driver\MemDev\MemDev.c` / `SD_MMC\SDCtrl.c` / `FileSys\fat.c`
  - `..\..\Common\Driver\USB\device\USBDevice.c` / `Codec\UsbControl\USBControl.c`
  - `..\..\Common\Driver\CRU\cru.c` / `Driver\BB\BBSystem.c`
  - `..\..\Common\System\SysService\PowerManager.c` / `battery.c` / `UsbAdapterProbe.c` / `Service.c`
  - `..\..\Common\System\Os\interrupt.c` / `OsHook.c`
  - `..\..\Common\System\ModuleOverlay\SysReservedOperation.c`
  - `..\..\Common\FwUpdate\FwUpdate.c`（**`FW2Valid = 1`** / `FwUpdate SUCCESS,REBOOT...`）

### オーディオコーデック（組み込み済み）
- MP3 (`libMad` / `pMP3.c`), AAC (`pAAC.c`), WMA (`pWMA.c` / `pWMA2.c`), OGG Vorbis (`pOGG.c`)
- WAV (`pWAV.c` / `pWAV2.c` / `pWAVEnc.c`)
- FLAC (`hifi_flacdec.c` / `p_hifi_flac.c`)
- APE (`p_hifi_Ape.c`), ALAC (`p_hifi_alac.c`)
- **DSD**: DSF (`pDSF.c`), DSDIFF (`pDSDIFF.c`)
- ID3 (`ID3.c`, `AsicToUnicode.c`), Record (`RecordControl.c`), FM Radio (`FmControl.c`), Thumbnail (`thumbnail_parse.c`)

### UI ウィンドウ層
- `..\main.c`
- `..\UI\MainMenu\MainMenu.c`
- `..\UI\Medialib\MDBBuildWin.c`
- `..\UI\Browser\BrowserUI\BrowserUI.c`
- `..\UI\MusicWin\MusicWin.c` / `MusicLrc.c`
- `..\UI\PicWin\PicWin.c`
- `..\UI\RecordWin\RecordWin.c`
- `..\UI\SetMenu\SetCommon.c`
- `..\UI\USB\FunUSB.c`

---

## 3. 主要モジュールのファイルオフセット（足がかり）

| モジュール / 機能 | ファイルオフセット | 周辺デバッグ文字列 |
| :--- | :--- | :--- |
| **`rockcodec.c`** | `0x02bb64` / `0x039f80` | `ACodec_Set_ADC_DigVol = %d`, `Codec_PowerOn` |
| **`Hw_alc5633.c`** | `0x02d1e4` | `uCmd` |
| **`LcdInterface.c`** | `0x03cd81` / `0x05a71d` | `DIRECTION_RIG...`, `pSystemLcdPar...` |
| **`UsbAdapterProbe.c`** | `0x03e9ff` | `USB:...` |
| **`battery.c`** | `0x045477` | — |
| **`PowerManager.c`** | `0x0455d7` | — |
| **`KeyDevice` / `ADCDevice`** | `0x045d2c` / `0x0860d9` | `dKeyCounter = %d` |
| **`LcdImage.c`** | `0x05a5a9` | `ImageLogicAddress` |
| **`FwUpdate.c`** | `0x05b421` / `0x08332d` | `FW2Valid = 1`, `FwUpdate SUCCESS,REBOOT...` |
| **`MainMenu.c`** | `0x082e4e` | `MainMenu Enter` |
| **`MusicWin.c`** | `0x087ae6` / `0x087b68` | `MusicWin Enter` / `MusicWin Exit` |
| **`SetCommon.c`** | `0x0945ee` | `menuId = %d` |
| **`pDSDIFF.c`** | `0x0c39e5` | `hifi dff open` |
| **`hifi_flacdec.c`** | `0x0e2318` / `0x0f7944` | `FLAC_FileSeekFast: timeout!!` |

---

## 4. 今後のコード解析・改造の入口候補
1. **`FwUpdate.c`（`0x05b421`）**: `FW2Valid = 1` の意味（**Slot B デュアルブート検証の仕組み**）を逆アセンブルして把握する
2. **`SetCommon.c`（`0x0945ee`）**: メニュー項目やデフォルト値、`Direction Setting` / `Shortcut Keys` の分岐ロジック確認
3. **`MusicWin.c`（`0x087ae6`）**: 再生画面の背景色・レイアウト描画位置の調査（Dodocool DA106 MOD のような再生画面スッキリ化）
4. **`rockcodec.c` / `Hw_alc5633.c`**: DAC 出力・音量テーブルの仕組み調査
5. 本格的な関数グラフ・XREF 解析をするときは **Ghidra**（ARM Cortex-M3 / Thumb Little-Endian、base `0x03000000`）で読むと効率的。

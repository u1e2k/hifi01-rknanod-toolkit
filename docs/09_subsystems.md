# 09. 主要サブシステム詳細仕様（関数アドレス & XREF）

[analysis/hotspots.md](../analysis/hotspots.md) および [analysis/callgraph.json](../analysis/callgraph.json) から抽出した主要モジュールの関数一覧。全体構成は [07_firmware_architecture.md](07_firmware_architecture.md) を参照。

---

## 1. 常駐カーネル（`Module 00` @ `0x03050000`, 713 関数）

- **`0x03053814` / `0x030539ee`** (`Hw_alc5633.c`): Realtek `ALC5633` 制御（レジスタ書込 `uCmd`/`uData`、サンプリングレート切替 `44.1KHZ` 等）。
- **`0x03058e48` / `0x03059196`** (`fat.c`): `MemDevSetup MDProbe Error` / `Check FileSystem Error` / `RECORD` フォルダ生成・フォーマット。
- **`0x0305dbe6`** (`SDCtrl.c`): SD/eMMC コマンド送信 (`SDC_Req cmd%d`)。
- **`0x0305f830`**: DMA チャネル管理 (`Dma Channel Busy/Error`)。
- **`0x030639a0`** (`battery.c`): バッテリー残量計測。
- **`0x030650f8` / `0x030651b8`** (`UsbAdapterProbe.c`): USB 挿抜・サスペンド/レジューム・充電検出。
- **`0x030653d8`** (`PowerManager.c`): 電源状態遷移・スリープ制御。
- **`0x03065b4c`**: ウィンドウ/モジュールディスパッチャ（`MainMenu`, `MediaLib`, `MediaBro` 等）。
- **`0x03066760` / `0x03068468` / `0x030687e6` / `0x03068bd0` / `0x03068ea2`** (`ID3.c`):
  - ID3v2 / `APETAGEX` / Vorbis (`TITLE`/`ARTIST`/`ALBUM`) / MP4 (`moov`/`udta`/`meta`) 解析。
  - **既知の制約**: `0x03068bd0` に `Error Four byte UTF8, need to add case`（4 バイト UTF-8＝絵文字等の未対応ログ）。

---

## 2. 起動・LCD・設定 CRC・デュアルスロット検証（`Module 01`, 23 関数）

- **`0x0307d3b6`** (`main.c`): `Enter` / `Format....`。
- **`0x0307d610`** (`LcdImage.c`): `ImageLogicAddress = 0x%x`（`ROCK26IMAGERES` の画像アドレス解決）。
- **`0x0307d6b4`** (`LcdInterface.c`): `pSystemLcdPara->LcdDriverIndex = %d`。
- **`0x0307d94c`** (`Service.c`): `system service initial...`。
- **`0x0307daa8`** (`SysReservedOperation.c`): 設定保存領域の CRC 検証（`crcval = %d, pconfig->crc = %d`）。
- **`0x0307e2c4`** (`FwUpdate.c`): **Slot A vs Slot B 比較・`FW2Valid = 1` 判定**（`fw2 compare error! 0x%x`）。

---

## 3. ファームウェア更新・復旧（`Module 08: FwUpdate`, 4 関数）

- **`0x0307db78`**: メモリ比較ヘルパー（`memcmp Error!`）。
- **`0x0307dc02`**: `FwRecovery Enter: addr = %d`（Slot B 等からのリカバリ処理）。
- **`0x0307dcfa`**: 更新完了後の `RKNANOFW.IMG` 削除（`Delete fwfile!`）。
- **`0x0307dd4a`**: `FwUpdate Enter`（`RKnanoFW` イメージ解析・書込本体）。

---

## 4. UI 主要ウィンドウ（いずれも `0x0307cfe8` 共有スロット）

### `Module 20: MainMenu` (11 関数)
- `0x0307cfe8`: `MainMenu Enter` / `Exit`
- `0x0307d0a0`: `FwUpdate Fail` 通知
- `0x0307d0f2`: `MSG_SYS_FW_RECOVERY Reboot...` / `FwUpdate SUCCESS,REBOOT...`

### `Module 26: MusicWin / MusicLrc` (27 関数)
- `0x0307cfe8`: `MusicWin Enter`
- `0x0307d076`: `MusicWin Exit`
- `0x0307d68c`: `TotalFiles = %d`
- `0x0307d81c`: `MusicLrc.c`（`LrC FILE is : %s,buflen = %d`）
- `0x0307eec0`: 再生ディスパッチャ（`MP1..DSF`）

### `Module 31: SetCommon` (51 関数)
- `0x0307cfe8`: `Setdef = %d`
- `0x0307eb00`: `menuId = %d` / `itemNum = %d`（設定メニュー本体ディスパッチャ）

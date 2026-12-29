# 14. オーディオ（`ALC5633`）・Core 2 IPC・USB OTG・`hifi_adb` 仕様

Realtek `ALC5633` 制御、Core 2（BB DSP）との `MailBox` IPC プロトコル、USB OTG (`dwc2`)、および ADB 風 PC リモート制御ブリッジ **`hifi_adb`** の仕様書。

- ブート / システム MMIO / eMMC → [12_boot_and_system_regs.md](12_boot_and_system_regs.md)
- ディスプレイ & 入力（GPIO / `SARADC` / ホイール）→ [13_display_and_input_hal.md](13_display_and_input_hal.md)

---

## 1. Realtek `ALC5633` DAC & `I2S0`

- **内蔵コーデックベース（参考）**: `ACODEC = 0x40090000`（`rockcodec.c` 系）
- **`I2S0` / `I2S1`**: `0x40020000` / `0x40030000`（`I2S0_TXDR = 0x40020024`）
- **HIFI-01 外付け DAC**: Realtek `ALC5633`（I2C bus 1、2B ビッグエンディアン書込）

| 関数 / レジスタ | アドレス / 値 | 役割 |
| :--- | :--- | :--- |
| `ALC5633_WriteReg` | `0x03053814` | `(uint8_t reg, uint16_t val)` を I2C bus 1 へ 2B BE 書込 |
| `ALC5633_Init` | `0x0305389c` | 初期レジスタ設定一式 |
| `ALC5633_DeInit` | `0x03053992` | `SPK`/`HP` ミュート（`0x8080`）＋電源断（`0x3a..0x3e = 0`） |
| `ALC5633_SetSR` | `0x030539ee` | サンプリングレート設定（`44100` 等） |
| `REG_SPK_VOL` / `REG_HP_VOL` | `0x02` / `0x04` | 左右音量レジスタ（bit 15/7 = mute、`0x8080` で完全ミュート） |

- **`cfw/` 音量変換式**（[hal_hw_rknanod.c](../cfw/src/hal_hw_rknanod.c)）:
  - `vol == 0` → `0x8080`（ミュート）
  - `vol 1..100` → `att = ((100 - vol) * 31) / 100`, `reg_val = (att << 8) | att`
- `HIFI01_USE_STOCK_AUDIO` 定義時に純正 `Mod 00` 関数を呼び出す安全分離構造。

---

## 2. Core 2（BB）ブート & `MailBox` IPC（`0x40110000`）

### Core 2 起動シーケンス（`BBSystem.c` @ `0x0306ac04`）
1. `0x90` B のベクタテーブル（`0x03005398`）を **`0x01020000`** へコピー
2. リセット解除（`0x03053176(0x32, 0)`）
3. `dw_wdt`（`0x03060c74`）をキックしながら `MailBox` **`B2A_CMD[0] == 1`** を待機（`0x0306ac72` 割込ハンドラが `0x03004130 = 1` を設定）

### `MailBox` レジスタマップ（`0x40110000`, stride `0x50`）
| オフセット | レジスタ | 用途 |
| :--- | :--- | :--- |
| `+0x00` / `+0x04` | `A2B_INTEN` / `A2B_STATUS` | Core 1 → Core 2 割込許可 / クリア |
| `+0x08/+0x10/+0x18/+0x20` | `A2B_CMD[0..3]` | AP → BB コマンド |
| `+0x0C/+0x14/+0x1C/+0x24` | `A2B_DATA[0..3]` | AP → BB データ |
| `+0x28` / `+0x2C` | `B2A_INTEN` / `B2A_STATUS` | Core 2 → Core 1 割込許可 / クリア |
| `+0x30/+0x38/+0x40/+0x48` | `B2A_CMD[0..3]` | BB → AP コマンド |
| `+0x34/+0x3C/+0x44/+0x4C` | `B2A_DATA[0..3]` | BB → AP データ |

> **⚠️ 最重要（書込順序）**: `Mod 32 AudioControl`（`0x030889f6` → `0x03088a04`）の実測により、A2B 送信は **`CMD` を先に書き、`DATA` を後に書く** 順序が正解。`rknanod_mailbox_a2b_send()` はこの順序に修正済み。

### 確認済みコマンド ID（`Mod 32 AudioControl` / `BBSystem.c`）
- **制御 ch 0**: `1` = `CORE2_READY` / `3` = `DECODE_READY`
- **PCM ch 3**: `5` = `PCM_READY`
- **ファイル I/O RPC ch 2**: `0x6A` READ_ACK / `0x6C` SEEK_ACK / `0x6E` WRITE_ACK / `0x70` TELL_ACK / `0x72` SIZE_ACK / `0x74` CLOSE_ACK

---

## 3. USB OTG（`dwc2`）& `hifi_adb`（PC リモート制御ブリッジ）

- **USB OTG コントローラ**: **`0x60080000`**（Synopsys DWC2 USB 2.0 OTG、`Mod 10 USBControl` 逆アセンブルで確認：`0x60080000`, `0x60080800`, `0x60080b00`, `0x60080b10`, `0x60081000`）
- **トランスポート設計**: [cfw/include/hifi_adb.h](../cfw/include/hifi_adb.h) / [cfw/src/hifi_adb.c](../cfw/src/hifi_adb.c) は弱シンボル `hal_adb_rx_byte()` / `hal_adb_tx_byte()` で抽象化：
  - **Unicorn 検証**: [tools/cfw_emu_arm.py](../tools/cfw_emu_arm.py) が直接フック
  - **実機 `-HwTarget`**: [cfw/src/hal_hw_rknanod.c](../cfw/src/hal_hw_rknanod.c) が `UART0` (`0x400B0000`) に配線
  - **USB-CDC ACM（`-UsbCdc`）**: [cfw/include/hal_usb_cdc.h](../cfw/include/hal_usb_cdc.h) / [cfw/src/hal_usb_cdc.c](../cfw/src/hal_usb_cdc.c) が `dwc2` (`0x60080000`) ベアメタルドライバとして実装済み（`VID=0x2207, PID=0x0101`, Class `0x02` CDC、**わずか `+1,000 B`**！EP0 `GET_DESCRIPTOR` / `SET_ADDRESS` / `SET_CONFIGURATION` / `GET_LINE_CODING` / `SET_LINE_CODING` / `SET_CONTROL_LINE_STATE` + EP1 Bulk IN/OUT）

### コマンド一覧（テキスト 1 行プロトコル）
| コマンド | 応答例 | 用途 |
| :--- | :--- | :--- |
| `PING` | `PONG HIFI01-CFW` | 疎通確認 |
| `INFO` | `OK SCREEN=0 VOL=55 PLAY=0 TRACK=0 WDT=OK` | 画面・音量・再生状態・WDT 確認 |
| `KEY <1..9>` | `OK KEY=3` | PC からボタン・ホイール入力を遠隔注入 |
| `VOL <0..100>` | `OK VOL=80` | 音量変更＋`ALC5633` 反映＋再描画 |
| `LOG` | `OK LOG COUNT=6 FAULT=0` | `HFLG` デバッグログ件数・Fault 状態確認 |
| `FBCRC` | `OK FBCRC=0xaaaede00` | `320×240` フレームバッファの FNV-1a ハッシュ |
| `PEEK <hex>` | `OK PEEK=0x00000076` | 任意 MMIO / SRAM 32bit 読み出し |
| `HELP` | `OK CMDS: PING INFO KEY VOL LOG FBCRC PEEK HELP` | コマンド一覧 |

## 4. 純正 USB マスストレージ内蔵ベンダーコマンド（`Mod 11: mod_usb`）

`Mod 11`（file `0x0818f8` → SRAM `0x0307e318`, size `0x1028`）の SCSI ディスパッチャ（`0x0307e540`）に、すでに **`0xFF / 0xE0` ベンダーコマンド** が実装済みであることを確認（`0x0307ea62`）：

- **CBW 形式**: `cbw[15] = 0xFF`, `cbw[16] = 0xE0`, `r5 = be32(cbw[17..20])`, `r7 = be16(cbw[21..22])`
- **既存サブコマンド**:
  - `0xFFFFFFFF` (`len=0x0C`): 12B デバイス情報送信（`0x307e3aa` → `EP1 IN 0x307d4e4`）
  - `0xFFFFFFFC` (`len=0x10`): 16B チップ情報送信
  - `0xFFFFFFFE` / `0xFFFFFFF6`: Loader モード遷移
- **空きサブコマンド**: `0xFFFFFFFD` は `0x307eb00` へ素通り → **`Mod 11` インライン領域 `0x0307eadc..0x0307eaf7`（28 B、旧 `0xFFFFFFFE`/`0xFFFFFFF6` ソフト再起動枠）** へ配置した `PEEK` ハンドラ（[tools/build_cfw_v1_peek_inline.py](../tools/build_cfw_v1_peek_inline.py)）が **実機 `071B:3203`（Windows 標準 `USBSTOR` + `IOCTL_SCSI_PASS_THROUGH_DIRECT`、Zadig 不要）で動作検証済み！**
  - **重要（実機知見 1）**: `Entry 0 code_len` を拡張して置いた `0x0307bb78` は実機でロードされず `WinError 121` になった。確実にロードされている `Mod 11` 内インライン配置（`cfw_v1` 比わずか **1 セクタ `1040`**）にすることで一発動作。
  - **重要（実機知見 2）**: `usb_write_ep` (`0x0307d4e4`) は **`len >= 0x200` (512 B) で DMA 経路** に入りタイムアウト (`WinError 121`) する。**`chunk = 256` (`< 512`) の PIO FIFO 経路** を使うことで `115,200 B` の `FBDUMP`（`0x03005460` → [extracted/live_hw_fb.png](../extracted/live_hw_fb.png)）が `scsi_status=0` で完全取得できる。
  - **ハードウェア RockUSB**: `音量UP + USB` は ROM 経路のため、`0xFFFFFFFE`/`0xFFFFFFF6` 置換の影響はゼロ。
- **USB Inquiry 文字列**（`0x08291c`, `0x0829a4`, `0x0829c8`）: `1.00` → `CFW1`（実機 Windows `Get-Disk` で確認済み）
- **強制 UI ロック経路**: `VBUS INSET` (`0x03064441`) → `0x03064194` → `UsbAdapterProbe` (`0x030651b8`) → `FunUSB` (`Mod 09`, `0x0307f340`) が `Mod 11` (`USBMSC`) を共有オーバーレイ枠 `0x0307cfe8` へロード。通常 UI（`MainMenu`/`Music`/`Settings`）も同枠を共有するため、PC から通常 UI をリアルタイム操作するには **別空き SRAM への常駐ミニ USB ＋ `GetKeyVal` (`0x030610ae`) フック** が必要。

### ホスト CLI 使い方（[tools/hifi_adb.py](../tools/hifi_adb.py)）
```powershell
# 実 ARM バイナリを Unicorn 上で全項目セルフテスト / 段階検証
uv run python tools\hifi_adb.py --emu selftest
uv run python tools\test_cfw_stages.py

# 単発コマンド実行 / スクリーンショット取得 / 対話シェル
uv run python tools\hifi_adb.py --emu cmd "INFO"
uv run python tools\hifi_adb.py --emu screenshot --out extracted\hifi_adb_screenshot.png
uv run python tools\hifi_adb.py --emu shell

# 実機 USB-CDC / UART0 接続時（pyserial 導入後）
uv run python tools\hifi_adb.py --serial COM3 --baud 115200 selftest
uv run python tools\hifi_adb.py --serial COM3 --baud 115200 shell
```

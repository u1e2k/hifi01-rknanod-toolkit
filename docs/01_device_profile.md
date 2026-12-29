# 01. HIFI-01 実機プロファイル・USB 識別情報

- **確認日**: 2026-12-29
- **対象機種（見立て）**: ノーブランド DAP「HIFI-01」（2.4インチ / 240×320 / 16GB 内蔵＋microSD 最大 128GB / USB-C）

---

## 1. 本体外観・画面情報（Google ドキュメント記録 + 実機解析）

| 項目 | 内容 |
| :--- | :--- |
| **画面表記** | `HIFI` / `Ver: 1.0.1` / `Date:2025-02-27` / `C: 614/14635MB` |
| **SoC / チップ識別** | **Rockchip `RKnanoD` 系（`READ_CHIP_INFO`: `C262`）** |
| **内蔵フラッシュ** | **`EMMC`**（`30,535,680` セクタ / 約 **14.56 GiB** / 16GB クラス） |
| **FW ビルド日付（BCD）** | `0x0000`–`0x0003`: `25 20 27 02`（= **2025-02-27**） |
| **LCD 解像度 / 色形式** | **320×240** / ビッグエンディアン **`RGB565` (`>H`)**（`WELCOME` / `GOODBYE` ともに実機赤表示と一致確認） |
| **物理操作** | 左側に 5 つの丸ボタン（`M` / 戻る / 再生・一時停止 / 早戻し / 早送り）、右下に機械式スクロールホイール |
| **設定メニュー** | `Direction Setting`、`Shortcut Keys`、`Information`、`Language`、`Initialize` |

---

## 2. PC USB 接続時の識別結果（2026-12-29 Windows 実機確認）

### USB デバイスプロパティ

| プロパティ | 値 |
| :--- | :--- |
| **DeviceDesc** | `USB Mass Storage Device` |
| **BusReportedDeviceDesc** | **`ROCK MP3`** |
| **HardwareIds** | `USB\VID_071B&PID_3203&REV_0200`, `USB\VID_071B&PID_3203` |
| **CompatibleIds** | `USB\COMPAT_VID_071B&Class_08&SubClass_06&Prot_50` |
| **InstanceId** | `USB\VID_071B&PID_3203\USBV1.00` |
| **Service / INF** | `USBSTOR` / `usbstor.inf` (`USBSTOR_BULK.NT`, `10.0.26100.9818`) |
| **Manufacturer** | `Compatible USB storage device` |
| **BusRelations (Children)** | `USBSTOR\Disk&Ven_HIFI_MP3&Prod_USB_MP3&Rev_1.00\USBV1.00&0`<br>`USBSTOR\Disk&Ven_HIFI_MP3&Prod______SD&Rev_1.00\USBV1.00&1` |
| **LocationInfo** | `Port_#0009.Hub_#0002` (`\_SB.PC00.XHCI.RHUB.HS09`) |
| **Parent** | `USB\ROOT_HUB30\4&8385d45&0&0` |
| **SafeRemovalRequired** | `False` |

### 認識されたディスク（`Get-Disk`）

| 項目 | Disk 1（内蔵ストレージ） | Disk 2（microSD スロット） |
| :--- | :--- | :--- |
| **DriveLetter** | `D:` | `E:` |
| **FriendlyName** | `HIFI MP3 USB MP3` | `HIFI MP3 SD` |
| **Manufacturer / Model** | `HIFI MP3` / `USB MP3` | `HIFI MP3` / `SD` |
| **FirmwareVersion** | `1.00` | `1.00` |
| **SerialNumber** | `USBV1.00` | `USBV1.01` |
| **PartitionStyle** | `MBR` | `RAW` |
| **OperationalStatus** | `Online` | `No Media` |
| **FileSystem** | `FAT32` | `Unknown` |
| **Size** | `15,363,735,552` bytes (14.29 GB) | `0` bytes |
| **SizeRemaining** | 13.69 GB | 0 B |
| **Logical / Physical Sector** | `512` / `512` | `0` / `0` |
| **Partition Signature** | `<redacted>` | — |
| **Partition 1 Offset / Size** | `32768` bytes (64 sectors) / `15,363,702,784` bytes (`MbrType: 12` / `FAT32 XINT13`) | — |
| **UniqueId** | `USBSTOR\DISK&VEN_HIFI_MP3&PROD_USB_MP3&REV_1.00\USBV1.00&0` | `USBSTOR\DISK&VEN_HIFI_MP3&PROD______SD&REV_1.00\USBV1.00&1` |

> **注**: 通常モードの USB Mass Storage が公開するのはユーザー用 FAT32 パーティション（1 つのみ）で、ファームウェア領域はこのドライブ上には見えていない（RKnano 系で一般的な予約領域配置）。

---

## 3. 内蔵ストレージ（`D:\`）のファイル構成

### ルート直下
```text
D:\
├── MUSIC\
│   └── <user music folders>\
├── RECORD\
│   └── VOICE\
├── System Volume Information\   (Windows 生成)
└── WMPInfo.xml                  (296 bytes, Windows Media Player 連携情報)
```

### 確認メモ
- 隠しファイルを含め、ファームウェアファイル（`.IMG`, `.BIN`, `.FW` 等）や設定ファイルはルート直下には存在しない。
- `D:\WMPInfo.xml` の内容（ID は伏字）：
  ```xml
  <DeviceInfo>
      <WMP DeviceID="{<redacted>}" RelationshipID="{00000000-0000-0000-0000-000000000000}"/>
  </DeviceInfo>
  ```
- タイムスタンプが `1601/01/01 9:00` のフォルダ（`MUSIC`, `RECORD`）は工場出荷時／本体側生成のディレクトリと思われる。

---

## 4. Maskrom / Loader モード識別結果（2026-12-29 突入成功！）

| プロパティ | 値 |
| :--- | :--- |
| **HardwareIds** | `USB\VID_2207&PID_262D&REV_0100`, `USB\VID_2207&PID_262D` |
| **CompatibleIds** | `USB\COMPAT_VID_2207&Class_FF&SubClass_06&Prot_05`（RockUSB Vendor-Specific） |
| **InstanceId** | `USB\VID_2207&PID_262D\<instance>` |
| **LocationInfo** | `Port_#0009.Hub_#0002` (`\_SB.PC00.XHCI.RHUB.HS09`) |
| **Status / ProblemCode** | `Error` / `28`（Windows 標準ドライバ未導入。正常な未ドライバ状態） |
| **突入操作** | **電源オフ状態で `音量UP` ボタンを押しながら USB 接続** |

> **重要**: **`VID_2207&PID_262D`** は **Snowsky ECHO MINI（Rockchip `RKnanoD`）の Maskrom / Loader モードと完全一致**！

## 5. 未確認項目
- [x] アップグレード / Maskrom モード接続時の VID/PID（**`VID_2207&PID_262D` と判明！**）
- [x] `VID_2207&PID_262D` 突入に成功した具体的なボタン操作の記録（**`音量UP` 押下＋USB 接続**）
- [ ] microSD カード挿入時の認識挙動・更新ファイル自動認識の有無
- [ ] （必要時）分解による基板リビジョン・SoC 型番・フラッシュチップ型番の確認

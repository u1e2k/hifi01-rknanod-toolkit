# 02. ファームウェア・カスタマイズ可能性と課題

---

## 1. SoC 系譜の推定

- **`VID_071B` / `PID_3203`** は公式登録上 *Domain Technologies, Inc.* だが、Rockchip 系ポータブルメディアプレイヤーで長年流用されている ID。
- Windows の `DEVPKEY_Device_BusReportedDeviceDesc` が **`ROCK MP3`** と返しているため、**Rockchip RKnano 系（RKnano / RKnanoC / RKnanoD など、ARM Cortex-M3 ベース低消費電力オーディオ SoC）** である可能性が極めて高い。
- 特に、OS 構成が似ているとされる **Dodocool DA106（RKnanoD 搭載）と VID/PID が完全一致 (`071B:3203`)** している。
- ただしホワイトレーベル品のため、バッチや基板リビジョンにより実装 SoC・フラッシュ種別・LCD ドライバが異なる可能性は残る。

---

## 2. カスタマイズ手段の比較

| アプローチ | 実現性 | リスク | 概要 |
| :--- | :--- | :--- | :--- |
| **Rockbox 移植** | 極めて低い | — | RKnanoD 等のデュアルコア Cortex-M3 はメモリが小さくコア間分離されており、公式資料も乏しいため Rockbox 開発陣も実質断念している系譜。 |
| **他機種 CFW の流用**（`EchoPod` / `RECHO` 等） | 不可（そのままはNG） | **極大（文鎮化）** | 同じ RKnanoD 系でも画面ドライバ・ボタンマトリクス・DAC 構成・フラッシュ容量が異なる。 |
| **純正 FW バイナリパッチ** | **可能性あり（本命）** | 中〜高（バックアップ必須） | Dodocool DA106 や Snowsky ECHO MINI と同様に、画像リソース（起動画面・UI アイコン）、配色、文字列テーブル（誤字修正・日本語化）等を差し替える手法。 |
| **USB 経由のファイル配置のみ** | 可能 | 極小 | 楽曲管理・プレイリスト等の範囲。FW 自体は変更しない。 |

---

## 3. RKnano 系ファームウェアの構造とツール群

### モードと USB ID の違い
| モード | 典型的な VID:PID | 用途 |
| :--- | :--- | :--- |
| **通常 USB Mass Storage モード** | `071B:3203` (`ROCK MP3`) | 内蔵フラッシュ / SD カードの読み書き（HIFI-01 で確認済み） |
| **RockUSB / Upgrade / Maskrom モード（RKnano）** | `071B:3226` など | ファームウェアの読み書き・復旧（要ボタン操作 or テストポイント） |
| **Maskrom / Loader モード（Snowsky ECHO MINI 等）** | `2207:262d` など | `rkdeveloptool`（一部パッチ版）でのローレベル復旧 |

> ※ HIFI-01 が `071B:3226`（旧 RKnano 系プロトコル）と `2207:262d`（新系譜）のどちらの RockUSB モードを持つかは、**実際にボタン押下＋USB 接続して確認する必要がある**。

### ファームウェアコンテナ（`RKNANOFW.IMG`）の構造・解析ツール
- **更新ファイルの慣例（Dodocool DA106 等）**:
  - `.img` ファイルを **`RKNANOFW.IMG`** にリネームし、内蔵ストレージのルート直下に置いて再起動すると自動アップデートが起動する。
  - **HIFI-01 が同じ自動更新トリガを持つかは未確認**（試す前に必ずバックアップ確保が前提）。
- **`rknanoutils` / `rkboottool`**（[Rockbox/rockbox `utils/rknanoutils`](https://github.com/Rockbox/rockbox/tree/master/utils/rknanoutils)）
  - `RKnanoFW` コンテナファイルのヘッダ解析、ベンダー情報、ブートステージ（`stage0`〜`stage3`）、フォント、GBK テーブル、画像リソースの展開・解析用。
- **`RKnano Developer Tool`**（例: v3.0.7）
  - RKnano 系デバイス向けの書き込み・フラッシュ情報読み取りツール。
  - 標準 UI に「フルダンプを `.bin` 出力するボタン」はないが、16MB〜32MB 程度のブロック指定で部分読み出しできるケースが報告されている（大きすぎるサイズを一括指定すると空ファイルになる場合あり）。
- **`rkDumper`（一般的な Rockchip 用）**
  - 通常 Rockchip SoC（`VID_2207`）向けのため、**`VID_071B` の RKnano 系にはそのまま非対応**。
- **`rkdeveloptool`（パッチ版 / コミュニティフォーク）**
  - Snowsky ECHO MINI（`VID_2207&PID_262d`）では `rkdeveloptool` を使って先頭 32MiB（65536 セクタ）の読み書き・復旧に成功している。
- **`pyusb` 等による独自スクリプト**
  - Loader / Maskrom モードで Rockusb の CBW（Command Block Wrapper）を直接送信し、セクタ単位で LBA 読み出しを行う手法。

### 注意点（RKnano プロトコル特有の事情）
- フルフラッシュの読み出しにデバイス固有の `MiniLoader` バイナリが必要になる場合がある（公開情報が少ない）。
- RKnano の BootROM（`071B:3226`）は、通常の Mass Storage ではなくベンダーコントロール転送（例: `bRequest 12`、4,096 byte チャンク＋RC4 スクランブル＋CRC16）を前提としている。
- 機種によっては**有効な FW ヘッダが読めない場合やハードウェア的なテストポイント短絡でしか Maskrom モードに入らない**ため、単体ボタン押下だけでは `071B:3203` のまま起動するケースが多い。
- RKnano の USB プロトコルは XOR / RC4 難読化・独自ブロック要求構造を持つ世代があり、通常の USB Mass Storage 操作とは異なる。

---

## 4. 最大の壁：バックアップ（復旧手段）

- **HIFI-01 向けの純正 `.IMG` は公開されていない。**
- したがって、**本体側からの読み出し（ダンプ）に成功するまで、一切の書き込み実験は行うべきではない。**

### 推奨される段階的アプローチ（低リスク順）
1. **読み取り専用の情報収集**
   - 特定ボタン押下＋USB 接続で Loader / Maskrom モード（別 PID）に入れるか検証する。
   - 接続時の USB デスクリプタ・インターフェース構成だけ確認する。
2. **非破壊の吸い出し試行**
   - `RKnano Developer Tool` や独自読み出しスクリプトで、書き込みコマンドを一切使わずにフラッシュ情報・先頭ブロックが読めるか検証する。
3. **ハードウェア確認（最終手段）**
   - ソフト経由で読めない場合、筐体を開けて SoC 型番・SPI NOR / NAND フラッシュ型番・UART/テストポイントを確認する。
   - フラッシュが外付けであればプログラマでの直接ダンプが最も確実。
4. **リソース解析**
   - ダンプが得られたら、`rknanoutils` や `Echo Mini Customizer` の知見（`ROCK26` 画像テーブル、`RGB565`、`StrTbl` / UTF-16LE 等）を参考に構造を特定する。

---

## 5. Linux / OS 転送時の既知クセ（参考）
- `071B:3203` は Linux カーネルにおいて `MODE_SENSE` / `DRIVE_CAPACITY` 等の SCSI コマンド挙動にクセがあり、過去カーネルでは切断ループや転送遅延が起きるため `usb-storage` の quirks 対象になってきた。
- Windows 10/11 では標準の `usbstor.sys` でそのままマウント可能。

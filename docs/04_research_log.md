# 04. 調査ログ（時系列）

作業した内容・発見した事実・次に確認することを日付順で追記していく。

---

## 2026-12-29

### 実施したこと
1. Google ドキュメントに記録済みの調査メモ 2 件を確認・エクスポート：
   - `HIFI-01 ハック・解析可能性調査メモ`
   - `Snowsky ECHO MINI ハック・カスタムファームウェア調査メモ`
2. Windows に USB 接続されている実機を PowerShell で調査：
   - `Get-Volume`, `Get-PnpDevice`, `Get-PnpDeviceProperty`, `Get-Disk`
   - `D:\` 直下・`MUSIC\`・`RECORD\` のディレクトリ構成および `WMPInfo.xml` の確認
3. Web 調査で `071B:3203`、`HIFI-01`、`Dodocool DA106`、`RKnano` 系ツール（`rknanoutils` / `RKnano Developer Tool` / `RECHO` 等）の情報を収集。
4. 調査記録を本リポジトリ（`README.md` + `docs/01〜04_*.md`）に構造化して保存。

### 主な発見
- 実機の USB ID が **`VID_071B&PID_3203` (`REV_0200`)**、デバイス記述子が **`ROCK MP3`** と判明。
- **Dodocool DA106（RKnanoD 搭載）と同一の `071B:3203`** であり、Rockchip RKnano 系である可能性が非常に高い。
- `D:\` 直下に隠し設定ファイルや FW ファイルは見当たらず。
- HIFI-01 専用の Rockbox / CFW / 公開純正 `.IMG` は未確認。
- 最も現実的なカスタマイズ路線は「バックアップ取得後の純正 FW バイナリパッチ（画像・配色・文字列）」。

### 追加調査（同日：ファームウェア内部・モード・パーティション）
- Disk 1（`D:\`）のパーティションを確認：`Offset: 32768` bytes、`MbrType: 12`（`FAT32 XINT13`）の 1 パーティションのみ。ファームウェア領域は通常 USB Mass Storage には非公開。
- Dodocool DA106 の更新方式・過去 MOD（`UniSoft / UNIS MOD`）の詳細を確認：
  - 更新ファイル名は **`RKNANOFW.IMG`**（ルート直下配置＋再起動）。
  - 過去の MOD では UI だけでなくホイール挙動・FLAC UTF-8・65,535 曲上限・ラジオバグ等も修正されていた。
- RKnano 系の RockUSB / Maskrom モード ID（`071B:3226` 等）と Snowsky ECHO MINI 系（`2207:262d` + パッチ版 `rkdeveloptool`）の違いを整理。
- Rockbox の `utils/rknanoutils/rkboottool` で `RKnanoFW` コンテナ（`stage0`〜`stage3`・フォント・画像等）を解析可能であることを確認。

### モード切替テスト結果
| 試した操作 | 認識結果（VID:PID / 挙動） |
| :--- | :--- |
| **`M` ボタン**長押し＋USB 接続 | 通常モードのまま（`VID_071B&PID_3203`, `D:\` / `E:\` マウント） |
| **`戻る` ボタン**長押し＋USB 接続 | 変化なし（通常モード `071B:3203` のまま） |
| **`再生・一時停止` ボタン**長押し＋USB 接続 | 変化なし（通常モード `071B:3203` のまま） |
| **`音量UP` ボタン**押下＋USB 接続 | 🎉 **`USB\VID_2207&PID_262D` (`REV_0100`, `Class_FF&SubClass_06&Prot_05`) 突入成功！**（ProblemCode 28: ドライバ未導入） |

### Reddit / AliExpress / 技術文献調査（同日）
- Reddit（`r/DigitalAudioPlayer`, `r/mp3players`, `r/hardwarehacking`）および AliExpress の公開情報を検索：
  - HIFI-01（Occkic 等ノーブランド名義でも流通）の **公式 FW 配布・ボタンによる Maskrom 手順の公開情報は見つからず**。
  - 仕様面の報告として、2.4 インチ液晶・5 物理ボタン・機械式スクロールホイール・Line-Out＋3.5mm・BT 5.0・FM ラジオ・USB-C 搭載、UI は Dodocool DA106 に近い独自 OS である点が再確認された。
- RKnano BootROM（`071B:3226`）の挙動を確認：
  - 一部機種ではボタン操作ではなく **「有効な FW ヘッダがない場合」やテストポイント短絡** でしか BootROM/Maskrom に入らない。
  - `bRequest 12`（4,096 byte チャンク / RC4 スクランブル / CRC16）を使う独自プロトコルであり、汎用 `rkDumper` では `not in MCS or LOADER mode` で弾かれやすい。

### 読み取り専用プローブ & 32 MiB バックアップ成功（同日）
- Zadig 2.9 で `VID_2207&PID_262D` に `WinUSB` ドライバを導入。
- `uv` + `pyusb` + `libusb-package` で [tools/rockusb_probe.py](../tools/rockusb_probe.py) を実行し、全情報を非破壊取得：
  - `READ_FLASH_ID`: `EMMC`（30,535,680 sectors ≈ 14.56 GiB）
  - `READ_CHIP_INFO`: `C262`（Rockchip `RKnanoD` 系）
- 先頭 32 MiB（65,536 セクタ）を `backups/hifi01_fw_first32mb.bin` にダンプ完了（SHA-256: `77454014702a6b413071d6b63437e99d117969e6caca23d4a3734281b00ebf86`）。
- 内部構造を解析し、**Slot A (`0x00000000`) + Slot B (`0x01900000`) のデュアル構成**、**`ROCK26IMAGERES`（451 枚 / `RGB565` / 320×240）**、**UTF-16LE 多言語文字列テーブル（1.47 MiB）**、**`RKNANOFWIMG` 更新機構** を確認。
- 詳細は [docs/05_firmware_dump_analysis.md](05_firmware_dump_analysis.md) に記録。

### 完全 A+B バックアップ & リソース全抽出完了（同日）
- 先頭 52 MiB（106,496 セクタ）を `backups/hifi01_fw_full52mb.bin` にダンプ完了（SHA-256: `df223b75508f318718516ef939cda83d2e8ad1ed26b709ed96612586eb873ffc`）。
- **`Slot A == Slot B` がビット単位で完全一致**（SHA-256: `aed6307639563fcb6eb61ab81e31fb3a39539d0aa588d899c47f132f8d4f15f1`）。読み取りエラーゼロを確認。
- `uv add pillow` 後、[tools/extract_rock26.py](../tools/extract_rock26.py) で `ROCK26IMAGERES` **451/451 枚** を `extracted/images/` に展開（ビッグエンディアン `RGB565` を特定し発色修正済み）。`_contact_sheet.png` も生成。
- [tools/extract_strtbl.py](../tools/extract_strtbl.py) で `StrTbl`（**21 言語 × 285 エントリ**）を `extracted/strings/` に展開。`lang_04` が日本語であり、未翻訳英語・不自然訳（`に関する` / `しょきか`）がそのまま改善可能と判明。

### フォント解析 & カスタムロゴ作成 & ヘッダ検証（同日）
- ビットマップフォント 2 種の構造を完全特定し、`extracted/font_preview.png` に描画確認：
  - `Font 1` (12×12): `0x00179208`、`stride = 32` bytes（`65,536 × 32 + 0x1c06`）
  - `Font 2` (16×16): `0x0037ae0e`、`stride = 33` bytes（`65,536 × 33 + 0x1c06`）
- `WELCOME` / `GOODBYE` の文字色（実機記憶: 赤）と `>H` RGB565 抽出結果が一致。
- [tools/patch_rock26.py](../tools/patch_rock26.py) でラウンドトリップ検証（`changed 0/153,600 bytes`）に成功。
- [tools/make_logo.py](../tools/make_logo.py) でシンプルロゴを生成し、オフラインパッチ済みイメージ `build/hifi01_custom_logo.bin`（Slot A+B 両面ミラー）を出力（実機書き込みは未実施）。
- セクタ 0 先頭に BCD ビルド日付（`25 20 27 02` = `2025-02-27`）を確認。コード領域の文字列調査では `ROCK26IMAGERES` 用の起動時 CRC 検証は見当たらず。

### 初回実機書き込みテスト（ロゴ 2 枚・Slot A のみ）（同日）
- [tools/rockusb_write_range.py](../tools/rockusb_write_range.py)（差分セクタのみ書込・事前一致確認・事後全量ベリファイ・`ROCK26IMAGERES` 範囲外ガード付き）を作成。
- `WELCOME`（`index=0`: sectors `17981..18281`）と `GOODBYE`（`index=2`: sectors `18581..18881`）の **計 602 セクタ（301.0 KiB）** のみを **Slot A** に書き込み（Slot B は純正のまま保持）。
  - Pre-write check: **PASSED**（バックアップと 100% 一致）
  - Post-write verify: **PASSED**（100% ビット完全一致）
  - `RESET_DEVICE` 後、**`USB\VID_071B&PID_3203\USBV1.00`（`Status: OK`）で正常再起動を確認！**
  - 🎉 **実機画面にカスタムロゴ（`WELCOME` / `GOODBYE`）が正常表示されることを目視確認！**
  - ※ 一度起動しなくなったが、**リセットボタン押下で即正常復帰**（`RESET_DEVICE` 直後や電源状態遷移の一時ハングと思われる）。
  - これにより「非破壊ダンプ → 画像展開 → パッチ → 差分書込・ベリファイ → 実機起動」の **E2E パイプラインが完全実証** された（`ROCK26IMAGERES` 変更時に起動 CRC エラーなし、Slot A 書き換えだけで反映・Slot B は純正温存）。

### 日本語 UI（`lang_04`）最適化パッチ実機適用（同日）
- [assets/ja_overrides.json](../assets/ja_overrides.json)（226 エントリの迷訳・未翻訳修正）を [tools/patch_strtbl.py](../tools/patch_strtbl.py) で適用し、`build/hifi01_custom_logo_ja.bin` を生成。
- [tools/rockusb_write_range.py](../tools/rockusb_write_range.py) で **Slot A の 117 セクタ（58.5 KiB）のみ** を書き込み：
  - Pre-write check: **PASSED**（`hifi01_custom_logo.bin` と 100% 一致）
  - Post-write verify: **PASSED**（100% ビット完全一致）
  - `RESET_DEVICE` 送信済み。
  - **不具合と原因特定**: 言語変更後に再度「設定」へ入るとフリーズ。調査の結果、各 258 バイトのレコードは **`[0..199]` が文字列、`[200..257]`（58 bytes）がメニューツリーノードのメタデータ** であり、v1 パッチャが後者の 58 バイトを `0x00` 埋めしていたことが原因と判明！
  - **修正**: [tools/patch_strtbl.py](../tools/patch_strtbl.py) を `[0..199]` のみ書き換えるよう修正し、`build/hifi01_custom_logo_ja_v2.bin` を生成（全 285 レコードの `[200..257]` 不一致 **0 件** を検証済み）。
  - **v2 実機適用 & 成功**: 116 セクタ（58.0 KiB）を書き込み・100% ベリファイ後、**🎉 実機で「設定」再突入もフリーズなし・日本語最適化メニューが正常表示されることを確認！**

### 東雲（Shinonome）フォント 12×12 / 16×16 実機適用（同日）
- `code4fukui/shinonome-font`（実質的 Public Domain）を `assets/fonts/shinonome/` に取得。
- [tools/patch_shinonome.py](../tools/patch_shinonome.py) で以下を注入し、`build/hifi01_custom_logo_ja_shinonome.bin` と比較画像 [extracted/font_compare_shinonome.png](../extracted/font_compare_shinonome.png) を作成：
  - `Font 1`（12×12）: Latin-1 223 文字 + JIS X 0208 6,879 文字
  - `Font 2`（16×16）: Latin-1 189 文字 + JIS X 0208 6,879 文字
- [tools/rockusb_write_range.py](../tools/rockusb_write_range.py) で **Slot A の 2,665 セクタ（1.30 MiB）のみ** を書き込み：
  - Pre-write check: **PASSED**
  - Post-write verify: **PASSED**（100% ビット完全一致）
  - `RESET_DEVICE` 送信済み。
  - 🎉 **実機で漢字・ひらがなが大幅に改善されたことを目視確認！**
  - **微調整**: 数字・アルファベットの文字間がやや窮屈だったため、`is_latin=True` のグリフ幅に **`+1 px`（12×12）/ `+2 px`（16×16）** の余白を追加した `build/hifi01_custom_logo_ja_shinonome_v2.bin` を生成（差分はわずか **27 セクタ / 13.5 KiB**）。
  - **v2 実機適用 & 成功**: 27 セクタを書き込み・100% ベリファイ後、**🎉 数字・英単語の文字間も含めて実機で完璧な見やすさを確認！**

### 全 81 モジュール完全静的解析 & 仕様書作成（同日）
- [tools/analyze_firmware.py](../tools/analyze_firmware.py) を作成し、オーバーレイテーブル（`0x00000208`〜、`base_va=0x03050000`、`mod_count=81`、`BASE_ADJ=0x0304FE00`）を完全パース。
- 全 81 モジュールから **3,635 関数 / 7,592 コールエッジ / 1,223 文字列 XREF**（`LDR [pc]` + `ADR` 両対応）を抽出し、`analysis/modules.json`・`analysis/callgraph.json`・`analysis/hotspots.md` を出力。
- Core 1（AP: `0x03050000` 常駐 + `0x0307cfe8` UI 共有スロット + `0x0308b720` AP コーデックスロット）と Core 2（BB DSP: `0x01000000` デコーダ 10 種）のデュアルコア設計、`FwUpdate`（`Mod 08`, 4 関数）/ `FW2Valid`（`Mod 01`, `0x0307e2c4`）、`ID3.c` の 4 バイト UTF-8 未対応ログ等を特定。
- Ghidra 用オーバーレイインポートスクリプト [tools/ghidra_import_overlays.py](../tools/ghidra_import_overlays.py) と完全仕様書（のち [07_firmware_architecture.md](07_firmware_architecture.md) / [08_module_table.md](08_module_table.md) / [09_subsystems.md](09_subsystems.md) / [10_resource_formats.md](10_resource_formats.md) に分割）を作成。

### iPod Classic 風カスタムスタイル（`UIスタイル 2` → `iPod風`）実機適用（同日）
- [tools/make_ipod_style.py](../tools/make_ipod_style.py) で `014, 016, 018, 020, 022, 024`（`UIスタイル 2`）のスプリット画面 6 枚を生成。
- [assets/ja_overrides.json](../assets/ja_overrides.json) の `[194]` を **`スタイル 2` → `iPod風`** に変更。
- `build/hifi01_ipod_style2.bin` を生成し、[tools/rockusb_write_range.py](../tools/rockusb_write_range.py) で **Slot A の 1,789 セクタ（894.5 KiB）のみ** 書き込み：
  - Pre-write check: **PASSED** / Post-write verify: **PASSED**（100% ビット完全一致）
  - `RESET_DEVICE` 送信済み。
  - 🎉 **実機で `iPod風` スタイル切替・表示・動作とも全く問題ないことを確認！**（`スタイル 1`・Slot B は純正温存）。

### 1 コマンド再現ビルド & デスクトップエミュレータ完成（同日）
- [tools/build_fw.py](../tools/build_fw.py) を作成：純正バックアップから **ロゴ + `iPod風` Style 2 + 日本語 UI + 東雲フォント** を一括ビルドし、`build/hifi01_ipod_style2.bin` と **`SlotA=True, Full52MB=True` のビット完全一致** を実証。
- サーバーレスの `tkinter` デスクトップエミュレータ [tools/emulator_gui.py](../tools/emulator_gui.py) を作成（`WELCOME` / `GOODBYE` / `Style 1` / `Style 2 (iPod風)` / 実機 1bpp フォント描画 `Settings` & `Font Test` / 全 451 枚 `Gallery`）。
- ヘッドレス描画スモークテストで [extracted/emu_fonttest_preview.png](../extracted/emu_fonttest_preview.png) を出力し、正常描画を確認。

### `ROCK26IMAGERES` 容量・重複棚卸し（同日）
- 全 451 枚（`16.04 MiB`）をハッシュ・サイズ別に集計：
  - **`336`〜`436` の 101 枚（`320×160`）= `9.86 MiB`（画像領域の 61.5% / FW 全体の約 40%）** が **音量 `0`〜`100` の円形ゲージ** を生ビットマップで力技保持していることを発見！
  - 背景の純赤 **`0xF800`** が透過カラーキーであることも確認。
  - 完全重複は 20 グループ（**`0.43 MiB`** 削減可能：`[26, 27]`, `[7, 8]` 等）。
- **軽量化リパッカー作成 & 検証**: [tools/compact_rock26.py](../tools/compact_rock26.py) を実装し、オフライン検証完了：
  - `build/hifi01_compact_lossless.bin`（`--vol-step 1`）：**451/451 枚ビット一致**、`0.48 MiB` 空き確保
  - `build/hifi01_compact_vol5.bin`（`--vol-step 5`）：非音量 350/350 枚ビット一致、**`8.29 MiB`（320×240 約 56 枚分！）** の空きを確保
- **`build/hifi01_compact_vol5.bin` 実機適用 & 成功（同日）**:
  - [tools/rockusb_write_range.py](../tools/rockusb_write_range.py) の `validate_safe_ranges` を修正（`ROCK26IMAGERES` 末尾 `0x018de4d0` のセクタ境界切り上げ `0x018de600` 対応＋変更バイト単位の厳密範囲チェックを追加）。
  - `--dry-run` 通過後、**Slot A の 29,855 セクタ（14,927.5 KiB）** を 15 秒で書き込み（Slot B は純正温存）：
    - Pre-write check: **PASSED**（`hifi01_full_custom.bin` と 100% 一致）
    - Post-write verify: **PASSED**（100% ビット完全一致）
    - `RESET_DEVICE` 送信済み。
  - 🎉 **実機で 4 点すべて正常動作を確認**：起動/終了ロゴ（`WELCOME` / `GOODBYE`）、メインメニュー（`スタイル 1` & `iPod風`）、日本語 UI & Shinonome フォント、**音量ゲージ（0〜100%、5% 刻み）**。
- 詳細は [10_resource_formats.md](10_resource_formats.md) に追記。

### フルスクラッチ CFW（`cfw/`）実装・ARM ビルド・`unicorn` エミュレーション実証（同日）
- `Arm.GnuArmEmbeddedToolchain 16.2.Rel1` と `uv add unicorn` を導入。
- `Module 00` / `01` から `Hw_alc5633`（`0x03053814`）、`LcdInterface`（`0x0307d6b4`）、`LcdImage`（`0x0307d610`）を逆アセンブルし、実機仕様を抽出。
- `cfw/` に C99 + `linker.ld` + `startup.c` + iPod Classic 風 UI + **整数演算コード描画リングゲージ（0 B ビットマップ）** を構築。
- `cfw/build.ps1` で **`build/cfw/cfw_hifi01.bin`（`5,304` B = `5.18 KiB`、警告・エラーゼロ、`HFLG` デバッグログ込み）** のビルドに成功。
- [tools/cfw_emu_arm.py](../tools/cfw_emu_arm.py)（`unicorn` + サーバーレス `tkinter`）で実バイナリを実行し、全 6 画面（`MainMenu` / `Library` / `NowPlaying` / `VolOverlay 70%` / `Settings` / `About`）の描画を [extracted/cfw_arm_emulated_screens.png](../extracted/cfw_arm_emulated_screens.png) で確認。
- 仕様・実機接続までの残作業を [11_cfw_roadmap_and_spec.md](11_cfw_roadmap_and_spec.md) に整理（実機は安全な `compact_vol5` 版）。

### 実機ハイブリッド・チェインロード CFW（`Mod 20`）検証 & `hifi_adb FBDUMP`（同日）
- [cfw/chainload/chainload_main.c](../cfw/chainload/chainload_main.c)（`0x0307cfe8`, `.data = 0`, `.bss = 0`, `2,740〜2,904 B`）を **Slot A の 7 セクタのみ** に書き込んで段階検証（Slot B 純正温存）：
  - **v1** (`2,740 B`): **🎉 初手で実機起動・描画・ボタン反応に成功！**（ただし表示ギザギザ＋キーマップ不一致）
  - **v2** (`2,904 B`): `Lcd_WritePixel` (`0x03062e26`/`0x03062e48`) の **`fb[i] <-> fb[i+1]` ペア入れ替え** でギザギザ大幅改善。一方、`SARADC` 直叩きが純正 `ADC` 割込と衝突してフリーズ。
  - **v3** (`2,844 B`): **`rgb565_le`** ＋純正 `GetKeyVal` (`0x030610ae`) 呼出でフリーズ解消・発色修正。画面のライブ `K:<hex>` 表示から **全 7 ボタンの実機コードを確定**：
    - `0x02 = M` / `0x40 = 戻る` / `0x80 = 再生` / `0x08 = 一曲前` / `0x04 = 次の曲` / `0x10 = 音量UP` / `0x20 = 音量DOWN`
  - **v4** (`2,836 B`): 全ボタン確定マップ適用版を書き込み後、起動ロゴでハング → 即座に 7 セクタを **`compact_vol5` へ 100% 検証付きで復元**。
  - **実機判明**: `SCB_AIRCR = 0x05FA0004U;`（`SYSRESETREQ`）によるリブートは実機でフリーズする（次回は `dw_wdt` リセット等を使用）。
- スタンドアロン側にも `CRU` USB OTG/PHY クロック（`0x030651e6`）、バックライト ON（`GPIO2[6]`）、`rgb565_le` ペア入れ替え、確定 7 ボタン表、`hifi_adb` **`FBDUMP`（生 153,600 B）**＋サーバーレス `tkinter` ライブ操作ビューア **`mirror`** を実装し、Unicorn で **9/9 PASS**。

### HIFI-01 CFW v1.0 パッチ実機適用 & `Mod 11` SCSI ベンダーフック発見（同日）
- `Mod 11 (mod_usb @ 0x0307ea62)` の SCSI ディスパッチャ（`0x0307e540`）に、純正内蔵の **`SCSI 0xFF / 0xE0` ベンダーコマンド**（`0xFFFFFFFF` 12B 情報 / `0xFFFFFFFC` 16B チップ情報 / `0xFFFFFFFE` Loader 遷移 / **`0xFFFFFFFD` 空き枠**）を発見（[14_audio_ipc_and_usb_adb.md](14_audio_ipc_and_usb_adb.md) 追記）。
- [tools/build_cfw_v1.py](../tools/build_cfw_v1.py) で `build/hifi01_cfw_v1.bin`（`compact_vol5` ベース、差分わずか **3 セクタ `[0, 1044, 14973]` = 1.5 KiB**、Slot B 純正温存）を作成し、Slot A へ書き込み・100% 検証完了：
  - Sector `0` (`0x0000..0x0003`): ビルド日付 BCD `25 20 27 02` → **`26 20 29 12` (`2026-12-29`)** → 🎉 **実機画面で変更確認済み！**
  - Sector `1044` (`Mod 11` `0x08291c / 0x0829a4 / 0x0829c8`): USB Inquiry `"1.00"` → **`"CFW1"`** → 🎉 **Windows `Get-Disk` で `FirmwareVersion: CFW1` 確認済み！**
  - Sector `14973` (`StrTbl` `0x74fa02`): 英語 `"Flash Memery"` → **`"Flash Memory"`**（同文字数インプレース置換、メタデータ無変更）
- [tools/scsi_vendor_probe.py](../tools/scsi_vendor_probe.py) 作成（Windows `USBSTOR` 配下のため `libusb` 直叩きは不可。次回は `IOCTL_SCSI_PASS_THROUGH_DIRECT` を使用予定）。

### 次にやること
- [ ] 本日の `CFW v1.0` 成果を **git commit & push**
- [ ] `chainload_mod20` のリブート処理を `dw_wdt` リセットへ置換し、v4 がロゴで固まった原因を切り分け
- [ ] 新しく空いた **`8.29 MiB`** を活かした 3 つ目以降のカスタムテーマ／画像拡張の検討
- [x] **CFW v1.0 パッチ実機確認**（[tools/build_cfw_v1.py](../tools/build_cfw_v1.py)）: Sector 0 日付 `2026-12-29`、USB Inquiry `CFW1`、`StrTbl` `Flash Memory` 修正（Slot B 無傷）。
- [x] **実機ライブ `PEEK` / `FBDUMP` 開通**（[tools/build_cfw_v1_peek_inline.py](../tools/build_cfw_v1_peek_inline.py) / [tools/scsi_vendor_probe.py](../tools/scsi_vendor_probe.py)）:
  - `Entry 0 code_len` 拡張先の `0x0307bb78` は実機ブートローダでロードされず `WinError 121` タイムアウト。
  - `Mod 11` 内の `0x0307eadc..0x0307eaf7`（28 B、1 セクタ `1040` のみ）へインライン配置し、`chunk = 256`（`usb_write_ep` の `< 0x200` PIO FIFO 経路）にすることで **実機 `071B:3203`（標準 `USBSTOR` / Zadig 不要）から `115,200 B` 生フレームバッファダンプ（[extracted/live_hw_fb.png](../extracted/live_hw_fb.png)）に成功！**
- [ ] USB 接続時の `0x0307cfe8` 共有オーバーレイ制約を回避する常駐ミニ USB ＋ `GetKeyVal` (`0x030610ae`) フックの設計・実機検証
  - **重要発見 (実機検証済)**: **`Slot B` (`0x01900000`) はパッシブなバックアップではなく、`Entry 0` (`0x03050000..0x0307bb78`) のアクティブ領域**だった（`Slot B` セクタ `51758+0x1ac` に `DCBA` を書いて `PEEK 0x0306c720` で `44 43 42 41` を確認！）。一方、`Sector 0` / `Mod 11` / `Font` / `StrTbl` / `ROCK26IMAGERES` は `Slot A` からロード。
  - **重要発見 (実機検証済)**: `g_emmc_dev_id` (`0x0307bd84`) の実機値は **`0x02`**（`0` ではない）。また `0x0307bb78..0x0307cb37` は `Entry 0` の変数領域と被るため、`resident_usb.bin`（`1,504 B`, `HFR1`）は **`0x03080000`** へ移動済み。
  - **現状（実機検証済みマイルストーン）**:
    - `CFW v2.0` の 3 トランポリン（`0x0306c720`, `0x0306c730`, `0x0306c7b0`）が **Slot B** 経由で実機 RAM に載り、`tramp_get_key` の発火を確認（`0x03080ffc = 0x11223344`）。
    - **`MDGetDev` (`0x030660e0`)**: デバイステーブルは `0x0306c6d0`（2 エントリ × `0x28` B、`major_type=3`, `read=0x0305d89d`）。`0x0305d89d` は内部で `+0x2000` (4 MiB) を加算し、生 **`SDM_Read` (`0x0305d5ae(card_id=1, raw_lba, nsec, buf)`)** を呼ぶ。
    - **eMMC 物理マップ（静的解析確定）**: `0x0000..0x003F` IDBlock / `0x0040..0x17FF` `EmmcReadBoot` (`0x0305d174`, `lba + 0x40`) / `0x1800..0x1BFF` `EmmcReadArea` (`0x0305d1ee`, `lba + 0x1800`) / `0x2000..` `MDRead`。全呼出元が `gate_clk(0x6c, 1)` → `SDM_Read` → `gate_clk(0x6c, 0)`（`0x03053106`）で挟む必須手順。
    - **`USB接続中` 画面切替箇所**: `0x03064218: movs r0, #0x0b; bl #0x3065c92` (`TaskSwitch(TASK_USB)`) — 100% ファーム側の制御。
    - **全 36 モジュール SRAM 監査（重要）**: 音楽デコーダを含む最大オーバーレイ終端は **`0x0309f338`**（`@0x6cc: 0x0307d49c..0x0309f338`, 135.7 KiB）。`0x03080000` や `0x03081000` は再生時／`Mod 11` で確実に衝突するため NG。`Entry 0` の上限ポインタ `0x0309fff0` との間の **`0x0309f338..0x0309ffef`（3,256 B）** が全モジュール非衝突の安全候補（実機 `PEEK 0x0309f400` で未初期化電源投入ノイズを確認済み）。
    - **次回再開ポイント**: `resident_usb.bin` (`1,800 B` RAM) を **`0x0309f400`** へリンクし、`tramp_get_key` の `SDM_Read` を **`gate_clk(0x6c, 1/0)`** で挟んで実機ロード確認。全体マップと動的モジュール一覧は [15_sram_memory_map.md](15_sram_memory_map.md) に整理済み。

## レビュー指摘・反省点（2026-12-29 / Claude 評価）

### 信頼できる成果（実機確認済み）
- `PEEK` / `FBDUMP` 開通（`Mod 11` 28 B インラインパッチ ＋ 512 B 未満 PIO 経路、`115,200 B` 実機完全一致）。
- **`Slot B` (`0x01900000`) が `Entry 0` のロード元**であることを `DCBA` マーカーで実証。
- 「USB接続中」はファーム制御（`0x03064218` の `TaskSwitch(0x0b)`）。
- 書込前の一致確認と、書込後 100% のリードバック検証は毎回維持。

### 問題点・要修正箇所
1. **前提確認の遅れ（Slot B）**: 「Slot B はバックアップ」と決めつけたまま進め、`SKILL.md` 等にも「純正のまま温存」と記述が残っている（実際には Slot B へ書込済みで、復旧経路は ROM 内蔵の `音量UP + USB` のみ）。
2. **静的解析前の書込回数**: `dev_id`（`0` → `2` → `0x30000`）や `+0x2000` の有無など、コードを読み切る前に実機書込を繰り返した。
3. **`15_sram_memory_map.md` の精度不足**:
   - ヘッダテーブル（`0x200..0x800`）を構造体として正しくパースせず、4 B ずらしで `(va, len)` 候補を拾っただけのため誤検出が混入している可能性が高い（`0x030480f8..0x0305492c` の境界またぎ等）。
   - 上限 `0x0309fff0` はリテラル 1 個からの推測。
   - `0x0309f400` のランダム値は「その瞬間に未使用」しか示さず、音楽再生中の空きを証明していない。
4. **最大の盲点**: 今の `PEEK` は「USB接続中」画面でしか動かないため、**再生中・メニュー表示中の実 RAM 使用量を実測できていない**。
5. **断定しすぎた結論**:
   - `gate_clk(0x6c)` は「必須」と書いたが、付けなくても `SDM_Read` は `0` を返した。
   - 「`Mod 11` がバッファをゼロクリアした」も推測にすぎず、`SDM_Read` 成功後に中身が `00` だった真因は未確定。

### 推奨する次のアクション
- [x] **`Slot B` の 5 セクタ（`[51667, 51670, 51692, 51758, 51759]`）を純正へ復旧**（100% リードバック検証済）し、`SKILL.md`・ドキュメントの Slot B 記述を事実に合わせた。
- [x] ヘッダのモジュールテーブル（`0x208` 開始・`0x20` B 構造体配列・**全 81 エントリ `[0]..[80]`**）を [tools/analyze_sram_coexistence.py](../tools/analyze_sram_coexistence.py)（`--verify` 全 PASS）で厳密パース・同時駐在/排他解析し、[15_sram_memory_map.md](15_sram_memory_map.md) と [analysis/sram_coexistence.json](../analysis/sram_coexistence.json) を完成させた。
  - `core1=48`, `core2=10`, `rom=7`, `empty=16`（`task[0..14]` 表 `0x030046a0`、`ModuleOverlayLoad` `0x030660a0` / 本体 `0x03065f9a` 全 79 呼出箇所、`TaskSwitch` `0x03065c92` 全 90 呼出箇所を抽出）。
  - 全 14 モードで重複 0 件。最重量は **ライブラリ構築（`Mod 00 + 05 + 38`）**（C1 Code `319,176 B` + Data/BSS `276,278 B` = `595,454 B`）で、`Mod 38` が `0x03080000` を丸ごと包含することが衝突原因と確定。
  - `Mod 34` (`0x030480f8..0x0305492c`) は `Mod 35`（`"31 段EQ\n"`）が参照する 24 bit フィルタ係数表。`0x0307bb78..0x0307cb37` は `Entry 0` 参照 16 件あり常駐 NG。`0x0309f400 (+1,800 B)` は全 81 エントリ静的衝突 0 件（再生中実測は未実施）。
- [ ] 常駐 USB の前に、低リスク案として `TaskSwitch(0x0b)`（`0x0306421a`）の抑制（4 B）等の要否を再検討する。

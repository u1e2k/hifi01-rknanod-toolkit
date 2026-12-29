# 03. 類縁機種の調査比較（Dodocool DA106 / Snowsky ECHO MINI）

HIFI-01 単体の公開情報が極めて少ないため、同一 SoC 系譜・類似 UI 構成を持つ機種のハック事例とツールをリファレンスとして整理する。

---

## 1. 機種比較表

| 項目 | HIFI-01（対象機） | Dodocool DA106 | Snowsky (FiiO) ECHO MINI |
| :--- | :--- | :--- | :--- |
| **USB VID / PID** | `071B:3203` (`ROCK MP3`) | **`071B:3203`** (`ROCK MP3`) | Rockchip RKnanoD 系 |
| **SoC** | 未確定（RKnano 系推定） | **`RKnanoD`**（デュアルコア ARM Cortex-M3） | **`RKnanoD`**（8GB版 / 512MB版） |
| **公式 FW 公開** | 未確認（更新なし報告） | あり（v3.0.8 等） | 活発に更新（2026年12月時点で V5.0.0） |
| **Rockbox 移植** | なし | 実質断念（資料不足・コア間メモリ分離） | 現実的でない（RAM 制約大） |
| **CFW** | なし | なし | あり（`EchoPod` / `RECHO` 等） |
| **純正 FW パッチ事例** | これから調査 | **あり（2026年10月 Reddit 報告）** | 非常に活発（`FlameOcean` / `Echo Mini Customizer`） |

---

## 2. Dodocool DA106（最も近い比較対象）

### 参考スレッド
- [Review of the 16GB Unbranded DAC (HIFI-01) : r/DigitalAudioPlayer](https://www.reddit.com/r/DigitalAudioPlayer/comments/1fzgoti/review_of_the_16gb_unbranded_dac_hifi01/)
  - HIFI-01 はメーカー FW 更新が来ない点、Dodocool DA106 と似た OS 構成である点の報告。
- [Dodocool DA106 firmware mod : r/DigitalAudioPlayer](https://www.reddit.com/r/DigitalAudioPlayer/comments/1xgnveb/dodocool_da106_firmware_mod/)
  - 2026年10月、純正 FW（v3.0.8）を AI 支援（Claude 等）も併用しながら解析し、軽量パッチを作成した事例。

### DA106 での改修内容
- **2026年10月 AI 支援 MOD（v3.0.8 ベース）**:
  - 起動画面 / 終了画面（goodbye screen）のブランド表示変更
  - Now Playing 画面のクリーンアップ（純黒背景化、メタデータ横のアイコン枠除去、ジャンル表示欄を ID3 タグの曲名表示へ差し替え）
  - アルバムアート周囲のグレー枠の除去
  - 純正翻訳の誤字修正（`'memery'` など）
- **過去のコミュニティ MOD（UniSoft / UNIS MOD, v3.0.8 ベース）**:
  - スクロールホイールの安定性・処理改善
  - FLAC タグ（Vorbis comment）の UTF-8 バグ修正
  - 音楽画面のトラック数上限拡張（3 桁制限 → 65,535 曲）
  - ラジオアプリ起動時／空プリセット切替時のクラッシュ・大音量ノイズ修正
- **適用方式**: 改造済みファームウェアを **`RKNANOFW.IMG`** にリネームして内蔵ストレージ直下に配置し、再起動して自動アップデートを起動。

### HIFI-01 への示唆
- VID/PID・`ROCK MP3`・画面構成が近いため、**HIFI-01 でも純正 FW が手に入りさえすれば、同種のバイナリパッチで UI・誤字・起動画面を改善できる見込みが高い**。

---

## 3. Snowsky (FiiO) ECHO MINI（ツール・構造の参考）

Google ドキュメント「Snowsky ECHO MINI ハック・カスタムファームウェア調査メモ」（2026-12-29）より整理。

### 3-1. 完全置き換え型 CFW
- **EchoPod**: [BasilSkyWalk/echopod](https://github.com/BasilSkyWalk/echopod)（Releases で 0.16.0 を確認）
  - iPod 風 Cover Flow、本体側ライブラリ構築（`/.echo`）、お気に入りアルバム、M3U プレイリスト、Up Next キュー、Ogg Vorbis 再生、EQ プリセット読込、ブラウザ版テーマエディタ。
  - 8GB 版に加え 0.14.0 以降は 512MB 版にも対応。
  - 派生例: [1zh3n/EchoNeubrutalism](https://github.com/1zh3n/EchoNeubrutalism)
- **RECHO / ReChord**（周辺エコシステム）
  - RKnanoD 向けにゼロから書かれた／SDK 再構築したオープンソース CFW 群。

### 3-2. 純正 FW の UI・テーマ改造ツール
- **FlameOcean**: [Losses/flame-ocean-website](https://github.com/losses/flame-ocean-website)
  - ブラウザ上で純正 `.IMG` 内の埋め込み画像リソースを展開・閲覧・差し替え。
  - 無印 ECHO 対応フォーク: [unitreign/ocean-flame](https://github.com/unitreign/ocean-flame)
- **Echo Mini Customizer**: [BlackVllad/Echo-Mini-Customizer](https://github.com/BlackVllad/Echo-Mini-Customizer)
  - PyQt5 製デスクトップアプリ（`EchoMiniCustomizer.exe`）。
  - **`ROCK26` 画像リソーステーブル / `RGB565` ビットマップ** を差し替え可能。
  - ARM Thumb2 のテーマ分岐関数をワンクリックでパッチ（`CMP R0, #0x43` → `CMP R0, #0x00`）し、起動・充電アニメをテーマ別化。
  - **`StrTbl`（21 言語・UTF-16LE）** の文字列テーブル構造を扱っており、日本語化（ローカライズ）の参考になる。

### 3-3. 文鎮化（Brick）からの復旧事例
- [TheMVS/snowsky-echo-mini-recovery](https://github.com/TheMVS/snowsky-echo-mini-recovery)
  - 4 ボタン復旧コマンド＋USB 接続で Loader モードに入り、`rkdeveloptool` で先頭 32MiB（65536 セクタ）の純正イメージを書き戻すスクリプト（`scripts/recover-hifiec39.sh`）が公開されている。

### 3-4. 純正 FW 更新動向（2026年）
- V4.0.0（2026年10月）: M3U プレイリスト機能追加など
- V5.0.0（2026年12月）: ファイル名ソート追加、異なるブロックサイズの FLAC 互換性改善など

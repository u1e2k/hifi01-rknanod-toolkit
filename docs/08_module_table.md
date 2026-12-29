# 08. 全 81 モジュール一覧表

オーバーレイテーブル（`0x00000208`〜、`base_va = 0x03050000`、`file_offset = load_addr - 0x0304FE00`）から [tools/analyze_firmware.py](../tools/analyze_firmware.py) で自動抽出した全 81 モジュールの配置一覧。

全体構成図は [07_firmware_architecture.md](07_firmware_architecture.md)、主要サブシステムの詳細は [09_subsystems.md](09_subsystems.md) を参照。

| Idx | 推定名 | Code（file → SRAM, size） | Data / BSS | 関数数 | 主なソース / 役割 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 00 | `kernel_resident` | `0x02968c` → `0x03050000` (`0x2bb78`) | d:`0x862` / b:`0x1e990` | 713 | Core 1 常駐カーネル (OS/ドライバ/ID3/FAT/電源/ALC5633) |
| 01 | `LcdImage` | `0x059f18` → `0x0307cfe8` (`0x17b4`) | d:`0x5b` / b:`0x0` | 23 | LcdImage.c, LcdInterface.c, MemDev.c 他4件 |
| 02 | `empty` | — | — | 0 | (空スロット) |
| 03 | `empty` | — | — | 0 | (空スロット) |
| 04 | `overlay_04` | `0x059a68` → `0x0307cb38` (`0x4ae`) | d:`0x0` / b:`0x2` | 11 | overlay_04 |
| 05 | `MDBBuildWin` | `0x05b728` → `0x0307cfe8` (`0x4b4`) | d:`0x1c` / b:`0xc` | 5 | MDBBuildWin.c |
| 06 | `overlay_06` | `0x082cf4` → `0x0307cfe8` (`0xf8`) | d:`0x1c` / b:`0x0` | 5 | overlay_06 |
| 07 | `overlay_07` | `0x07da9c` → `0x0307d49c` (`0x1b4`) | d:`0x0` / b:`0x10000` | 1 | overlay_07 |
| 08 | `FwUpdate` | `0x0839e4` → `0x0307db78` (`0x694`) | d:`0x0` / b:`0x4000` | 4 | FwUpdate.c |
| 09 | `FunUSB` | `0x082a14` → `0x0307f340` (`0x2b8`) | d:`0x25` / b:`0x0` | 5 | FunUSB.c |
| 10 | `USBControl` | `0x080544` → `0x0307cfe8` (`0x1330`) | d:`0x82` / b:`0x240` | 21 | USBControl.c, USBDevice.c |
| 11 | `mod_usb` | `0x0818f8` → `0x0307e318` (`0x1028`) | d:`0xf2` / b:`0x100d6` | 22 | mod_usb |
| 12 | `empty` | — | — | 0 | (空スロット) |
| 13 | `empty` | — | — | 0 | (空スロット) |
| 14 | `empty` | — | — | 0 | (空スロット) |
| 15 | `empty` | — | — | 0 | (空スロット) |
| 16 | `PicWin` | `0x09519c` → `0x0307cfe8` (`0xb54`) | d:`0x20` / b:`0x199` | 10 | PicWin.c |
| 17 | `Thumbnail_Read_Task` | `0x095d10` → `0x0307fa24` (`0x5185`) | d:`0xd0` / b:`0x1325` | 66 | Thumbnail_Read_Task.c, thumbnail_parse.c |
| 18 | `overlay_18` | `0x09af68` → `0x03084bac` (`0x2930`) | d:`0xc0` / b:`0xfb2c` | 50 | overlay_18 |
| 19 | `overlay_19` | `0x09d958` → `0x03084bac` (`0xa98`) | d:`0x14` / b:`0x8440` | 19 | overlay_19 |
| 20 | `MainMenu` | `0x082e08` → `0x0307cfe8` (`0xb90`) | d:`0x4c` / b:`0x6` | 11 | MainMenu.c |
| 21 | `mod_record` | `0x084078` → `0x0307cfe8` (`0xcb0`) | d:`0x4c` / b:`0x6` | 11 | mod_record (`U:\RECORD\VOICE`) |
| 22 | `mod_record` | `0x084d74` → `0x0307cfe8` (`0x1c28`) | d:`0x34` / b:`0xf00` | 27 | mod_record (`totalFmfile`, `U:\RECORD\FM`) |
| 23 | `overlay_23` | `0x0869d0` → `0x0307ec10` (`0x40c`) | — | 1 | アルバム集計 (`All Album TotalNum = %d`) |
| 24 | `overlay_24` | `0x086ddc` → `0x0307ec10` (`0x6f0`) | d:`0x20` / b:`0x0` | 4 | ファイル存在確認 (`the file is exist`) |
| 25 | `overlay_25` | `0x0874ec` → `0x0307ec10` (`0x4f8`) | d:`0x24` / b:`0x0` | 5 | overlay_25 |
| 26 | `MusicLrc` | `0x087a08` → `0x0307cfe8` (`0x2788`) | d:`0x1d` / b:`0x156c` | 27 | MusicLrc.c, MusicWin.c |
| 27 | `mod_record` | `0x08a1b0` → `0x0307cfe8` (`0x1ea4`) | d:`0x68` / b:`0x63` | 31 | mod_record (`_FM_RECORD_`) |
| 28 | `RecordWin` | `0x08c0bc` → `0x0307cfe8` (`0x1640`) | d:`0x1c` / b:`0x10` | 14 | RecordWin.c |
| 29 | `overlay_29` | `0x08d718` → `0x0307cfe8` (`0x1668`) | d:`0x38` / b:`0xdd8` | 34 | overlay_29 |
| 30 | `BrowserUI` | `0x0905b8` → `0x0307cfe8` (`0x20f0`) | d:`0x48` / b:`0x7d0` | 29 | BrowserUI.c |
| 31 | `SetCommon` | `0x0926f0` → `0x0307cfe8` (`0x2a3c`) | d:`0x70` / b:`0x1df` | 51 | SetCommon.c |
| 32 | `AudioControl` | `0x09e404` → `0x030874dc` (`0x3968`) | d:`0x122e0` / b:`0x6b0` | 62 | AudioControl.c |
| 33 | `AudioControl` | `0x0b404c` → `0x0308ae44` (`0x8dc`) | — | 5 | AudioControl.c |
| 34 | `data_only` | — | d:`0xc834` / b:`0x0` | 0 | data_only |
| 35 | `overlay_35` | `0x0c115c` → `0x0308ae44` (`0x4c4`) | d:`0x0` / b:`0x282e` | 5 | overlay_35 |
| 36 | `mod_cue` | `0x07dc50` → `0x0307d49c` (`0xaac`) | d:`0x11d8` / b:`0x408` | 9 | CUE シートパーサ & ID3 ジャンル名表 |
| 37 | `mod_dsf` | `0x07f8d4` → `0x0307df48` (`0xc70`) | d:`0x0` / b:`0x17e3c` | 5 | 対応拡張子表 (`MP1..DSF/CUE`) |
| 38 | `overlay_38` | `0x05bbf8` → `0x0307d49c` (`0x21e9c`) | d:`0x8` / b:`0x24514` | 10 | メディアライブラリ DB (`ChildChainInit`) |
| 39 | `overlay_39` | `0x0c1620` → `0x0308b720` (`0x1f0`) | d:`0x0` / b:`0x2000` | 1 | overlay_39 |
| 40 | `pMP3` | `0x0c1810` → `0x0308b720` (`0x3c0`) | — | 1 | pMP3.c |
| 41 | `pWMA` | `0x0c1bd0` → `0x0308b720` (`0x3d0`) | d:`0x2` / b:`0x0` | 1 | pWMA.c |
| 42-48 | `empty` | — | — | 0 | (空スロット) |
| 49 | `pAAC` | `0x0c2378` → `0x0308b720` (`0x3a4`) | d:`0x2` / b:`0x0` | 1 | pAAC.c |
| 50 | `pWAV` | `0x0c1fa4` → `0x0308b720` (`0x3d4`) | — | 1 | pWAV.c |
| 51 | `pOGG` | `0x0c2720` → `0x0308b720` (`0x3b0`) | d:`0x2` / b:`0x0` | 1 | pOGG.c |
| 52 | `p_hifi_flac` | `0x0c2ad4` → `0x0308b720` (`0x3c8`) | d:`0xc` / b:`0x0` | 1 | p_hifi_flac.c |
| 53 | `p_hifi_alac` | `0x0c2ea8` → `0x0308b720` (`0x3c8`) | d:`0xc` / b:`0x0` | 1 | p_hifi_alac.c |
| 54 | `p_hifi_Ape` | `0x0c327c` → `0x0308b720` (`0x490`) | d:`0x16` / b:`0x80` | 1 | p_hifi_Ape.c |
| 55 | `pDSDIFF` | `0x0c3724` → `0x0308b720` (`0x404`) | d:`0x8` / b:`0x0` | 1 | pDSDIFF.c |
| 56 | `pDSF` | `0x0c3b30` → `0x0308b720` (`0x430`) | d:`0x2` / b:`0x0` | 1 | pDSF.c |
| 57 | `FmControl` | `0x0d80cc` → `0x03093b30` (`0xee0`) | d:`0x62f8` / b:`0x52` | 25 | FmControl.c |
| 58 | `empty` | — | — | 0 | (空スロット) |
| 59 | `overlay_59` | `0x0df2a4` → `0x03094a10` (`0x4c8`) | d:`0x78` / b:`0x83` | 20 | overlay_59 |
| 60 | `RecordControl` | `0x0c3f64` → `0x0307fa24` (`0x1410c`) | d:`0x5b` / b:`0x3d08` | 35 | RecordControl.c, pWAVEnc.c |
| 61 | `empty` | — | — | 0 | (空スロット) |
| 62 | `overlay_62` | `0x000e4c` → `0x00000000` (`0x100`) | — | 1 | ROM ルックアップテーブル (音声コードブック等) |
| 63 | `overlay_63` | `0x000f4c` → `0x00000000` (`0x100`) | — | 1 | ROM ルックアップテーブル (音声コードブック等) |
| 64 | `overlay_64` | `0x00104c` → `0x00000000` (`0xdb7a`) | — | 1 | ROM ルックアップテーブル (音声コードブック等) |
| 65 | `overlay_65` | `0x00ebc8` → `0x00000000` (`0x30c`) | — | 1 | ROM ルックアップテーブル (音声コードブック等) |
| 66 | `overlay_66` | `0x00eed4` → `0x00000000` (`0xb17e`) | — | 1 | ROM ルックアップテーブル (音声コードブック等) |
| 67 | `overlay_67` | `0x01a054` → `0x00000000` (`0x8f7c`) | — | 256 | ROM ルックアップテーブル (音声コードブック等) |
| 68 | `overlay_68` | `0x022fd0` → `0x00000000` (`0x66bc`) | — | 1 | ROM ルックアップテーブル (音声コードブック等) |
| 69 | `empty` | — | — | 0 | (空スロット) |
| 70 | `mp3_decinternal` | `0x0df7e4` → `0x01000000` (`0x8ec4`) | d:`0xc648` / b:`0x0` | 182 | mp3_decinternal.c, mp3_preparse.c |
| 71 | `pWMA2` | `0x0f4cf0` → `0x01000000` (`0x1626c`) | d:`0x67c0` / b:`0x0` | 302 | pWMA2.c, wmaudio_parse.c |
| 72 | `aac_MovFile` | `0x11f31c` → `0x01000000` (`0x12184`) | d:`0x24dc` / b:`0x0` | 246 | aac_MovFile.c, aac_aacdec.c |
| 73 | `pWAV_lib` | `0x11171c` → `0x01000000` (`0x8dd0`) | d:`0x4e30` / b:`0x0` | 155 | pWAV_lib.c, pWAV2.c |
| 74 | `ogg_vorbisfile` | `0x13397c` → `0x01000000` (`0xf2e8`) | d:`0xd160` / b:`0x0` | 254 | ogg_vorbisfile.c |
| 75 | `hifi_flacdec` | `0x14fdc4` → `0x01000000` (`0x5acc`) | d:`0x24a8` / b:`0x0` | 166 | hifi_flacdec.c |
| 76 | `hifi_decoder_76` | `0x157d38` → `0x01000000` (`0x7180`) | d:`0x23a4` / b:`0x0` | 196 | Core 2 HiFi デコーダ (`HifiFileOpen: timeout!!`) |
| 77 | `hifi_decoder_77` | `0x16125c` → `0x01000000` (`0x5978`) | d:`0x2464` / b:`0x0` | 174 | Core 2 HiFi デコーダ (`HifiFileOpen: timeout!!`) |
| 78 | `hifi_decoder_78` | `0x169038` → `0x01000000` (`0x5f70`) | d:`0x2308` / b:`0x0` | 150 | Core 2 HiFi デコーダ (`HifiFileOpen: timeout!!`) |
| 79 | `hifi_decoder_79` | `0x1712b0` → `0x01000000` (`0x5c50`) | d:`0x2308` / b:`0x0` | 149 | Core 2 HiFi デコーダ (`HifiFileOpen: timeout!!`) |
| 80 | `overlay_80` | `0x08edb8` → `0x0307cfe8` (`0x16e8`) | d:`0x118` / b:`0x0` | 12 | overlay_80 |

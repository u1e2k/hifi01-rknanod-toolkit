# HIFI-01 ファームウェア主要モジュール解析（関数コールグラフ & XREF）

`tools/analyze_firmware.py` によるオーバーレイ認識型 Thumb-2 静的解析結果。

## Module 00: `kernel_resident`

- **ソースファイル**: `..\..\Common\Codec\Audio\AudioControl\AudioControl.c`, `..\..\Common\Codec\Audio\ID3\AsicToUnicode.c`, `..\..\Common\Codec\Audio\ID3\ID3.c`, `..\..\Common\Codec\Audio\RecordControl\RecordControl.c`, `..\..\Common\Codec\Audio\Wav\pWAVEnc.c`, `..\..\Common\Codec\Radio\FMControl\FmControl.c`, `..\..\Common\Codec\UsbControl\USBControl.c`, `..\..\Common\Display\LcdInterface.c`, `..\..\Common\Driver\BB\BBSystem.c`, `..\..\Common\Driver\CRU\cru.c`, `..\..\Common\Driver\DAC\ALC5633\Hw_alc5633.c`, `..\..\Common\Driver\DAC\rockcodec\rockcodec.c`, `..\..\Common\Driver\MemDev\SD_MMC\SDCtrl.c`, `..\..\Common\FileSys\fat.c`, `..\..\Common\System\ModuleOverlay\SysReservedOperation.c`, `..\..\Common\System\Os\OsHook.c`, `..\..\Common\System\Os\interrupt.c`, `..\..\Common\System\SysService\PowerManager.c`, `..\..\Common\System\SysService\Service.c`, `..\..\Common\System\SysService\UsbAdapterProbe.c`, `..\..\Common\System\SysService\battery.c`, `..\main.c`
- **Code**: file `0x02968c` -> SRAM `0x03050000` (`0x2bb78` bytes)
- **Data**: file `0x059204` -> SRAM `0x03004000` (`0x862` bytes)
- **BSS**: SRAM `0x03004864` (`0x1e990` bytes)
- **検出関数数**: 713

| 関数アドレス | サイズ | 呼び出し数 | 解決された文字列 XREF（抜粋） |
| :--- | :--- | :--- | :--- |
| `0x03068ea2` | 2456 B | 6 (called by 1) | AENC / APIC / ASPI |
| `0x03065b4c` | 290 B | 7 (called by 1) | MainMenu / MediaLib / MediaBro |
| `0x03066760` | 1900 B | 4 (called by 0) | audio auto anlayse == wma / audio auto anlayse == no.id3.mp3 / 1111 audio auto anlayse == AAC |
| `0x030539ee` | 842 B | 2 (called by 0) | ..\..\Common\Driver\DAC\ALC5633\Hw_alc5633.c / FILE: %s, LINE: %d: / FILE: %s, LINE: %d: 44.1KHZ |
| `0x03068468` | 894 B | 8 (called by 1) | APETAGEX / Title / Artist |
| `0x03059196` | 438 B | 9 (called by 0) | ..\..\Common\FileSys\fat.c / FILE: %s, LINE: %d: foramt fail....... / RECORD |
| `0x030687e6` | 428 B | 5 (called by 2) | TITLE / ARTIST / ALBUM |
| `0x0306a08a` | 300 B | 5 (called by 1) | moov / udta / meta |
| `0x030650f8` | 192 B | 2 (called by 0) | USB:Reset->Suspend / USB:Suspend / USB:wrm Reset |
| `0x030651b8` | 140 B | 13 (called by 1) | ..\..\Common\System\SysService\UsbAdapterProbe.c / FILE: %s, LINE: %d: / USB:Detect Start |
| `0x03058e48` | 182 B | 8 (called by 2) | ..\..\Common\FileSys\fat.c / FILE: %s, LINE: %d: MemDevSetup MDProbe Error / FILE: %s, LINE: %d: MemDevSetup Check FileSystem Error |
| `0x0305dbe6` | 688 B | 5 (called by 8) | ..\..\Common\Driver\MemDev\SD_MMC\SDCtrl.c / FILE: %s, LINE: %d: SDC_Req cmd%d,Arg:0x%x,status:0x%x / FILE: %s, LINE: %d: SDC_Req cmd%d,CmdArg:0x%x,ERR:0x%x |
| `0x0306a1b6` | 430 B | 5 (called by 1) | moov / meta / ID32 |
| `0x0305f830` | 214 B | 4 (called by 7) | Dma Channel error: ch = %d! / Dma Ch%d size so large! / Dma Channel Busy: ch = %d! |
| `0x03053814` | 136 B | 3 (called by 3) | ..\..\Common\Driver\DAC\ALC5633\Hw_alc5633.c / FILE: %s, LINE: %d: uCmd = 0x%x / FILE: %s, LINE: %d: uData = 0x%x |

## Module 01: `LcdImage`

- **ソースファイル**: `..\..\Common\Display\LcdImage.c`, `..\..\Common\Display\LcdInterface.c`, `..\..\Common\Driver\MemDev\MemDev.c`, `..\..\Common\FwUpdate\FwUpdate.c`, `..\..\Common\System\ModuleOverlay\SysReservedOperation.c`, `..\..\Common\System\SysService\Service.c`, `..\main.c`
- **Code**: file `0x059f18` -> SRAM `0x0307cfe8` (`0x17b4` bytes)
- **Data**: file `0x05b6cc` -> SRAM `0x030231f8` (`0x5b` bytes)
- **BSS**: SRAM `0x03023254` (`0x0` bytes)
- **検出関数数**: 23

| 関数アドレス | サイズ | 呼び出し数 | 解決された文字列 XREF（抜粋） |
| :--- | :--- | :--- | :--- |
| `0x0307d3b6` | 178 B | 12 (called by 0) | ..\main.c / FILE: %s, LINE: %d: Enter / FILE: %s, LINE: %d: Format.... |
| `0x0307e2c4` | 700 B | 4 (called by 0) | fw2 compare error! 0x%x / ..\..\Common\FwUpdate\FwUpdate.c / FILE: %s, LINE: %d: FW2Valid = 1 |
| `0x0307daa8` | 2076 B | 15 (called by 1) | ..\..\Common\System\ModuleOverlay\SysReservedOperation.c / FILE: %s, LINE: %d: crcval = %d, pconfig->crc = %d / FILE: %s, LINE: %d: |
| `0x0307d94c` | 212 B | 5 (called by 0) | ..\..\Common\System\SysService\Service.c / FILE: %s, LINE: %d: system service initial... |
| `0x0307d6b4` | 200 B | 4 (called by 1) | ..\..\Common\Display\LcdInterface.c / FILE: %s, LINE: %d: pSystemLcdPara->LcdDriverIndex= %d |
| `0x0307d610` | 164 B | 2 (called by 2) | ..\..\Common\Display\LcdImage.c / FILE: %s, LINE: %d: ImageLogicAddress = 0x%x |
| `0x0307e580` | 54 B | 1 (called by 1) | ..\..\Common\Driver\MemDev\MemDev.c / FILE: %s, LINE: %d: Device %d init ERORR. |
| `0x0307d344` | 114 B | 16 (called by 0) | ..\main.c |
| `0x0307d4a8` | 312 B | 4 (called by 0) | ..\main.c |
| `0x0307d1fe` | 266 B | 13 (called by 0) | — |
| `0x0307d050` | 196 B | 9 (called by 0) | — |
| `0x0307d308` | 60 B | 6 (called by 0) | — |
| `0x0307cfe8` | 104 B | 5 (called by 1) | — |
| `0x0307d77c` | 200 B | 4 (called by 2) | — |
| `0x0307d114` | 140 B | 3 (called by 0) | — |

## Module 08: `FwUpdate`

- **ソースファイル**: `..\..\Common\FwUpdate\FwUpdate.c`
- **Code**: file `0x0839e4` -> SRAM `0x0307db78` (`0x694` bytes)
- **Data**: file `0x000000` -> SRAM `0x0302324c` (`0x0` bytes)
- **BSS**: SRAM `0x0302324c` (`0x4000` bytes)
- **検出関数数**: 4

| 関数アドレス | サイズ | 呼び出し数 | 解決された文字列 XREF（抜粋） |
| :--- | :--- | :--- | :--- |
| `0x0307dd4a` | 1218 B | 11 (called by 0) | RKnanoFWFILE: %s, LINE: %d: FwUpdate Enter / ..\..\Common\FwUpdate\FwUpdate.c / FILE: %s, LINE: %d: FwUpdate Enter |
| `0x0307dcfa` | 80 B | 3 (called by 0) | ..\..\Common\FwUpdate\FwUpdate.c / FILE: %s, LINE: %d: Enter / FILE: %s, LINE: %d: Delete fwfile! |
| `0x0307dc02` | 248 B | 5 (called by 2) | ..\..\Common\FwUpdate\FwUpdate.c / FILE: %s, LINE: %d: FwRecovery Enter: addr = %d / FILE: %s, LINE: %d: Error! |
| `0x0307db78` | 138 B | 6 (called by 2) | ..\..\Common\FwUpdate\FwUpdate.c / FILE: %s, LINE: %d: / FILE: %s, LINE: %d: memcmp Error! |

## Module 20: `MainMenu`

- **ソースファイル**: `..\UI\MainMenu\MainMenu.c`
- **Code**: file `0x082e08` -> SRAM `0x0307cfe8` (`0xb90` bytes)
- **Data**: file `0x083998` -> SRAM `0x030231f8` (`0x4c` bytes)
- **BSS**: SRAM `0x03023244` (`0x6` bytes)
- **検出関数数**: 11

| 関数アドレス | サイズ | 呼び出し数 | 解決された文字列 XREF（抜粋） |
| :--- | :--- | :--- | :--- |
| `0x0307d0f2` | 628 B | 16 (called by 1) | ..\UI\MainMenu\MainMenu.c / FILE: %s, LINE: %d: MSG_SYS_FW_RECOVERY Reboot... / FILE: %s, LINE: %d:  ### FwUpdate SUCCESS,REBOOT... #### |
| `0x0307cfe8` | 184 B | 3 (called by 0) | ..\UI\MainMenu\MainMenu.c / FILE: %s, LINE: %d: MainMenu Enter / FILE: %s, LINE: %d: MainMenu Exit |
| `0x0307d0a0` | 82 B | 8 (called by 0) | ..\UI\MainMenu\MainMenu.c / FILE: %s, LINE: %d:  ### FwUpdate Fail,Not find FW or Other  |
| `0x0307d87e` | 346 B | 9 (called by 1) | — |
| `0x0307d6e2` | 318 B | 8 (called by 0) | — |
| `0x0307d9d8` | 156 B | 7 (called by 1) | — |
| `0x0307d402` | 736 B | 6 (called by 1) | — |
| `0x0307da74` | 260 B | 6 (called by 0) | — |
| `0x0307d366` | 78 B | 5 (called by 1) | — |
| `0x0307d3b4` | 78 B | 5 (called by 1) | — |
| `0x0307d820` | 94 B | 3 (called by 0) | — |

## Module 26: `MusicLrc`

- **ソースファイル**: `..\UI\MusicWin\MusicLrc.c`, `..\UI\MusicWin\MusicWin.c`
- **Code**: file `0x087a08` -> SRAM `0x0307cfe8` (`0x2788` bytes)
- **Data**: file `0x08a190` -> SRAM `0x030231f8` (`0x1d` bytes)
- **BSS**: SRAM `0x03023218` (`0x156c` bytes)
- **検出関数数**: 27

| 関数アドレス | サイズ | 呼び出し数 | 解決された文字列 XREF（抜粋） |
| :--- | :--- | :--- | :--- |
| `0x0307eec0` | 2224 B | 19 (called by 0) | ..\UI\MusicWin\MusicWin.c / FILE: %s, LINE: %d: / MP1MP2MP3WMAWAVAPEFLAAACM4AOGGMP43GPDFFDSF |
| `0x0307d81c` | 672 B | 12 (called by 1) | ..\UI\MusicWin\MusicLrc.c / FILE: %s, LINE: %d: LrC FILE is : %s,buflen = %d |
| `0x0307cfe8` | 142 B | 8 (called by 0) | ..\UI\MusicWin\MusicWin.c / FILE: %s, LINE: %d: MusicWin Enter |
| `0x0307d076` | 230 B | 4 (called by 0) | ..\UI\MusicWin\MusicWin.c / FILE: %s, LINE: %d: MusicWin Exit |
| `0x0307d68c` | 400 B | 7 (called by 1) | TotalFiles = %d |
| `0x0307e44e` | 2200 B | 32 (called by 1) | — |
| `0x0307e36c` | 226 B | 9 (called by 1) | — |
| `0x0307d1c4` | 376 B | 8 (called by 1) | — |
| `0x0307daee` | 586 B | 7 (called by 0) | — |
| `0x0307ece6` | 150 B | 7 (called by 1) | — |
| `0x0307ed7c` | 236 B | 6 (called by 0) | — |
| `0x0307d18c` | 56 B | 3 (called by 1) | — |
| `0x0307e0f4` | 364 B | 3 (called by 1) | — |
| `0x0307e260` | 268 B | 3 (called by 1) | — |
| `0x0307ee68` | 44 B | 3 (called by 0) | — |

## Module 31: `SetCommon`

- **ソースファイル**: `..\UI\SetMenu\SetCommon.c`
- **Code**: file `0x0926f0` -> SRAM `0x0307cfe8` (`0x2a3c` bytes)
- **Data**: file `0x09512c` -> SRAM `0x030231f8` (`0x70` bytes)
- **BSS**: SRAM `0x03023268` (`0x1df` bytes)
- **検出関数数**: 51

| 関数アドレス | サイズ | 呼び出し数 | 解決された文字列 XREF（抜粋） |
| :--- | :--- | :--- | :--- |
| `0x0307eb00` | 1492 B | 21 (called by 1) | ..\UI\SetMenu\SetCommon.c / FILE: %s, LINE: %d: menuId = %d / FILE: %s, LINE: %d: itemNum = %d |
| `0x0307cfe8` | 80 B | 5 (called by 0) | Setdef = %d |
| `0x0307d602` | 504 B | 18 (called by 0) | — |
| `0x0307e692` | 1090 B | 16 (called by 0) | — |
| `0x0307db3e` | 1470 B | 13 (called by 0) | — |
| `0x0307d0d4` | 904 B | 12 (called by 1) | — |
| `0x0307f3f2` | 378 B | 9 (called by 1) | — |
| `0x0307f208` | 490 B | 8 (called by 0) | — |
| `0x0307d45c` | 180 B | 7 (called by 1) | — |
| `0x0307f56c` | 150 B | 7 (called by 1) | — |
| `0x0307d510` | 242 B | 6 (called by 1) | — |
| `0x0307d896` | 680 B | 6 (called by 1) | — |
| `0x0307e402` | 462 B | 6 (called by 0) | — |
| `0x0307f602` | 256 B | 6 (called by 0) | — |
| `0x0307d7fa` | 78 B | 5 (called by 2) | — |


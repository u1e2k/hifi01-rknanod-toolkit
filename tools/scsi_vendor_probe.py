"""Windows native SCSI pass-through probe for HIFI-01 (VID 071B / PID 3203).

Uses IOCTL_SCSI_PASS_THROUGH_DIRECT on \\\\.\\PhysicalDriveN (no Zadig/WinUSB needed!)
to call Mod 11's built-in SCSI 0xFF / 0xE0 vendor commands (0x0307ea62):
  - 0xFFFFFFFF (len=12): 12-byte device info
  - 0xFFFFFFFC (len=16): 16-byte Rockchip chip info
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import struct

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value

IOCTL_SCSI_PASS_THROUGH_DIRECT = 0x0004D014
SCSI_IOCTL_DATA_IN = 1

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateFileW.restype = wintypes.HANDLE
kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
    ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
]
kernel32.DeviceIoControl.restype = wintypes.BOOL
kernel32.DeviceIoControl.argtypes = [
    wintypes.HANDLE, wintypes.DWORD,
    ctypes.c_void_p, wintypes.DWORD,
    ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


class SCSI_PASS_THROUGH_DIRECT(ctypes.Structure):
    _fields_ = [
        ("Length", wintypes.USHORT),
        ("ScsiStatus", ctypes.c_ubyte),
        ("PathId", ctypes.c_ubyte),
        ("TargetId", ctypes.c_ubyte),
        ("Lun", ctypes.c_ubyte),
        ("CdbLength", ctypes.c_ubyte),
        ("SenseInfoLength", ctypes.c_ubyte),
        ("DataIn", ctypes.c_ubyte),
        ("DataTransferLength", wintypes.ULONG),
        ("TimeOutValue", wintypes.ULONG),
        ("DataBuffer", ctypes.c_void_p),
        ("SenseInfoOffset", wintypes.ULONG),
        ("Cdb", ctypes.c_ubyte * 16),
    ]


class SPTD_WITH_SENSE(ctypes.Structure):
    _fields_ = [
        ("sptd", SCSI_PASS_THROUGH_DIRECT),
        ("Filler", wintypes.ULONG),
        ("SenseBuf", ctypes.c_ubyte * 32),
    ]


def scsi_vendor_read(drive_path: str, subcmd: int, length: int) -> tuple[bytes, int]:
    h = kernel32.CreateFileW(
        drive_path,
        GENERIC_READ | GENERIC_WRITE,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        None,
        OPEN_EXISTING,
        0,
        None,
    )
    if h == INVALID_HANDLE_VALUE:
        err = ctypes.get_last_error()
        raise OSError(err, f"CreateFileW({drive_path}) failed (WinError {err}; try Administrator shell if err==5)")
    try:
        buf = (ctypes.c_ubyte * length)()
        cdb = struct.pack(">BBIH", 0xFF, 0xE0, subcmd, length).ljust(16, b"\x00")
        req = SPTD_WITH_SENSE()
        req.sptd.Length = ctypes.sizeof(SCSI_PASS_THROUGH_DIRECT)
        req.sptd.CdbLength = 16
        req.sptd.SenseInfoLength = 32
        req.sptd.DataIn = SCSI_IOCTL_DATA_IN
        req.sptd.DataTransferLength = length
        req.sptd.TimeOutValue = 5
        req.sptd.DataBuffer = ctypes.addressof(buf)
        req.sptd.SenseInfoOffset = SPTD_WITH_SENSE.SenseBuf.offset
        for i, b in enumerate(cdb):
            req.sptd.Cdb[i] = b

        returned = wintypes.DWORD(0)
        ok = kernel32.DeviceIoControl(
            h,
            IOCTL_SCSI_PASS_THROUGH_DIRECT,
            ctypes.byref(req),
            ctypes.sizeof(req),
            ctypes.byref(req),
            ctypes.sizeof(req),
            ctypes.byref(returned),
            None,
        )
        if not ok:
            err = ctypes.get_last_error()
            raise OSError(err, f"DeviceIoControl failed (WinError {err})")
        return bytes(buf), int(req.sptd.ScsiStatus)
    finally:
        kernel32.CloseHandle(h)


def scsi_peek(drive_path: str, addr: int, length: int, chunk_size: int = 256) -> tuple[bytes, int]:
    """Read arbitrary live SRAM/MMIO bytes using patched Mod 11 subcmd 0xFFFFFFFD.

    Note: usb_write_ep uses a DMA path for >= 512 B that can stall on arbitrary SRAM
    addresses; keeping chunk_size < 512 (default 256) uses the safe PIO FIFO path.
    """
    h = kernel32.CreateFileW(
        drive_path,
        GENERIC_READ | GENERIC_WRITE,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        None,
        OPEN_EXISTING,
        0,
        None,
    )
    if h == INVALID_HANDLE_VALUE:
        err = ctypes.get_last_error()
        raise OSError(err, f"CreateFileW({drive_path}) failed (WinError {err}; run as Administrator)")
    try:
        out = bytearray()
        cur = addr
        left = length
        status = 0
        while left > 0:
            chunk = min(left, chunk_size)
            buf = (ctypes.c_ubyte * chunk)()
            cdb = struct.pack(">BBIH", 0xFF, 0xE0, 0xFFFFFFFD, chunk) + struct.pack("<I", cur)
            cdb = cdb.ljust(16, b"\x00")
            req = SPTD_WITH_SENSE()
            req.sptd.Length = ctypes.sizeof(SCSI_PASS_THROUGH_DIRECT)
            req.sptd.CdbLength = 16
            req.sptd.SenseInfoLength = 32
            req.sptd.DataIn = SCSI_IOCTL_DATA_IN
            req.sptd.DataTransferLength = chunk
            req.sptd.TimeOutValue = 5
            req.sptd.DataBuffer = ctypes.addressof(buf)
            req.sptd.SenseInfoOffset = SPTD_WITH_SENSE.SenseBuf.offset
            for i, b in enumerate(cdb):
                req.sptd.Cdb[i] = b
            returned = wintypes.DWORD(0)
            ok = kernel32.DeviceIoControl(
                h, IOCTL_SCSI_PASS_THROUGH_DIRECT,
                ctypes.byref(req), ctypes.sizeof(req),
                ctypes.byref(req), ctypes.sizeof(req),
                ctypes.byref(returned), None,
            )
            if not ok:
                err = ctypes.get_last_error()
                raise OSError(err, f"DeviceIoControl failed at 0x{cur:08x} (WinError {err})")
            status = int(req.sptd.ScsiStatus)
            out.extend(bytes(buf))
            cur += chunk
            left -= chunk
        return bytes(out), status
    finally:
        kernel32.CloseHandle(h)


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe HIFI-01 SCSI 0xFF/0xE0 vendor commands via Windows IOCTL.")
    parser.add_argument("--drive", type=str, default=r"\\.\PhysicalDrive1")
    parser.add_argument("--peek", type=str, default=None, help="Hex address to read (requires hifi01_cfw_v1_peek.bin)")
    parser.add_argument("--len", type=int, default=64, help="Bytes to read for --peek")
    parser.add_argument("--chunk", type=int, default=256, help="Max bytes per SCSI transfer (<512 avoids DMA path)")
    parser.add_argument("--fbdump", type=str, default=None, help="Dump live 320x180 top FB (0x03005460) to PNG")
    args = parser.parse_args()

    if args.peek:
        addr = int(args.peek, 0)
        data, status = scsi_peek(args.drive, addr, args.len, chunk_size=args.chunk)
        print(f"PEEK 0x{addr:08x} ({len(data)} B, scsi_status={status}):")
        for i in range(0, len(data), 16):
            row = data[i : i + 16]
            asc = "".join(chr(b) if 32 <= b < 127 else "." for b in row)
            print(f"  0x{addr+i:08x}: {row.hex(' '):47s}  {asc}")
        return 0

    if args.fbdump:
        from PIL import Image
        w, h = 320, 180
        raw, status = scsi_peek(args.drive, 0x03005460, w * h * 2, chunk_size=args.chunk)
        print(f"FBDUMP 0x03005460 ({len(raw)} B, scsi_status={status})")
        # Decode LE RGB565 with pair-swap (fb[i^1]) verified on real hardware!
        rgb = bytearray(w * h * 3)
        j = 0
        for i in range(0, w * h * 2, 2):
            src_i = i ^ 2  # swap adjacent uint16_t pixels
            v = raw[src_i] | (raw[src_i + 1] << 8)
            rgb[j] = ((v >> 11) & 0x1F) * 255 // 31
            rgb[j + 1] = ((v >> 5) & 0x3F) * 255 // 63
            rgb[j + 2] = (v & 0x1F) * 255 // 31
            j += 3
        im = Image.frombytes("RGB", (w, h), bytes(rgb))
        im.save(args.fbdump)
        print(f"Saved live hardware framebuffer top (320x180) -> {args.fbdump}")
        return 0

    print(f"Probing {args.drive} via IOCTL_SCSI_PASS_THROUGH_DIRECT...")
    for name, subcmd, length in [
        ("DEVICE_INFO", 0xFFFFFFFF, 12),
        ("CHIP_INFO", 0xFFFFFFFC, 16),
    ]:
        data, status = scsi_vendor_read(args.drive, subcmd, length)
        asc = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
        print(f"  {name:12s} (0x{subcmd:08x}): scsi_status={status} hex={data.hex(' ')} asc={asc!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

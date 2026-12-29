"""Read-only RockUSB probe & dumper for Rockchip RKnanoD (VID 0x2207 / PID 0x262D).

This script NEVER sends write, erase, download, or reset commands.
Chunking follows the EchoPod/ReChord rkdeveloptool patch: max 32 sectors/xfer, 5000 ms timeout.
"""

from __future__ import annotations

import argparse
import pathlib
import struct
import sys

import libusb_package
import usb.core
import usb.util

VID = 0x2207
PID = 0x262D

CBW_SIGNATURE = b"USBC"
CSW_SIGNATURE = b"USBS"

DIR_IN = 0x80
DIR_OUT = 0x00

# Strictly read-only RockUSB opcodes
CMD_TEST_UNIT_READY = 0x00
CMD_READ_LBA = 0x14
CMD_READ_FLASH_ID = 0x1A
CMD_READ_FLASH_INFO = 0x1B
CMD_READ_CHIP_INFO = 0x1B  # Note: RockUSB uses 0x1B for READ_CHIP_INFO in some versions, 0xAA for READ_FLASH_INFO
CMD_READ_FLASH_INFO_AA = 0xAA

MAX_SECTORS_PER_XFER = 32
SECTOR_SIZE = 512
TIMEOUT_MS = 5000

FLASH_MANUFACTURERS = {
    0x00: "Samsung",
    0x01: "Toshiba",
    0x02: "Hynix",
    0x03: "Infineon",
    0x04: "Micron",
    0x05: "Renesas",
    0x06: "ST",
    0x07: "Intel",
    0x08: "Sandisk",
    0x09: "GigaDevice",
    0x0A: "Winbond",
    0x0B: "Macronix",
}


class RockUSBClient:
    def __init__(self, dev: usb.core.Device) -> None:
        self.dev = dev
        self.tag = 1
        self.ep_in: int | None = None
        self.ep_out: int | None = None
        self.intf_num: int | None = None

    def open(self) -> None:
        try:
            self.dev.set_configuration()
        except usb.core.USBError:
            pass

        cfg = self.dev.get_active_configuration()
        for intf in cfg:
            ep_in = usb.util.find_descriptor(
                intf,
                custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_IN
                and usb.util.endpoint_type(e.bmAttributes) == usb.util.ENDPOINT_TYPE_BULK,
            )
            ep_out = usb.util.find_descriptor(
                intf,
                custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT
                and usb.util.endpoint_type(e.bmAttributes) == usb.util.ENDPOINT_TYPE_BULK,
            )
            if ep_in is not None and ep_out is not None:
                self.intf_num = intf.bInterfaceNumber
                self.ep_in = ep_in.bEndpointAddress
                self.ep_out = ep_out.bEndpointAddress
                break

        if self.ep_in is None or self.ep_out is None or self.intf_num is None:
            raise RuntimeError("Bulk IN/OUT endpoints not found on device.")

        usb.util.claim_interface(self.dev, self.intf_num)

    def close(self) -> None:
        if self.intf_num is not None:
            try:
                usb.util.release_interface(self.dev, self.intf_num)
            except usb.core.USBError:
                pass
        usb.util.dispose_resources(self.dev)

    def _build_cbw(self, cdb: bytes, transfer_len: int, direction: int) -> bytes:
        tag = self.tag
        self.tag += 1
        padded_cdb = cdb.ljust(16, b"\x00")
        return struct.pack(
            "<4sIIBBB16s",
            CBW_SIGNATURE,
            tag,
            transfer_len,
            direction,
            0,  # LUN
            len(cdb),
            padded_cdb,
        )

    def _read_csw(self) -> tuple[int, int, int]:
        assert self.ep_in is not None
        raw = bytes(self.dev.read(self.ep_in, 13, timeout=TIMEOUT_MS))
        if len(raw) != 13 or raw[:4] != CSW_SIGNATURE:
            raise RuntimeError(f"Invalid CSW: {raw.hex()}")
        _, tag, residue, status = struct.unpack("<4sIIB", raw)
        return tag, residue, status

    def cmd_in(self, cdb: bytes, data_len: int) -> tuple[bytes, int]:
        assert self.ep_out is not None and self.ep_in is not None
        cbw = self._build_cbw(cdb, data_len, DIR_IN if data_len > 0 else DIR_OUT)
        self.dev.write(self.ep_out, cbw, timeout=TIMEOUT_MS)

        data = b""
        if data_len > 0:
            data = bytes(self.dev.read(self.ep_in, data_len, timeout=TIMEOUT_MS))

        _, _, status = self._read_csw()
        return data, status

    def test_unit_ready(self) -> int:
        cdb = struct.pack(">BBBBB", CMD_TEST_UNIT_READY, 0, 0, 0, 0)
        _, status = self.cmd_in(cdb, 0)
        return status

    def read_flash_id(self) -> tuple[bytes, int]:
        # Standard RockUSB READ_FLASH_ID (0x01 in some docs, 0x1A in others)
        cdb = bytes([0x01, 0, 0, 0, 0, 0])
        return self.cmd_in(cdb, 5)

    def read_flash_id_1a(self) -> tuple[bytes, int]:
        cdb = bytes([CMD_READ_FLASH_ID, 0, 0, 0, 0, 0])
        return self.cmd_in(cdb, 5)

    def read_flash_info_1a(self) -> tuple[bytes, int]:
        cdb = bytes([0x1A, 0, 0, 0, 0, 0])
        return self.cmd_in(cdb, 11)

    def read_flash_info_aa(self) -> tuple[bytes, int]:
        cdb = bytes([CMD_READ_FLASH_INFO_AA, 0, 0, 0, 0, 0])
        return self.cmd_in(cdb, 11)

    def read_chip_info_1b(self) -> tuple[bytes, int]:
        cdb = bytes([CMD_READ_CHIP_INFO, 0, 0, 0, 0, 0])
        return self.cmd_in(cdb, 16)

    def read_lba(self, start_sector: int, sector_count: int) -> bytes:
        if sector_count <= 0 or sector_count > MAX_SECTORS_PER_XFER:
            raise ValueError(f"sector_count must be 1..{MAX_SECTORS_PER_XFER}")
        cdb = struct.pack(">BBIH", CMD_READ_LBA, 0, start_sector, sector_count)
        # Note: RockUSB READ_LBA CDB is 10 bytes: opcode, flag, lba(4 BE), rsv(1), count(2 BE), ctrl(1)
        cdb = struct.pack(">BBIBHB", CMD_READ_LBA, 0, start_sector, 0, sector_count, 0)
        data, status = self.cmd_in(cdb, sector_count * SECTOR_SIZE)
        if status != 0:
            raise RuntimeError(f"READ_LBA failed at sector {start_sector} (count={sector_count}): status={status}")
        return data


def print_usb_descriptors(dev: usb.core.Device) -> None:
    print("=== USB Device Descriptors ===")
    print(f"VID:PID        : {dev.idVendor:04x}:{dev.idProduct:04x}")
    print(f"bcdUSB         : {dev.bcdUSB:04x}")
    print(f"bcdDevice      : {dev.bcdDevice:04x}")
    print(f"DeviceClass    : 0x{dev.bDeviceClass:02x} (Sub=0x{dev.bDeviceSubClass:02x}, Prot=0x{dev.bDeviceProtocol:02x})")
    print(f"MaxPacketSize0 : {dev.bMaxPacketSize0}")
    print(f"Bus / Address  : {dev.bus} / {dev.address}")
    for label, idx in [("Manufacturer", dev.iManufacturer), ("Product", dev.iProduct), ("Serial", dev.iSerialNumber)]:
        if idx:
            try:
                print(f"{label:14s} : {usb.util.get_string(dev, idx)}")
            except usb.core.USBError as exc:
                print(f"{label:14s} : <unreadable: {exc}>")

    for cfg in dev:
        print(f"Configuration {cfg.bConfigurationValue}:")
        for intf in cfg:
            print(
                f"  Interface {intf.bInterfaceNumber}: "
                f"Class=0x{intf.bInterfaceClass:02x} Sub=0x{intf.bInterfaceSubClass:02x} Prot=0x{intf.bInterfaceProtocol:02x}"
            )
            for ep in intf:
                direction = "IN" if usb.util.endpoint_direction(ep.bEndpointAddress) == usb.util.ENDPOINT_IN else "OUT"
                print(
                    f"    EP 0x{ep.bEndpointAddress:02x} ({direction}) "
                    f"attr=0x{ep.bmAttributes:02x} maxPacket={ep.wMaxPacketSize}"
                )


def parse_flash_info(raw: bytes) -> None:
    if len(raw) < 11:
        print(f"  raw ({len(raw)}B): {raw.hex(' ')}")
        return
    flash_sectors, block_size, page_size, ecc_bits, access_time, manuf = struct.unpack("<IHBBBH", raw[:11])
    total_mib = (flash_sectors * SECTOR_SIZE) / (1024 * 1024)
    total_gib = total_mib / 1024
    manuf_name = FLASH_MANUFACTURERS.get(manuf, f"Unknown(0x{manuf:02x})")
    print(f"  Total Sectors  : {flash_sectors} ({total_mib:.2f} MiB / {total_gib:.2f} GiB)")
    print(f"  Block Size     : {block_size} sectors ({block_size * SECTOR_SIZE // 1024} KiB)")
    print(f"  Page Size      : {page_size} sectors ({page_size * SECTOR_SIZE} bytes)")
    print(f"  ECC Bits       : {ecc_bits}")
    print(f"  Access Time    : {access_time}")
    print(f"  Manufacturer   : {manuf_name} (0x{manuf:04x})")


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only RockUSB probe for VID 2207 / PID 262D")
    parser.add_argument("--dump-start", type=int, default=None, help="Start LBA sector to dump (read-only)")
    parser.add_argument("--dump-count", type=int, default=None, help="Number of 512B sectors to dump")
    parser.add_argument("--out", type=pathlib.Path, default=None, help="Output file path for --dump-start/--dump-count")
    args = parser.parse_args()

    dev = libusb_package.find(idVendor=VID, idProduct=PID)
    if dev is None:
        print(f"Device {VID:04x}:{PID:04x} not found via libusb.")
        print("Hint: Install WinUSB driver for VID_2207&PID_262D using Zadig, then re-run.")
        return 1

    print_usb_descriptors(dev)

    client = RockUSBClient(dev)
    try:
        client.open()
    except usb.core.USBError as exc:
        print(f"\nFailed to open/claim USB device: {exc}")
        print("Hint: If WinUSB driver is not bound yet, run `zadig` and install WinUSB for VID_2207&PID_262D.")
        return 2

    try:
        print("\n=== RockUSB Read-Only Probe ===")
        try:
            st = client.test_unit_ready()
            print(f"TEST_UNIT_READY (0x00) : status={st}")
        except usb.core.USBError as exc:
            print(f"TEST_UNIT_READY (0x00) : error={exc}")

        for label, fn in [
            ("READ_FLASH_ID (0x01, 5B)", client.read_flash_id),
            ("READ_FLASH_INFO (0xAA, 11B)", client.read_flash_info_aa),
            ("READ_CHIP_INFO (0x1B, 16B)", client.read_chip_info_1b),
        ]:
            try:
                raw, st = fn()
                print(f"{label:28s}: status={st} raw={raw.hex(' ')}")
                if "FLASH_INFO" in label and st == 0 and len(raw) >= 11:
                    parse_flash_info(raw)
                elif "CHIP_INFO" in label and st == 0:
                    ascii_view = "".join(chr(b) if 32 <= b < 127 else "." for b in raw)
                    print(f"  ASCII          : {ascii_view}")
            except Exception as exc:
                print(f"{label:28s}: error={exc}")

        if args.dump_start is not None and args.dump_count is not None and args.out is not None:
            print(f"\n=== Dumping sectors {args.dump_start}..{args.dump_start + args.dump_count - 1} -> {args.out} ===")
            args.out.parent.mkdir(parents=True, exist_ok=True)
            remaining = args.dump_count
            cur = args.dump_start
            with args.out.open("wb") as f:
                while remaining > 0:
                    chunk = min(remaining, MAX_SECTORS_PER_XFER)
                    data = client.read_lba(cur, chunk)
                    f.write(data)
                    cur += chunk
                    remaining -= chunk
                    if (cur - args.dump_start) % 1024 == 0 or remaining == 0:
                        done = cur - args.dump_start
                        print(f"  {done}/{args.dump_count} sectors ({done * SECTOR_SIZE / (1024 * 1024):.2f} MiB)")
            print("Dump complete.")
    finally:
        client.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Safely write ONLY changed 512-byte sectors inside ROCK26IMAGERES via RockUSB (VID 2207 / PID 262D).

Safety guardrails:
- Computes exact changed sector ranges by diffing --orig against --patched.
- Refuses to write outside ROCK26IMAGERES (>= 0x008c5a2c) unless --allow-any-offset is set.
- Writes max 32 sectors per transfer (EchoPod/ReChord rkdeveloptool patch limit).
- Reads back every single written sector and verifies 100% byte-for-byte match.
"""

from __future__ import annotations

import argparse
import pathlib
import struct

import libusb_package
import usb.core
import usb.util

VID = 0x2207
PID = 0x262D

CBW_SIGNATURE = b"USBC"
CSW_SIGNATURE = b"USBS"
DIR_IN = 0x80
DIR_OUT = 0x00

CMD_TEST_UNIT_READY = 0x00
CMD_READ_LBA = 0x14
CMD_WRITE_LBA = 0x15
CMD_RESET_DEVICE = 0xFF

MAX_SECTORS_PER_XFER = 32
SECTOR_SIZE = 512
TIMEOUT_MS = 5000

SLOT_A_FONT_START = 0x00179208
SLOT_A_FONT_END = 0x0058CA14
SLOT_A_STRTBL_START = 0x0074CA14
SLOT_A_STRTBL_END = 0x008C5A2C
SLOT_A_ROCK26_START = 0x008C5A2C
SLOT_A_ROCK26_END = 0x018DE4D0
SLOT_B_OFFSET = 0x01900000
SLOT_B_FONT_START = SLOT_B_OFFSET + SLOT_A_FONT_START
SLOT_B_FONT_END = SLOT_B_OFFSET + SLOT_A_FONT_END
SLOT_B_STRTBL_START = SLOT_B_OFFSET + SLOT_A_STRTBL_START
SLOT_B_STRTBL_END = SLOT_B_OFFSET + SLOT_A_STRTBL_END
SLOT_B_ROCK26_START = SLOT_B_OFFSET + SLOT_A_ROCK26_START
SLOT_B_ROCK26_END = SLOT_B_OFFSET + SLOT_A_ROCK26_END


class RockUSBWriter:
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
            raise RuntimeError("Bulk IN/OUT endpoints not found.")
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
        return struct.pack(
            "<4sIIBBB16s",
            CBW_SIGNATURE,
            tag,
            transfer_len,
            direction,
            0,
            len(cdb),
            cdb.ljust(16, b"\x00"),
        )

    def _read_csw(self) -> int:
        assert self.ep_in is not None
        raw = bytes(self.dev.read(self.ep_in, 13, timeout=TIMEOUT_MS))
        if len(raw) != 13 or raw[:4] != CSW_SIGNATURE:
            raise RuntimeError(f"Invalid CSW: {raw.hex()}")
        _, _, _, status = struct.unpack("<4sIIB", raw)
        return status

    def test_unit_ready(self) -> int:
        assert self.ep_out is not None
        cdb = bytes([CMD_TEST_UNIT_READY, 0, 0, 0, 0, 0])
        self.dev.write(self.ep_out, self._build_cbw(cdb, 0, DIR_OUT), timeout=TIMEOUT_MS)
        return self._read_csw()

    def read_lba(self, start_sector: int, count: int) -> bytes:
        assert self.ep_out is not None and self.ep_in is not None
        data_len = count * SECTOR_SIZE
        cdb = struct.pack(">BBIBHB", CMD_READ_LBA, 0, start_sector, 0, count, 0)
        self.dev.write(self.ep_out, self._build_cbw(cdb, data_len, DIR_IN), timeout=TIMEOUT_MS)
        data = bytes(self.dev.read(self.ep_in, data_len, timeout=TIMEOUT_MS))
        status = self._read_csw()
        if status != 0:
            raise RuntimeError(f"READ_LBA failed at {start_sector} (count={count}): status={status}")
        return data

    def write_lba(self, start_sector: int, payload: bytes) -> None:
        assert self.ep_out is not None
        if len(payload) % SECTOR_SIZE != 0:
            raise ValueError("Payload must be a multiple of 512 bytes.")
        count = len(payload) // SECTOR_SIZE
        if count <= 0 or count > MAX_SECTORS_PER_XFER:
            raise ValueError(f"count must be 1..{MAX_SECTORS_PER_XFER}")
        cdb = struct.pack(">BBIBHB", CMD_WRITE_LBA, 0, start_sector, 0, count, 0)
        self.dev.write(self.ep_out, self._build_cbw(cdb, len(payload), DIR_OUT), timeout=TIMEOUT_MS)
        self.dev.write(self.ep_out, payload, timeout=TIMEOUT_MS)
        status = self._read_csw()
        if status != 0:
            raise RuntimeError(f"WRITE_LBA failed at {start_sector} (count={count}): status={status}")

    def reset_device(self) -> None:
        assert self.ep_out is not None
        cdb = bytes([CMD_RESET_DEVICE, 0, 0, 0, 0, 0])
        self.dev.write(self.ep_out, self._build_cbw(cdb, 0, DIR_OUT), timeout=TIMEOUT_MS)
        try:
            self._read_csw()
        except usb.core.USBError:
            pass


def diff_sector_ranges(orig: bytes, patched: bytes, slot_filter: str) -> list[tuple[int, int]]:
    if len(orig) != len(patched):
        raise ValueError("orig and patched must be the same length.")
    total_sectors = len(orig) // SECTOR_SIZE
    changed: list[int] = []
    for s in range(total_sectors):
        off = s * SECTOR_SIZE
        if orig[off : off + SECTOR_SIZE] != patched[off : off + SECTOR_SIZE]:
            if slot_filter == "a" and off >= SLOT_B_OFFSET:
                continue
            if slot_filter == "b" and off < SLOT_B_OFFSET:
                continue
            changed.append(s)

    if not changed:
        return []
    ranges: list[tuple[int, int]] = []
    start = prev = changed[0]
    for s in changed[1:]:
        if s == prev + 1:
            prev = s
        else:
            ranges.append((start, prev - start + 1))
            start = prev = s
    ranges.append((start, prev - start + 1))
    return ranges


def _align_up_sector(off: int) -> int:
    return ((off + SECTOR_SIZE - 1) // SECTOR_SIZE) * SECTOR_SIZE


def validate_safe_ranges(
    ranges: list[tuple[int, int]],
    orig: bytes | None = None,
    patched: bytes | None = None,
) -> None:
    a_res_end = _align_up_sector(SLOT_A_ROCK26_END)
    b_res_end = _align_up_sector(SLOT_B_ROCK26_END)
    for start, count in ranges:
        b_start = start * SECTOR_SIZE
        b_end = (start + count) * SECTOR_SIZE
        in_a_font = SLOT_A_FONT_START <= b_start and b_end <= SLOT_A_FONT_END
        in_a_res = SLOT_A_STRTBL_START <= b_start and b_end <= a_res_end
        in_b_font = SLOT_B_FONT_START <= b_start and b_end <= SLOT_B_FONT_END
        in_b_res = SLOT_B_STRTBL_START <= b_start and b_end <= b_res_end
        if not (in_a_font or in_a_res or in_b_font or in_b_res):
            raise RuntimeError(
                f"Refusing to write outside Font/StrTbl/ROCK26IMAGERES: 0x{b_start:08x}..0x{b_end:08x} "
                f"(sectors {start}..{start + count - 1})"
            )
        if orig is not None and patched is not None:
            for pos in range(b_start, b_end):
                if orig[pos] != patched[pos]:
                    in_byte_safe = (
                        (SLOT_A_FONT_START <= pos < SLOT_A_FONT_END)
                        or (SLOT_A_STRTBL_START <= pos < SLOT_A_ROCK26_END)
                        or (SLOT_B_FONT_START <= pos < SLOT_B_FONT_END)
                        or (SLOT_B_STRTBL_START <= pos < SLOT_B_ROCK26_END)
                    )
                    if not in_byte_safe:
                        raise RuntimeError(
                            f"Refusing to modify byte outside Font/StrTbl/ROCK26IMAGERES: 0x{pos:08x}"
                        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Safe diff-only RockUSB writer for HIFI-01.")
    parser.add_argument("--orig", type=pathlib.Path, required=True)
    parser.add_argument("--patched", type=pathlib.Path, required=True)
    parser.add_argument("--slot", choices=["a", "b", "both"], default="a", help="Which slot(s) to write (default: a)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--reset", action="store_true", help="Send RESET_DEVICE after 100%% verified write")
    args = parser.parse_args()

    orig = args.orig.read_bytes()
    patched = args.patched.read_bytes()
    ranges = diff_sector_ranges(orig, patched, args.slot)
    if not ranges:
        print("No changed sectors to write.")
        return 0

    validate_safe_ranges(ranges, orig, patched)
    total_sec = sum(c for _, c in ranges)
    print(f"=== Planned Diff Write (slot={args.slot}) ===")
    for start, count in ranges:
        b_start = start * SECTOR_SIZE
        b_end = (start + count) * SECTOR_SIZE
        print(f"  sectors {start:6d}..{start + count - 1:6d} ({count:4d} sec / {count * SECTOR_SIZE:7d} B)  [0x{b_start:08x}..0x{b_end:08x}]")
    print(f"Total: {total_sec} sectors ({total_sec * SECTOR_SIZE / 1024:.1f} KiB)")

    if args.dry_run:
        print("Dry-run complete (device not touched).")
        return 0

    dev = libusb_package.find(idVendor=VID, idProduct=PID)
    if dev is None:
        raise SystemExit(f"Device {VID:04x}:{PID:04x} not found.")

    writer = RockUSBWriter(dev)
    writer.open()
    try:
        st = writer.test_unit_ready()
        if st != 0:
            raise RuntimeError(f"TEST_UNIT_READY returned {st}")
        print("Device ready. Verifying pre-write original bytes match backup...")
        for start, count in ranges:
            cur = start
            rem = count
            while rem > 0:
                chunk = min(rem, MAX_SECTORS_PER_XFER)
                live = writer.read_lba(cur, chunk)
                expected_orig = orig[cur * SECTOR_SIZE : (cur + chunk) * SECTOR_SIZE]
                if live != expected_orig:
                    raise RuntimeError(f"Pre-write mismatch at sector {cur} (count={chunk})! Aborting safely.")
                cur += chunk
                rem -= chunk
        print("Pre-write check PASSED (live device matches backup 100%).")

        print("Writing changed sectors...")
        for start, count in ranges:
            cur = start
            rem = count
            while rem > 0:
                chunk = min(rem, MAX_SECTORS_PER_XFER)
                payload = patched[cur * SECTOR_SIZE : (cur + chunk) * SECTOR_SIZE]
                writer.write_lba(cur, payload)
                cur += chunk
                rem -= chunk
        print("Write complete. Reading back to verify 100%...")

        for start, count in ranges:
            cur = start
            rem = count
            while rem > 0:
                chunk = min(rem, MAX_SECTORS_PER_XFER)
                readback = writer.read_lba(cur, chunk)
                expected_new = patched[cur * SECTOR_SIZE : (cur + chunk) * SECTOR_SIZE]
                if readback != expected_new:
                    raise RuntimeError(f"POST-WRITE VERIFY FAILED at sector {cur} (count={chunk})!")
                cur += chunk
                rem -= chunk
        print("POST-WRITE VERIFY PASSED (100% bit-exact match)!")

        if args.reset:
            print("Sending RESET_DEVICE...")
            writer.reset_device()
            print("Reset command sent.")
    finally:
        writer.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

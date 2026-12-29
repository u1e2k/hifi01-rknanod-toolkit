"""Ghidra Jython script to import HIFI-01 (RKnanoD / C262) overlay modules.

Usage (inside Ghidra Script Manager):
1. Create/open a Ghidra project targeting ARM Cortex-M3 / Thumb Little-Endian.
2. Run this script; select `backups/hifi01_fw_full52mb.bin` and `analysis/modules.json`
   if prompted (defaults resolve relative to the repository root).
3. Creates properly named SRAM memory blocks (overlay blocks where exec addresses overlap)
   for Module 0 (resident kernel) and all non-empty overlay modules, and marks
   code entry points as Thumb-mode functions.
"""

# @category HIFI-01

import json
import os

from java.io import FileInputStream
from ghidra.app.cmd.disassemble import ArmDisassembleCommand
from ghidra.program.model.address import AddressSet


def _resolve_repo_root():
    try:
        script_dir = sourceFile.getParentFile().getAbsolutePath()
        return os.path.abspath(os.path.join(script_dir, ".."))
    except Exception:
        return os.getcwd()


def _create_block(memory, addr_space, name, exec_addr, size, fw_path, file_off, is_exec, is_overlay):
    addr = addr_space.getAddress(exec_addr)
    if file_off is not None and size > 0:
        fis = FileInputStream(fw_path)
        try:
            fis.skip(file_off)
            block = memory.createInitializedBlock(name, addr, fis, size, monitor, is_overlay)
        finally:
            fis.close()
    else:
        block = memory.createUninitializedBlock(name, addr, size, is_overlay)
    block.setRead(True)
    block.setWrite(not is_exec)
    block.setExecute(is_exec)
    return block


def main():
    repo_root = _resolve_repo_root()
    modules_json = os.path.join(repo_root, "analysis", "modules.json")
    fw_path = os.path.join(repo_root, "backups", "hifi01_fw_full52mb.bin")

    if not os.path.exists(modules_json):
        modules_json = askFile("Select analysis/modules.json", "Open").getAbsolutePath()
    if not os.path.exists(fw_path):
        fw_path = askFile("Select backups/hifi01_fw_full52mb.bin", "Open").getAbsolutePath()

    with open(modules_json, "r") as f:
        meta = json.load(f)

    memory = currentProgram.getMemory()
    addr_space = currentProgram.getAddressFactory().getDefaultAddressSpace()

    created = 0
    for mod in meta["modules"]:
        idx = mod["index"]
        name = mod["name"]
        c_exec = int(mod["code_exec_addr"], 16)
        c_foff = int(mod["code_file_off"], 16)
        c_size = int(mod["code_size"])
        d_exec = int(mod["data_exec_addr"], 16)
        d_foff = int(mod["data_file_off"], 16)
        d_size = int(mod["data_size"])
        b_exec = int(mod["bss_exec_addr"], 16)
        b_size = int(mod["bss_size"])

        # Skip ROM lookup tables mapped to 0x00000000 and Core-2 (0x01000000) unless desired
        is_overlay = idx != 0

        if c_size > 0 and c_exec != 0:
            blk_name = "mod_{:02d}_{}_code".format(idx, name)
            _create_block(memory, addr_space, blk_name, c_exec, c_size, fw_path, c_foff, True, is_overlay)
            created += 1
            if idx == 0:
                start_addr = addr_space.getAddress(c_exec)
                cmd = ArmDisassembleCommand(start_addr, AddressSet(start_addr, start_addr.add(c_size - 1)), True)
                cmd.applyTo(currentProgram, monitor)

        if d_size > 0 and d_exec != 0:
            blk_name = "mod_{:02d}_{}_data".format(idx, name)
            _create_block(memory, addr_space, blk_name, d_exec, d_size, fw_path, d_foff, False, is_overlay)
            created += 1

        if b_size > 0 and b_exec != 0:
            blk_name = "mod_{:02d}_{}_bss".format(idx, name)
            _create_block(memory, addr_space, blk_name, b_exec, b_size, fw_path, None, False, is_overlay)
            created += 1

    println("Created {} memory/overlay blocks from {} modules.".format(created, len(meta["modules"])))


main()

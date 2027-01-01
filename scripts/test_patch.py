#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the original and the patched first-stage U-Boot in an emulator and compare them.

usage: test_patch.py FULL_FLASH_DUMP        (needs: pip install unicorn)
Hardware setup is stubbed out. This checks the patch logic, not the board.
"""
import lzma, struct, sys
from unicorn import Uc, UcError, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn.mips_const import (UC_MIPS_REG_A0, UC_MIPS_REG_GP, UC_MIPS_REG_K0, UC_MIPS_REG_PC,
                                UC_MIPS_REG_RA, UC_MIPS_REG_SP, UC_MIPS_REG_T9, UC_MIPS_REG_V0)
from patch_uboot1 import patch

if len(sys.argv) != 2:
    sys.exit(__doc__)
full = open(sys.argv[1], 'rb').read()
size = struct.unpack('>I', full[0x3f94 + 12:0x3f94 + 16])[0]
genuine = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(full[0x3fd4:0x3fd4 + size])


def run(block0):
    u = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_BIG_ENDIAN)
    for base, length in ((0, 64 << 20), (0x1f000000, 8 << 20), (0x18000000, 2 << 20), (0x1d000000, 1 << 20)):
        u.mem_map(base, length)
    u.mem_write(0x1f000000, block0 + full[0x10000:])
    get = lambda r: u.reg_read(r) & 0xffffffff
    entry = []

    def unpack(u, pc, n, _):
        pc &= 0xffffffff
        if pc == 0x9f000b68:                    # hardware init table: pretend 64 MB RAM, success
            u.mem_write((get(UC_MIPS_REG_K0) & 0x1fffffff) + 16, struct.pack('>I', 64 << 20))
            u.reg_write(UC_MIPS_REG_V0, 0)
            u.reg_write(UC_MIPS_REG_PC, 0x9f000b70)
        elif 0x80010000 <= pc < 0x80060000:
            entry.append(pc)
            u.emu_stop()

    h = u.hook_add(UC_HOOK_CODE, unpack)
    for r, v in ((UC_MIPS_REG_SP, 0x80004000), (UC_MIPS_REG_T9, 0x9f000b20), (UC_MIPS_REG_GP, 0x9f003ed0)):
        u.reg_write(r, v)
    u.emu_start(0x9f000b20, 0, timeout=60 * 10**6)
    u.hook_del(h)
    mem = bytes(u.mem_read(0x10000, len(genuine)))
    diff = [(0x80010000 + i, mem[i:i + 4].hex()) for i in range(0, len(genuine) - 3, 4) if mem[i:i + 4] != genuine[i:i + 4]]
    u.mem_write(0x3000000, b'1\0')
    u.mem_write(0x3000100, b'jmpaddr 0x9f030000\0')
    text = lambda a: bytes(u.mem_read(a & 0x1fffffff, 80)).split(b'\0')[0].decode('latin1')
    result = []
    for interrupted in (0, 1):
        events = []

        def ret(v):
            u.reg_write(UC_MIPS_REG_V0, v)
            u.reg_write(UC_MIPS_REG_PC, get(UC_MIPS_REG_RA))

        def boot(u, pc, n, _):
            pc &= 0xffffffff
            if pc == 0x8001353c:                # getenv
                ret({'bootdelay': 0x83000000, 'bootcmd': 0x83000100}.get(text(get(UC_MIPS_REG_A0)), 0))
            elif pc == 0x800150d0:              # autoboot prompt
                events.append('prompt'); ret(interrupted)
            elif pc == 0x80013e00:              # printf
                ret(0)
            elif pc == 0x800203d0:              # RSA check: fails for anything but stock firmware
                events.append('check'); ret(0xffffffff)
            elif pc == 0x8001579c:              # run_command
                events.append('run ' + text(get(UC_MIPS_REG_A0))); ret(1)
            elif pc == 0x80013f60:
                ret(0)
            elif pc == 0x80007000:
                u.emu_stop()

        h = u.hook_add(UC_HOOK_CODE, boot)
        for r, v in ((UC_MIPS_REG_SP, 0x83f00000), (UC_MIPS_REG_T9, 0x80015c88), (UC_MIPS_REG_RA, 0x80007000)):
            u.reg_write(r, v)
        u.emu_start(0x80015c88, 0, timeout=10 * 10**6)
        u.hook_del(h)
        result.append(events)
    return entry, diff, result


ok = True
for name, block, want in (
        ('original', full[:0x10000], ([0x80010000], [], [['prompt', 'check'], ['prompt']])),
        ('patched', patch(full[:0x10000]), ([0x80010000], [(0x80015d20, '24020000')],
                                            [['prompt', 'run jmpaddr 0x9f030000'], ['prompt']]))):
    try:
        got = run(block)
    except UcError as e:
        got = e
    good = got == want
    ok &= good
    print('PASS' if good else 'FAIL', name, got)
sys.exit(not ok)

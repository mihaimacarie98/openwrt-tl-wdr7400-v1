#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Patch the first 64 KB of a TL-WDR7400 v1 flash dump so autoboot skips the RSA check.

usage: patch_uboot1.py FULL_FLASH_DUMP OUTPUT

The first-stage U-Boot unpacks itself to 0x80010000. A hook placed in unused vector
slots runs after unpacking and before the cache flush. It replaces the single call to
the check (0x80015d20) with `li v0,0`, meaning "check passed". 20 bytes change.

Only the U-Boot built "Jul 10 2017 - 10:43:06" is accepted. The offsets are wrong for
any other build, and a wrong patch bricks the router, so do not remove the hash check.
"""
import hashlib, struct, sys

ORIGINAL = '63b7dc5e460048e0c724230b82734dc331268ea3254e623c3ea4ed16f015a952'
PATCHED = '35c4ed87f1824ccdec16a30f309584ea86fc8ecd1d55f9bd3512965a7e767965'
HOOK, FLUSH, FLUSH_CALL, TRAP = 0x100, 0x38c8, 0xaf8, 0x8f0


def branch(op, at, to):
    return (op << 16) | (((to - at - 4) >> 2) & 0xffff)


def patch(block):
    d = bytearray(block)
    if hashlib.sha256(d).hexdigest() != ORIGINAL:
        sys.exit('This is not the supported bootloader build. Nothing written.')

    def put(off, old, new):
        if struct.unpack_from('>I', d, off)[0] != old:
            sys.exit('Unexpected instruction at %#x. Nothing written.' % off)
        struct.pack_into('>I', d, off, new)

    code = [0x3c088001,                           # lui t0,0x8001
            0x3c092402,                           # lui t1,0x2402   (li v0,0)
            0xad095d20,                           # sw  t1,0x5d20(t0)
            branch(0x1000, HOOK + 12, FLUSH), 0]  # b   flush; nop
    for i, word in enumerate(code):
        at = HOOK + 4 * i
        put(at, branch(0x1000, at, TRAP) if i % 2 == 0 else 0, word)
    put(FLUSH_CALL, branch(0x0411, FLUSH_CALL, FLUSH), branch(0x0411, FLUSH_CALL, HOOK))
    if hashlib.sha256(d).hexdigest() != PATCHED:
        sys.exit('Unexpected result. Nothing written.')
    return bytes(d)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], 'rb') as f:
        out = patch(f.read(0x10000))
    with open(sys.argv[2], 'wb') as f:
        f.write(out)
    print('OK', PATCHED)

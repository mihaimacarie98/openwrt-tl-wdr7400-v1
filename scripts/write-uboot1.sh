#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Runs ON THE ROUTER. Writes the patched first 64 KB, verifies it, retries, and puts the
# original back if it cannot be verified. Needs in /tmp: uboot1-patched.bin,
# uboot1-original.bin (first 64 KB of your backup) and mtd-rw.ko.
O=63b7dc5e460048e0c724230b82734dc331268ea3254e623c3ea4ed16f015a952
N=35c4ed87f1824ccdec16a30f309584ea86fc8ecd1d55f9bd3512965a7e767965
exec > /tmp/write-uboot1.log 2>&1
sum() { sha256sum "$1" | cut -d' ' -f1; }
[ "$(cat /sys/class/mtd/mtd0/name)" = u-boot ] && [ "$(cat /sys/class/mtd/mtd0/size)" = 65536 ] &&
	[ "$(sum /dev/mtd0)" = $O ] && [ "$(sum /tmp/uboot1-original.bin)" = $O ] &&
	[ "$(sum /tmp/uboot1-patched.bin)" = $N ] || { echo "ABORT: unexpected bootloader or files, nothing written"; exit 1; }
insmod /tmp/mtd-rw.ko i_want_a_brick=1 || { echo "ABORT: mtd-rw did not load, nothing written"; exit 1; }
try() {
	for i in 1 2 3 4 5; do
		mtd write "$1" u-boot >/dev/null 2>&1
		echo 3 > /proc/sys/vm/drop_caches
		[ "$(sum /dev/mtd0)" = "$2" ] && return 0
	done
	return 1
}
if try /tmp/uboot1-patched.bin $N; then echo "RESULT: patched and verified"
elif try /tmp/uboot1-original.bin $O; then echo "RESULT: original restored"
else echo "RESULT: BAD - DO NOT POWER OFF, write a good copy first"; fi
rmmod mtd-rw 2>/dev/null || rmmod mtd_rw

# OpenWrt for the TP-Link TL-WDR7400 v1 (experimental)

An unofficial port of OpenWrt to the TL-WDR7400 **v1** (QCA9563, 64 MB RAM, 8 MB flash).

> **This can permanently brick your router.** The last step rewrites the first 64 KB of
> flash. If that write goes wrong, the only way back is to reprogram the flash chip
> directly. Have a full backup and a 3.3 V SPI programmer with a chip clip first.
> It has been tested on **one** router. There is no warranty.

Only for hardware **v1**. Other versions have different flash contents.

## Status

| Feature | State |
|---|---|
| Boot from flash, settings kept after a restart | works |
| Gigabit switch, WAN and LAN 1-4 | each port detected a cable; LAN traffic works |
| 2.4 GHz access point | works with WPA2 and WPA3; about 60 Mbit/s internet download (1) |
| 5 GHz access point | works with WPA2 and WPA3; about 80 Mbit/s internet download (1) |
| 5 GHz as a Wi-Fi client (internet source) | works with WPA3 |
| Internet through the wired WAN port | works at 1 Gbit link speed with DHCP; 5 GHz clients got about 100 Mbit/s, or 190 Mbit/s with software flow offloading; wired clients mostly 260-370 Mbit/s with it (2), or more with [a setting or a patch](#optional-faster-wired-connections) |
| Updating with `sysupgrade` or LuCI | works, settings kept (one real update through the web interface's upload and install calls, same OpenWrt revision); see [Updating](#updating) |
| Reset button | GPIO confirmed; the reset function is not tested |
| Status LED | white, works |

(1) One PC with a Wi-Fi 6 card close to the router, short tests. The router's own internet
came over its 5 GHz radio, so in the 5 GHz test both links shared one channel.

(2) Same PC, with the cable in WAN. The CPU was fully busy in the 5 GHz tests and about 85% busy
in the wired ones. The same PC got about 470 Mbit/s without this router.
Turn it on under Network > Firewall > Software flow offloading. PPPoE was not tested.

Set your country under Network > Wireless. Without it, 5 GHz does not start as an access point on
radar (DFS) channels such as 100. With it, the radar check takes at least a minute before the
network appears.

If you built an image before 2 January 2027, build it again. Heavy traffic on the wired ports could
crash the 5 GHz radio, which then stayed off until a restart. The cause is in OpenWrt's PCIe driver:
the radio could not write to the first 1 MiB of RAM. `patches/0002-ath79-pcie-set-up-the-forwarding-windows.patch`
fixes it and is also a [pull request](https://github.com/openwrt/openwrt/pull/28247) for OpenWrt.

Known problem: if the 5 GHz radio is an access point and a Wi-Fi client at the same time on a radar
channel, the access point can stay off when the client link drops at the wrong moment.
`wifi up radio0` brings it back. Avoid the combination if you can.

The image includes LuCI, the firewall, WPA2/WPA3, PPPoE and IPv6. To fit in 8 MB it has no
package manager, so extra packages must be built in.

## Why the bootloader has to change

The stock first-stage U-Boot checks an RSA signature on the firmware and refuses anything
else. `scripts/patch_uboot1.py` changes 20 bytes so that check is skipped. The `slp` rescue
prompt and the normal start-up code stay as they are. Details: [docs/hardware.md](docs/hardware.md).

This repository contains no TP-Link code. You make the patched block from your own backup,
and the script refuses any bootloader build other than the one it was written for.

## You need

- A 3.3 V USB serial adapter connected to the router's serial console
- A PC connected to a LAN port, with the fixed address `192.168.1.10/24`
- A Linux build environment for OpenWrt, and Python 3

## 1. Build

```sh
git clone https://git.openwrt.org/openwrt/openwrt.git && cd openwrt
git checkout 063a4421bae34c68c6a0bde6ba185d9148f9bc44
REPO=/path/to/this/repository
git apply $REPO/patches/0001-ath79-add-TP-Link-TL-WDR7400-v1.patch
git apply $REPO/patches/0002-ath79-pcie-set-up-the-forwarding-windows.patch
# Optional, see "Optional: faster wired connections":
# git apply $REPO/patches/0003-optional-faster-wired-path.patch
cp $REPO/config/feeds.conf feeds.conf
./scripts/feeds update -a && ./scripts/feeds install luci-light kmod-mtd-rw
cp -r $REPO/files .        # memory settings, needed for updates
cp $REPO/config/diffconfig .config && make defconfig && make -j$(nproc)
OUT=bin/targets/ath79/generic
cp $OUT/*wdr7400-v1-squashfs-sysupgrade.bin /some/folder/sysupgrade.bin
cp $(find build_dir -name mtd-rw.ko | head -1) /some/folder/

# The rescue image must also start while stock firmware is still in flash
git apply $REPO/patches/rescue-image.patch
make target/linux/install
cp $OUT/*wdr7400-v1-initramfs-kernel.bin /some/folder/rescue.bin
git apply -R $REPO/patches/rescue-image.patch
```

Keep `sysupgrade.bin`, `rescue.bin` and `mtd-rw.ko` from the same build.

## 2. Start the rescue system from RAM (writes nothing)

1. On the PC: `python3 scripts/serve_tftp.py rescue.bin 192.168.1.10 192.168.1.1`
2. Open the serial console at **120192 baud**. 115200 may show garbage in the bootloader.
3. Power on the router while typing `slp` repeatedly until `ath>` appears, then press Ctrl-C.
4. Enter:
   ```
   setenv ipaddr 192.168.1.1
   setenv serverip 192.168.1.10
   tftpboot 0x82000000 wdr7400.bin
   bootm 0x82000000
   ```
   The network link can take about a minute, so time-outs at first are normal.
5. Switch the console to **115200 baud**. After about 30 seconds, `ssh root@192.168.1.1` works.

**Never** run `erase`, `cp`, `progmac`, `httpd` or `run lu`, `run lf`, `run lk` at the `ath>` prompt.

## 3. Back up everything

```sh
ssh root@192.168.1.1 'cat /dev/mtd0 /dev/mtd1 /dev/mtd2 /dev/mtd3 /dev/mtd4 /dev/mtd5 /dev/mtd6' > full1.bin
ssh root@192.168.1.1 'cat /dev/mtd0 /dev/mtd1 /dev/mtd2 /dev/mtd3 /dev/mtd4 /dev/mtd5 /dev/mtd6' > full2.bin
cmp full1.bin full2.bin && ls -l full1.bin      # no difference, exactly 8388608 bytes
python3 scripts/check_image.py sysupgrade.bin full1.bin root
python3 scripts/patch_uboot1.py full1.bin uboot1-patched.bin
python3 scripts/test_patch.py full1.bin         # optional, needs: pip install unicorn
head -c 65536 full1.bin > uboot1-original.bin
```

Stop if any command reports a problem. Store the backup somewhere safe and **never publish
it**: it holds your Wi-Fi passwords, MAC address and radio calibration.

## 4. Write OpenWrt, and test it before touching the bootloader

```sh
scp -O sysupgrade.bin root@192.168.1.1:/tmp/fw.bin
ssh root@192.168.1.1 'sysupgrade -T /tmp/fw.bin && mtd write /tmp/fw.bin firmware && head -c $(wc -c < /tmp/fw.bin) /dev/mtd6 | sha256sum; sha256sum /tmp/fw.bin'
```

Both checksums must match. Then run `reboot`, catch the `ath>` prompt with `slp` again, and enter:

```
jmpaddr 0x9f030000
```

OpenWrt must now start from flash. If it does not, go back to step 2. Do not continue until it does.

## 5. Patch the bootloader

This is the risky step. Do not interrupt the power.

```sh
scp -O uboot1-patched.bin uboot1-original.bin mtd-rw.ko scripts/write-uboot1.sh root@192.168.1.1:/tmp/
ssh root@192.168.1.1 'sh /tmp/write-uboot1.sh; cat /tmp/write-uboot1.log'
```

Only restart once it says `RESULT: patched and verified` or `RESULT: original restored`.
After that the router starts OpenWrt by itself. **Set a root password** at
http://192.168.1.1 before you connect it to anything else.

## Updating

OpenWrt normally reserves 8 MB on routers with 64 MB of RAM. That leaves little room for a 7 MB
update image. `files/etc/sysctl.d/20-wdr7400-memory.conf` lowers the reserve to 4 MB. It also turns
off a temporary boost of that reserve, which had made the kernel kill `hostapd` under load.

Build a new `sysupgrade.bin` as in step 1 and check it with `scripts/check_image.py`. Then install it
under System > Backup / Flash Firmware. If the router runs an older build without that file, first run:

```sh
ssh root@192.168.1.1 'echo 4096 > /proc/sys/vm/min_free_kbytes; echo 0 > /proc/sys/vm/watermark_boost_factor'
```

The router can take about three minutes to come back. Do not unplug it, and keep the serial
adapter at hand: the rescue below is the only way back if an update fails.

## Optional: faster wired connections

By default the router bundles received packets (GRO) and calculates their checksums on the CPU. That
slows down wired traffic. There are two ways to avoid it. Use one of them.

**Without a patch:** turn GRO off on the ports. This is enough for faster downloads.

```sh
for p in wan lan1 lan2 lan3 lan4; do
  s=$(uci add network device); uci set network.$s.name=$p; uci set network.$s.gro=0
done
uci commit network; ubus call network reload
```

If your configuration already has a `device` section for a port, add `option gro '0'` there instead.
I tested this setting through the configuration on `wan` only, and set it on all ports by hand for the
results below.

**With a patch:** `patches/0003-optional-faster-wired-path.patch` also speeds up uploads. It adds a
switch named `rx_direct` that passes packets from the Ethernet switch straight on. It is off by default.
To turn it on at every start, add this line to `/etc/rc.local` above `exit 0`:

```sh
echo Y > /sys/module/dsa_core/parameters/rx_direct
```

Average of four runs each, one router, one PC, four connections, local server, software flow
offloading on:

| Test | Default | GRO off | `rx_direct` on |
|---|---|---|---|
| Download (WAN to LAN) | 598 Mbit/s (3 runs) | 898 Mbit/s | 899 Mbit/s |
| Upload (LAN to WAN) | 651 Mbit/s | 640 Mbit/s | 794 Mbit/s |

Over the internet I got 319-368 Mbit/s by default and 154-477 Mbit/s with `rx_direct`. The line itself
varied between 363 and 499 Mbit/s without the router. The two slowest results (154 and 292) came right
after a restart, with the CPU about half idle.

Five minutes of full load with `rx_direct`, and 5 GHz and wired load together, ran without errors. Longer
runs, IPv6, PPPoE and VLANs were not tested. The patch is not part of the OpenWrt pull requests.

It also adds `/sys/module/ag71xx_legacy/parameters/napi_weight`. Raising it to 64 brought no gain,
so leave it at 32.

## Rescue and going back to stock

Repeat step 2; the `slp` prompt still works after the patch. From the rescue system:

- OpenWrt again: repeat the commands in step 4.
- Stock firmware (this route has not been tested):
  `tail -c +262145 full1.bin > stock.bin`, copy it to `/tmp`, then `mtd write /tmp/stock.bin firmware`.
  The patched first block can stay.

Do not install stock TP-Link images, or OpenWrt images for other models, from the web page.

## Licence

GPL-2.0-only, except the device tree file, which is GPL-2.0-or-later OR MIT.
Not connected with TP-Link or the OpenWrt project.

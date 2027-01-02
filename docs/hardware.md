# Hardware and boot notes: TL-WDR7400 v1

Found by reading one router's own flash, boot log and bootloader code.

| Part | Detail |
|---|---|
| SoC | QCA9563 (MIPS 74Kc, 775 MHz), 2.4 GHz radio built in |
| RAM / flash | 64 MB / 8 MB SPI NOR (GD25Q64) |
| 5 GHz radio | QCA9880 on PCIe |
| Switch | RTL8367S, MDIO address 29, SGMII to eth0, CPU port 6 |
| Ports | switch port 0 = WAN, 1-4 = LAN 1-4 |
| Reset button | GPIO 1, active low |
| Status LED | white, GPIO 21, active low |
| Serial header | J1, next to the flash chip U2; pin 1 is at the triangle: TX, RX, GND, 3.3 V (do not connect 3.3 V) |
| Serial | bootloader about 120192 baud (117500-125000 was clean), Linux 115200, 8N1 |

## Flash layout

| Offset | Size | Content |
|---|---|---|
| 0x000000 | 0x1d800 | first-stage U-Boot (its first 64 KB block is the patched part) |
| 0x01d800 | 0x800 | factory info; MAC address at +0xd |
| 0x01e000 | 0x2000 | radio calibration: 2.4 GHz at +0x0, 5 GHz at +0x1000 |
| 0x020000 | 0x10000 | stock settings |
| 0x030000 | 0x10000 | second-stage U-Boot |
| 0x040000 | 0x7c0000 | firmware |

MAC addresses used: base for LAN and 2.4 GHz, +1 for WAN, +2 for 5 GHz. The stock firmware uses the same addresses.

## Boot sequence

1. First stage (built 10:43:06) offers a prompt for one second. The key is `slp`.
2. It checks RSA signatures on the second stage and the firmware. On failure it stops in recovery mode.
3. It runs `jmpaddr 0x9f030000`, which writes 0x5a9e8116 to 0xbd000000 and resets the chip.
   Early start-up code sees that value and jumps to the second stage. The address you type is ignored.
4. Second stage (built 10:52:01) runs `bootm 0x9f040000`. I found no signature check in it, and its
   `bootm` always reads from that address.

Typing `jmpaddr 0x9f030000` at the prompt therefore starts unsigned firmware without any patch.

## Firmware header

`bootm` does not take standard uImage files. The header is 0x200 bytes, followed by an LZMA kernel
with a known size (lc=1, lp=2, pb=2). All fields are big-endian.

| Field | Second stage | First stage |
|---|---|---|
| load address | 0x18 | 0x48 |
| entry point | 0x1c | 0x4c |
| compressed length | 0x5c | 0x68 |

These overlap only vendor, version and checksum fields of the usual TP-Link v1 header, which
Linux's `tplink,firmware` parser ignores. One image can therefore satisfy both U-Boot stages and Linux.

That parser drops **all** partitions when it finds the stock header. This is why the rescue image
uses a device tree without it.

## The bootloader patch

The first stage unpacks itself to 0x80010000. The patch redirects the cache-flush call at 0xaf8 to a
five-instruction hook in unused vector slots at 0x100. The hook changes the instruction at
0x80015d20 from a call to the signature check into `li v0,0`, then continues to the cache flush.

#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Minimal read-only TFTP server: one file, one client, then a time limit.

usage: serve_tftp.py FILE BIND_IP CLIENT_IP [MINUTES]
The file is served as "wdr7400.bin". Port 69 may need administrator rights.
"""
import socket, struct, sys, time

if len(sys.argv) < 4:
    sys.exit(__doc__)
data = open(sys.argv[1], 'rb').read()
bind, client = sys.argv[2:4]
minutes = float(sys.argv[4]) if len(sys.argv) > 4 else 30
PORT, NAME = 69, b'wdr7400.bin'

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind((bind, PORT))
s.settimeout(1)
print('serving %d bytes on %s to %s for %g minutes' % (len(data), bind, client, minutes), flush=True)
end = time.time() + minutes * 60
while time.time() < end:
    try:
        pkt, peer = s.recvfrom(2048)
    except (socket.timeout, ConnectionResetError):
        continue
    if peer[0] != client or pkt[:2] != b'\0\1' or pkt[2:].split(b'\0')[0].lstrip(b'/') != NAME:
        print('refused', peer, flush=True)
        continue
    print('request from', peer, flush=True)
    t = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    t.bind((bind, 0))
    t.settimeout(1)
    done = True
    for n in range(1, len(data) // 512 + 2):
        out = struct.pack('>HH', 3, n & 0xffff) + data[(n - 1) * 512:n * 512]
        for _ in range(8):
            t.sendto(out, peer)
            acked, limit = False, time.time() + 1
            while time.time() < limit:
                try:
                    a, p = t.recvfrom(2048)
                except (socket.timeout, ConnectionResetError):
                    break
                if p == peer and a[:4] == struct.pack('>HH', 4, n & 0xffff):
                    acked = True
                    break
            if acked:
                break
        else:
            done = False
            break
    t.close()
    print('complete' if done else 'gave up at block %d' % n, flush=True)

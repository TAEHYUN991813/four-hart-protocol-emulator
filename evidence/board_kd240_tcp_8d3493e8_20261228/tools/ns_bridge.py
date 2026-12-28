# 이름공간 안에서 tap 과 랜 카드 AF_PACKET 소켓(물려받은 번호) 사이로 프레임을 옮기는 다리: 시드로 정한 프레임을 양방향에서 버릴 수 있음
"""usage: ns_bridge.py <tap> <out dir> [--drop-seed S --drop-to-chip P --drop-from-chip P] [--blackhole-s S] (RAW_FD in the environment)
Frames the card received (not PACKET_OUTGOING) go to the tap; frames the tap's kernel sends go out of the card.
Stops when <out>/STOP exists. Writes <out>/bridge_wall.txt (time, direction, length, first 54 bytes) and bridge.json."""
import argparse
import fcntl
import json
import os
import random
import select
import socket
import struct
import time

a = argparse.ArgumentParser(); a.add_argument("tap"); a.add_argument("out")
a.add_argument("--drop-seed", type=int, default=1); a.add_argument("--drop-to-chip", type=float, default=0); a.add_argument("--drop-from-chip", type=float, default=0)
a.add_argument("--blackhole-s", type=float, default=0)   # rto: after the chip's first TCP payload, drop every frame to the chip this long
o = a.parse_args()
raw = socket.socket(fileno=int(os.environ["RAW_FD"]))
tap = os.open("/dev/net/tun", os.O_RDWR)
fcntl.ioctl(tap, 0x400454CA, struct.pack("16sH", o.tap.encode(), 0x0002 | 0x1000))
bh_until = None


def tcp_payload(f):
    if len(f) < 54 or f[12:14] != b"\x08\x00" or f[23] != 6:
        return 0
    ihl = (f[14] & 15) * 4; tot = int.from_bytes(f[16:18], "big"); doff = (f[14 + ihl + 12] >> 4) * 4
    return tot - ihl - doff


rng = random.Random(o.drop_seed); st = {"blackholed": 0, "to_chip": 0, "from_chip": 0, "dropped_to_chip": 0, "dropped_from_chip": 0, "outgoing_seen": 0}
log = open(os.path.join(o.out, "bridge_wall.txt"), "w"); stop = os.path.join(o.out, "STOP")
open(os.path.join(o.out, "BRIDGE_READY"), "w").write("%.3f\n" % time.time())
while not os.path.exists(stop):
    r, _, _ = select.select([raw, tap], [], [], 0.5)
    if raw in r:
        f, addr = raw.recvfrom(4096)
        if addr[2] == socket.PACKET_OUTGOING:
            st["outgoing_seen"] += 1
        elif o.drop_from_chip and rng.random() < o.drop_from_chip:
            st["dropped_from_chip"] += 1; log.write("%.6f from_chip DROP %d %s\n" % (time.time(), len(f), f[:54].hex()))
        else:
            if o.blackhole_s and bh_until is None and tcp_payload(f) > 0:
                bh_until = time.time() + o.blackhole_s; log.write("%.6f BLACKHOLE to_chip for %.1f s\n" % (time.time(), o.blackhole_s))
            os.write(tap, f); st["from_chip"] += 1; log.write("%.6f from_chip %d %s\n" % (time.time(), len(f), f[:54].hex()))
    if tap in r:
        f = os.read(tap, 4096)
        if bh_until is not None and time.time() < bh_until:
            st["blackholed"] += 1; log.write("%.6f to_chip BLACKHOLE %d %s\n" % (time.time(), len(f), f[:54].hex()))
        elif o.drop_to_chip and rng.random() < o.drop_to_chip:
            st["dropped_to_chip"] += 1; log.write("%.6f to_chip DROP %d %s\n" % (time.time(), len(f), f[:54].hex()))
        else:
            raw.send(f); st["to_chip"] += 1; log.write("%.6f to_chip %d %s\n" % (time.time(), len(f), f[:54].hex()))
log.close(); json.dump(st, open(os.path.join(o.out, "bridge.json"), "w")); print("BRIDGE_END", st)

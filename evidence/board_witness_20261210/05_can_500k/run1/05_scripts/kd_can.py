# KD240 can0 에서 칩 CAN 노드 상대로 프레임을 받아 찍고 정해진 시각에 프레임을 보내는 시험 스크립트(can-utils 없이 SocketCAN)
"""Run on the KD240 after `ip link set can0 type can bitrate 125000; ip link set can0 up`.

    python3 kd_can.py <secs> [T:ID:HEX ...]   send ID:HEX at T seconds, print every frame
"""
import socket
import struct
import sys
import time

EFF = 0x80000000


def main():
    secs = float(sys.argv[1])
    plan = []
    for a in sys.argv[2:]:
        t, ident, data = a.split(":")
        ident = int(ident, 16)
        plan.append((float(t), ident | (EFF if ident > 0x7FF else 0), bytes.fromhex(data)))
    s = socket.socket(socket.PF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    s.bind(("can0",))
    s.settimeout(0.002)
    t0 = time.time()
    n = 0
    while time.time() - t0 < secs:
        now = time.time() - t0
        while plan and plan[0][0] <= now:
            _, cid, data = plan.pop(0)
            s.send(struct.pack("=IB3x8s", cid, len(data), data.ljust(8, b"\0")))
            print("%8.3f TX id=0x%X data=%s" % (now, cid & 0x1FFFFFFF, data.hex()), flush=True)
        try:
            fr = s.recv(16)
        except socket.timeout:
            continue
        cid, dlc, data = struct.unpack("=IB3x8s", fr)
        n += 1
        print("%8.3f RX %s id=0x%X dlc=%d data=%s" % (time.time() - t0, "ext" if cid & EFF else "std",
                                                     cid & 0x1FFFFFFF, dlc, data[:dlc].hex()), flush=True)
    print("RESULT rx=%d" % n, flush=True)


main()

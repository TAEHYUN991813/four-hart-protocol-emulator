#!/usr/bin/env python3
# ZCU104 보드 쪽: 칩에 can_gen.pe 를 올려 preset 9 로 PS CAN0 와 두 노드 버스를 만들고, Linux xilinx_can(SocketCAN, python AF_CAN)으로 양방향·표준/확장 ID 프레임을 주고받아 칩 기록과 오류 계수를 남기는 스크립트(ps_hosts CAN 시험)
"""Run on the ZCU104 as root through zcu_exec_y03.sh mmio ps_hosts ..., next to pe_demo.py and pehost/.

  python3 ps_can_board.py up <images.json> <chip kbit/s> [stopped]   load can_gen.pe with the bit timing of that
                                                                     rate, run both harts (or keep them stopped:
                                                                     control C2), preset 9
  python3 ps_can_board.py link <kbit/s>          ip link set can0 type can bitrate <rate> sample-point 0.75
                                                 restart-ms 100, then up (overlay ps_can0 applied)
  python3 ps_can_board.py test <n> <out prefix>  n frames each way, alternating standard and extended IDs:
                                                 chip -> PS (host FIFO request; the socket receives it; chip
                                                 record status 0x81) and PS -> chip (socket send; chip record
                                                 0x01); then the counters of `ip -details -statistics link`
  python3 ps_can_board.py send1 <out prefix>     control C2: one PS frame with nobody to ACK; counters after 1 s
  python3 ps_can_board.py down                   ip link set can0 down, preset 0, chip stopped
  python3 ps_can_board.py selftest               parse_link() on a real `ip -details link` sample (KD240, 12-08)
frame_fields, bits_to_int, request and record_bits are copied from test/test_can_gen.py of
01_DESIGN_REPO d5b7c23a (no change); settings() is computed on the PC into the images file.
"""
import json
import os
import random
import socket
import struct
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
REC_LEN, REC_ADDR = 18, 0x40
CAN_EFF_FLAG = 0x80000000


def frame_fields(ident, data=(), ide=0, rtr=0, dlc=None):
    dlc = len(data) if dlc is None else dlc
    bits = [0]
    if ide:
        base, ext = ident >> 18, ident & 0x3FFFF
        bits += [(base >> (10 - i)) & 1 for i in range(11)] + [1, 1]
        bits += [(ext >> (17 - i)) & 1 for i in range(18)] + [rtr, 0, 0]
    else:
        bits += [(ident >> (10 - i)) & 1 for i in range(11)] + [rtr, 0, 0]
    bits += [(dlc >> (3 - i)) & 1 for i in range(4)]
    if not rtr:
        for byte in list(data)[:min(dlc, 8)]:
            bits += [(byte >> (7 - i)) & 1 for i in range(8)]
    return bits


def bits_to_int(bits):
    v = 0
    for b in bits:
        v = (v << 1) | b
    return v


def request(ident, data=(), ide=0, rtr=0, dlc=None):
    bits = frame_fields(ident, data, ide, rtr, dlc)
    bits += [0] * (-len(bits) % 8)
    body = [bits_to_int(bits[i:i + 8]) for i in range(0, len(bits), 8)]
    return [len(body)] + body


def record_bits(rec):
    end, left, status = rec[0], rec[1], rec[2]
    full = end - REC_ADDR - 3
    bits = []
    for b in rec[3:3 + full]:
        bits += [(b >> (7 - i)) & 1 for i in range(8)]
    if full < 15 and left < 8:
        last, k = rec[3 + full], 8 - left
        bits += [(last >> (k - 1 - i)) & 1 for i in range(k)]
    return status, bits


def frames(n, seed=1):
    r = random.Random(seed)
    out = []
    for i in range(n):
        ide = i % 2
        ident = r.randrange(1 << 29) if ide else r.randrange(1 << 11)
        out.append((ident, ide, [r.randrange(256) for _ in range(r.randrange(9))]))
    return out


def sh(cmd):
    return subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True).stdout


def parse_link(t):
    """CAN state, berr-counter tx, rx and bitrate from `ip -details link show can0`. The CAN state is the
    one after 'can' (the first line's 'state UP' is the interface's)."""
    import re
    st = re.search(r"\bcan (?:<\S*> )?state (\S+)", t)
    be = re.search(r"berr-counter tx (\d+) rx (\d+)", t)
    br = re.search(r"\bbitrate (\d+)", t)
    return (st.group(1) if st else "?", be.group(1) if be else "?", be.group(2) if be else "?", int(br.group(1)) if br else 0)


SAMPLE = """3: can0: <NOARP,UP,LOWER_UP,ECHO> mtu 16 qdisc pfifo_fast state UP mode DEFAULT group default qlen 10
    link/can  promiscuity 0 minmtu 0 maxmtu 0 
    can state ERROR-ACTIVE (berr-counter tx 0 rx 2) restart-ms 100 
	  bitrate 250000 sample-point 0.800"""   # verbatim, 40_BOARD_EVIDENCE_20261119/caninj_45bdd3f5_20261208_1505/03_logs/kd240_flip_data.txt 1-4


def counters():
    t = sh("ip -details -statistics link show can0")
    st, tx, rx, _ = parse_link(t)
    return "state %s berr tx %s rx %s" % (st, tx, rx), t


def chip():
    from pe_demo import open_chip
    return open_chip(release=False)


def sock():
    s = socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    s.bind(("can0",))
    s.settimeout(1.0)
    return s


def main(a):
    mode = a[0]
    if mode == "up":
        from pe_demo import open_chip
        imgs = json.load(open(a[1]))
        img, rate = imgs["can_gen"], int(a[2])
        c = open_chip()
        c.p.route_can(False); c.p.usb_detach(False); c.p.spi_out(False); c.p.spi_slave(False); c.p.uio_drive(0, 0)
        c.load(img["words"], img["hart1"], {0: imgs["settings"][str(rate)]}, 0)
        if len(a) < 4:
            c.run(3)                                   # both harts (CTRL = 3, docs/can.md)
        c.p.preset(9)
        print("PS_CAN_UP can_gen %d words, chip bit timing %d kbit/s, harts %s, preset 9" % (len(img["words"]), rate, "stopped" if len(a) > 3 else "3"))
    elif mode == "link":
        r = int(a[1]) * 1000
        t = sh("ip link set can0 down; ip link set can0 type can bitrate %d sample-point 0.75 restart-ms 100 && ip link set can0 up; ip -details link show can0" % r)
        print(t)
        st, tx, rx, br = parse_link(t)
        ok = st == "ERROR-ACTIVE" and br > 0 and abs(br - r) <= 0.005 * r
        print("PS_CAN_LINK %s state %s bitrate %d (asked %d, %+.3f %%) berr tx %s rx %s" % ("OK" if ok else "BAD", st, br, r, (br - r) * 100.0 / r, tx, rx))
    elif mode == "selftest":
        got = parse_link(SAMPLE)
        ok = got == ("ERROR-ACTIVE", "0", "2", 250000)
        print("PS_CAN_SELFTEST %s %s" % ("PASS" if ok else "FAIL", got))
        return 0 if ok else 1
    elif mode == "test":
        n, pre = int(a[1]), a[2]
        c, s = chip(), sock()
        out, ok = [], 0
        for k, (ident, ide, data) in enumerate(frames(n, 1)):          # chip -> PS
            got, st, bits = None, -1, []
            try:
                c.fifo_write(request(ident, data, ide))
                fr = s.recv(16)
                cid, dlc = struct.unpack("<IB", fr[:5])
                got = (cid & 0x1FFFFFFF, 1 if cid & CAN_EFF_FLAG else 0, list(fr[8:8 + dlc]))
            except Exception:                              # timeout, HostTimeout, bus errors: the frame is BAD
                pass
            try:
                st, bits = record_bits(c.fifo_read(REC_LEN, polls=500))
            except Exception:
                pass
            good = got == (ident, ide, data) and st == 0x81 and bits[:len(frame_fields(ident, data, ide))] == frame_fields(ident, data, ide)
            ok += good
            out.append("CAN_TX %02d id %08x ide %d dlc %d -> PS %s, chip status %s %s" % (k, ident, ide, len(data), "got" if got else "NOTHING", "0x%02x" % st if st >= 0 else "none", "OK" if good else "BAD"))
        for k, (ident, ide, data) in enumerate(frames(n, 2)):          # PS -> chip
            cid = ident | (CAN_EFF_FLAG if ide else 0)
            st, bits = -1, []
            try:
                s.send(struct.pack("<IB3x8s", cid, len(data), bytes(data)))
                st, bits = record_bits(c.fifo_read(REC_LEN, polls=500))
            except Exception:
                pass
            good = st == 0x01 and bits[:len(frame_fields(ident, data, ide))] == frame_fields(ident, data, ide)
            ok += good
            out.append("CAN_RX %02d id %08x ide %d dlc %d -> chip status %s %s" % (k, ident, ide, len(data), "0x%02x" % st if st >= 0 else "none", "OK" if good else "BAD"))
        line, full = counters()
        out.append("CAN_SUMMARY %d/%d frames right; %s" % (ok, 2 * n, line))
        open(pre + ".txt", "a").write("\n".join(out) + "\n")
        open(pre + "_link.txt", "a").write(full)
        print("\n".join(out[-3:]))
    elif mode == "send1":
        pre = a[1]
        s = sock()
        before, _ = counters()
        try:
            s.send(struct.pack("<IB3x8s", 0x123, 2, b"\x55\xaa"))
        except OSError as e:
            pass
        time.sleep(1.0)
        after, full = counters()
        line = "CAN_NOACK one PS frame with the chip stopped: before %s; after 1 s %s" % (before, after)
        open(pre + ".txt", "a").write(line + "\n")
        open(pre + "_link.txt", "a").write(full)
        print(line)
    elif mode == "down":
        print(sh("ip link set can0 down"))
        c = chip()
        c.p.preset(0)
        c.stop()
        print("PS_CAN_DOWN")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

# ZCU104 PS 에서 spwloop 비트(preset 7)의 칩 spw_pb.pe 와 SpaceWire Light 상대로 tb_spwloop.sv 의 L1/C1/F1/E1/E1b 를 같은 순서로 돌리고 같은 꼴의 결과 줄을 찍는 보드 시험
"""usage: sudo env PE_PRESET=7 python3 -B spwloop_board.py <image.mem> <words> <hart1> <test 0|1|2|3>

The order of tb_spwloop.sv (SPWLOOP_TB_20261127) with the board's own means:
  boot: SPI 01 00, 10 00 + words, 02 hart1, 01 04, 12 00 MODE RUNL, 01 03 (MODE 1, RUNL 0)
  L1: chip STATE 5 and the peer running (PSTAT), polled
  TEST 0: C1 (8 packets, 1..64 bytes, EOP; random.Random(1127))
  TEST 1: F1 (peer rx hold, one 200-byte packet, release)
  TEST 2: E1 (arm E1: D inverted 100 ns, 6 us after the next character, 16 x 0x55 + EOP), then C1
  TEST 3: E1b (arm E1b: D and S inverted for the D2 cell of a 0x00 character, 16 x 0x00 + EOP), then C1
  TEST 4: figure run only (2026-11-28, director): C1 repeated for 40 s, so an immediate ILA capture
          meets data characters; prints one C1 line per 100 rounds and a total, not a judgement
Board differences from the simulation are in ../BOARD_DIFFERENCES_spwloop.md (written before any run).
"""
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pe_demo import open_chip  # noqa: E402

PCTRL, PTX, PRX, PSTAT, PERR = 0x20, 0x24, 0x28, 0x2C, 0x30
AUTO, START, DIS, PRST, HOLD = 1, 2, 4, 8, 16
ARM_E1, ARM_E1B = 0x100, 0x200


def main(mem, nwords, hart1, test):
    words = [int(l, 16) for l in open(mem).read().split()][:nwords]
    chip = open_chip()
    io = chip.p.io
    io.wr(PCTRL, PRST)                      # peer reset, counters cleared
    time.sleep(0.01)
    io.wr(PCTRL, AUTO)                      # peer AutoStart (as tb: p_auto 1, p_start 0)
    while io.rd(PRX) & 0x200:               # drain anything left
        pass

    def x(b):
        return chip.xfer(b)

    def state():
        r = x([0x13, 0x02] + [0] * 10)
        return {"state": r[2], "nerr": r[9], "lerr": r[10], "npkt": r[11]}

    def peer():
        s = io.rd(PSTAT)
        e = io.rd(PERR)
        return {"run": (s >> 2) & 1, "conn": (s >> 1) & 1, "started": s & 1, "inj": (s >> 8) & 0xFF,
                "par": e & 0xFF, "disc": (e >> 8) & 0xFF, "esc": (e >> 16) & 0xFF, "cred": (e >> 24) & 0xFF}

    def send(d, flag):
        while io.rd(PTX) & 1:
            pass
        io.wr(PTX, (flag << 8) | (d & 0xFF))

    got, ends = [], [0]

    def drain():
        while True:
            v = io.rd(PRX)
            if not v & 0x200:
                return
            if v & 0x100:
                got.append(0xEE if v & 1 else 0xE0)
                ends[0] += 1
            else:
                got.append(v & 0xFF)

    x([0x01, 0x00])
    data = [0x10, 0x00]
    for w in words:
        data += [(w >> 8) & 0xFF, w & 0xFF]
    x(data)
    x([0x02, hart1 >> 8, hart1 & 0xFF] if hart1 > 255 else [0x02, hart1])
    x([0x01, 0x04])
    x([0x12, 0x00, 1, 0])
    x([0x01, 0x03])
    t_boot = time.time()
    print("TBINFO boot done (%d words, hart1 %d, image %s)" % (len(words), hart1, mem))

    t_run = None
    while time.time() - t_boot < 2.0:
        st, p = state(), peer()
        if st["state"] == 5 and p["run"]:
            t_run = time.time()
            break
    if t_run is None:
        st, p = state(), peer()
        print("TBRESULT L1 FAIL chip state %d peer started %d connecting %d running %d" % (st["state"], p["started"], p["conn"], p["run"]))
        return
    print("TBRESULT L1 RUN chip and peer in Run %.1f ms after boot (polled)" % ((t_run - t_boot) * 1e3))

    def c1(npkt=8, seed=1127):
        rnd = random.Random(seed)
        sent = []
        del got[:]
        ends[0] = 0
        for _ in range(npkt):
            n = rnd.randint(1, 64)
            for _ in range(n):
                d = rnd.randrange(256)
                sent.append(d)
                send(d, 0)
            sent.append(0xE0)
            send(0, 1)
            drain()
        t0 = time.time()
        while ends[0] < npkt and time.time() - t0 < 2.0:
            drain()
        time.sleep(0.01)
        drain()
        st, p = state(), peer()
        bad = int(len(got) != len(sent)) + sum(1 for a, b in zip(sent, got) if a != b)
        print("TBRESULT C1 %s sent %d got %d chars, mismatches %d, ends %d of %d; chip state %d nerr %d lerr %02x npkt %d; peer errors par %d disc %d esc %d cred %d"
              % ("MATCH" if bad == 0 and ends[0] == npkt else "DIFF", len(sent), len(got), bad, ends[0], npkt,
                 st["state"], st["nerr"], st["lerr"], st["npkt"], p["par"], p["disc"], p["esc"], p["cred"]))

    def wait_rerun(nerr0):
        t0 = time.time()
        while time.time() - t0 < 2.0:
            st, p = state(), peer()
            if st["nerr"] > nerr0 and st["state"] == 5 and p["run"]:
                break
        return state(), peer()

    if test == 0:
        c1()
    elif test == 4:
        t0, k = time.time(), 0
        while time.time() - t0 < 40.0:
            k += 1
            if k % 100 == 1:
                c1(seed=1127 + k)
            else:
                rnd = random.Random(1127 + k)
                for _ in range(8):
                    for _ in range(rnd.randint(1, 64)):
                        send(rnd.randrange(256), 0)
                    send(0, 1)
                    drain()
        drain()
        st = state()
        print("TBINFO TEST 4 (figure run): %d rounds of 8 packets in 40 s; chip state %d nerr %d npkt %d" % (k, st["state"], st["nerr"], st["npkt"]))
    elif test == 1:
        io.wr(PCTRL, AUTO | HOLD)
        sent = []
        for j in range(200):
            d = (7 * j + 3) & 0xFF
            sent.append(d)
            send(d, 0)
        sent.append(0xE0)
        send(0, 1)
        time.sleep(0.4)
        drain()
        g_hold = len(got)
        st, p = state(), peer()
        print("TBINFO F1 held: peer FIFO 64 chars, received while held (read count) %d" % g_hold)
        print("TBRESULT F1a %s chip state %d nerr %d lerr %02x; peer running %d cred errors %d par %d"
              % ("HELD_OK" if st["state"] == 5 and st["nerr"] == 0 and p["run"] and p["cred"] == 0 else "DIFF",
                 st["state"], st["nerr"], st["lerr"], p["run"], p["cred"], p["par"]))
        io.wr(PCTRL, AUTO)
        t0 = time.time()
        while ends[0] < 1 and time.time() - t0 < 2.0:
            drain()
        time.sleep(0.01)
        drain()
        st, p = state(), peer()
        bad = int(len(got) != len(sent)) + sum(1 for a, b in zip(sent, got) if a != b)
        print("TBRESULT F1b %s after release got %d of %d chars, mismatches %d; chip state %d nerr %d lerr %02x; peer cred errors %d"
              % ("MATCH" if bad == 0 and ends[0] == 1 and st["nerr"] == 0 and p["cred"] == 0 else "DIFF",
                 len(got), len(sent), bad, st["state"], st["nerr"], st["lerr"], p["cred"]))
    elif test in (2, 3):
        nerr0 = state()["nerr"]
        inj0 = peer()["inj"]
        io.wr(PCTRL, AUTO | (ARM_E1 if test == 2 else ARM_E1B))
        b = 0x55 if test == 2 else 0x00
        for _ in range(16):
            send(b, 0)
        send(0, 1)
        st, p = wait_rerun(nerr0)
        drain()
        tag = "E1 " if test == 2 else "E1b"
        ok = st["nerr"] == nerr0 + 1 and st["lerr"] == 0x20 and st["state"] == 5 and p["run"]
        print("TBRESULT %s %s chip nerr %d -> %d lerr %02x state %d; peer running %d; injections %d; peer errors par %d disc %d esc %d cred %d (recorded, not judged)"
              % (tag, "PARITY_SEEN_RELINKED" if ok else "DIFF", nerr0, st["nerr"], st["lerr"], st["state"], p["run"],
                 p["inj"] - inj0, p["par"], p["disc"], p["esc"], p["cred"]))
        c1()
    io.wr(PCTRL, PRST)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))

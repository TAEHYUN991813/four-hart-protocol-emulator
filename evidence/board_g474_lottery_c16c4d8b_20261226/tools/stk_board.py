# ZCU104 보드 쪽: images_stk.json 의 SeaTalk 1 칩 프로그램(seatalk1.pe 또는 결함 사본, 코어 0 hart 0)을 올리고, send 키는 시드의 datagram 을 SEND 명령으로 하나씩 내보내고 listen 키는 LISTEN 명령으로 받은 datagram 을 시드와 견주어 적는 스크립트
# usage (board, from the folder of pe_demo.py): python3 -B stk_board.py <images.json> <key> <seconds> mode=<send|listen> seed=<hex> n=<datagrams> [delay=<s>]
# Lines: READY, then send: STK_SENT n= answered= coll= e1= other= first_other=, or listen: STK_HEARD n= right= wrong= first_wrong=
#   a0= extra= junk= fnv=<FNV-1a 32 over the reported characters, byte then command bit> and STK_WRONG <k> <hex> for the first 5 wrong ones; then STATUS, LATE, END. No verdict.
# Datagram k of a seed: as g474_stk_unit.c gen(): x = xorshift32 of the last x; L = 3 + (x & 15); D1 = x >> 8 & 0xFF;
# D2 = (x >> 16 & 0xF0) | (L - 3); D3.. = the low byte of each next x. SEND waits for 11 + W idle bit times, W = k % 4.
import json, os, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))[sys.argv[2]]
limit = float(sys.argv[3])
opt = dict(a.split("=", 1) for a in sys.argv[4:])
mode, seed, n, delay = opt.get("mode", "send"), int(opt.get("seed", "5ea7a1c0"), 16), int(opt.get("n", "200")), float(opt.get("delay", "3"))


def datagrams(seed, n):
    x, out = seed, []
    for _ in range(n):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        L = 3 + (x & 15)
        d = [(x >> 8) & 0xFF, ((x >> 16) & 0xF0) | (L - 3)]
        for _ in range(L - 2):
            x ^= (x << 13) & 0xFFFFFFFF
            x ^= x >> 17
            x ^= (x << 5) & 0xFFFFFFFF
            d.append(x & 0xFF)
        out.append(d)
    return out


dg = datagrams(seed, n)
c0 = img["core0"]
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
say = lambda s: print("%.3f %s" % (time.time(), s), flush=True)
hexs = lambda b: "".join("%02x" % x for x in b)
chip = open_chip()
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    chip.load(c0["words"], c0["hart1"], {}, c0["harts"], 0)
    chip.p.spi_slave(True)          # PADS bit 18: P0 on S0
    if mode == "listen":
        chip.fifo_write([3, n & 0xFF])
    with open(ready, "w") as f:
        f.write("%.3f %s %d words\n" % (time.time(), sys.argv[2], len(c0["words"])))
    say("READY %s %d words, mode %s seed %08x n %d" % (sys.argv[2], len(c0["words"]), mode, seed, n))
    t0 = time.time()
    if mode == "send":
        while time.time() - t0 < delay and not os.path.exists(end):
            time.sleep(0.1)
        ans, coll, e1, other, first_other = 0, 0, 0, 0, -1
        for k, d in enumerate(dg):
            if time.time() - t0 > limit or os.path.exists(end):
                break
            chip.fifo_write([2, k % 4, len(d)] + d)
            r = chip.fifo_read(2, polls=5000, gap=200)
            if r[0] == 0xA0:
                ans += 1
                coll += r[1]
            else:
                e1 += r[0] == 0xE1
                other += r[0] != 0xE1
                if first_other < 0:
                    first_other = k
                    say("STK_ANSWER %d %s" % (k, hexs(r)))
        say("STK_SENT n=%d answered=%d coll=%d e1=%d other=%d first_other=%d" % (len(dg), ans, coll, e1, other, first_other))
    else:
        buf, rep, a0 = [], [], 0
        while time.time() - t0 < limit and not os.path.exists(end) and not a0:
            buf += chip.fifo_drain()
            while buf:
                if buf[0] == 0xA0:
                    a0, buf = 1, buf[1:]
                    break
                if buf[0] != 0xA1:
                    rep.append(("junk", buf[:1]))
                    buf = buf[1:]
                    continue
                if len(buf) < 2 or len(buf) < 2 + buf[1]:
                    break
                rep.append(("dg", buf[2:2 + buf[1]]))
                buf = buf[2 + buf[1]:]
            time.sleep(0.002)
        heard = [r for t, r in rep if t == "dg"]
        right = sum(1 for k, r in enumerate(heard) if k < len(dg) and list(r) == dg[k])
        wrong = [k for k, r in enumerate(heard) if k >= len(dg) or list(r) != dg[k]]
        fnv = 2166136261
        for r in heard:
            for j, v in enumerate(r):
                fnv = ((fnv ^ v) * 16777619) & 0xFFFFFFFF
                fnv = ((fnv ^ (0 if j else 1)) * 16777619) & 0xFFFFFFFF
        say("STK_HEARD n=%d right=%d wrong=%d first_wrong=%d a0=%d extra=%d junk=%d fnv=0x%08X" % (
            len(heard), right, len(wrong), wrong[0] if wrong else -1, a0, max(len(heard) - len(dg), 0), len(rep) - len(heard), fnv))
        for k in wrong[:5]:
            say("STK_WRONG %d %s want %s" % (k, hexs(heard[k]), hexs(dg[k]) if k < len(dg) else "-"))
    while time.time() - t0 < limit and not os.path.exists(end):
        time.sleep(0.1)
    chip.p.spi_slave(False)
    chip.stop()
    say("STATUS %s" % hexs(chip.status_raw(16)))
    say("LATE %d %d" % chip.late(0))
    say("END after %.1f s (%s)" % (time.time() - t0, "END file" if os.path.exists(end) else "time limit"))
finally:
    try:
        chip.p.spi_slave(False)
    finally:
        chip.stop()

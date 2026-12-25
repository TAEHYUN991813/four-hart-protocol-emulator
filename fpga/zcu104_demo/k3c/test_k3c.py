# K3c: 반응형 최속 펌웨어와 예측 발사 펌웨어를 같은 G474 꼴 master 모델로 SCK 속도와 발사 offset 별로 돌려 통과 여부를 적는 cocotb 시험
"""K3c: does the launcher pass where a reactive reply fails? Simulation of the board run.

Bench, master model and judged read as ../pel_sweep/test_pel_sweep_g474.py (G6): the chip
bench test/tb.v, pins P0 MOSI, P1 MISO, P2 SCK, P3 CS; a mode 0 master whose SCK is not
locked to the chip clock, MISO read SETUP_NS before each SCK rise; per case a load, one
5-byte read to lock the launcher, a pause, the judged read `80 00 00 00 00` that must
return A5 5A C3 3C.

The plan comes from K3C_PLAN, a file of lines `<image> <half period in clocks> <offsets>`
(offsets `a:b:s` or a single number; the reactive image ignores its offset). Each case
prints one line
  K3C <image> H <half period> off <off>: <class> <5 bytes read>
with class pass, early, late or mixed (test_pel_sweep_g474.classify) or other.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, First
from cocotb.utils import get_sim_time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pel_sweep"))
import test_pel_sweep_g474 as g6  # noqa: E402

CLK_PS = 20000


def plan():
    out = []
    for line in open(os.environ["K3C_PLAN"]):
        f = line.split()
        if not f or f[0].startswith("#"):
            continue
        img, h, offs = f[0], float(f[1]), f[2]
        if ":" in offs:
            a, b, s = (int(x) for x in offs.split(":"))
            offs = list(range(a, b + 1, s))
        else:
            offs = [int(offs)]
        out += [(img, h, o) for o in offs]
    return out


def classify(got):
    c = g6.classify(got)
    return c


@cocotb.test(timeout_time=100000, timeout_unit="ms")
async def test_k3c(dut):
    b = g6.Bench(dut)
    await b.start()
    b.drive(g6.CS, 1)
    b.drive(g6.SCK, 0)
    b.drive(g6.MOSI, 0)
    texts = {}
    for img, h, off in plan():
        if img not in texts:
            texts[img] = open(os.path.join(HERE, "k3c_%s.pe" % img), encoding="utf8").read()
        hp = round(h * CLK_PS)
        ev = []                                 # (time ps, SCK, MISO) at every change of either

        async def watch():
            while True:
                await First(Edge(b.line(g6.SCK)), Edge(b.line(g6.MISO)))
                ev.append((get_sim_time("ps"), b.level(g6.SCK), b.level(g6.MISO)))
        w = cocotb.start_soon(watch())
        got = await g6.one(dut, b, texts[img], off, hp)
        w.cancel()
        # the judged read is the last 40 SCK periods: each MISO change there against the SCK
        # fall before it (a reactive reply: its latency; a launch: period + off when off < 0)
        falls = [i for i in range(1, len(ev)) if ev[i - 1][1] == 1 and ev[i][1] == 0]
        start = falls[-40] if len(falls) >= 40 else 0
        dly, last = [], None
        for i in range(start, len(ev)):
            if i in falls:
                last = ev[i][0]
            if i and ev[i][2] != ev[i - 1][2] and last is not None:
                dly.append((ev[i][0] - last) / CLK_PS)
        dtxt = "fall->MISO %.1f..%.1f clocks" % (min(dly), max(dly)) if dly else "fall->MISO none"
        dut._log.info("K3C %s H %.2f off %+d: %s %s; %s" % (img, h, off, classify(got),
                                                        " ".join("%02x" % x for x in got), dtxt))

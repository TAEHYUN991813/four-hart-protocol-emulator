# clkfollow 보드 시험을 칩 RTL 에서 미리 돌려, G474 와 같은 형식의 VCP 원문(비동기 기준, 임의 위상, 16 bit capture 모형)을 만드는 cocotb 시험
"""Board sequence of board_clkfollow_20261225 on the RTL (r5 tree, src 8c316b21 = the bit's src).

One test, the images loaded one after another as on the board (chip/images_board_clkfollow.json):
  cf_echo: 'P' bursts at ECHO_SIM ticks           (wiring step)
  cf_cal : one 'C' with CAL_SIM_EDGES edges        (the board takes 64; the simulation takes 8)
  cf_main: 'P' bursts at MAIN_SIM ticks in one load (the board order: neighbours far apart, so every
           burst after the first restarts the estimator through the gap and re-init path)
  cf_ctl : 'P' bursts at CTL_SIM ticks in one load
The G474 is modelled, not simulated: its timer tick is 1/144 MHz made 37 ppm slow (so the ratio of
the two clocks is not the nominal one and the period in chip clocks is not known in advance), each
burst starts at a random phase against the chip clock (random.Random(SEED)), reference edge n
reaches P2 D_IN_PS after 2 + (n - 1) p ticks of TIM2, and a P1 edge is captured as
floor((t + D_OUT_PS - t_tim3) / tick) + CAP_LAG ticks, mod 65536 (TIM3 starts TIM3_LAG ticks after
TIM2). Between bursts the bench waits as long as the G474's capture window, (65 + 70) p + 100000
ticks, so the reference pauses more than 32768 clocks as on the board (pe_pel.v tsl saturates).
Output: the VCP text in the format of main_clkfollow.c to $CF_SIM_VCP (judge it with
judge_board_clkfollow.py --sim), plus one TRUE line per burst with the residuals in exact chip
clocks (no capture quantization) for the prediction table.
"""
import json
import math
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from test import CLK_PS, Bench  # noqa: E402

CF = os.environ["CF_DIR"]
sys.path.insert(0, CF)
import cf_common as cc  # noqa: E402

SEED = 20261225
TICK_PS = 1e12 / cc.TIM_HZ * (1 + 37e-6)
D_IN_PS, D_OUT_PS = 2000, 2500
TIM3_LAG, CAP_LAG = 2, 2
ECHO_SIM = [300, 1000]
CAL_SIM_EDGES = 8
MAIN_SIM = [107, 1144, 235, 1700, 519, 10079]
CTL_SIM = [235, 1144, 632]
REF, OUT = 2, 1
if os.environ.get("CF_QUICK"):   # smoke run of the bench itself (not the prediction)
    ECHO_SIM, CAL_SIM_EDGES, MAIN_SIM, CTL_SIM = [300], 3, [107, 235], [235]
TEXTS = {"cf_echo": "cf_echo.pe", "cf_cal": "cf_cal.pe", "cf_main": "clkfollow_tx_board.pe",
         "cf_ctl": "clkfollow_tx_board_ctl.pe"}


class EdgeLog:
    def __init__(self, line):
        self.events = []
        self.task = cocotb.start_soon(self._run(line))

    async def _run(self, line):
        last = int(line.value)
        while True:
            await Edge(line)
            v = int(line.value)
            if v != last:
                self.events.append((get_sim_time("ps"), v))
            last = v


async def until(ps):
    now = get_sim_time("ps")
    if ps > now:
        await Timer(round(ps - now), unit="ps")


class Host:
    def __init__(self, dut, b, out):
        self.dut, self.b, self.out, self.rng = dut, b, out, random.Random(SEED)
        self.log = EdgeLog(dut.p1)

    def w(self, s):
        self.out.write(s)
        self.out.flush()

    async def load(self, key, phase):
        img = json.load(open(os.path.join(CF, "chip", "images_board_clkfollow.json")))[key]
        text = open(os.path.join(CF, "chip", TEXTS[key]), encoding="utf8").read()
        words = await self.b.run_program(text=text, harts=1)
        assert words == img["words"], f"{key}: assembled words differ from the json"
        await ClockCycles(self.dut.clk, 200)
        self.w(f"# {get_sim_time('ps') / 1e12:.9f} phase {phase} image {key} round 1\n")

    async def burst(self, p):
        h = p // 2
        self.w(f"# {get_sim_time('ps') / 1e12:.9f} send P{p};\n")
        t2 = get_sim_time("ps") + 1000 * CLK_PS + self.rng.random() * 50 * CLK_PS   # random phase
        t3 = t2 + TIM3_LAG * TICK_PS
        n0 = len(self.log.events)
        refs = []
        for n in range(1, cc.REF_EDGES + 1):
            tr = t2 + (2 + (n - 1) * p) * TICK_PS
            await until(tr + D_IN_PS)
            self.b.drive(REF, 1)
            refs.append(get_sim_time("ps"))
            await until(tr + h * TICK_PS + D_IN_PS)
            self.b.drive(REF, 0)
        win_end = t2 + ((cc.REF_EDGES + 70) * p + 100000) * TICK_PS
        await until(win_end)
        ev = [(t, v) for t, v in self.log.events[n0:] if t3 <= t + D_OUT_PS < win_end]
        caps = [math.floor((t + D_OUT_PS - t3) / TICK_PS) + CAP_LAG for t, _ in ev[:cc.NCAP]]
        self.w(cc.fmt_run(p, h, caps, max(0, len(ev) - cc.NCAP)))
        return refs, ev

    async def cal(self, n_edges):
        self.w(f"# {get_sim_time('ps') / 1e12:.9f} send C\n")
        t3 = get_sim_time("ps") + self.rng.random() * 50 * CLK_PS
        n0 = len(self.log.events)
        while len([1 for t, _ in self.log.events[n0:] if t + D_OUT_PS >= t3]) < n_edges:
            await ClockCycles(self.dut.clk, 1000)
        ev = [(t, v) for t, v in self.log.events[n0:] if t + D_OUT_PS >= t3][:n_edges]
        caps = [math.floor((t + D_OUT_PS - t3) / TICK_PS) for t, _ in ev]
        self.w(cc.fmt_cal(caps, 0))
        return ev


def true_line(tag, p, refs, ev):
    """Residuals in exact chip clocks: r_i against t_last + i P + 10 (the registered form) and d_i
    against the first edge (the board form), P = p ticks in chip clocks."""
    pc = p * TICK_PS / CLK_PS
    if len(ev) < 2:
        return f"TRUE {tag} p {p} P_clk {pc:.4f} edges {len(ev)}\n"
    tl = refs[-1] / CLK_PS
    r = [t / CLK_PS - (tl + (j + 2) * pc + 10) for j, (t, _) in enumerate(ev[:cc.NCAP])]
    d = [x - r[0] for x in r]
    rb = max(range(len(r)), key=lambda j: abs(r[j]) / ((j + 2) / 16 + 2))
    db = max(range(1, len(d)), key=lambda j: abs(d[j]) / (j / 16 + 2))
    return (f"TRUE {tag} p {p} P_clk {pc:.4f} edges {len(ev)} r_2 {r[0]:+.3f} "
            f"worst_r i {rb + 2} {r[rb]:+.3f} (bound {(rb + 2) / 16 + 2:.3f}) "
            f"worst_d i {db + 2} {d[db]:+.3f} (bound {db / 16 + 2:.3f}) d_65 {d[-1]:+.3f}\n")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_board_clkfollow(dut):
    b = Bench(dut)
    await b.start()
    for pin in (0, 2, 3):          # PA7, PA5, PA4 on the board: PA5 low between bursts, PA4/PA7 pulled down
        b.drive(pin, 0)
    out = open(os.environ["CF_SIM_VCP"], "w")
    h = Host(dut, b, out)
    h.w(f"# 0 sim tick_ps {TICK_PS:.6f} rho_true {TICK_PS / CLK_PS:.9f} seed {SEED} d_in_ps {D_IN_PS} "
        f"d_out_ps {D_OUT_PS}\n")
    await h.load("cf_echo", "ECHO")
    for p in ECHO_SIM:
        refs, ev = await h.burst(p)
        lat = [(ev[j][0] - (refs[j // 2] if j % 2 == 0 else refs[j // 2] + (p // 2) * TICK_PS)) / CLK_PS
               for j in range(min(len(ev), cc.NCAP))]
        h.w(f"TRUE ECHO p {p} edges {len(ev)} latency_clk min {min(lat):.3f} max {max(lat):.3f} "
            f"rise_mean {sum(lat[0::2]) / len(lat[0::2]):.3f} fall_mean {sum(lat[1::2]) / len(lat[1::2]):.3f}\n")
        dut._log.info(f"ECHO p {p}: {len(ev)} edges")
    await h.load("cf_cal", "CAL")
    ev = await h.cal(CAL_SIM_EDGES)
    gaps = [(b2 - a2) / CLK_PS for (a2, _), (b2, _) in zip(ev, ev[1:])]
    h.w(f"TRUE CAL edges {len(ev)} gaps_clk min {min(gaps):.3f} max {max(gaps):.3f}\n")
    for phase, key, plist in (("MAIN", "cf_main", MAIN_SIM), ("CTL", "cf_ctl", CTL_SIM)):
        await h.load(key, phase)
        for p in plist:
            refs, ev = await h.burst(p)
            line = true_line(phase, p, refs, ev)
            h.w(line)
            dut._log.info(line.strip())
    out.close()

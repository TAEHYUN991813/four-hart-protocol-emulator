# clkfollow 보드 시험의 공통 정의: 주기 목록, VCP 원문 읽기, 16 bit capture 펼치기, 판정 규칙(판정기·시뮬레이션·호스트 루프가 함께 씀)
"""Shared by judge_board_clkfollow.py, cf_loop.py and sim/test_board_clkfollow.py.

Time bases
- G474 timer tick: 1 / 144 MHz nominal (HSE crystal or HSI16 through the PLL, main_clkfollow.c).
- chip clock: 50 MHz on the ZCU104 (300 MHz board clock x 4 / 24 in the MMCM of
  zcu104_demo_top.v), independent of the G474.
- RHO = chip clocks per G474 tick, nominal 50 / 144; the run measures it with the cf_cal image
  (P1 toggles every 20000 chip clocks, k = 0) and every conversion uses the measured value.

Edges of one burst on the TIM3 time line (TIM3 starts from TIM2's enable, a fixed lag of a few
ticks that cancels below): reference rising edge n (1..65) at 2 + (n - 1) p ticks, falling at that
+ h. T_LAST = 2 + 64 p. The response edge j (0..63) belongs to tick i = j + 2 of the chip's grid.
Unwrapping of the 16-bit captures: e_0 = T_LAST + ((c_0 - T_LAST) mod 65536) (the first response
edge comes after the last reference edge and within 65536 ticks of it: 2 P + 10 clocks is at most
7010 clocks = 20200 ticks), e_j = e_{j-1} + ((c_j - c_{j-1}) mod 65536) (edges P apart, P at most
10079 ticks).

Judged quantity (PREREG_board_clkfollow 4): d_i = (e_j - e_0) - (i - 2) p, in ticks, times RHO in
clocks. Taking e_0 as the reference removes every fixed delay (wires, FPGA pads, the TIM3 start
lag and capture latency) and the anchor jitter of the chip (input synchronizer phase and hart slot,
common to all edges of a frame), and leaves the read error (i - 2) * EPS and the twait.f jitter of
two edges (each +-1 clock around its centre, docs/tickgen.md), so |d_i| <= (i - 2) / 16 + 2 for a
correct chip; this is never wider than the registered i / 16 + 2 of PREREG_r5_clkfollow. Added for
the board only: Q = 1 tick (the difference of two captures, each quantized to one tick) and, on
falling edges (odd j), A_RF = the rise/fall difference of the wires measured by the echo step.
"""
import math
import re

TIM_HZ = 144_000_000
CHIP_HZ = 50_000_000
RHO_NOM = CHIP_HZ / TIM_HZ          # chip clocks per tick, 0.347222
REF_EDGES = 65
NCAP = 64
FIRST_TICK = 2
EPS_READ = 1 / 16                   # docs/architecture.md: one read, up to 1/16 clock per period
INT_NOTE = 8 / 256                  # a whole-number period may stay 8/256 clock off
JIT2 = 2.0                          # two twait.f edges, each +-1 clock: (-2, 2)
Q_TICK = 1.0                        # capture quantization of a difference, ticks
CAL_N = 20000                       # cf_cal.pe: chip clocks between edges
WRAP = 65536

# periods in G474 ticks: 24 values about log-spaced from 37 to 3500 chip clocks (nominal RHO), none of them a
# multiple of 72 ticks (25 nominal chip clocks per 72 ticks: a multiple would be a whole number of clocks)
# and none within 0.08 clock of a whole number at nominal RHO; the real fraction is known only after CAL
PERIODS = [107, 130, 158, 194, 235, 287, 349, 426, 519, 632, 770, 940,
           1144, 1395, 1700, 2071, 2524, 3077, 3749, 4569, 5569, 6787, 8271, 10079]
ORDER = [x for a, b in zip(PERIODS[:12], PERIODS[12:]) for x in (a, b)]   # neighbours differ by 330 clocks or more
MAIN_ROUNDS, CTL_ROUNDS, CAL_REPEATS = 6, 2, 4
ECHO_PERIODS = [300, 1000, 2881]
# control bursts judged only where the fraction f of P (in chip clocks, measured RHO) is in this range:
# k = 0 then gives N = floor(P) and a drift of f per period that leaves the bound before i = 65
CTL_F_LO, CTL_F_HI = 0.20, 0.85
# echo (wiring) gate: every echo edge 0 to 60 ticks after its reference edge (about 0 to 21 clocks)
ECHO_LAT_MAX = 60


def int_like(p_clk, guard):
    f = p_clk - math.floor(p_clk)
    return min(f, 1 - f) < INT_NOTE + guard


def eps_of(p_clk, guard):
    return EPS_READ + (INT_NOTE if int_like(p_clk, guard) else 0.0)


def bound(i, eps, rho, a_rf, falling):
    """|d_i| bound in chip clocks for tick i (i >= 2)."""
    return (i - FIRST_TICK) * eps + JIT2 + Q_TICK * rho + (a_rf if falling else 0.0)


def i_sure_ctl(f, rho, a_rf):
    """First tick from which the k = 0 control is outside the bound for every jitter."""
    m = JIT2 + Q_TICK * rho + a_rf
    return FIRST_TICK + math.floor(2 * m / (f - EPS_READ)) + 1


def unwrap_after(t_ref, caps):
    """caps (16-bit) -> times on the unwrapped line, the first after t_ref (within WRAP)."""
    if not caps:
        return []
    e = [t_ref + ((caps[0] - t_ref) % WRAP)]
    for a, b in zip(caps, caps[1:]):
        e.append(e[-1] + ((b - a) % WRAP))
    return e


def unwrap_free(caps):
    if not caps:
        return []
    return unwrap_after(caps[0], caps)


def lsq_slope(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx
    return b, my - b * mx


RUN = re.compile(r"^CF RUN P (\d+) H (\d+) UPD (\d+) W (\d+) L (\d+) CAP (\d+) OVF (\d+) X (\d+)\s*$")
CAL = re.compile(r"^CF CAL CAP (\d+) OVF (\d+) X (\d+)\s*$")
TLINE = re.compile(r"^CF T((?: [0-9a-f]{4})*)\s*$")
IDL = re.compile(r"^CF ID CLK (\w+) TIMHZ (\d+)\s*$")
PHASE = re.compile(r"^# ([0-9.]+) phase (\w+) image (\w+)(?: round (\d+))?")
SEND = re.compile(r"^# ([0-9.]+) send (\S+)")


class Rec:
    def __init__(self, phase, image, rnd, cmd, t):
        self.phase, self.image, self.round, self.cmd, self.t = phase, image, rnd, cmd, t
        self.run = self.cal = self.caps = self.clk = None
        self.ended, self.other = False, []

    def readable_g474(self):
        """the G474 side did what it should (the chip's edges are judged separately)"""
        if not self.ended or self.caps is None:
            return False, "no CF END or no CF T line"
        if self.run:
            p, h, upd, w, late, n, ovf, x = self.run
            if upd != REF_EDGES + 1 or late or ovf or n != len(self.caps):
                return False, f"G474: UPD {upd} L {late} OVF {ovf} CAP {n}/{len(self.caps)}"
            return True, ""
        if self.cal:
            n, ovf, x = self.cal
            if ovf or n != len(self.caps):
                return False, f"G474: OVF {ovf} CAP {n}/{len(self.caps)}"
            return True, ""
        return False, "no CF RUN or CF CAL line"


def parse(text):
    """VCP log -> list of Rec (one per command sent)."""
    recs, phase, image, rnd, cur = [], None, None, None, None
    for line in text.replace("\r", "").split("\n"):
        if m := PHASE.match(line):
            phase, image, rnd = m.group(2), m.group(3), int(m.group(4)) if m.group(4) else None
            continue
        if m := SEND.match(line):
            cur = Rec(phase, image, rnd, m.group(2), float(m.group(1)))
            recs.append(cur)
            continue
        if cur is None or not line.strip() or line.startswith("#"):
            continue
        if m := RUN.match(line):
            cur.run = tuple(int(g) for g in m.groups())
        elif m := CAL.match(line):
            cur.cal = tuple(int(g) for g in m.groups())
        elif m := TLINE.match(line):
            cur.caps = [int(v, 16) for v in m.group(1).split()]
        elif m := IDL.match(line):
            cur.clk = (m.group(1), int(m.group(2)))
        elif line.strip() == "CF END":
            cur.ended = True
        else:
            cur.other.append(line)
    return recs


def fmt_run(p, h, caps, x, upd=REF_EDGES + 1, w=1, late=0, ovf=0):
    """The G474's output for one 'P' command (used by the simulation to write the same text)."""
    return (f"CF RUN P {p} H {h} UPD {upd} W {w} L {late} CAP {len(caps)} OVF {ovf} X {x}\n"
            "CF T" + "".join(f" {c & 0xFFFF:04x}" for c in caps) + "\nCF END\n")


def fmt_cal(caps, x, ovf=0):
    return (f"CF CAL CAP {len(caps)} OVF {ovf} X {x}\n"
            "CF T" + "".join(f" {c & 0xFFFF:04x}" for c in caps) + "\nCF END\n")


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--shell"]:      # the lists for run_clkfollow_board.sh
        print(f'ORDER="{" ".join(map(str, ORDER))}"; ECHO_PERIODS="{" ".join(map(str, ECHO_PERIODS))}"; '
              f"MAIN_ROUNDS={MAIN_ROUNDS}; CTL_ROUNDS={CTL_ROUNDS}; CAL_REPEATS={CAL_REPEATS}")

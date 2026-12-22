# I2C target 의 data valid 창(T_HD, T_SU)을 가진 독립 모델로 margin_i2c.pe 가 스스로 만든 eye 와 shmoo 지도를 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run: make -B COCOTB_TEST_MODULES=test_margin   (MARGIN_FW=<file> runs another firmware)

The counterpart is an I2C target written from UM10204 (START and STOP are SDA changes
while SCL is high; data is latched at the SCL rise; 7-bit address with R/W, ACK, the
controller NACKs the last byte read) with a data valid window as two numbers:

  T_SU  the target latches the level SDA had T_SU before the SCL rise, so a change
        less than T_SU before the rise is missed (setup violation);
  T_HD  the target's own SCL falls T_HD after the bus SCL (UM10204 Table 10, note:
        a device must provide an internal hold time to bridge the falling edge of SCL),
        so an SDA change less than T_HD after the fall happens while SCL is still high
        for the target: a START or a STOP.

So a controller SDA change at the SCL fall + d passes only if T_HD <= d <= T_LOW - T_SU.
Expected values come from this rule, the model parameters and the times measured at the
pins (SCL low time, every SDA change of the address byte); nothing is taken from the
firmware. Every number is in clocks of 20 ns. Results are printed as 'MARGIN ...' lines.
"""
import math
import os
import sys

import cocotb
from cocotb.triggers import First, ReadOnly, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from test import Bench, CLK_PS  # noqa: E402
from fw_host import Edges, load, mem  # noqa: E402

FW = os.environ.get("MARGIN_FW", os.path.join(HERE, "..", "firmware", "margin_i2c.pe"))
SCL, SDA = 0, 1
ADDR7 = 0x55            # address byte 0xAB = 1010 1011: SDA changes at 7 of the 8 bits
DATA = 0x3C
CLK_NS = CLK_PS / 1000
# Measured here, not assumed: with the chip's own SCL as the launcher's reference (an edge
# made on the clock grid), every launch lands one clock after the commanded offset.
LAUNCH_LATE = 1


def pins(lefts, c):
    """(LEFT, WIDTH) of the chip, LEFT turned from commanded into measured clocks."""
    return [(l + c, w) for l, w in lefts]


class WindowTarget:
    """I2C target with the data valid window above; logs (ps, kind, value)."""

    def __init__(self, b, t_hd_ns, t_su_ns, t_out_ns, addr7=ADDR7, data=DATA):
        self.b = b
        self.thd, self.tsu, self.tout = t_hd_ns * 1000, t_su_ns * 1000, t_out_ns * 1000
        self.addr_byte, self.data = (addr7 << 1) | 1, data
        self.scl, self.sda = 1, 1
        self.hist = [(0, 1)]        # SDA (ps, level)
        self.t_fall = None
        self.state, self.n, self.sh, self.k = "idle", 0, 0, 0
        self.gen = 0
        self.log = []
        cocotb.start_soon(self._run())

    def level_at(self, t):
        for tc, v in reversed(self.hist):
            if tc <= t:
                return v
        return self.hist[0][1]

    async def _run(self):
        scl_l, sda_l = self.b.line(SCL), self.b.line(SDA)
        while True:
            await First(scl_l.value_change, sda_l.value_change)
            await ReadOnly()
            t = get_sim_time("ps")
            scl, sda = int(scl_l.value), int(sda_l.value)
            if sda != self.sda:          # judged with SCL as it was before this instant
                self._sda(t, sda)
            if scl != self.scl:
                self.scl = scl
                if scl:
                    self._rise(t)
                else:
                    self._fall(t)

    def _sda(self, t, v):
        self.sda = v
        self.hist.append((t, v))
        high_inside = self.scl == 1 or (self.t_fall is not None and t - self.t_fall < self.thd)
        if not high_inside:
            return
        self.gen += 1
        self._sched(None, t)
        if v == 0:
            self.log.append((t, "S", 0))
            self.state, self.n, self.sh = "addr", 0, 0
        else:
            self.log.append((t, "P", 0))
            self.state = "idle"

    def _rise(self, t):
        bit = self.level_at(t - self.tsu)
        if self.state == "addr":
            self.sh = (self.sh << 1) | bit
            self.n += 1
            if self.n == 8:
                ok = self.sh == self.addr_byte
                self.log.append((t, "ACK" if ok else "NACK", self.sh))
                self.state = "ack" if ok else "idle"
        elif self.state == "mack":
            self.log.append((t, "MACK" if bit == 0 else "MNACK", 0))
            self.state = "again" if bit == 0 else "idle"

    def _fall(self, t):
        self.t_fall = t
        if self.state == "ack":
            self._sched(0, t + self.tout)
            self.state = "ackbit"
        elif self.state in ("ackbit", "again"):
            self.k = 7
            self._sched((self.data >> 7) & 1, t + self.tout)
            self.state = "tx"
        elif self.state == "tx":
            self.k -= 1
            if self.k >= 0:
                self._sched((self.data >> self.k) & 1, t + self.tout)
            else:
                self._sched(None, t + self.tout)
                self.state = "mack"

    def _sched(self, level, t_at):
        cocotb.start_soon(self._drive(level, t_at, self.gen))

    async def _drive(self, level, t_at, gen):
        await Timer(max(1, int(t_at - get_sim_time("ps"))), unit="ps")
        if gen == self.gen:
            self.b.drive(SDA, 0 if level == 0 else None)


def falls_rises(ev, init):
    """SCL falls and rises (clocks) from an Edges event list."""
    lv, falls, rises = init, [], []
    for c, v in ev:
        if v != lv:
            (rises if v else falls).append(c)
            lv = v
    return falls, rises


def level_at(ev, init, c):
    lv = init
    for t, v in ev:
        if t > c:
            break
        lv = v
    return lv


def analyse(scl, sda, tgt, n_trials):
    """Split the run into trials and measure each one at the pins.

    A trial starts at the controller's START: SDA falls while SCL is high after SDA was
    high for at least 1.4 SCL periods (inside a byte SDA stays high one period at most).
    The address byte 1010 1011 changes SDA at bits 7 to 1, so the i-th SDA change after
    the START belongs to the i-th SCL fall after it, whether it comes before or after it.
    Returns one dict per trial: those offsets, the SCL low time, and whether the target
    ACKed at the 8th rise."""
    falls, rises = falls_rises(scl.ev, scl.init)
    sda_ev = [(c, v) for c, v in sda.ev]
    starts, lv = [], sda.init
    last_rise = -10 ** 9 if lv else None  # high since before the log started
    for c, v in sda_ev:
        if v == lv:
            continue
        if v == 1:
            last_rise = c
        else:
            fi = [f for f in falls if f < c][-2:]
            per = fi[1] - fi[0] if len(fi) == 2 else None
            if (level_at(scl.ev, scl.init, c) == 1 and per and last_rise is not None
                    and c - last_rise >= 1.4 * per):
                starts.append(c)
        lv = v
    assert len(starts) == n_trials, f"{len(starts)} trials found, {n_trials} expected"
    acks = [round(t / CLK_PS) for t, k, _ in tgt.log if k == "ACK"]
    out = []
    for s in starts:
        f = [x for x in falls if x > s][:9]
        r = [x for x in rises if x > s][:8]
        edges = [c for c, _ in sda_ev if s < c < f[8]]
        offs = [c - f[i] for i, c in enumerate(edges[:8])]
        t_low = r[0] - f[0]
        out.append(dict(start=s, offs=offs, t_low=t_low, ack=r[7] in acks))
    return out


def rule_pass(off_clk, t_low_clk, thd_ns, tsu_ns):
    d = off_clk * CLK_NS
    return thd_ns <= d <= t_low_clk * CLK_NS - tsu_ns


async def run_scan(dut, rows, off0, noff, k, thd, tsu, tout, tag, warm=48):
    """Load the firmware with this scan, run it to DONE, check the map against the rule
    and the target, and return (map rows, (LEFT, WIDTH) per row, constant offset error)."""
    b = Bench(dut)
    await b.start()
    tgt = WindowTarget(b, thd, tsu, tout)
    scl, sda = Edges(b, SCL), Edges(b, SDA)
    data = {0: off0 & 0xFF, 1: noff, 2: k, 3: len(rows), 4: (ADDR7 << 1) | 1, 5: DATA,
            6: warm, 7: 0}
    for i, h in enumerate(rows):
        data[8 + i] = h
    with open(FW, encoding="utf8") as f:
        words, _ = await load(b, f.read(), 3, data=data)
    dut._log.info(f"MARGIN {tag}: firmware {len(words)} words, rows H {rows}, offsets "
                  f"{off0}..{off0 + noff - 1} clocks, K {k}, target T_HD {thd} ns T_SU {tsu} ns")
    t0 = get_sim_time("us")
    while (await mem(b, 7))[0] != 1:
        assert get_sim_time("us") - t0 < 40000, "DONE not set"
        await Timer(100, unit="us")
    st = await b.status()
    late0, late1, perr = (st[3] >> 3) & 1, (st[3] >> 7) & 1, (st[4] >> 7) & 1
    cmap = await mem(b, 0xA0, len(rows) * noff)
    res = await mem(b, 0x10, 2 * len(rows))
    trials = analyse(scl, sda, tgt, len(rows) * noff * k)
    dut._log.info(f"MARGIN {tag}: {len(trials)} trials in {get_sim_time('us') - t0:.0f} us, "
                  f"late {late0} {late1}, launcher err {perr}")
    assert (late0, late1, perr) == (0, 0, 0), "late flag or launcher error"

    # every SDA change of the address byte at the same offset from its SCL fall
    errs = set()
    for j, t in enumerate(trials):
        cmd = off0 + (j // k) % noff
        assert len(t["offs"]) == 7 and len(set(t["offs"])) == 1, \
            f"trial {j} (offset {cmd}): address byte SDA changes at {t['offs']}"
        errs.add(t["offs"][0] - cmd)
    assert len(errs) == 1, f"launch error not constant: {sorted(errs)} clocks"
    c = errs.pop()
    dut._log.info(f"MARGIN {tag}: all {7 * len(trials)} address SDA changes at commanded "
                  f"offset {c:+d} clocks from the SCL fall")

    lefts, out_rows = [], []
    for r, h in enumerate(rows):
        tr = trials[r * noff * k:(r + 1) * noff * k]
        t_low = {t["t_low"] for t in tr}
        assert t_low == {2 * h}, f"row {r}: SCL low {t_low} clocks, expected {2 * h}"
        exp = []
        for i in range(noff):
            pts = tr[i * k:(i + 1) * k]
            want = [rule_pass(p["offs"][0], p["t_low"], thd, tsu) for p in pts]
            got = [p["ack"] for p in pts]
            assert want == got, f"row {r} offset {off0 + i}: rule {want}, target ACK {got}"
            exp.append(sum(want))
        chip = list(cmap[r * noff:(r + 1) * noff])
        assert chip == exp, f"row {r}: chip map {chip}, expected {exp}"
        # expected window in commanded offsets, from the rule alone
        lo = math.ceil(thd / CLK_NS) - c
        hi = math.floor((2 * h * CLK_NS - tsu) / CLK_NS) - c
        lo_s, hi_s = max(lo, off0), min(hi, off0 + noff - 1)
        width = max(0, hi_s - lo_s + 1)
        left = (res[2 * r] - 256 if res[2 * r] > 127 else res[2 * r])
        dut._log.info(f"MARGIN {tag}: row {r} H {h} ticks (SCL low {2 * h} clocks): pass "
                      f"{''.join('#' if v == k else ('.' if v == 0 else '?') for v in chip)} "
                      f"rule window at the pins {lo + c}..{hi + c} (commanded {lo}..{hi}), "
                      f"chip LEFT {left} WIDTH {res[2 * r + 1]}")
        assert [v == k for v in chip] == [lo_s <= off0 + i <= hi_s for i in range(noff)]
        if width:
            assert (left, res[2 * r + 1]) == (lo_s, width), \
                f"row {r}: chip window {left}, {res[2 * r + 1]}; expected {lo_s}, {width}"
        else:
            assert res[2 * r + 1] == 0, f"row {r}: chip WIDTH {res[2 * r + 1]}, expected 0"
        lefts.append((left, res[2 * r + 1]))
        out_rows.append(chip)
    return out_rows, lefts, c


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_margin_eye(dut):
    """1-D eye: SCL 16 ticks low and high (781 kHz), commanded offsets -6..29 clocks, 2
    trials each, target T_HD 250 ns, T_SU 110 ns. Window at the pins 13..26 clocks
    (260..520 ns after the SCL fall), 14 wide."""
    rows, lefts, c = await run_scan(dut, [16], -6, 36, 2, 250, 110, 300, "eye")
    assert c == LAUNCH_LATE and pins(lefts, c) == [(13, 14)], (c, lefts)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_margin_eye_moves_with_target(dut):
    """Control on the counterpart: the same scan against a target with T_HD 330 ns and
    T_SU 190 ns. The window at the pins must move to 17..22 (left +4, right -4 clocks)."""
    rows, lefts, c = await run_scan(dut, [16], -6, 36, 1, 330, 190, 400, "eye shifted target")
    assert c == LAUNCH_LATE and pins(lefts, c) == [(17, 6)], (c, lefts)


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_margin_shmoo(dut):
    """2-D shmoo: SCL half period 16, 14, 12, 10 ticks x offsets 4..27 clocks, 1 trial
    each. At the pins the left edge stays at T_HD (13), the right edge follows
    T_LOW - T_SU: 26, 22, 18, 14, so the windows are 14, 10, 6 and 2 clocks wide."""
    rows, lefts, c = await run_scan(dut, [16, 14, 12, 10], 4, 24, 1, 250, 110, 270, "shmoo")
    assert c == LAUNCH_LATE and pins(lefts, c) == [(13, 14), (13, 10), (13, 6), (13, 2)], (c, lefts)

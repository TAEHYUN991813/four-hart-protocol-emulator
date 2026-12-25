# 예측 발사기로 I2C 타깃의 SDA 변경 시점을 N 단계로 옮겨 호스트가 SDA 를 읽는 순간을 4 클록 단위로 찾는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The launcher is locked first by a long read (48 bytes, more than 32 SCL falls) at the fixed SCL period of the sweep, before the sweep.

firmware/i2c_target_pelwin.pe puts bits 2 to 8 of every byte it sends with the launcher at the
predicted SCL fall + (N - 16) * 4 clocks, N from GPI. The controller model here is the one of
test_i2c.py with one change: it reads SDA at a single instant it chooses, the SCL rise + t_read,
through an input that sees a released SDA only t_rise after the line rose (the pull-up RC; tb.v
itself has a zero-delay bus, so the rise is modelled at the host's input only).

For each N = 0 to 31 the test sets N, reads registers 0 to 2 (0xA5, 0x5A, 0xC3: pulls and
releases among bits 2 to 8) through the register pointer, and logs one 'I2C pelwin' line. The set
of N that read right must equal the window that test/pelwin_expect.py computes from the model's
parameters before the run (SCL shape, t_read, t_rise, 20 ns clock, the offset formula), within
one N (4 clocks) at each end. That window is the host's read instant found to 4 clocks.

test_i2c_pelwin_control: the same sweep with the firmware changed by text substitution so that
bits 2 to 8 are put by shout.od right after each SCL fall (no launch): the result must not depend
on N.

Run from a private build folder: COCOTB_TEST_MODULES=test_i2c_pelwin. No WAND build is needed.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, First, RisingEdge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_i2c import CTL_SHAPE, SPEC, TSCL, TSDA, Bus, Controller, gpi, now_ns, t_set  # noqa: E402
import pelwin_expect as pe  # noqa: E402

FW = "i2c_target_pelwin.pe"
ADDR = 0x3C
REGS = list(pe.PATTERN) + [0x3C, 0x96, 0x69, 0x0F, 0xF0, 0x55, 0xAA, 0x33, 0xCC, 0x81, 0x7E, 0x24, 0xDB]
LOCK_BYTES = 48
# Control: bits 2 to 8 by shout.od after each SCL fall instead of the launch.
CONTROL_SUBST = (("plaunchr SDA, 1, r4", "nop"), ("plaunchr SDA, 0, r4", "nop"),
                 ("r_fall:                         ;", "r_fall: shout.od r0, SDA        ;"))


def fw_text(control=False):
    with open(os.path.join(HERE, "..", "firmware", FW), encoding="utf8") as f:
        text = f.read()
    if control:
        for old, new in CONTROL_SUBST:
            assert text.count(old) == 1, f"control substitution: {old!r} found {text.count(old)} times"
            text = text.replace(old, new)
    return text


async def boot_text(b, text, settings):
    """Load a firmware text, write its settings with DATA_W while the harts are stopped, run hart 0."""
    words, labels = assemble(text)
    await b.xfer([0x01, 0])
    await b.load(words)
    for addr, data in settings.items():
        await b.xfer([0x12, addr] + list(data))
    await b.xfer([0x02, labels.get("hart1", 0)])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await ClockCycles(b.dut.clk, 100)          # the firmware reads its settings first
    return len(words)


class HostSda:
    """The host's SDA input: low at once when the line falls, high only t_rise after it rose."""

    def __init__(self, bus, t_rise):
        self.bus, self.t_rise, self.t_up = bus, t_rise, -1e18
        cocotb.start_soon(self._run())

    async def _run(self):
        line = self.bus.line(self.bus.sda)
        while True:
            await RisingEdge(line)
            self.t_up = now_ns()

    def level(self):
        v = self.bus.level(self.bus.sda)
        return 1 if v and now_ns() - self.t_up >= self.t_rise else 0


class ReadAt(Controller):
    """The controller of test_i2c.py; it reads SDA once per clock, at the SCL rise + t_read,
    through HostSda, and keeps its LOW and HIGH (the period does not change)."""

    def __init__(self, bus, sda_in, t_read, **kw):
        super().__init__(bus, **kw)
        self.sda_in, self.t_read = sda_in, t_read
        assert 0 < t_read < self.high

    async def _clock(self, bit, arb=True):
        scl = self.bus.line(self.bus.scl)
        await Timer(self.hold, unit="ns")
        self._sda(not bit)
        await Timer(self.low - self.hold, unit="ns")
        self._scl(False)
        await self._scl_high()
        await Timer(self.t_read, unit="ns")
        got = self.sda_in.level()
        if arb and bit and not got:
            self.lost = True
            return got
        await First(Timer(self.high - self.t_read, unit="ns"), FallingEdge(scl))
        self._scl(True)
        return got


def host(bus, mode):
    p = pe.params(mode)
    assert (p["low"], p["high"]) == CTL_SHAPE[mode], "pelwin_expect.MODES must use the SCL shape of test_i2c"
    sp = SPEC[mode]
    return ReadAt(bus, HostSda(bus, p["t_rise"]), p["t_read"], low_ns=p["low"], high_ns=p["high"],
                  hold_ns=300, su_sta=sp["su_sta"], hd_sta=sp["hd_sta"], su_sto=sp["su_sto"],
                  buf=sp["buf"], name="host")


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b, Bus(b, TSCL, TSDA)


async def sweep(dut, b, bus, mode, control=False):
    """Boot (soft reset: the launcher starts unlocked), lock the launcher with a long read,
    sweep N. Returns (N read right, expected N, expected low end, expected high end)."""
    tag = f"{mode}{' control' if control else ''}"
    exp, lo, hi, _, _ = pe.window(mode, control=control)
    dut._log.info(f"I2C pelwin {tag} expected before the run: {pe.describe(mode)}")
    gpi(b, 16)
    words = await boot_text(b, fw_text(control), t_set(addr=ADDR, regs=REGS))
    c = host(bus, mode)
    dut._log.info(f"I2C pelwin {tag}: firmware {FW}{' (control)' if control else ''}, {words} words")
    # Lock: one long read at the sweep's SCL period, N = 16 (inside the window of both modes).
    acks, got = await c.read(ADDR, LOCK_BYTES, ptr=0)
    want = [REGS[i % 16] for i in range(LOCK_BYTES)]
    right = [i for i in range(LOCK_BYTES) if got[i:i + 1] == want[i:i + 1]]
    dut._log.info(f"I2C pelwin {tag} lock read: acks {acks}, {len(right)} of {LOCK_BYTES} bytes right, "
                  f"first right byte {right[0] if right else None}")
    assert all(acks) and got[-16:] == want[-16:], f"{tag}: launcher not locked after the lock read: {got}"
    ok_n = []
    for n in pe.N_RANGE:
        gpi(b, n)
        acks, got = await c.read(ADDR, len(pe.PATTERN), ptr=0)
        ok = all(acks) and got == list(pe.PATTERN)
        if ok:
            ok_n.append(n)
        dut._log.info(f"I2C pelwin {tag} N={n} off={(n - 16) * pe.STEP_CLK:+d} clk "
                      f"({pe.off_ns(n):+d} ns): {'right' if ok else 'wrong'} read {[hex(x) for x in got]} acks {acks}")
    dut._log.info(f"I2C pelwin {tag}: read right for N = {ok_n}; expected {lo}..{hi}" if exp else
                  f"I2C pelwin {tag}: read right for N = {ok_n}; expected none")
    return ok_n, exp, lo, hi


def judge(tag, ok_n, lo, hi):
    assert ok_n, f"{tag}: no N read right"
    assert ok_n == list(range(ok_n[0], ok_n[-1] + 1)), f"{tag}: the N read right are not contiguous: {ok_n}"
    assert abs(ok_n[0] - lo) <= pe.TOL_N and abs(ok_n[-1] - hi) <= pe.TOL_N, \
        f"{tag}: window {ok_n[0]}..{ok_n[-1]}, expected {lo}..{hi} +-{pe.TOL_N}"


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_i2c_pelwin_fm(dut):
    """Fast mode (LOW 1300 ns, HIGH 1200 ns): the N read right = pelwin_expect's window +-1 at each end."""
    ok_n, _, lo, hi = await sweep(dut, *await setup(dut), "Fm")
    judge("Fm", ok_n, lo, hi)


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_i2c_pelwin_sm(dut):
    """Standard mode (LOW 5300 ns, HIGH 4700 ns): the N read right = pelwin_expect's window +-1 at each end."""
    ok_n, _, lo, hi = await sweep(dut, *await setup(dut), "Sm")
    judge("Sm", ok_n, lo, hi)


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_i2c_pelwin_control(dut):
    """Negative control: bits 2 to 8 by shout.od at a fixed time after the SCL fall; at Fm and Sm
    every N gives the same outcome (pelwin_expect: all right)."""
    b, bus = await setup(dut)
    for mode in ("Fm", "Sm"):
        ok_n, exp, _, _ = await sweep(dut, b, bus, mode, control=True)
        outcomes = {n in ok_n for n in pe.N_RANGE}
        assert len(outcomes) == 1, f"{mode} control: the result depends on N: right for {ok_n}"
        assert ok_n == exp, f"{mode} control: right for {ok_n}, expected {exp}"

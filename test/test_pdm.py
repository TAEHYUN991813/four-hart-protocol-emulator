# PDM 수신(clock, L/R 표본, 1차 CIC 의 PCM)과 PDM 마이크 흉내(1차 sigma-delta 송신)를 마이크/코덱 모델로 판정하는 cocotb 시험: clock 주기와 duty, 데이터 구동 지연, bit 단위 대조
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/pdm.pe (docs/pdm.md). Run from a private run directory with
COCOTB_TEST_MODULES=test_pdm; PDM_FW selects another firmware file (controls).

The models are written from the documents, not from the firmware: Infineon IM69D130 data
sheet 1.0 (2017-12-19) Table 4 (PDM clock 0.4 to 3.3 MHz, the operating ranges, duty
cycle 40 to 60 % below 2.65 MHz) and Table 5 (DATA driven 40 to 80 ns after the clock
edge, high impedance 5 to 30 ns after the other one); the channel edges of TDK's INMP621
data sheet and Nordic's nRF52 PDM description (left sampled at the falling edge of CLK,
right at the rising edge). Mic is a microphone model with those times and a first-order
sigma-delta modulator (acc += level, the carry is the bit; written from the textbook
definition, not from the firmware); Codec is a receiver model that drives CLK and samples
DATA at the edges. The expected PCM values are the numbers of 1 bits in each window of R
clock periods, the window starting at the first falling edge.
"""
import math
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("PDM_FW", os.path.join(HERE, "..", "firmware", "pdm.pe"))
CLK, DATA = 0, 1
CLK_NS = 20


def fw():
    with open(FW, encoding="utf8") as f:
        return f.read()


class Sd:
    """First-order sigma-delta modulator, 8-bit accumulator."""

    def __init__(self):
        self.acc = 0

    def step(self, level):
        self.acc += level
        bit = self.acc >> 8
        self.acc &= 0xFF
        return bit


class Mic:
    """Two microphones on DATA (IM69D130 Table 5 times, INMP621/Nordic edges): the left one
    drives after each rising edge (tDD) and lets go after the falling edge (tHZ), the right
    one the other way round. levels(i) gives the input level of bit i of each channel."""

    def __init__(self, b, left, right, tdd_ns=60, thz_ns=20):
        self.b, self.left, self.right = b, left, right
        self.tdd, self.thz = tdd_ns, thz_ns
        self.lb, self.rb = [], []
        self.sl, self.sr = Sd(), Sd()
        self.task = cocotb.start_soon(self._run())

    async def _drive(self, bit, delay):
        await Timer(delay, unit="ns")
        self.b.drive(DATA, bit)

    async def _release(self, delay):
        await Timer(delay, unit="ns")
        self.b.drive(DATA, None)

    async def _run(self):
        line = self.b.line(CLK)
        while True:
            await RisingEdge(line)
            if self.right is not None and self.rb:
                cocotb.start_soon(self._release(self.thz))
            if self.left is not None:
                bit = self.sl.step(self.left(len(self.lb)))
                self.lb.append(bit)
                cocotb.start_soon(self._drive(bit, self.tdd))
            await FallingEdge(line)
            if self.left is not None:
                cocotb.start_soon(self._release(self.thz))
            if self.right is not None:
                bit = self.sr.step(self.right(len(self.rb)))
                self.rb.append(bit)
                cocotb.start_soon(self._drive(bit, self.tdd))

    def stop(self):
        self.task.cancel()


def windows(bits, r, n):
    return [sum(bits[k * r:(k + 1) * r]) for k in range(n)]


def clock_stats(ck):
    ev = ck.ev
    highs = [b[0] - a[0] for a, b in zip(ev, ev[1:]) if a[1] == 1 and b[1] == 0]
    lows = [b[0] - a[0] for a, b in zip(ev, ev[1:]) if a[1] == 0 and b[1] == 1]
    return highs[1:], lows[1:]


async def run_rx(dut, half, r, left, right, nwin, tdd_ns=60, thz_ns=20):
    b = Bench(dut)
    await b.start()
    ck = Edges(b, CLK)
    mic = Mic(b, left, right, tdd_ns, thz_ns)
    await load(b, fw(), 1, data={0x00: half, 0x01: r})
    host = Host(b)
    await host.wait_got(2 * nwin, timeout_us=nwin * (r or 64) * 2 * (half or 11) * 0.04 + 500)
    await host.stop()
    mic.stop()
    lt = (await late(b))[0]
    return b, ck, mic, host.got[:2 * nwin], lt


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pdm_receive(dut):
    """Hart 0 alone with two microphone models: CLK period and duty against IM69D130 Table 4;
    a left channel carrying a sine (period 1000 bits) and a right channel at level 40h;
    every PCM pair equal to the 1-bit counts of the bits the models sent in each window;
    then HALF 10 and R 32 (1.25 MHz, fs 39 kHz); then the defaults again with the
    microphones at the two corners of Table 5 (tDD 40 ns with tHZ 5 ns, tDD 80 ns with
    tHZ 30 ns)."""
    rows = []
    for half, r, nwin, tdd, thz in ((0, 0, 24, 60, 20), (10, 32, 24, 60, 20), (0, 0, 24, 40, 5),
                                    (0, 0, 24, 80, 30)):
        hh = half or 11
        rr = r or 64

        def sine(i):
            return int(128 + 100 * math.sin(2 * math.pi * i / 1000))

        b, ck, mic, got, lt = await run_rx(dut, half, r, sine, lambda i: 0x40, nwin, tdd, thz)
        want_l, want_r = windows(mic.lb, rr, nwin), windows(mic.rb, rr, nwin)
        assert got[0::2] == want_l, f"tDD {tdd} tHZ {thz}: left {got[0::2]} model {want_l}"
        assert got[1::2] == want_r, f"tDD {tdd} tHZ {thz}: right {got[1::2]} model {want_r}"
        highs, lows = clock_stats(ck)
        assert set(highs) == set(lows) == {2 * hh}, (set(highs), set(lows))
        f_mhz = 1e3 / (4 * hh * CLK_NS)
        assert 1.05 <= f_mhz <= 1.9, f_mhz                 # IM69D130 operating range
        assert lt == 0
        rows.append((hh, rr, tdd, thz, round(f_mhz, 3), round(f_mhz * 1e3 / rr, 2), min(got[0::2]),
                     max(got[0::2]), sorted(set(got[1::2]))))
    dut._log.info(f"PDM receive (HALF ticks, R, tDD ns, tHZ ns, MHz, fs kHz, left min/max, right counts): {rows}; "
                  f"duty 50 % (Table 4: 40-60 %)")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pdm_loopback(dut):
    """Both harts: the receiver's CLK drives the microphone hart. Stereo (SEL 2) with levels
    40h and C0h; left only (SEL 0) at 55h; right only (SEL 1) at 0A0h. Each PCM value equals
    the window count of the model modulator's bits; DATA changes come a few ticks after the
    edge that starts the bit and never next to the sampling edge."""
    rows = []
    for sel, ll, rl in ((2, 0x40, 0xC0), (0, 0x55, 0), (1, 0, 0xA0)):
        b = Bench(dut)
        await b.start()
        ck, dt = Edges(b, CLK), Edges(b, DATA)
        await load(b, fw(), 3, data={0x02: sel, 0x03: ll, 0x04: rl})
        host = Host(b)
        nwin = 12
        await host.wait_got(2 * nwin, timeout_us=nwin * 64 * 0.9 + 300)
        await host.stop()
        got = host.got[:2 * nwin]
        sl, sr = Sd(), Sd()
        lb = [sl.step(ll) for _ in range(64 * nwin)]
        rb = [sr.step(rl) for _ in range(64 * nwin)]
        if sel in (0, 2):
            assert got[0::2] == windows(lb, 64, nwin), (sel, got[0::2])
        else:
            assert got[0::2] == [64] * nwin, (sel, got[0::2])      # released line, pull-up
        if sel in (1, 2):
            assert got[1::2] == windows(rb, 64, nwin), (sel, got[1::2])
        else:
            assert got[1::2] == [64] * nwin, (sel, got[1::2])
        # DATA changes relative to the CLK edges (clocks)
        edges = [c for c, _ in ck.ev[1:]]
        delays = []
        for c, _ in dt.ev[1:]:
            prev = max((e for e in edges if e <= c), default=None)
            nxt = min((e for e in edges if e > c), default=None)
            if prev is not None and nxt is not None:
                delays.append((c - prev, nxt - c))
        dmax = max(d for d, _ in delays)
        mmin = min(m for _, m in delays)
        assert mmin >= 12, mmin  # measured 13 clocks before the next edge, 1 clock of room
        assert dmax <= 11, dmax  # measured 9 clocks after the edge, 2 clocks of room
        rows.append((sel, sorted(set(got[0::2])), sorted(set(got[1::2])), dmax, mmin))
    dut._log.info(f"PDM loopback (SEL, left counts, right counts, DATA change after the edge max, "
                  f"before the next edge min, in clocks): {rows}")


class Codec:
    """Receiver model: drives CLK at half_ns, samples DATA just before each edge."""

    def __init__(self, b, half_ns):
        self.b, self.half = b, round(half_ns * 1000)    # ps
        self.at_fall, self.at_rise = [], []
        b.drive(CLK, 0)
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        b = self.b
        while True:
            await Timer(self.half, unit="ps")
            self.at_rise.append(b.level(DATA))
            b.drive(CLK, 1)
            await Timer(self.half, unit="ps")
            self.at_fall.append(b.level(DATA))
            b.drive(CLK, 0)

    def stop(self):
        self.task.cancel()


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pdm_mic_external(dut):
    """Hart 1 alone as a left microphone (SEL 0, level 6Dh) clocked by a codec model at
    0.768, 1.0, 1.536, 2.0, 2.4 and 3.072 MHz: the bits taken at the falling edges against
    the modulator model; the time from the rising edge to DATA driven and from the falling
    edge to DATA released, against tDD and tHZ; the fastest clock that stays right, which
    must be 2.4 MHz or more (docs/pdm.md)."""
    rows, best = [], None
    for f_khz in (768, 1000, 1536, 2000, 2400, 3072):
        b = Bench(dut)
        await b.start()
        ck, oe1 = Edges(b, CLK), []
        await load(b, fw(), 2, data={0x02: 0, 0x03: 0x6D})
        await ClockCycles(dut.clk, 40)
        half = 1e6 / f_khz / 2
        codec = Codec(b, half)

        async def watch_oe():
            last = 0
            while True:
                await RisingEdge(dut.clk)
                v = (int(dut.uio_oe.value) >> DATA) & 1
                if v != last:
                    oe1.append((round(get_sim_time("ns")), v))
                    last = v

        t = cocotb.start_soon(watch_oe())
        await Timer(300 * 2 * half, unit="ns")
        codec.stop()
        t.cancel()
        sd = Sd()
        want = [sd.step(0x6D) for _ in range(len(codec.at_fall))]
        n = len(codec.at_fall) - 4
        ok = any(codec.at_fall[k:k + n] == want[:n] for k in range(3))   # the first edge seen
        rises = [c * CLK_NS for c, v in ck.ev if v == 1]
        falls = [c * CLK_NS for c, v in ck.ev if v == 0]
        on = [t2 - max(r for r in rises if r <= t2) for t2, v in oe1 if v == 1 and any(r <= t2 for r in rises)]
        off = [t2 - max(f for f in falls if f <= t2) for t2, v in oe1 if v == 0 and any(f <= t2 for f in falls)]
        rows.append((f_khz, ok, max(on) if on else None, max(off) if off else None))
        if not ok:
            break
        best = f_khz
    assert best is not None and best >= 2400, rows
    dut._log.info(f"PDM microphone hart (kHz, bits right, drive after rise max ns, release after "
                  f"fall max ns): {rows}; IM69D130 tDD 40-80 ns, tHZ 5-30 ns")

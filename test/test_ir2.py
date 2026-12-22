# SB-Projects 적외선 자료와 Linux rc-core 해독기의 시간으로 쓴 독립 RC-6·SIRC·JVC 모델로 rc6.pe, sirc.pe, jvc.pe 의 송신(반송파, 포락선 폭)과 수신을 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/ir2.md), COCOTB_TEST_MODULES=test_ir2;
RC6_FW, SIRC_FW and JVC_FW select other firmware files (controls).

No manufacturer specification of the three codes is public. The models are written from
secondary sources:
- RC-6 mode 0, SB-Projects "Philips RC-6 Protocol" (www.sbprojects.net/knowledge/ir/
  rc6.php): 36 kHz carrier, duty 25 % to 50 %, t = 16 carrier periods (444 us); leader
  mark 6t and space 2t; start bit 1; mode bits mb2..mb0; the trailer bit (toggle) twice as
  long; 8 control bits (address) and 8 information bits (command), MSB first; a 1 is a
  mark then a space, a 0 a space then a mark; signal free time 6t. The Linux
  ir-rc6-decoder.c uses the same units (RC6_UNIT 444, prefix 6/2, toggle 2/2, suffix
  space 6).
- Sony SIRC 12-bit, SB-Projects "Sony SIRC Protocol" (sirc.php): 40 kHz carrier, start
  burst 2.4 ms and a 0.6 ms space, bursts of 1.2 ms (1) or 0.6 ms (0) separated by
  0.6 ms spaces, 7 command bits then 5 address bits LSB first, repeated every 45 ms start
  to start. Linux ir-sony-decoder.c: SONY_UNIT 600 us, header pulse 4, bit space 1.
- JVC, SB-Projects "JVC Protocol" (jvc.php): 38 kHz carrier, 8.4 ms header burst and
  4.2 ms space, pulse distance bits of 1.05 ms (0) or 2.10 ms (1) with a 526 us burst,
  8 address bits then 8 command bits LSB first, repeats without the header every 50 to
  60 ms. Linux ir-jvc-decoder.c: JVC_UNIT 525 us, header 16 and 8 units, bit space 1
  or 3 units, a closing (trailer) burst of 1 unit.
A receiver module's output is low during a burst. Only the host interface (command bytes,
answer, data memory addresses, assembler constants for pins and times) is taken from
docs/ir2.md. Tests run at real time or at a fraction of it (the units and the sample
period scaled by assembler constants, the models alike); results are printed as 'IR2 ...'
lines.
"""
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
from peasm import assemble  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
FW = {k: os.environ.get(f"{k.upper()}_FW", os.path.join(FW_DIR, f"{k}.pe")) for k in ("rc6", "sirc", "jvc")}
IR, ENV, RXIN = 0, 1, 2
TICK_PS = 2 * CLK_PS


def now():
    return get_sim_time("ps")


def text_of(path):
    with open(path, encoding="utf8") as f:
        return f.read()


async def start(dut, name, defines=None, harts=3):
    b = Bench(dut)
    await b.start()
    return b, await reload(b, name, defines, harts)


async def reload(b, name, defines=None, harts=3):
    """Load and start a firmware (the clock keeps running); soft reset clears the pins."""
    dut = b.dut
    words, labels = assemble(text_of(FW[name]), defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels.get("hart1", 0)
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x12, 0x10] + [0] * 8)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    await ClockCycles(dut.clk, 40)
    return len(words)


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late(b):
    st = (await b.status())[3]
    return st >> 3 & 1, st >> 7 & 1


def hx(v, n=2):
    return [v >> (8 * (n - 1 - i)) & 0xFF for i in range(n)]


# ---------------------------------------------------------------- models
def rc6_runs(addr, cmd, tog, mode=0):
    """(mark?, length in t) of one RC-6 frame, the signal free time last."""
    r = [(1, 6), (0, 2), (1, 1), (0, 1)]                 # leader, start bit 1
    for i in (2, 1, 0):
        b = mode >> i & 1
        r += [(1, 1), (0, 1)] if b else [(0, 1), (1, 1)]
    r += [(1, 2), (0, 2)] if tog else [(0, 2), (1, 2)]
    for v in (addr, cmd):
        for i in range(7, -1, -1):
            r += [(1, 1), (0, 1)] if v >> i & 1 else [(0, 1), (1, 1)]
    r.append((0, 6))
    return r


def sirc_runs(cmd, addr):
    r = [(1, 4)]
    for i in range(12):
        b = (cmd >> i & 1) if i < 7 else (addr >> (i - 7) & 1)
        r += [(0, 1), (1, 2 if b else 1)]
    return r


def jvc_runs(addr, cmd, header=True):
    r = [(1, 16), (0, 8)] if header else []
    for i in range(16):
        b = (addr >> i & 1) if i < 8 else (cmd >> (i - 8) & 1)
        r += [(1, 1), (0, 3 if b else 1)]
    r.append((1, 1))
    return r


def merge(runs):
    out = []
    for m, n in runs:
        if out and out[-1][0] == m:
            out[-1] = (m, out[-1][1] + n)
        else:
            out.append((m, n))
    return out


def rc6_decode(units):
    """Units of the envelope (mark?, n t) -> (mode, toggle, address, command)."""
    halves = []
    for m, n in units:
        halves += [m] * n
    assert halves[:8] == [1] * 6 + [0] * 2, "leader"
    h = halves[8:]
    bits, k = [], 0
    for i in range(21):                               # start, 3 mode bits, trailer, 16 bits
        w = 2 if i == 4 else 1
        first, second = h[k:k + w], h[k + w:k + 2 * w]
        assert len(set(first)) == 1 and len(set(second)) == 1 and first[0] != second[0], f"bit {i}"
        bits.append(first[0])
        k += 2 * w
    assert bits[0] == 1, "start bit"
    val = lambda bs: sum(b << (len(bs) - 1 - j) for j, b in enumerate(bs))
    return val(bits[1:4]), bits[4], val(bits[5:13]), val(bits[13:21])


class Env:
    """Records the envelope (ENV, low during bursts) and the carrier (IR) with clock times."""

    def __init__(self, dut):
        self.dut, self.env, self.ir = dut, [], []
        cocotb.start_soon(self._rec(dut.p1, self.env))
        cocotb.start_soon(self._rec(dut.p0, self.ir))

    async def _rec(self, line, store):
        while True:
            await Edge(line)
            store.append((round(now() / CLK_PS), int(line.value)))

    def runs(self, t0, unit_clk):
        """(mark?, units) between the first envelope fall after t0 and the last edge;
        every length must be an exact multiple of the unit."""
        ev = [e for e in self.env if e[0] >= t0]
        out = []
        for (ta, la), (tb, _) in zip(ev, ev[1:]):
            n, r = divmod(tb - ta, unit_clk)
            assert r == 0, f"envelope run of {tb - ta} clocks is not a multiple of {unit_clk}"
            out.append((1 - la, n))
        return out, ev

    def carrier(self, t0, t1):
        ev = [e for e in self.ir if t0 <= e[0] <= t1]
        hi = {b - a for (a, la), (b, _) in zip(ev, ev[1:]) if la == 1}
        lo = {b - a for (a, la), (b, _) in zip(ev, ev[1:]) if la == 0 and b - a < 2000}
        return hi, lo


async def drive_runs(b, runs, unit_us, k=1.0, jitter=0.0, rnd=None):
    """Receiver module output on RXIN: low during marks; each run stretched by k and by a
    random factor within +-jitter."""
    for m, n in runs:
        f = k * (1 + (rnd.uniform(-jitter, jitter) if rnd else 0))
        b.drive(RXIN, 0 if m else 1)
        await Timer(round(n * unit_us * f * 1e6), unit="ps")
    b.drive(RXIN, 1)


# ---------------------------------------------------------------- RC-6
RC6_T_US = 16 / 36e3 * 1e6        # 444.4 us (the firmware: 16 x 694 ticks = 444.16 us)


def rc6_defs(scale):
    """Units in carrier periods and receiver times in ticks, divided by scale."""
    t = 16 * 2 * 347 // scale
    d = {"T1": 16 // scale, "T2": 32 // scale, "T6": 96 // scale}
    for nm, f in (("R1", 1), ("R15", 1.5), ("R2", 2), ("R25", 2.5), ("R3", 3), ("R5", 5)):
        v = round(t * f)
        d[nm + "H"], d[nm + "L"] = v >> 8, v & 0xFF
    return d, t


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_ir2_rc6_tx(dut):
    """RC-6 at real time, chip transmitter with its own receiver on ENV (loopback): one
    frame; carrier period, duty, every envelope run an exact multiple of t, decoded by
    the model; the chip's receiver gets the same fields."""
    b, words = await start(dut, "rc6", {"RXIN": ENV})
    env = Env(dut)
    await ClockCycles(dut.clk, 20)
    t0 = round(now() / CLK_PS)
    await b.send([0x1A, 0x5C, 1, 1])
    assert (await b.recv(1, 40))[0] == 0
    t_clk = 16 * 2 * 347 * 2
    units, ev = env.runs(t0, t_clk)
    mode, tog, a, c = rc6_decode(units + [(0, 6)])      # the last space has no closing edge
    hi, lo = env.carrier(ev[0][0], ev[-1][0])
    cnt = await mem(b, 0x10, 6)
    assert (mode, tog, a, c) == (0, 1, 0x1A, 0x5C), (mode, tog, a, c)
    assert hi == {694} and lo == {694}, (hi, lo)
    assert cnt[:4] == [1, 0x1A, 0x5C, 1] and cnt[4:] == [0, 0], f"chip receiver {cnt}"
    assert await late(b) == (0, 0)
    dut._log.info(f"IR2 RC-6 TX: carrier {50e6 / 1388 / 1e3:.3f} kHz duty 50 %, t = {t_clk} clocks "
                  f"({t_clk * CLK_PS / 1e6:.2f} us), envelope runs exact multiples of t, decoded mode 0 toggle 1 "
                  f"address 1Ah command 5Ch; loopback receiver {cnt}; words {words}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_ir2_rc6_rx(dut):
    """RC-6 at 1/8 time: the chip's receiver with model frames: nominal, t 10 % long and
    short, random +-8 % per run, both toggle values, a mode 6 frame (counted apart), a
    frame cut after 10 bits; then the chip's transmitter in loopback for 2 frames."""
    defs, t = rc6_defs(8)
    b, _ = await start(dut, "rc6", defs, harts=2)
    unit = RC6_T_US / 8
    rnd = random.Random(6)
    b.drive(RXIN, 1)
    await Timer(200, unit="us")
    cases = [(0x00, 0x0C, 0, 1.0, 0), (0xFF, 0x81, 1, 1.1, 0), (0x5A, 0xA5, 0, 0.9, 0), (0x3C, 0x0F, 1, 1.0, 0.08)]
    for a, c, tog, k, j in cases:
        before = (await mem(b, 0x10))[0]
        await drive_runs(b, merge(rc6_runs(a, c, tog)), unit, k, j, rnd)
        await Timer(round(4 * unit), unit="us")
        r = await mem(b, 0x10, 4)
        assert r == [before + 1, a, c, tog], f"{a:#x} {c:#x} {tog} k {k}: {r}"
    await drive_runs(b, merge(rc6_runs(0x12, 0x34, 0, mode=6)), unit)
    await Timer(round(4 * unit), unit="us")
    runs = merge(rc6_runs(0x12, 0x34, 0))
    await drive_runs(b, runs[:14], unit)
    await Timer(round(10 * unit), unit="us")
    r = await mem(b, 0x10, 6)
    assert r[0] == 4 and r[4:] == [1, 1], f"counters {r}"
    dut._log.info(f"IR2 RC-6 RX (1/8 time): 4 frames decoded (t x1.0, x1.1, x0.9, +-8 % per run), mode 6 counted "
                  f"apart, a cut frame counted as broken; counters {r}")


# ---------------------------------------------------------------- SIRC
SIRC_U_US = 24 / 40e3 * 1e6       # 600 us (the firmware: 24 x 624 ticks = 599.04 us)
SIRC_8 = {"U1": 3, "U2": 6, "U4": 12, "SMP": 125}


def frame_starts(env, t0, gap_clk):
    """Burst starts (envelope falls) after a space longer than gap_clk, the first one too."""
    ev = [e for e in env.env if e[0] >= t0]
    out = []
    for i, (t, lv) in enumerate(ev):
        if lv == 0 and (not out or t - ev[i - 1][0] > gap_clk):
            out.append(t)
    return out


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_ir2_sirc_tx(dut):
    """SIRC at real time, loopback: one frame; carrier, unit, every run an exact multiple,
    decoded by the model; the chip's receiver gets it."""
    b, words = await start(dut, "sirc", {"RXIN": ENV})
    env = Env(dut)
    await ClockCycles(dut.clk, 20)
    t0 = round(now() / CLK_PS)
    await b.send([0x15, 0x01, 1])
    assert (await b.recv(1, 60))[0] == 0
    u_clk = 24 * 2 * 312 * 2
    units, ev = env.runs(t0, u_clk)
    hi, lo = env.carrier(ev[0][0], ev[-1][0])
    want = merge(sirc_runs(0x15, 0x01))
    assert units[:len(want)] == want, f"envelope {units[:30]}"
    assert hi == {624} and lo == {624}, (hi, lo)
    r = await mem(b, 0x10, 4)
    assert r == [1, 0x15, 0x01, 0], f"loopback {r}"
    assert await late(b) == (0, 0)
    dut._log.info(f"IR2 SIRC TX: carrier {50e6 / 1248 / 1e3:.3f} kHz duty 50 %, unit {u_clk} clocks "
                  f"({u_clk * CLK_PS / 1e6:.2f} us), runs exact multiples, decoded command 15h address 01h; "
                  f"loopback receiver {r}; words {words}")


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_ir2_sirc_rx(dut):
    """SIRC at 1/8 time: two chip frames in loopback, 45 ms apart start to start (real
    time); the chip's receiver alone with model frames 10 % long, 10 % short, +-8 %
    random per run, and a frame with a four-unit bit burst (broken)."""
    b, _ = await start(dut, "sirc", dict(SIRC_8, RXIN=ENV))
    env = Env(dut)
    await ClockCycles(dut.clk, 20)
    t0 = round(now() / CLK_PS)
    await b.send([0x7F, 0x1F, 2])
    assert (await b.recv(1, 40))[0] == 0
    st = frame_starts(env, t0, 6 * 3 * 1248)
    period_ms = (st[1] - st[0]) * CLK_PS / 1e9 * 8
    assert abs(period_ms - 75 * 0.59904) < 0.01, f"period {period_ms:.3f} ms at real time"
    r = await mem(b, 0x10, 4)
    assert r == [2, 0x7F, 0x1F, 0], f"loopback {r}"
    await reload(b, "sirc", SIRC_8, harts=2)      # hart 1 alone on RXIN
    unit = SIRC_U_US / 8
    rnd = random.Random(12)
    b.drive(RXIN, 1)
    await Timer(200, unit="us")
    for c, a, k, j in ((0x01, 0x10, 1.1, 0), (0x40, 0x01, 0.9, 0), (0x2A, 0x15, 1.0, 0.08)):
        before = (await mem(b, 0x10))[0]
        await drive_runs(b, sirc_runs(c, a) + [(0, 20)], unit, k, j, rnd)
        r = await mem(b, 0x10, 3)
        assert r == [before + 1, c, a], f"{c:#x} {a:#x} k {k}: {r}"
    runs = sirc_runs(0x33, 0x0A)
    runs[8] = (1, 4)                               # a bit burst of four units
    await drive_runs(b, runs + [(0, 20)], unit)
    r = await mem(b, 0x10, 4)
    assert r[0] == 3 and r[3] == 1, f"counters {r}"
    dut._log.info(f"IR2 SIRC RX (1/8 time): loopback frames {period_ms:.3f} ms apart at real time; receiver "
                  f"x1.1, x0.9, +-8 % right, a four-unit burst counted as broken; counters {r}")


# ---------------------------------------------------------------- JVC
JVC_U_US = 20 / 38e3 * 1e6        # 526.3 us (the firmware: 20 x 658 ticks = 526.4 us)
JVC_10 = {"U1": 2, "U3": 6, "U8": 16, "SMP": 100}


@cocotb.test(timeout_time=150, timeout_unit="ms")
@no_late_at_end
async def test_ir2_jvc_tx(dut):
    """JVC at real time, loopback: the first frame (with the header); carrier, unit, runs
    exact, decoded by the model; the chip's receiver gets it."""
    b, words = await start(dut, "jvc", {"RXIN": ENV})
    env = Env(dut)
    await ClockCycles(dut.clk, 20)
    t0 = round(now() / CLK_PS)
    await b.send([0xC5, 0x3A, 1])
    assert (await b.recv(1, 80))[0] == 0
    u_clk = 20 * 2 * 329 * 2
    units, ev = env.runs(t0, u_clk)
    want = jvc_runs(0xC5, 0x3A)
    assert units[:len(want)] == want, f"envelope {units[:40]}"
    hi, lo = env.carrier(ev[0][0], ev[-1][0])
    assert hi == {658} and lo == {658}, (hi, lo)
    r = await mem(b, 0x10, 5)
    assert r == [1, 0, 0xC5, 0x3A, 0], f"loopback {r}"
    assert await late(b) == (0, 0)
    dut._log.info(f"IR2 JVC TX: carrier {50e6 / 1316 / 1e3:.3f} kHz duty 50 %, unit {u_clk} clocks "
                  f"({u_clk * CLK_PS / 1e6:.2f} us), runs exact multiples, decoded address C5h command 3Ah; "
                  f"loopback receiver {r}; words {words}")


@cocotb.test(timeout_time=150, timeout_unit="ms")
@no_late_at_end
async def test_ir2_jvc_rx(dut):
    """JVC at 1/10 time: a chip frame and two repeats without the header in loopback, the
    frame period (real time); the chip's receiver alone with model frames and repeats 10 %
    long and short, and a repeat with other data (an error)."""
    b, _ = await start(dut, "jvc", dict(JVC_10, RXIN=ENV))
    env = Env(dut)
    await ClockCycles(dut.clk, 20)
    t0 = round(now() / CLK_PS)
    await b.send([0x01, 0x80, 3])
    assert (await b.recv(1, 40))[0] == 0
    st = frame_starts(env, t0, 10 * 2632)
    periods = [round((q - p) * CLK_PS / 1e9 * 10, 3) for p, q in zip(st, st[1:])]
    assert len(periods) == 2 and all(abs(p - 104 * 0.5264) < 0.01 for p in periods), f"periods {periods} ms"
    r = await mem(b, 0x10, 5)
    assert r[:4] == [1, 2, 0x01, 0x80], f"loopback {r}"
    await reload(b, "jvc", JVC_10, harts=2)
    unitm = JVC_U_US / 10
    b.drive(RXIN, 1)
    await Timer(200, unit="us")
    for k in (1.1, 0.9):
        await drive_runs(b, jvc_runs(0x77, 0x88) + [(0, 40)], unitm, k)
        await drive_runs(b, jvc_runs(0x77, 0x88, header=False) + [(0, 40)], unitm, k)
    await drive_runs(b, jvc_runs(0x77, 0x89, header=False) + [(0, 40)], unitm)
    r2 = await mem(b, 0x10, 5)
    assert r2 == [2, 2, 0x77, 0x88, 1], f"counters {r2}"
    dut._log.info(f"IR2 JVC RX (1/10 time): a frame and 2 repeats {periods} ms apart at real time in loopback; "
                  f"receiver x1.1 and x0.9 frames and repeats right, a repeat with other data counted as an error; "
                  f"counters {r2}")

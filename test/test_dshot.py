# DShot600 펌웨어(dshot.pe)의 frame 폭, checksum, bidirectional GCR 응답 해독을 공개 설명과 Betaflight 해독기에서 쓴 ESC 모델로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/dshot.pe. Run from a private run directory (docs/dshot.md),
COCOTB_TEST_MODULES=test_dshot; DSHOT_FW selects another firmware file (controls).

DShot has no standard document. The ESC model below is written from:
- brushlesswhoop.com, "DShot and Bidirectional DShot": DShot600 bit 1.67 us, T1H 1.25 us,
  T0H 0.625 us; frame = 11-bit throttle, telemetry bit, 4-bit checksum
  (value ^ value >> 4 ^ value >> 8) & 0xF, MSB first; worked example throttle 1046 ->
  1000001011000110, bidirectional 1000001011001001. Bidirectional: inverted signal and
  inverted checksum; the ESC answers about 30 us after the frame with 21 bits at 5/4 of
  the bit rate: a start 0, then the GCR code of the 16-bit value as transitions; GCR
  table 0:19 1:1B 2:12 3:13 4:1D 5:15 6:16 7:17 8:1A 9:09 A:0A B:0B C:1E D:0D E:0E F:0F.
- Betaflight src/main/drivers/dshot_bitbang_decode.c: the reply's first bit is a start
  bit, 20 GCR bits follow, and a reply is valid when the XOR of its four nibbles is 0xF
  (the reply checksum is inverted). brushlesswhoop says the reply checksum is computed
  "as in uninverted DShot"; the model follows Betaflight, which decodes real ESCs.
The model accepts a bit when its period is 1.67 us +-3 % and the high (low, inverted)
part is within +-5 % of T0H or T1H; these windows are the test's own (no document gives
any). The firmware's exact widths (16, 31, 42 ticks) are asserted to the clock.
Results are printed as 'DSHOT ...' lines; DSHOT_DEBUG=1 also prints every edge of DP.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import Edge, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

FW = os.environ.get("DSHOT_FW", os.path.join(HERE, "..", "firmware", "dshot.pe"))
DP = 0
BIDIR = {"BIDIR": 1, "LEAD": 0, "TRAIL": 0xFF, "DX": 0xFF, "CX": 15}
BIT_NS, T0H_NS, T1H_NS = 1666.7, 625.0, 1250.0
GCR = [0x19, 0x1B, 0x12, 0x13, 0x1D, 0x15, 0x16, 0x17, 0x1A, 0x09, 0x0A, 0x0B, 0x1E, 0x0D, 0x0E, 0x0F]


def csum(v12, inverted=False):
    c = (v12 ^ (v12 >> 4) ^ (v12 >> 8)) & 0xF
    return (~c & 0xF) if inverted else c


def frame(throttle, telem=0, inverted=False):
    v = (throttle << 1) | telem
    return (v << 4) | csum(v, inverted)


def erpm_value(e, m):
    """16-bit eRPM reply value eeem mmmm mmmm cccc with the Betaflight checksum."""
    v12 = (e << 9) | m
    n = (v12 >> 8) ^ ((v12 >> 4) & 15) ^ (v12 & 15)
    return (v12 << 4) | (~n & 15)


def gcr_of(value):
    """20-bit GCR code of a 16-bit value, high nibble first."""
    gcr = 0
    for k in range(3, -1, -1):
        gcr = (gcr << 5) | GCR[(value >> (4 * k)) & 15]
    return gcr


def levels_of(gcr):
    """21 line levels: start 0, then a change of level for every GCR 1."""
    lv, out = 0, [0]
    for i in range(19, -1, -1):
        if (gcr >> i) & 1:
            lv ^= 1
        out.append(lv)
    return out


def reply_levels(value):
    return levels_of(gcr_of(value))


async def load(b, defines=None):
    with open(FW, encoding="utf8") as f:
        words, labels = assemble(f.read(), defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    return words


class Esc:
    """ESC side: records the chip's edges on DP, decodes each 16-bit frame by pulse width
    and, in bidirectional mode, answers each frame (reply value from a queue)."""

    def __init__(self, b, inverted):
        self.b, self.inv = b, inverted
        self.line = b.line(DP)
        self.edges, self.frames, self.errors = [], [], []
        self.replies = []            # per frame: None (no reply) or dict(value, clock, jitter, levels)
        self.driving = False
        self.task = cocotb.start_soon(self._run())
        self.mon = cocotb.start_soon(self._mon()) if os.environ.get("DSHOT_DEBUG") else None

    async def _mon(self):
        while True:
            await Edge(self.line)
            cocotb.log.info(f"edge {int(self.line.value)} at {get_sim_time('ps') / 1e6:.3f} us "
                            f"oe {int(self.b.dut.uio_oe.value) & 1} ext {self.b.oe & 1}")

    async def _run(self):
        lead = FallingEdge if self.inv else RisingEdge
        while True:
            starts = []
            widths = []
            for k in range(16):
                await lead(self.line)
                t0 = get_sim_time("ps")
                starts.append(t0)
                await (RisingEdge if self.inv else FallingEdge)(self.line)
                widths.append((get_sim_time("ps") - t0) / 1000)
            bits, v = [], 0
            for k, w in enumerate(widths):
                if abs(w - T1H_NS) <= 0.05 * T1H_NS:
                    bit = 1
                elif abs(w - T0H_NS) <= 0.05 * T0H_NS:
                    bit = 0
                else:
                    self.errors.append(f"pulse {k} {w:.0f} ns")
                    bit = 0
                v = (v << 1) | bit
            per = [(b - a) / 1000 for a, b in zip(starts, starts[1:])]
            bad = [p for p in per if abs(p - BIT_NS) > 0.03 * BIT_NS]
            if bad:
                self.errors.append(f"bit periods {bad[:3]} ns")
            ok = (v & 15) == csum(v >> 4, self.inv)
            self.frames.append((v, ok, [round(x / CLK_PS) for x in starts],
                                [round(w * 1000 / CLK_PS) for w in widths]))
            if self.inv and self.replies:
                r = self.replies.pop(0)
                if r is not None and ok:            # no reply to a frame with a bad checksum
                    end = starts[-1] + BIT_NS * 1000
                    await Timer(round(end + 30e6 - get_sim_time("ps")), unit="ps")
                    await self._reply(r)

    async def _reply(self, r):
        tb = 1e9 / 750e3 * 1000 * (1 + r.get("clock", 0.0))      # ps per reply bit
        jit = r.get("jitter", 0)
        levels = r.get("levels") or reply_levels(r["value"])
        rng = random.Random(r.get("seed", 1))
        t = get_sim_time("ps")
        for i, lv in enumerate(levels):
            self.b.drive(DP, lv)
            stretch = r.get("stall", {}).get(i, 1)
            nxt = t + tb * stretch + (rng.uniform(-jit, jit) if jit else 0)
            await Timer(round(nxt - get_sim_time("ps")), unit="ps")
            t += tb * stretch
        self.b.drive(DP, None)       # release: the pull-up takes the line high


async def command(b, throttle, telem=0):
    v = (throttle << 1) | telem
    await b.send([v >> 8, v & 0xFF])


def check_exact(fr, inverted):
    """Clock-exact widths: bit starts 84 clocks apart, pulses 32 (0) or 62 (1) clocks."""
    v, ok, starts, widths = fr
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    assert all(g == 84 for g in gaps), f"bit starts {gaps}"
    want = [62 if (v >> (15 - k)) & 1 else 32 for k in range(16)]
    assert widths == want, f"pulse widths {widths}, want {want}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_dshot_normal(dut):
    """BIDIR = 0: frames for throttle 0, 48, 1046 (the brushlesswhoop example), 2047
    with and without the telemetry bit; each decoded by the ESC model, checksum right,
    every width exact to the clock."""
    b = Bench(dut)
    await b.start()
    await load(b)
    esc = Esc(b, inverted=False)
    cmds = [(0, 0), (48, 0), (1046, 0), (1046, 1), (2047, 1), (1000, 0)]
    for th, t in cmds:
        await command(b, th, t)
        await Timer(60, unit="us")
    assert not esc.errors, esc.errors
    got = [f[0] for f in esc.frames]
    want = [frame(th, t) for th, t in cmds]
    dut._log.info(f"DSHOT normal: frames {[f'{x:016b}' for x in got]}")
    assert got == want, ([hex(x) for x in got], [hex(x) for x in want])
    assert frame(1046) == 0b1000001011000110
    for fr in esc.frames:
        assert fr[1]
        check_exact(fr, False)
    assert ((await b.status())[3] >> 3) & 1 == 0, "late flag"


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_dshot_bidir(dut):
    """BIDIR = 1: inverted frames with the inverted checksum (example 1000001011001001),
    then the ESC model's GCR replies: several eRPM values with the ESC clock at 0, +5,
    -5, +10, -10 % and +-80 ns jitter per edge; no reply (status 1); a run of 5 bits
    (status 2); a 5-bit group 11111 that is no GCR code (status 3); a wrong checksum
    (status 4)."""
    b = Bench(dut)
    await b.start()
    await load(b, BIDIR)
    esc = Esc(b, inverted=True)
    rng = random.Random(600)
    cases = []
    for clk in (0.0, 0.05, -0.05, 0.10, -0.10, 0.0, 0.0):
        e, m = rng.randrange(8), rng.randrange(512)
        val = erpm_value(e, m)
        cases.append((dict(value=val, clock=clk, jitter=80_000, seed=rng.randrange(99)), (0, val)))
    cases.append((None, (1, 0)))
    val = erpm_value(3, 0x155)
    lv = reply_levels(val)
    one = next(i for i in range(1, 20) if lv[i - 1] != lv[i] != lv[i + 1])
    cases.append((dict(value=val, stall={one: 3.7}), (2, 0)))      # a run of 3.7 bits
    cases.append((dict(value=val, levels=levels_of((0x1F << 15) | (gcr_of(val) & 0x7FFF))),
                  (3, None)))                                     # first group 11111
    bad = val ^ 1                               # checksum off by one bit
    cases.append((dict(value=bad), (4, bad)))
    throttles = [rng.randrange(48, 2048) for _ in cases]
    for (r, want), th in zip(cases, throttles):
        esc.replies.append(r)
        await command(b, th, 0)
        got = await b.recv(3, timeout_ms=5)
        st, value = got[0], got[1] << 8 | got[2]
        dut._log.info(f"DSHOT bidir: reply {r and {k: v for k, v in r.items() if k != 'levels'}} "
                      f"-> status {st} value {value:04x}")
        assert st == want[0], (got, want)
        if want[1] is not None:
            assert value == want[1], (hex(value), hex(want[1]))
    assert not esc.errors, esc.errors
    got = [f[0] for f in esc.frames]
    assert got == [frame(th, 0, True) for th in throttles], [hex(x) for x in got]
    assert frame(1046, 0, True) == 0b1000001011001001
    for fr in esc.frames:
        assert fr[1]
        check_exact(fr, True)
    e, m = 3, 0x155
    dut._log.info(f"DSHOT bidir: eRPM example e={e} m={m:#x}: period {m << e} us")
    assert ((await b.status())[3] >> 3) & 1 == 0, "late flag"

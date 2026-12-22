# XY2-100 galvo 송신 펌웨어(xy2.pe)를 공개 설명으로 쓴 수신 모델로 판정하는 cocotb 시험: 20 bit frame, type 001, 짝수 parity, SYNC, clock 주기와 data setup/hold
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/xy2.pe (docs/xy2.md). Run from a private run directory with
COCOTB_TEST_MODULES=test_xy2; XY2_FW selects another firmware file (controls).

The receiver model is written from two public descriptions of XY2-100 that agree (the
sigrok xy2-100 decoder and the ScannerMAX Mach-DSP manual; there is no public standard
text), not from the firmware: DATA and SYNC are taken at each falling edge of CLOCK; SYNC
low marks bit 19, the last of a 20-bit frame; bits 0-2 are the type, 001 for a 16-bit
position; bits 3-18 the position, MSB first; bit 19 makes the parity of the 20 bits even;
XY2-100 runs at up to 2 MHz.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, late, load  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("XY2_FW", os.path.join(HERE, "..", "firmware", "xy2.pe"))
CLK, SYNC, XD, YD = 0, 1, 2, 3
CLK_NS = 20


def fw():
    with open(FW, encoding="utf8") as f:
        return f.read()


def decode(ck, sy, xd, yd):
    """Frames as the receiver takes them: list of (x bits, y bits); also bits before the
    first SYNC low are dropped (a frame starts after a SYNC-low bit)."""
    falls = [c for c, v in ck.ev[1:] if v == 0]
    frames, cur, started = [], [], False
    for c in falls:
        s = sy.level_at(c)
        cur.append((xd.level_at(c), yd.level_at(c)))
        if s == 0:
            if started:
                frames.append(cur)
            started, cur = True, []
    return frames


def value(bits):
    """Type (bits 0-2), position (3-18, MSB first), parity even over all 20 bits."""
    t = bits[0] << 2 | bits[1] << 1 | bits[2]
    pos = 0
    for b in bits[3:19]:
        pos = pos << 1 | b
    return t, pos, sum(bits) % 2 == 0


async def run(dut, points, period):
    b = Bench(dut)
    await b.start()
    pins = [Edges(b, p) for p in (CLK, SYNC, XD, YD)]
    fb = []
    for x, y in points:
        fb += [x >> 8, x & 0xFF, y >> 8, y & 0xFF]
    await b.xfer([0x40, 0] + fb + [0] * (len(fb) % 2))
    await load(b, fw(), 1, data={0x00: len(points), 0x01: period})
    p = period or 13
    await Timer(int((len(points) * 2 + 3) * 20 * p * 40), unit="ns")
    lt = (await late(b))[0]
    return pins, lt


def timing(ck, xd, yd, sy):
    ev = ck.ev[1:]
    highs = [b[0] - a[0] for a, b in zip(ev, ev[1:]) if a[1] == 1 and b[1] == 0]
    lows = [b[0] - a[0] for a, b in zip(ev, ev[1:]) if a[1] == 0 and b[1] == 1]
    rises = [c for c, v in ev if v == 1]
    falls = [c for c, v in ev if v == 0]
    lat, setup, hold = 0, 10 ** 9, 10 ** 9
    for line in (xd, yd, sy):
        for c, _ in line.ev[1:]:
            r = max((x for x in rises if x <= c), default=None)
            f_next = min((x for x in falls if x >= c), default=None)
            f_prev = max((x for x in falls if x <= c), default=None)
            if r is None or f_next is None:
                continue
            lat = max(lat, c - r)
            setup = min(setup, f_next - c)
            if f_prev is not None:
                hold = min(hold, c - f_prev)
    return min(highs[1:]), max(highs[1:]), min(lows[1:]), max(lows[1:]), lat, setup, hold


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_xy2_frames(dut):
    """Eight points (corners, centre, extremes; positions with odd and even parity) played
    twice at the default period: every frame 20 bits with SYNC low only on bit 19, type
    001, even parity, X and Y in list order; CLOCK widths, data change after the rising
    edge, setup and hold around the falling edge, in clocks; one point; late flag 0."""
    pts = [(0x8000, 0x8000), (0x0000, 0xFFFF), (0xFFFF, 0x0000), (0x1234, 0xFEDC),
           (0x7FFF, 0x8001), (0x0001, 0x0003), (0xA5A5, 0x5A5A), (0x00FF, 0xFF00)]
    for points in (pts, [(0x4321, 0x8765)]):
        (ck, sy, xd, yd), lt = await run(dut, points, 0)
        frames = decode(ck, sy, xd, yd)
        assert len(frames) >= len(points) + 1, len(frames)
        k0 = None
        for i, fr in enumerate(frames):
            assert len(fr) == 20, (i, len(fr))
            tx, px, okx = value([a for a, _ in fr])
            ty, py, oky = value([b for _, b in fr])
            assert tx == ty == 1 and okx and oky, (i, tx, ty, okx, oky)
            if k0 is None:
                k0 = points.index((px, py))
            assert (px, py) == points[(k0 + i) % len(points)], (i, hex(px), hex(py))
        assert lt == 0
    hmin, hmax, lmin, lmax, lat, setup, hold = timing(ck, xd, yd, sy)
    period = hmin + lmin
    f = 1e3 / (period * CLK_NS)
    assert f <= 2.0 and hmin == hmax and lmin == lmax, (hmin, hmax, lmin, lmax)
    assert setup >= 4 and hold >= 4, (setup, hold)
    dut._log.info(f"XY2-100: {len(frames)} frames checked; CLOCK high {hmin} low {lmin} clocks "
                  f"({f:.3f} MHz, frames {f * 1e3 / 20:.1f} kHz); DATA/SYNC change at most {lat} "
                  f"clocks after the rising edge, setup {setup} clocks before and hold {hold} "
                  f"clocks after the falling edge")


@cocotb.test(timeout_time=100, timeout_unit="ms")
# the sweep goes on to settings that are late on purpose; the test reads the flag per setting
@late_on_purpose
async def test_xy2_period_sweep(dut):
    """PERIOD 12 to 25 ticks: 13 and up keep a constant clock and late 0; 12 (2.08 MHz) runs
    late. Every frame decodes right at every period."""
    rows = []
    pts = [(0x1111, 0xEEEE), (0x8000, 0x7FFF), (0xC3C3, 0x3C3C)]
    for period in (25, 16, 14, 13, 12):
        (ck, sy, xd, yd), lt = await run(dut, pts, period)
        frames = decode(ck, sy, xd, yd)
        ok = len(frames) >= 3 and all(len(fr) == 20 and value([a for a, _ in fr])[2]
                                      and value([b for _, b in fr])[2] for fr in frames)
        hmin, hmax, lmin, lmax, lat, setup, hold = timing(ck, xd, yd, sy)
        rows.append((period, round(1e3 / (period * 40), 3), ok, lt, hmin + lmin, hmax + lmax))
        assert ok, rows
        # type 001 and the positions sent, in list order (as test_xy2_frames), at every period
        k0 = None
        for i, fr in enumerate(frames):
            tx, px, _ = value([a for a, _ in fr])
            ty, py, _ = value([b for _, b in fr])
            assert tx == ty == 1, (period, i, tx, ty)
            if k0 is None:
                k0 = pts.index((px, py))
            assert (px, py) == pts[(k0 + i) % len(pts)], (period, i, hex(px), hex(py))
        if period >= 13:
            # not late: a constant bit, and not faster than the 2 MHz of XY2-100
            assert hmin == hmax and lmin == lmax, rows
            assert 1e3 / ((hmin + lmin) * CLK_NS) <= 2.0, rows
        assert (lt == 0) == (period >= 13), rows
    dut._log.info(f"XY2-100 period sweep (ticks, MHz, frames right, late, bit clocks min/max): {rows}")

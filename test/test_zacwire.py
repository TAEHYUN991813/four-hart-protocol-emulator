# ZACwire 수신 펌웨어(zacwire.pe)를 ZMD/IST 기술 노트로 쓴 TSic 송신 모델로 판정하는 cocotb 시험: 두 packet 11 bit 온도, strobe 표본 시점 경계, bit 창 변화, parity·형식·time-out 오류
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/zacwire.pe (docs/zacwire.md). Run from a private run directory with
COCOTB_TEST_MODULES=test_zacwire; ZACWIRE_FW selects another firmware file (controls).

The sensor model is written from ZMD AG and IST AG, "TSic Technical Notes - ZACwire
Digital Output", Rev. 2.3 (October 17, 2006), not from the firmware: the line idles
high; a packet is a start bit, 8 data bits MSB first and an even parity bit; a bit window
is nominally 125 us; every bit starts with a falling edge; the start bit has a 50 % duty
cycle, a 1 75 %, a 0 25 % (the duty cycle is the high part, after the low part: the
reader takes the line Tstrobe, the start bit's low time, after each falling edge, and
"the data present on the signal at this time is the bit"); a temperature is two packets,
the first 00000 and bits 10 to 8, the second bits 7 to 0, with a half bit window high
(stop) between them; the example packet 0x96 has the parity bit 0.
"""
import os
import sys

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import late, load  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("ZACWIRE_FW", os.path.join(HERE, "..", "firmware", "zacwire.pe"))
ZAC = 0
OK, E_CMD, E_TO, E_FRM, E_PAR, E_FMT = 0xA0, 0xE0, 0xE2, 0xE4, 0xE5, 0xE6


def fw():
    with open(FW, encoding="utf8") as f:
        return f.read()


def parity_bit(byte):
    """Even parity over the 8 data bits and the parity bit."""
    return bin(byte & 0xFF).count("1") & 1


class Tsic:
    """The TSic output: push-pull, idle high."""

    def __init__(self, b, window_us=125.0):
        self.b, self.window_us = b, window_us
        b.drive(ZAC, 1)

    async def _level(self, level, us):
        self.b.drive(ZAC, level)
        await Timer(round(us * 1e6), unit="ps")

    async def packet(self, byte, w, low1=0.25, low0=0.75, flip_parity=False):
        """Start bit (low 50 %), 8 data bits MSB first, parity; each bit low first."""
        await self._level(0, w * 0.5)
        await self._level(1, w * 0.5)
        p = parity_bit(byte) ^ (1 if flip_parity else 0)
        for bit in [(byte >> i) & 1 for i in range(7, -1, -1)] + [p]:
            low = low1 if bit else low0
            await self._level(0, w * low)
            await self._level(1, w * (1 - low))

    async def send(self, value=None, first=None, second=None, window_us=None, flip=(False, False), **duty):
        """One temperature transmission: the two packets of an 11-bit value (or the two
        bytes given), half a window high between them."""
        w = window_us or self.window_us
        if value is not None:
            first, second = (value >> 8) & 0x07, value & 0xFF
        await self.packet(first, w, flip_parity=flip[0], **duty)
        await self._level(1, w * 0.5)
        await self.packet(second, w, flip_parity=flip[1], **duty)
        self.b.drive(ZAC, 1)


async def setup(dut, data=None):
    b = Bench(dut)
    await b.start()
    t = Tsic(b)
    await load(b, fw(), 1, data=data)
    return b, t


async def read(b, t, value=None, gap_us=300.0, **kw):
    """Host read command, then (after gap_us of high line) one transmission."""
    await b.send([0x01])
    await Timer(round(gap_us * 1e3), unit="ns")
    await t.send(value, **kw)
    return await b.recv(3, timeout_ms=10)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_zacwire_read(dut):
    """Nominal 125 us window: 11-bit values 0x000, 0x7FF, 0x2FF (about 25 C on a TSic 306),
    0x555, 0x2AA, 0x123 and 0x096 (the note's example packet 0x96, parity bit 0) are read
    with their two bytes; a read asked in the middle of a transmission skips it and takes
    the next one; late flag 0."""
    assert parity_bit(0x96) == 0
    b, t = await setup(dut)
    vals = [0x000, 0x7FF, 0x2FF, 0x555, 0x2AA, 0x123, 0x096]
    got = []
    for v in vals:
        r = await read(b, t, v)
        got.append(r)
        assert r == [OK, v >> 8, v & 0xFF], (hex(v), r)
    # a read that starts inside a transmission: the first is skipped, the second read
    task = cocotb.start_soon(t.send(0x3C3))
    await Timer(700, unit="us")
    await b.send([0x01])
    await task
    await Timer(5, unit="ms")          # 10 Hz in the sensor; shortened here
    await t.send(0x1A5)
    r = await b.recv(3, timeout_ms=10)
    assert r == [OK, 0x01, 0xA5], r
    assert (await late(b))[0] == 0
    dut._log.info(f"ZACwire: {len(vals)} transmissions read at 125 us; a read started 700 us "
                  f"into a transmission skipped it and took the next one")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_zacwire_timing_boundary(dut):
    """Bit windows of 100 and 160 us read right (the reader follows the start bit). The
    sample is at Tstrobe after each falling edge: with the start bit at 50 %, a 1 held low
    for 48 % of its window and a 0 held low for 52 % still read right, and the other side
    of the boundary (a 1 low for 52 %) reads as 0: 0x7FF comes back as 0x000, and the
    parity check passes, since the first byte's parity bit (a 1) is misread too."""
    b, t = await setup(dut)
    rows = []
    for w in (100.0, 160.0):
        r = await read(b, t, 0x5A5, window_us=w)
        rows.append((w, r))
        assert r == [OK, 0x05, 0xA5], (w, r)
    r = await read(b, t, 0x5A5, low1=0.48, low0=0.52)
    rows.append(("48/52 %", r))
    assert r == [OK, 0x05, 0xA5], r
    # every 1 now looks like a 0 at the sample point: 0x7FF reads as 0x000; the parity does
    # not see it, because the parity bit of the first byte (a 1) is misread as well
    r = await read(b, t, 0x7FF, low1=0.52, low0=0.75)
    rows.append(("1 low 52 %", r))
    assert r == [OK, 0x00, 0x00], r
    dut._log.info(f"ZACwire timing (window or duty, answer): {rows}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_zacwire_errors(dut):
    """A wrong parity in the second packet: 0xE5 with both bytes; a first byte with bit 3
    set: 0xE6; no transmission within a time-out of 1 unit (4 ms): 0xE2; an unknown host
    command: 0xE0."""
    b, t = await setup(dut, data={0x00: 1})
    r = await read(b, t, 0x2FF, flip=(False, True))
    assert r == [E_PAR, 0x02, 0xFF], r
    r = await read(b, t, first=0x0A, second=0x55)
    assert r == [E_FMT, 0x0A, 0x55], r
    t0 = get_sim_time("us")
    await b.send([0x01])
    r = await b.recv(3, timeout_ms=10)
    dt = get_sim_time("us") - t0
    assert r == [E_TO, 0, 0] and 4000 <= dt < 5000, (r, dt)
    await b.send([0x42])
    assert await b.recv(1, timeout_ms=1) == [E_CMD]
    dut._log.info(f"ZACwire errors: parity, format, time-out after {dt:.0f} us, unknown command")

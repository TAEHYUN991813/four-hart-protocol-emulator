# DS1302 펌웨어를 데이터시트가 허용하는 범위의 끝(CE 하강 시점, 초 변경과의 겹침, 긴 멈춤, 달력 전부)에서 검사하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Boundary tests of firmware/ds1302.pe, written by the firmware session. Host, judge and AC
limits are those of the frozen ds1302_model.py (2.0 V column); "p." is a page of the DS1302
data sheet, REV: 3/15. DS1302_FW names another firmware file, as in test_ds1302.py."""
import os
from datetime import datetime, timedelta

import cocotb
from cocotb.triggers import Timer

from ds1302_model import (CLOCK_BURST, CTRL, DATE, HOUR, MIN, MS, NS, RAM0, RAM_BURST, RAM_BYTES, SEC, TRICKLE, US,
                          YEAR, Host, bits_lsb, now)
from late_check import no_late_at_end
from test_ds1302 import RD, VCC, boot, report

STEP = int(os.environ.get("DS1302_STEP", "160"))      # ns, step of the two sweeps over a change of the second


class AnyOf(Host):
    """The host with a judge that accepts one of several answers and tells which."""
    alts, which = None, None

    def judge(self, tr):
        if self.alts is None:
            return super().judge(tr)
        err = []
        for i, a in enumerate(self.alts):
            tr.expect = bits_lsb(a)
            try:
                super().judge(tr)
                self.which = i
                return None
            except AssertionError as e:
                err.append(str(e)[-160:])
        raise AssertionError("no legal answer: " + " || ".join(err))

    async def read_any(self, cmd, alts, at=None):
        self.alts = alts
        await self.read(cmd, alts[0], at=at)
        self.alts = None
        return self.which

    async def play_cut(self, cmd, data, nbits, d):
        """A read of nbits bits, CE falling d ns after the last SCLK fall."""
        ev = self.timeline(bits_lsb([cmd]), read_bits=nbits)
        fall = max(t for t, w, v in ev if w == "SCLK" and v == 0)
        ev = sorted([e if e[1:] != ("CE", 0) else (fall + d, "CE", 0) for e in ev], key=lambda e: e[0])
        await self.play(f"read {cmd:02X}h, {nbits} bits, CE low {d} ns after the SCLK fall", ev, bits_lsb([data])[:nbits])

    def fall_after(self, out_bits, **kw):
        """ps from the CE rise to the CE fall of a write."""
        return max(t for t, w, v in self.timeline(out_bits, **kw) if (w, v) == ("CE", 0)) * NS


async def start(dut, second_ms=1000):
    return AnyOf((await boot(dut, second_ms)).link, VCC)


def bcd(n):
    return n // 10 * 16 + n % 10


def enc(t, day, h12=False):
    """The seven time registers of a datetime (Table 3, p. 9), from datetime alone."""
    hour = bcd(t.hour)
    if h12:
        hour = 0x80 | (0x20 if t.hour >= 12 else 0) | bcd((t.hour + 11) % 12 + 1)
    return [bcd(t.second), bcd(t.minute), hour, bcd(t.day), bcd(t.month), day, bcd(t.year % 100)]


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_edge_ce_fall(dut):
    """p. 11 limits the CE fall only from the last SCLK rise (tCCH), so CE may fall at any time
    in the low time of a read, also together with SCLK or while the device turns its driver on.
    Passes when I/O is off 280 ns after every such CE fall and the next read is right."""
    h = await start(dut)
    await h.write(CTRL, 0x00)
    await h.write(RAM0, 0x5A)
    await h.cut_command(RAM0, 0)                       # CE high without a clock
    for i, d in enumerate(list(range(0, 420, 20)) + [500, 640, 800, 999]):
        await h.play_cut(RAM0 + RD, 0x5A, 1 + i % 3, d)
        if i % 5 == 0:
            await h.read(RAM0 + RD, 0x5A)
    await h.read(RAM0 + RD, 0x5A)
    report(dut, h, "CE fall in the low time")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_edge_long_bursts(dut):
    """Bursts longer than the register file, and clock addresses 9 to 30 (p. 6: "no data storage
    capacity"; "Additional SCLK cycles retransmit the data bytes"; p. 8: 8 and 31 registers).
    Passes when a burst read starts again after the last register, further bytes of a burst
    write change nothing, and writes to addresses that do not exist change nothing. That
    they read 00h is the choice of this firmware and of the reference device."""
    h = await start(dut)
    clock = [0x80 | 0x59, 0x59, 0x23, 0x31, 0x12, 0x07, 0x99, 0x00]
    val = [(0x6B * a + 0x2F) & 0xFF for a in range(RAM_BYTES)]
    await h.write(CTRL, 0x00)
    await h.write(TRICKLE, 0xA6)
    await h.write(CLOCK_BURST, clock + [0xFF] * 4, end="tCCH")
    await h.write(RAM_BURST, val + [0x00, 0xFF, 0x55], end="tCCH")
    for a in range(9, 31):
        await h.write(SEC + 2 * a, 0xE0 + a)
    for a in range(9, 31, 3):
        await h.read(SEC + 2 * a + RD, 0x00)
    await h.read(CLOCK_BURST + RD, clock + clock + clock[:2])
    await h.read(RAM_BURST + RD, val + val[:3])
    await h.read(TRICKLE + RD, [0xA6] * 2)
    report(dut, h, "long bursts")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_edge_pause(dut):
    """SCLK from DC (p. 11) with the clock running, SECOND_MS = 1: 3.4 seconds without an SCLK
    edge inside a burst read, inside a burst write and with CE high behind a write.
    Passes when the read gives the time of its CE rise in all bytes (p. 6, 8), the clock went
    on meanwhile, and written time counts from the CE fall (p. 6)."""
    h = await start(dut, 1)
    stop = 3_400_000                                   # ns
    a = datetime(2019, 12, 31, 23, 59, 58)
    reg = lambda n: enc(a + timedelta(seconds=n), 7 if n < 2 else 1) + [0x00]  # noqa: E731
    await h.write(CTRL, 0x00)
    t = await h.write(CLOCK_BURST, reg(0))
    await h.read(CLOCK_BURST + RD, reg(0), stall={27: stop}, at=t + MS // 2)
    n = (now() + 4 * US - t) // MS                     # seconds shown at the next CE rise
    assert (now() + 4 * US - t) % MS > 20 * US and n >= 3, "the test's own phase"
    await h.read(CLOCK_BURST + RD, reg(n))
    t = await h.write(CLOCK_BURST, reg(1), stall={40: stop})
    await h.read(CLOCK_BURST + RD, reg(1), at=t + MS // 2)
    await h.read(CLOCK_BURST + RD, reg(2), at=t + MS + 20 * US)
    # one byte written, then CE high for 2.3 seconds: the seconds go on, the minutes are set at the CE fall
    t0 = t
    t = await h.write(MIN, 0x30, more=[1], stall={16: 2_300_000})
    n = (now() + 4 * US - t0) // MS
    assert (now() + 4 * US - t0) % MS > 20 * US, "the test's own phase"
    want = reg(1 + n)
    want[1] = 0x30
    await h.read(CLOCK_BURST + RD, want)
    report(dut, h, "pauses")


YEAR_END = datetime(2019, 12, 31, 23, 59, 59)          # 11 PM in the 12-hour mode: every register changes


@cocotb.test(timeout_time=1000, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_edge_read_over_change(dut):
    """The CE rise of a burst read swept over the change of the year (SECOND_MS = 1).
    Passes when all eight bytes are the old time or all are the new one (p. 6: "the user
    buffers are synchronized to the internal registers [at] the rising edge of CE"), and the new
    one from some point of the sweep on, not later than 1 % of the second."""
    h = await start(dut, 1)
    old, new = (enc(YEAR_END + timedelta(seconds=n), d, True) + [0x00] for n, d in ((0, 7), (1, 1)))
    await h.write(CTRL, 0x00)
    seen = []
    for x in range(-1000, 9000, STEP):
        t = await h.write(CLOCK_BURST, old)
        seen.append((x, await h.read_any(CLOCK_BURST + RD, [old, new], at=t + MS + x * NS)))
    first = [x for x, w in seen if w == 1]
    dut._log.info(f"DS1302 read over the change: {len(seen)} CE rises, new time from {first[0]} ns after the second on")
    assert all(w == 1 for x, w in seen if x > first[0] + STEP), seen
    assert seen[0][1] == 0 and first[0] <= 10_000, seen
    report(dut, h, "read over the change")


@cocotb.test(timeout_time=1000, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_edge_write_over_change(dut):
    """The CE fall of a write swept over the change of the year (SECOND_MS = 1), the next CE rise
    tCWH (4 us) later and its first SCLK rise tCC (4 us) after that.
    Passes when a write of the year register and the change both take effect, in one of the
    two orders; when a burst write is read back whole; and when a write of the seconds register
    restarts the second."""
    h = await start(dut, 1)
    old, new = (enc(YEAR_END + timedelta(seconds=n), d, True) + [0x00] for n, d in ((0, 7), (1, 1)))
    other = [0x07, 0x45, 0x13, 0x28, 0x02, 0x04, 0x24, 0x00]
    y = lambda r, v: r[:6] + [v, 0x00]  # noqa: E731
    s = lambda r, v: [v] + r[1:]  # noqa: E731
    len1 = h.fall_after(bits_lsb([0, 0]), end="tCCH")
    len8 = h.fall_after(bits_lsb([0] * 9), end="tCCH")
    await h.write(CTRL, 0x00)
    count = {}
    for x in range(-1000, 6000, STEP):
        # year: written before the change (45, then 46) or after it (45)
        t = await h.write(CLOCK_BURST, old)
        await h.write(YEAR, 0x45, at=t + MS + x * NS - len1, end="tCCH")
        w = await h.read_any(CLOCK_BURST + RD, [y(old, 0x45), y(new, 0x46), y(new, 0x45)])
        await h.read(CLOCK_BURST + RD, y(new, 0x45 if w == 2 else 0x46))
        count["year", w] = count.get(("year", w), 0) + 1
        # burst: nothing is left of the time before
        t = await h.write(CLOCK_BURST, old)
        await h.write(CLOCK_BURST, other, at=t + MS + x * NS - len8, end="tCCH")
        await h.read(CLOCK_BURST + RD, other)
        # seconds: the others changed or not, and one second from here
        if x % (4 * STEP) == -1000 % (4 * STEP):
            t = await h.write(CLOCK_BURST, old)
            t = await h.write(SEC, 0x30, at=t + MS + x * NS - len1, end="tCCH")
            w = await h.read_any(CLOCK_BURST + RD, [s(old, 0x30), s(new, 0x30)])
            now_is = (old, new)[w]
            await h.read(CLOCK_BURST + RD, s(now_is, 0x30), at=t + MS - 5 * US)
            await h.read(CLOCK_BURST + RD, s(now_is, 0x31), at=max(t + MS + 10 * US, now() + 5 * US))
            count["seconds", w] = count.get(("seconds", w), 0) + 1
    dut._log.info(f"DS1302 write over the change: {count}")
    assert count.get(("year", 2)) and (count.get(("year", 0)) or count.get(("year", 1))), "the sweep missed the change"
    report(dut, h, "write over the change")


async def one_second_each(h, cases):
    """cases: (datetime, 12-hour mode); the day of week counts through the cases."""
    await h.write(CTRL, 0x00)
    for i, (a, h12) in enumerate(cases):
        b, day = a + timedelta(seconds=1), i % 7 + 1
        nxt = day % 7 + 1 if b.day != a.day else day
        t = await h.write(CLOCK_BURST, enc(a, day, h12) + [0x00])
        await h.read(CLOCK_BURST + RD, enc(b, nxt, h12) + [0x00], at=t + MS + 10 * US)


@cocotb.test(timeout_time=1000, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_edge_months(dut):
    """The last second of the last day of the twelve months and of the day before it (p. 2:
    "automatically adjusted for months with fewer than 31 days"), and every hour of both modes
    (p. 6). SECOND_MS = 1. Passes when the next second is that of Python's datetime."""
    h = await start(dut, 1)
    cases = []
    for m in range(1, 13):
        end = datetime(2027 + m // 12, m % 12 + 1, 1) - timedelta(seconds=1)
        cases += [(end - timedelta(days=1), m % 2 == 1), (end, m % 2 == 0)]
    cases += [(datetime(2026, 8, 9, hr, 59, 59), h12) for h12 in (False, True) for hr in range(24)]
    await one_second_each(h, cases)
    report(dut, h, f"{len(cases)} month ends and hours")


@cocotb.test(timeout_time=1000, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_edge_years(dut):
    """28 February 23:59:59 of the hundred years 00 to 99, 29 February of each tenth leap year and
    31 December of each tenth year (p. 1: "Leap-Year Compensation Valid Up to 2100").
    SECOND_MS = 1. Passes when the next second is that of Python's datetime."""
    h = await start(dut, 1)
    cases = [(datetime(2000 + y, 2, 28, 23, 59, 59), False) for y in range(100)]
    cases += [(datetime(2000 + y, 2, 29, 23, 59, 59), True) for y in range(0, 100, 20)]
    cases += [(datetime(2000 + y, 12, 31, 23, 59, 59), True) for y in range(9, 100, 10)]
    await one_second_each(h, cases)
    report(dut, h, f"{len(cases)} ends of February and of the year")


@cocotb.test(timeout_time=1000, timeout_unit="ms", skip="DS1302_SCALED" not in os.environ)
@no_late_at_end
async def test_ds1302_edge_count_1000(dut):
    """The count of SECOND_MS = 1000, the real clock, on firmware/ds1302_tick10us.pe, whose only
    change is a grid of 10 us instead of 1 ms (one second = 10 ms of simulation).
    Passes when the second changes 10 ms after the write, and again 10 ms later.
    The test loads that file itself unless DS1302_FW names another (a run given only the module
    and the test name used firmware/ds1302.pe, whose second is 1,000 ms, x64 ADD2 2026-12-24)."""
    import test_ds1302
    fw = test_ds1302.FW
    if "DS1302_FW" not in os.environ:
        test_ds1302.FW = os.path.join(os.path.dirname(fw), "ds1302_tick10us.pe")
    try:
        h = await start(dut, 1000)
        a = [0x58, 0x59, 0x09, 0x15, 0x05, 0x03, 0x26, 0x00]
        await h.write(CTRL, 0x00)
        t = await h.write(CLOCK_BURST, a)
        for n, regs in ((1, [0x59] + a[1:]), (2, [0x00, 0x00, 0x10] + a[3:])):
            before = a if n == 1 else [0x59] + a[1:]
            await h.read(CLOCK_BURST + RD, before, at=t + n * 10 * MS - 6 * US)
            await h.read(CLOCK_BURST + RD, regs, at=max(t + n * 10 * MS + 12 * US, now() + 5 * US))
        report(dut, h, "count of 1000")
    finally:
        test_ds1302.FW = fw

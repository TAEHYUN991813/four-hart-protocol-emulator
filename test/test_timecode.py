# PTB DCF77 시간 부호 설명(2차 표 포함)과 IRIG Standard 200-04 로 쓴 독립 송신 모델로 timecode.pe 의 DCF77/IRIG-B 해독을 시간 축소판과 실시간판으로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/timecode.pe. Run from a private run directory (docs/timecode.md),
COCOTB_TEST_MODULES=test_timecode; TC_FW selects another firmware file (controls).

The two transmitter models are written from these sources, not from the firmware:
- DCF77: PTB, "DCF77 time code" web page (second marks of 0.1 s = 0 and 0.2 s = 1 at the
  start of each second, bit 0 always 0, call bit 15, A1 16, Z1/Z2 17/18, A2 19, BCD
  minutes, hours, date with the weekday 1 = Monday, two-digit year, P1/P2/P3 making each
  field's number of ones even), and the bit-by-bit table of the English Wikipedia
  article "DCF77" (secondary: bit 20 always 1, minutes 21-27 with weights 1, 2, 4, 8, 10,
  20, 40, P1 28, hours 29-34, P2 35, day 36-41, weekday 42-44, month 45-49, year 50-57,
  P3 58 over 36-57, no reduction in second 59).
- IRIG-B: IRIG Standard 200-04 (Range Commanders Council, September 2004), 3.2.x and
  6.3: 100 bits a second; binary 0 and index bits 0.2, binary 1 0.5, position identifiers
  0.8 of the 10 ms interval; P0 followed by the reference bit Pr starts a frame, whose
  on-time point is Pr's leading edge; identifiers P1..P9, P0 at bits 9, 19, ..., 99;
  Table 6-5: seconds 1-4 and 6-8, minutes 10-13 and 15-17, hours 20-23 and 25-26, days
  30-33, 35-38 and 40-41, year 50-53 and 55-58, straight binary seconds 80-88 and 90-97,
  LSB first.
Only the data memory addresses and the time unit constants come from the firmware.
Results are printed as 'TC ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import late, load, mem  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("TC_FW", os.path.join(HERE, "..", "firmware", "timecode.pe"))
DIN, IIN = 0, 1
DMIN, DOK, DERR, DLAST = 0x00, 0x07, 0x08, 0x09
ISEC, IOK, IERR, ILAST = 0x10, 0x19, 0x1A, 0x1B


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def bcd(v):
    return (v // 10) << 4 | v % 10


def lsb(v, n):
    return [(v >> i) & 1 for i in range(n)]


# ---------------------------------------------------------------- DCF77 model
def dcf_bits(minute, hour, day, wday, month, year, cest=False, a1=0, a2=0, call=0, rng=None):
    b = [0] + [rng.randrange(2) if rng else 0 for _ in range(14)]
    b += [call, a1, 1 if cest else 0, 0 if cest else 1, a2, 1]
    m, h = lsb(bcd(minute), 7), lsb(bcd(hour), 6)
    b += m + [sum(m) & 1] + h + [sum(h) & 1]
    date = lsb(bcd(day), 6) + lsb(wday, 3) + lsb(bcd(month), 5) + lsb(bcd(year), 8)
    b += date + [sum(date) & 1]
    assert len(b) == 59
    return b


class Dcf:
    """Second marks on DIN: high (carrier reduced) for the bit's width at each second."""

    def __init__(self, b, ms_ps):
        self.b, self.ms = b, ms_ps
        b.drive(DIN, 0)

    async def second(self, width_ms):
        if width_ms:
            self.b.drive(DIN, 1)
            await Timer(round(width_ms * self.ms), unit="ps")
            self.b.drive(DIN, 0)
        await Timer(round((1000 - width_ms) * self.ms), unit="ps")

    async def minute(self, bits, widths=(100, 200)):
        for v in bits:
            await self.second(widths[v] if isinstance(widths, tuple) else widths(v))
        await self.second(0)  # second 59: no mark


# ---------------------------------------------------------------- IRIG-B model
def irig_bits(sec, minute, hour, day, year):
    """100 symbols: 'P' for position identifiers and Pr, else 0/1 (Table 6-5)."""
    s = [0] * 100
    def put(start, v, n):
        for i in range(n):
            s[start + i] = (v >> i) & 1
    put(1, sec % 10, 4); put(6, sec // 10, 3)
    put(10, minute % 10, 4); put(15, minute // 10, 3)
    put(20, hour % 10, 4); put(25, hour // 10, 2)
    put(30, day % 10, 4); put(35, day // 10 % 10, 4); put(40, day // 100, 2)
    put(50, year % 10, 4); put(55, year // 10, 4)
    sbs = hour * 3600 + minute * 60 + sec
    put(80, sbs & 0x1FF, 9); put(90, sbs >> 9, 8)
    s[0] = "P"
    for k in range(9, 100, 10):
        s[k] = "P"
    return s


class Irig:
    def __init__(self, b, ms_ps):
        self.b, self.ms = b, ms_ps
        b.drive(IIN, 0)

    async def symbol(self, v, width=None):
        w = width if width is not None else {0: 2, 1: 5, "P": 8}[v]
        self.b.drive(IIN, 1)
        await Timer(round(w * self.ms), unit="ps")
        self.b.drive(IIN, 0)
        await Timer(round((10 - w) * self.ms), unit="ps")

    async def frame(self, syms, widths=None):
        for k, v in enumerate(syms):
            await self.symbol(v, (widths or {}).get(k))


async def dcf_res(b):
    r = await mem(b, DMIN, 10)
    return {"min": r[0], "hour": r[1], "day": r[2], "wday": r[3], "mon": r[4], "year": r[5], "flg": r[6],
            "ok": r[7], "err": r[8], "last": r[9]}


async def irig_res(b):
    r = await mem(b, ISEC, 12)
    return {"sec": r[0], "min": r[1], "hour": r[2], "dayl": r[3], "dayh": r[4], "year": r[5],
            "sbs": r[6] | r[7] << 8 | r[8] << 9, "ok": r[9], "err": r[10], "last": r[11]}


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_tc_model(dut):
    """The models alone: parity bits make each DCF77 field even, bit 20 is 1, the IRIG-B
    identifiers sit at 0, 9, 19, ..., 99 and the SBS word matches the BCD time."""
    b = dcf_bits(37, 21, 11, 3, 11, 26)
    assert b[0] == 0 and b[20] == 1 and b[17:19] == [0, 1]
    assert sum(b[21:29]) % 2 == 0 and sum(b[29:36]) % 2 == 0 and sum(b[36:59]) % 2 == 0
    assert sum(v << i for i, v in enumerate(b[21:28])) == 0x37
    s = irig_bits(59, 59, 23, 366, 26)
    assert [k for k, v in enumerate(s) if v == "P"] == [0] + list(range(9, 100, 10))
    sbs = sum(s[80 + i] << i for i in range(9)) | sum(s[90 + i] << (9 + i) for i in range(8))
    assert sbs == 23 * 3600 + 59 * 60 + 59
    dut._log.info("TC model: DCF77 parities even, IRIG-B identifiers and SBS")


@cocotb.test(timeout_time=560, timeout_unit="ms")
@no_late_at_end
async def test_tc_scaled(dut):
    """Both harts at 1/500 (DCF77, unit 2 us) and 1/20 (IRIG-B, unit 5 us) of real time,
    at the same time. DCF77: a valid minute (CET), a minute with P1 wrong, a minute in
    CEST with A1 set and pulses at 60/130 ms (zeros) and 160/240 ms (ones), a minute
    with 12 in the hour units (parities right), then five seconds and a minute mark (too
    few bits). IRIG-B: P0 and two valid frames (next
    seconds), a frame with the identifier P5 missing, the next frame (found again from P0
    and Pr), a frame with 12 in a units digit."""
    b = Bench(dut)
    await b.start()
    words, labels = await load(b, fw_text(), 3, {"DUH": 0, "DUL": 50, "IUNIT": 125},
                               data={DOK: 0, DERR: 0, IOK: 0, IERR: 0})
    dcf, irig = Dcf(b, 2_000_000), Irig(b, 50_000_000)
    rng = random.Random(9)

    async def run_dcf():
        for s in (57, 58):
            await dcf.second(100)
        await dcf.second(0)
        await dcf.minute(dcf_bits(37, 21, 11, 3, 11, 26, rng=rng))
        r = await dcf_res(b)
        assert (r["min"], r["hour"], r["day"], r["wday"], r["mon"], r["year"], r["ok"], r["err"]) == \
            (0x37, 0x21, 0x11, 3, 0x11, 0x26, 1, 0), f"minute A {r}"
        assert r["flg"] == 0b01000, f"flags {r['flg']:05b}"
        dut._log.info(f"TC dcf77 minute A: 2026-11-11 (Wed) 21:37 CET decoded, last pulse {r['last']} units")
        bad = dcf_bits(38, 21, 11, 3, 11, 26, rng=rng)
        bad[28] ^= 1
        await dcf.minute(bad)
        r = await dcf_res(b)
        assert r["ok"] == 1 and r["err"] == 1 and r["min"] == 0x37, f"minute B {r}"
        dut._log.info("TC dcf77 minute B: P1 wrong, dropped (DERR 1), results kept")
        await dcf.minute(dcf_bits(59, 23, 31, 7, 12, 99, cest=True, a1=1, rng=rng),
                         widths=lambda v: rng.choice((60, 130)) if v == 0 else rng.choice((160, 240)))
        r = await dcf_res(b)
        assert (r["min"], r["hour"], r["day"], r["wday"], r["mon"], r["year"], r["ok"]) == \
            (0x59, 0x23, 0x31, 7, 0x12, 0x99, 2), f"minute C {r}"
        assert r["flg"] == 0b00110, f"flags {r['flg']:05b}"
        dut._log.info("TC dcf77 minute C: 1999-12-31 (Sun) 23:59 CEST with A1, pulses at 60/130/160/240 ms: decoded")
        bad = dcf_bits(0, 23, 1, 1, 1, 0, rng=rng)
        bad[29:33] = [0, 0, 1, 1]          # hour units 12, P2 kept even
        bad[35] = sum(bad[29:35]) & 1
        await dcf.minute(bad)
        r = await dcf_res(b)
        assert r["ok"] == 2 and r["err"] == 2 and r["min"] == 0x59, f"minute D {r}"
        dut._log.info("TC dcf77 minute D: hour units 12 with right parities, dropped (DERR 2, counted once)")
        for _ in range(5):
            await dcf.second(100)
        await dcf.second(0)
        await dcf.second(0)
        r = await dcf_res(b)
        assert r["ok"] == 2 and r["err"] == 3, f"short minute {r}"
        dut._log.info("TC dcf77: a minute of 5 bits dropped (DERR 3)")

    async def run_irig():
        await irig.symbol("P")          # P0 of the previous frame
        for k, t in enumerate(((10, 15, 30, 100, 26), (11, 15, 30, 100, 26))):
            await irig.frame(irig_bits(*t))
            r = await irig_res(b)
            want = (bcd(t[0]), bcd(t[1]), bcd(t[2]), bcd(t[3] % 100), t[3] // 100, bcd(t[4]),
                    t[2] * 3600 + t[1] * 60 + t[0], k + 1, 0)
            got = (r["sec"], r["min"], r["hour"], r["dayl"], r["dayh"], r["year"], r["sbs"], r["ok"], r["err"])
            assert got == want, f"frame {k}: {got} want {want}"
        dut._log.info("TC irig-b: day 100 10:15:30 and :31 of 2026 decoded, SBS 36930 and 36931")
        f = irig_bits(32, 15, 10, 100, 26)
        f[49] = 0                        # P5 missing: a data bit in an identifier slot
        await irig.frame(f)
        r = await irig_res(b)
        assert r["ok"] == 2 and r["err"] == 1, f"missing P5: {r}"
        await irig.frame(irig_bits(33, 15, 10, 100, 26))   # found again: P0 of the bad frame, Pr
        r = await irig_res(b)
        assert r["ok"] == 3 and r["sec"] == 0x33 and r["err"] == 1, f"after a missing identifier {r}"
        f = irig_bits(34, 15, 10, 100, 26)
        f[30:34] = [0, 0, 1, 1]          # units of days = 12
        await irig.frame(f)
        r = await irig_res(b)
        assert r["ok"] == 3 and r["err"] == 2 and r["sec"] == 0x33, f"BCD 12: {r}"
        dut._log.info("TC irig-b: a frame without P5 dropped and the next one found again (:33 decoded); a "
                      "units digit of 12 dropped, results kept")

    t1 = cocotb.start_soon(run_irig())
    await run_dcf()
    await t1
    assert await late(b) == (0, 0)
    dut._log.info(f"TC scaled: {len(words)} words (hart 1 from {labels['hart1']}), late flags 0")


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_tc_realtime(dut):
    """Real time, default constants (DCF77 unit 1 ms = 25,000 ticks, IRIG-B unit 0.1 ms):
    DCF77 pulses of 100 and 200 ms measured as 100 and 200 units; IRIG-B P0, Pr and the
    first 12 bits measured as 20, 50 and 80 units, without errors."""
    b = Bench(dut)
    await b.start()
    await load(b, fw_text(), 3, data={DOK: 0, DERR: 0, IOK: 0, IERR: 0})
    dcf, irig = Dcf(b, 1_000_000_000), Irig(b, 1_000_000_000)
    seen = []

    async def run_irig():
        syms = ["P"] + irig_bits(10, 15, 30, 100, 26)[:13]
        for v in syms:
            await irig.symbol(v)
            seen.append((v, (await irig_res(b))["last"]))

    t1 = cocotb.start_soon(run_irig())
    dl = []
    for w in (100, 200):
        b.drive(DIN, 1)
        await Timer(w, unit="ms")
        b.drive(DIN, 0)
        await Timer(20, unit="ms")
        dl.append((await dcf_res(b))["last"])
    await t1
    widths = {v: sorted({w for s, w in seen if s == v}) for v in (0, 1, "P")}
    assert dl == [100, 200] or all(abs(x - y) <= 1 for x, y in zip(dl, (100, 200))), f"DCF77 widths {dl}"
    assert all(abs(w - {0: 20, 1: 50, "P": 80}[v]) <= 1 for v in widths for w in widths[v]), f"IRIG {widths}"
    assert (await irig_res(b))["err"] == 0
    assert await late(b) == (0, 0)
    dut._log.info(f"TC realtime: DCF77 pulses 100 and 200 ms measured {dl} units of 1 ms; IRIG-B widths "
                  f"{widths} units of 0.1 ms; no errors")

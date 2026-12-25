# W25Q128JV Quad SPI 흉내(w25q_quad.pe)의 6Bh/EBh/35h 를 데이터시트 Rev F 로 쓴 quad host 모델과 flash 모델로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for the quad part of firmware/w25q_quad.pe (docs/w25q_quad.md). Run from a
private run directory with COCOTB_TEST_MODULES=test_w25q_quad; W25Q_FW selects another
firmware file (controls). The single-SPI instructions of the same firmware are checked by
test_w25q.py with W25Q_FW=<w25q_quad.pe> W25Q_PINS=2,4,5,3.

QuadHost is written from the Winbond W25Q128JV datasheet, Revision F (2018), not from
the firmware: 8.2.9 / Figure 20 6Bh: instruction and 24-bit address on IO0, 8 dummy
clocks, then data on IO0-IO3; the host lets go of the IO lines before the falling edge
of the first data clock. 8.2.11 / Figure 24a EBh: instruction on IO0, A23-A0 and M7-M0 on
IO0-IO3 (6 + 2 clocks, note 8), 4 dummy clocks, data; note 11 M7-M0 = Fxh. Note 9: a data
byte is IO3..IO0 = D7..D4, then D3..D0, MSB first. 4.2 / 9.7: the device changes its
outputs after a CLK fall and the host samples at the rise; mode 0 and mode 3. 7.1.1:
everything but the status reads is ignored while BUSY. 7.1.4: QE (S9) is 1 on the IQ/JQ
parts. 8.2.4: 35h repeats status register 2. The data and the BUSY state come from
FlashModel of test_w25q.py (the window 000000h-00007Fh, FFh elsewhere).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("W25Q_FW", os.path.join(HERE, "..", "firmware", "w25q_quad.pe"))
os.environ.setdefault("W25Q_PINS", "2,4,5,3")

import cocotb  # noqa: E402
from cocotb.triggers import Edge  # noqa: E402
from late_check import no_late_at_end  # noqa: E402

sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
import test_w25q as W  # noqa: E402

CLK, CS = 2, 3
IOS = (4, 5, 6, 7)
CLK_NS = 20


class QuadHost:
    """SPI master on CLK, /CS and IO0-IO3 (P2, P3, P4-P7), mode 0 or 3, half period in ps.
    Records the chip's output enables and IO edges for the checks."""

    def __init__(self, b, mode=0, half=500_000, deselect=2_000_000):
        self.b, self.mode, self.half, self.deselect = b, mode, half, deselect
        self.io_edges, self.oe_ev = [], []         # (ps, nibble, CLK) / (ps, oe nibble)
        self.falls, self.rises = [], []
        b.drive(CLK, 1 if mode == 3 else 0)
        b.drive(CS, 1)
        for p in IOS:
            b.drive(p, None)
        self.tasks = [cocotb.start_soon(self._mon())]

    async def _mon(self):
        dut = self.b.dut
        last_oe = None
        while True:
            await self._any()
            oe = (int(dut.uio_oe.value) >> 4) & 0xF
            if oe != last_oe:
                self.oe_ev.append((W.now(), oe))
                last_oe = oe
            nib = sum(self.b.level(p) << k for k, p in enumerate(IOS))
            self.io_edges.append((W.now(), nib, self.b.level(CLK)))

    def _any(self):
        from cocotb.triggers import First
        dut = self.b.dut
        return First(Edge(dut.uio_oe), *(Edge(self.b.line(p)) for p in IOS))

    def stop(self):
        for t in self.tasks:
            t.cancel()

    def _clk(self, v):
        if self.b.level(CLK) != v:
            (self.rises if v else self.falls).append(W.now())
        self.b.drive(CLK, v)

    async def frame(self, clocks):
        """clocks: per CLK cycle, the nibble the host drives (an int; for single bits only
        IO0 is driven, given as ('s', bit)), or None to let go of IO0-IO3. Returns the
        nibble on IO0-IO3 at every rise, the oe nibble at every rise, the rise times and
        the /CS rise time."""
        b, h = self.b, self.half
        t = W.now()
        b.drive(CS, 0)
        t += h
        got, oes, rises = [], [], []
        for c in clocks:
            await W.wait_until(t)
            self._clk(0)
            if c is None:
                for p in IOS:
                    b.drive(p, None)
            elif isinstance(c, tuple):
                b.drive(IOS[0], c[1])
                for p in IOS[1:]:
                    b.drive(p, None)
            else:
                for k, p in enumerate(IOS):
                    b.drive(p, (c >> k) & 1)
            t += h
            await W.wait_until(t)
            got.append(sum(b.level(p) << k for k, p in enumerate(IOS)))
            oes.append((int(b.dut.uio_oe.value) >> 4) & 0xF)
            rises.append(W.now())
            self._clk(1)
            t += h
        await W.wait_until(t)
        if self.mode == 0:
            self._clk(0)
            t += h
            await W.wait_until(t)
        tcs = W.now()
        b.drive(CS, 1)
        for p in IOS:
            b.drive(p, None)
        await W.wait_until(tcs + self.deselect)
        return got, oes, rises, tcs

    def io_timing(self, t0, t1):
        """Chip-driven IO changes between t0 and t1 while /CS is low: those while CLK is
        high, the worst delay after the CLK fall before, the least margin to the next rise
        (ns)."""
        import bisect
        bad, lat, margin = [], 0.0, None
        drive_on = [t for t, oe in self.oe_ev if oe]
        start = min([t for t in drive_on if t >= t0], default=None)
        if start is None:
            return bad, lat, margin
        prev = None
        for t, nib, clk in self.io_edges:
            if not start <= t < t1 or nib == prev:
                prev = nib
                continue
            prev = nib
            if clk == 1:
                bad.append(t)
                continue
            i = bisect.bisect_right(self.falls, t)
            j = bisect.bisect_right(self.rises, t)
            if i:
                lat = max(lat, (t - self.falls[i - 1]) / 1000)
            if j < len(self.rises) and self.rises[j] < t1:
                m = (self.rises[j] - t) / 1000
                margin = m if margin is None else min(margin, m)
        return bad, lat, margin


def single(byte):
    return [("s", (byte >> k) & 1) for k in range(7, -1, -1)]


def quad_in(byte):
    return [byte >> 4, byte & 0xF]


def frame_6b(addr, n):
    c = single(0x6B)
    for k in (16, 8, 0):
        c += single((addr >> k) & 0xFF)
    return c + [None] * 8 + [None] * (2 * n), 40


def frame_eb(addr, n, m=0xF0):
    c = single(0xEB)
    for k in (16, 8, 0):
        c += quad_in((addr >> k) & 0xFF)
    c += quad_in(m)
    return c + [None] * 4 + [None] * (2 * n), 20


class Quad:
    """Runs quad reads on the chip and the flash model; records errors and timing."""

    def __init__(self, dut, b, model):
        self.dut, self.b, self.m = dut, b, model
        self.errs, self.lat, self.margin = [], 0.0, None

    async def read(self, host, name, op, addr, n):
        clocks, first = (frame_6b if op == 0x6B else frame_eb)(addr, n)
        t0 = W.now()
        got, oes, rises, tcs = await host.frame(clocks)
        st = self.m.busy_state(rises[7])
        errs = []
        if any(oes[:first]):
            errs.append(f"IO driven before the data clocks: {oes[:first]}")
        data = [(got[first + 2 * i] << 4) | got[first + 2 * i + 1] for i in range(n)]
        if st == "BUSY":
            if any(oes[first:]):
                errs.append("answered while BUSY")
        else:
            assert st == "READY"
            want = [self.m.byte(addr + i) if addr + i < W.WSIZE else 0xFF for i in range(n)]
            if data != want:
                errs.append(f"data {[hex(x) for x in data]}, model {[hex(x) for x in want]}")
            if any(o != 0xF for o in oes[first:]):
                errs.append(f"IO not driven in the data clocks: {oes[first:]}")
        bad, lat, margin = host.io_timing(t0, tcs)
        if bad:
            errs.append(f"{len(bad)} IO changes while CLK high")
        self.lat = max(self.lat, lat)
        if margin is not None:
            self.margin = margin if self.margin is None else min(self.margin, margin)
        self.dut._log.info(f"W25Q quad {name}: {'BUSY, not answered' if st == 'BUSY' else [hex(x) for x in data]}"
                           f" {'errors ' + str(errs) if errs else 'ok'}")
        if errs:
            self.errs.append((name, errs))
        return data


async def boot_quad(dut, mode=0, half=500_000):
    import random
    rng = random.Random(0x6B)
    window = [rng.randrange(256) for _ in range(W.WSIZE)]
    b, single_host, s = await W.new_session(dut, window, mode=mode, half=half)
    return b, s, window


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_w25q_quad_reads(dut):
    """Mode 0 at 1 MHz: 35h (QE = 1); 6Bh from 000000h, from 000078h across the window end
    (FFh after it) and from 010000h; EBh from 000010h and 00007Ch; a page program, then 6Bh
    and EBh while BUSY (ignored, IO not driven), then EBh reads the programmed bytes; a 6Bh
    cut by /CS inside the data, then 9Fh and 03h in single SPI."""
    b, s, window = await boot_quad(dut)
    got, driven, _, _ = await s.h.frame([0x35, 0, 0, 0])
    assert got[1:] == [0x02] * 3 and all(driven[1:]) and not driven[0], (got, driven)
    q = Quad(dut, b, s.m)
    hq = QuadHost(b, 0, 500_000)
    await q.read(hq, "6Bh 000000h x 16", 0x6B, 0x000000, 16)
    await q.read(hq, "6Bh 000078h x 12", 0x6B, 0x000078, 12)
    await q.read(hq, "6Bh 010000h x 4", 0x6B, 0x010000, 4)
    await q.read(hq, "EBh 000010h x 8", 0xEB, 0x000010, 8)
    await q.read(hq, "EBh 00007Ch x 8", 0xEB, 0x00007C, 8)
    hq.stop()
    await s.frame("06h", [0x06])
    await s.frame("02h 000020h", [0x02, 0x00, 0x00, 0x20, 0x0F, 0xF0, 0x3C, 0xC3])
    hq = QuadHost(b, 0, 500_000)
    await q.read(hq, "6Bh while BUSY", 0x6B, 0x000020, 4)
    await q.read(hq, "EBh while BUSY", 0xEB, 0x000020, 4)
    hq.stop()
    await s.wait_ready("02h")
    hq = QuadHost(b, 0, 500_000)
    await q.read(hq, "EBh 00001Eh x 8 after the program", 0xEB, 0x00001E, 8)
    clocks, first = frame_6b(0, 4)
    await hq.frame(clocks[:first + 3])                  # /CS rises inside a data byte
    hq.stop()
    assert await s.frame("9Fh", [0x9F], 3) == [0xEF, 0x40, 0x18]
    await s.frame("03h 000000h", [0x03, 0, 0, 0], 8)
    await W.check_array(s, "window")
    s.check()
    assert not q.errs, q.errs
    dut._log.info(f"W25Q quad mode 0 1 MHz: IO change at most {q.lat:.0f} ns after the CLK fall "
                  f"({q.lat / CLK_NS:.0f} clocks), at least {q.margin:.0f} ns before the rise")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_w25q_quad_mode3_speed(dut):
    """6Bh and EBh in mode 3 at 1 MHz, then both in mode 0 at rising CLK rates until one
    fails: the fastest rate where both are right."""
    b, s, window = await boot_quad(dut, mode=3)
    q = Quad(dut, b, s.m)
    hq = QuadHost(b, 3, 500_000)
    await q.read(hq, "mode 3 6Bh", 0x6B, 0x000040, 8)
    await q.read(hq, "mode 3 EBh", 0xEB, 0x000070, 8)
    hq.stop()
    assert not q.errs, q.errs
    lat3, mar3 = q.lat, q.margin
    rows, best = [], None
    for half in (500_000, 440_000, 400_000, 360_000, 320_000, 280_000):
        q2 = Quad(dut, b, s.m)
        hq = QuadHost(b, 0, half)
        await q2.read(hq, f"{1e6 / (2 * half):.2f} MHz 6Bh", 0x6B, 0x000008, 6)
        await q2.read(hq, f"{1e6 / (2 * half):.2f} MHz EBh", 0xEB, 0x000050, 6)
        hq.stop()
        ok = not q2.errs
        rows.append((round(1e6 / (2 * half), 2), ok, round(q2.margin or 0)))
        if not ok:
            break
        best = half
    assert best is not None, rows
    # docs/w25q_quad.md: right up to 1.25 MHz, wrong at 1.39 MHz (rows: MHz, pass, margin ns)
    assert best == 400_000 and rows[-1][:2] == (1.39, False), rows
    dut._log.info(f"W25Q quad mode 3 1 MHz: IO at most {lat3:.0f} ns after the fall, {mar3:.0f} ns "
                  f"before the rise; speed (MHz, pass, margin ns): {rows}")

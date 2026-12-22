# HEIDENHAIN EnDat 2.2 기술 문서(ID 383 942-25)와 TI·NXP EnDat 자료로 쓴 독립 master·encoder 모델로 endat.pe 의 mode command, 방향 전환, start bit, F1/F2, 위치, CRC5, recovery tm 을 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/endat.pe. Run from a private run directory (docs/endat.md),
COCOTB_TEST_MODULES=test_endat; ENDAT_FW selects another firmware file (controls).

The models are written from HEIDENHAIN Technical Information "EnDat 2.2 - Bidirectional
Interface for Position Encoders", ID 383 942-25 (9/2011):
- p.4, p.6: CLOCK high when idle; without propagation-delay compensation 100 kHz to
  2 MHz; tHI 0.2 to 10 us, tLO 0.2 us to 50 ms; the transfer begins with the first falling
  clock edge (the position is saved); after two clock pulses (2T) the mode command; the
  direction of DATA changes after 10 clock periods in all; the encoder then puts out the
  start bit, error 1, error 2 (EnDat 2.2 commands only), the position LSB first and a
  5-bit CRC; with the end of the data word the clock is set high; the data line is high
  for the recovery time tm (10 to 30 us for EnDat 2.1 commands) and then low;
- p.5: mode commands 000111 (encoder send position values) and 111000 (position values
  with additional data, EnDat 2.2);
- p.7: error 2 is sent inverted;
HEIDENHAIN EnDat FAQ: the encoder places data on the line with the rising clock edge, the
control takes it with the rising edge of the next clock; master DATA changes on falling
edges (TI TIDUAL5); the CRC is x^5 + x^3 + x + 1 from 11111, complemented, over the error
bits and the position LSB first, sent MSB first (NXP AN15149 2.3, 2.5; TI TIDM-1008
POLY1 0Bh). The third-party values makeCrcPos(25 clocks, EnDat 2.1, F1 0, 1234324343) =
29 and makeCrcNorm(100, 10000) = 30 (github.com/thiagoesteves/endat README) check the
model's CRC. Only pins, host bytes and data memory addresses come from the firmware
header. Results are printed as 'ENDAT ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, FallingEdge, First, ReadOnly, RisingEdge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("ENDAT_FW", os.path.join(HERE, "..", "firmware", "endat.pe"))
CLK, DAT = 0, 1
M_N, M_HALF = 0, 1
E_POS, E_N, E_F1, E_TCAL, E_TMH, E_TML, E_CNT, E_BAD, E_HOST = 4, 8, 9, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F
POS21, POS22 = 0b000111, 0b111000


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def crc5(bits):
    r = 0x1F
    for b in bits:
        fb = ((r >> 4) & 1) ^ b
        r = (r << 1) & 0x1F
        if fb:
            r ^= 0x0B
    return (~r) & 0x1F


def answer_bits(mode, f1, pos, n):
    """Bits after the start bit: F1, F2 (2.2), position LSB first, CRC MSB first."""
    b = [f1] + ([1 - f1] if mode == POS22 else []) + [(pos >> i) & 1 for i in range(n)]
    c = crc5(b)
    return b + [(c >> (4 - i)) & 1 for i in range(5)]


class Rec:
    """CLOCK, DATA and the chip's DATA enable, in clocks."""

    def __init__(self, b):
        self.b, self.ev = b, []
        cocotb.start_soon(self._run())

    async def _run(self):
        d = self.b.dut
        while True:
            await First(Edge(d.p0), Edge(d.p1), Edge(d.uio_oe))
            await ReadOnly()
            self.ev.append((now_clk(), int(d.p0.value), int(d.p1.value), int(d.uio_oe.value) >> DAT & 1))


class ModelMaster:
    """EnDat master with clock period per_ps; DATA changed half a period after each
    falling edge... (here: right at the falling edge + 20 ns); read just before rising."""

    def __init__(self, b, per_ps=2_000_000):
        self.b, self.per = b, per_ps
        b.drive(CLK, 1)
        b.drive(DAT, 0)                 # the pull-down

    async def clock(self, data=None):
        """One period: falling edge, DATA = data (None: let go), low half, read, rising."""
        b = self.b
        b.drive(CLK, 0)
        await Timer(20_000, unit="ps")
        b.drive(DAT, 0 if data is None else data)
        await Timer(self.per // 2 - 20_000, unit="ps")
        got = b.level(DAT)
        b.drive(CLK, 1)
        await Timer(self.per // 2, unit="ps")
        return got

    async def request(self, mode, n, max_clocks=64):
        """Returns (bits after the start bit, clock of the last rising edge) or None."""
        await self.clock(None)                       # period 1
        await self.clock(0)                          # period 2
        for i in range(6):
            await self.clock((mode >> (5 - i)) & 1)  # periods 3..8
        await self.clock(None)                       # period 9: let go
        for k in range(max_clocks):
            if await self.clock(None):
                break
        else:
            return None
        nb = (2 if mode == POS22 else 1) + n + 5
        bits = [await self.clock(None) for _ in range(nb)]
        return bits, now_clk() - self.per // 2 // 20_000


class ModelEncoder:
    """EnDat encoder on CLOCK/DATA: saves the position at the first falling edge, reads the
    mode bits at rising edges 3..8, drives from period 10, tcal clocks low, then the
    start bit and the answer at rising edges, then DATA high for tm and low."""

    def __init__(self, b, pos, n, tcal=3, tm_us=15, f1=0, bad_crc=False):
        self.b, self.pos, self.n, self.tcal, self.tm, self.f1 = b, pos, n, tcal, tm_us, f1
        self.bad, self.log, self.on = bad_crc, [], True
        b.drive(DAT, 0)
        cocotb.start_soon(self._run())

    async def _run(self):
        b = self.b
        clk = b.line(CLK)
        while True:
            await FallingEdge(clk)
            pos = self.pos
            b.drive(DAT, 0)                          # let go (the pull-down)
            mode = 0
            for k in range(1, 9):
                await RisingEdge(clk)
                if k >= 3:
                    mode = (mode << 1) | b.level(DAT)
                await FallingEdge(clk)
            await RisingEdge(clk)                    # period 9
            await FallingEdge(clk)                   # period 10: the encoder drives
            self.log.append(mode)
            if not self.on:                          # silent: wait until CLOCK has stopped
                while True:
                    tmr = Timer(10, unit="us")
                    if await First(FallingEdge(clk), tmr) is tmr:
                        break
                continue
            if mode not in (POS21, POS22):
                continue
            for _ in range(self.tcal):
                await RisingEdge(clk)
                await FallingEdge(clk)
            bits = [1] + answer_bits(mode, self.f1, pos, self.n)
            if self.bad:
                bits[-1] ^= 1
            for v in bits:
                await RisingEdge(clk)
                await Timer(30_000, unit="ps")
                b.drive(DAT, v)
            await RisingEdge(clk)
            b.drive(DAT, 1)
            await Timer(self.tm * 1_000_000, unit="ps")
            b.drive(DAT, 0)


async def start(dut, harts, data=None):
    b = Bench(dut)
    await b.start()
    rec = Rec(b)
    d = {M_N: 25, M_HALF: 0, E_N: 25, E_F1: 0, E_TCAL: 0, E_TMH: 0, E_TML: 0, E_CNT: 0, E_BAD: 0, E_HOST: 0}
    d.update(data or {})
    words, _ = await load(b, text(), harts, data=d)
    return b, rec, words


def set_pos(data, pos):
    data.update({E_POS + i: (pos >> (8 * i)) & 0xFF for i in range(4)})


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_endat_model(dut):
    """The model alone: the third-party CRC values; the answer layout."""
    assert crc5([0] + [(1234324343 >> i) & 1 for i in range(25)]) == 29
    assert crc5([((100 << 16 | 10000) >> (23 - i)) & 1 for i in range(24)]) == 30
    a = answer_bits(POS22, 0, 0x123456, 25)
    assert len(a) == 2 + 25 + 5 and a[:2] == [0, 1]
    dut._log.info(f"ENDAT model: CRC5 29 and 30 as the third-party values; 2.2 answer of 123456h: "
                  f"CRC {crc5(a[:-5]):02X}")


def chip_drive(rec):
    """(start, end) of the chip's DATA drive stretches (end None: still driving)."""
    out, st = [], None
    for c, k, d, oe in rec.ev:
        if oe and st is None:
            st = c
        elif not oe and st is not None:
            out.append((st, c))
            st = None
    if st is not None:
        out.append((st, None))
    return out


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_endat_encoder(dut):
    """Hart 1 alone, model master at 500 kHz, 1 MHz and 100 kHz: EnDat 2.1 and 2.2 position requests
    (position 123456h of 25 bits), an error F1 = 1 (F2 = 0), a new position from the host,
    a mode command 001110 (not answered); the chip drives DATA only from period 10, puts
    its bits out after rising edges, holds DATA high for tm, then low."""
    data = {E_TCAL: 2, E_HOST: 1}
    set_pos(data, 0x123456)
    b, rec, words = await start(dut, 2, data)
    h = Host(b)
    m = ModelMaster(b)
    await Timer(30, unit="us")
    res = []
    # 500 kHz, 1 MHz and 100 kHz, the lower end of the range of p.4 (tHI and tLO 5 us)
    for mode, per in ((POS21, 2_000_000), (POS22, 2_000_000), (POS22, 1_000_000), (POS21, 10_000_000)):
        m.per = per
        t0 = now_clk()
        r = await m.request(mode, 25)
        assert r is not None, f"no start bit ({mode:06b})"
        bits, last_rise = r
        assert bits == answer_bits(mode, 0, 0x123456, 25), (mode, per, bits)
        await Timer(40, unit="us")
        dr = [x for x in chip_drive(rec) if x[0] > t0]
        falls = [e[0] for p, e in zip(rec.ev, rec.ev[1:]) if p[1] == 1 and e[1] == 0 and e[0] >= t0]
        let_go = [c for c, k, d, oe in rec.ev if t0 <= c and not oe][0]
        assert let_go <= falls[0] + 10, (let_go, falls[:2])        # let go in period 1
        assert dr and falls[9] <= dr[0][0] <= falls[9] + 10, (dr[:1], falls[8:10])  # drive from period 10
        fall = [c for c, k, d, oe in rec.ev if c > last_rise and d == 0][0]
        tm = (fall - last_rise) / 50
        assert 10 <= tm <= 30, tm
        res.append((f"{mode:06b}", round(1e6 / per, 2), round(tm, 2), let_go - falls[0], dr[0][0] - falls[9]))
    await h.xfer([0x01, 0])                          # F1 = 1, a new position from the host
    await h.xfer([0x12, E_F1, 1])
    await h.xfer([0x01, 4])
    await h.xfer([0x01, 2])
    h.out += [0x78, 0x56, 0x34, 0x02]
    await h.wait_sent(200)
    await Timer(50, unit="us")
    r = await m.request(POS22, 25)
    assert r[0] == answer_bits(POS22, 1, 0x02345678, 25), r
    await Timer(40, unit="us")                       # the recovery time tm
    r = await m.request(0b001110, 25, max_clocks=40)
    assert r is None
    await Timer(50, unit="us")
    cnt = await h.mem(E_CNT, 2)
    await h.stop()
    assert cnt == [5, 1], cnt
    assert await late(b) == (0, 0)
    dut._log.info(f"ENDAT encoder: answers right (mode, MHz, tm us, let go / drive clocks after falling edges "
                  f"1 / 10) {res}; F1 = 1 sent with F2 = 0; host "
                  f"position 02345678h; 001110 not answered; counters {cnt}; words {len(words)}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_endat_master(dut):
    """Hart 0 alone at its default 500 kHz, model encoder (tcal 3 clocks, tm 15 us):
    EnDat 2.1 and 2.2 requests, an encoder with F1 = 1, one with a wrong CRC, one that
    does not answer (status 1), then a good request again."""
    b, rec, words = await start(dut, 1)
    h = Host(b)
    enc = ModelEncoder(b, 0x1ABCDEF, 25)
    res = []
    for cmd in (1, 2):
        n0 = len(h.got)
        h.out += [cmd]
        await h.wait_got(n0 + 8, 2000)
        g = h.got[n0:]
        want_crc = answer_bits(POS21 if cmd == 1 else POS22, 0, 0x1ABCDEF, 25)[-5:]
        assert g[:3] == [0, 0, 1] and g[3:7] == [0xEF, 0xCD, 0xAB, 0x01], g
        assert g[7] == sum(v << (4 - i) for i, v in enumerate(want_crc)), g
        res.append(g)
    enc.f1, n0 = 1, len(h.got)
    h.out += [2]
    await h.wait_got(n0 + 8, 2000)
    assert h.got[n0:n0 + 3] == [0, 1, 0], h.got[n0:]
    enc.f1, enc.bad, n0 = 0, True, len(h.got)
    h.out += [2]
    await h.wait_got(n0 + 8, 2000)
    assert h.got[n0] == 2, h.got[n0:]
    # an encoder that does not answer: status 1 alone (no start bit), and the next request is right again
    enc.bad, enc.on, n0 = False, False, len(h.got)
    h.out += [1]
    await h.wait_got(n0 + 1, 2000)
    await Timer(200, unit="us")
    assert h.got[n0:] == [1], h.got[n0:]
    enc.on, n0 = True, len(h.got)
    h.out += [1]
    await h.wait_got(n0 + 8, 2000)
    assert h.got[n0:n0 + 7] == [0, 0, 1, 0xEF, 0xCD, 0xAB, 0x01], h.got[n0:]
    await h.stop()
    ce = [(c, k) for i, (c, k, d, oe) in enumerate(rec.ev) if i == 0 or k != rec.ev[i - 1][1]]
    per = sorted({b2[0] - a[0] for a, b2 in zip(ce, ce[2:]) if a[1] == 0 and b2[1] == 0 and b2[0] - a[0] < 200})
    lo = sorted({b2[0] - a[0] for a, b2 in zip(ce, ce[1:]) if a[1] == 0 and b2[0] - a[0] < 200})
    hi = sorted({b2[0] - a[0] for a, b2 in zip(ce, ce[1:]) if a[1] == 1 and b2[0] - a[0] < 200})
    modes = enc.log
    assert set(modes) <= {POS21, POS22}
    assert per == [100] and min(lo + hi) >= 10, (per, lo, hi)   # 500 kHz; tHI, tLO >= 0.2 us
    assert await late(b) == (0, 0)
    dut._log.info(f"ENDAT master 500 kHz: answers {res}, F1 = 1 seen, wrong CRC status 2; clock periods {per}, "
                  f"low {lo}, high {hi} clocks; words {len(words)}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_endat_loopback(dut):
    """Both harts: the master asks the chip encoder (position 0x0155AA55 of 25 bits) with
    EnDat 2.1 and 2.2."""
    data = {E_TCAL: 1}
    set_pos(data, 0x0155AA55)
    b, rec, words = await start(dut, 3, data)
    h = Host(b)
    h.out += [1, 2]
    await h.wait_got(16, 3000)
    await h.stop()
    g = h.got
    for k, mode in enumerate((POS21, POS22)):
        a = answer_bits(mode, 0, 0x0155AA55, 25)
        assert g[8 * k:8 * k + 7] == [0, 0, 1, 0x55, 0xAA, 0x55, 0x01], g
        assert g[8 * k + 7] == sum(v << (4 - i) for i, v in enumerate(a[-5:])), g
    assert await late(b) == (0, 0)
    dut._log.info(f"ENDAT loopback: {g}; words {len(words)}")

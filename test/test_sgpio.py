# SFF-8485 Rev 0.7 원문으로 쓴 독립 initiator·target 모델로 sgpio.pe 의 SClock, SLoad, SDataOut, SDataIn, bit stream, 64 ms reset 을 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/sgpio.pe. Run from a private run directory (docs/sgpio.md),
COCOTB_TEST_MODULES=test_sgpio; SGPIO_FW selects another firmware file (controls).

The models are written from SFF-8485 "Serial GPIO (SGPIO) Bus" Rev 0.7 (2006), read in
full from the SNIA copy:
- 6.2 / Table 4: every transmitter is open drain, 2 k pull-ups on both boards;
- Table 5: SClock period 10 us (100 kHz) to 31.25 ms (32 Hz), high at least 4.4 us, low
  at least 4.7 us; setup of SLoad / SDataOut / SDataIn to the falling edge at least
  200 ns, hold after it at least 4.4 us; transmitters may change on the rising edge;
- Figure 6 and 7.2: the initiator transmits SLoad and SDataOut, the target SDataIn, on
  the rising edge; the target latches SLoad and SDataOut, the initiator SDataIn, on the
  falling edge;
- 7.3 / Figure 7 / Figure 8: SLoad is 1 in the last clock period of a bit stream; the
  stream restarts on the next clock with the vendor-specific bits L0..L3 on SLoad in its
  first four bits, then 0; at least 4 drives' worth of bits; the target identifies the
  start by SLoad 0 for 5 or more bits then 1;
- 7.4 / Figure 9 / clause 8: drive n owns three SDataOut bits, ODn.0 activity, ODn.1
  locate, ODn.2 error; 7.5 / Figure 10: three SDataIn bits IDn.0..2 per drive;
- 7.1: SClock, SLoad and SDataOut at 1 for 64 ms is a reset: the target turns off every
  indicator.
Only the pins, host bytes and data memory addresses come from the firmware header.
Results are printed as 'SGPIO ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import Edge, Timer, with_timeout
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("SGPIO_FW", os.path.join(HERE, "..", "firmware", "sgpio.pe"))
CLK, SLD, SDO, SDI = 0, 1, 2, 3
I_ND, I_LV, I_HH, I_HL, I_CNT = 0x10, 0x11, 0x12, 0x13, 0x14
T_LV, T_ND, T_CNT, T_RST, T_ERR, T_RTO = 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A
I_CHG, I_ID, T_OD, T_ID = 0x1C, 0xA0, 0xB0, 0xD0
# Table 5 in clocks of 20 ns
TSCLK_MIN, TSCLK_MAX = 500, 1_562_500
TH_MIN, TL_MIN = 220, 235
TSU_MIN, THOLD_MIN = 10, 220


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


# ---------------------------------------------------------------- SFF-8485 model
def stream_bits(od, lbits):
    """(SLoad, SDataOut) bits of one bit stream: drive n's ODn.0..2 in bits 3n..3n+2
    (Figure 7, 7.4), L0..L3 on SLoad in bits 0..3, SLoad 1 in the last bit (7.3)."""
    sdo = [(v >> k) & 1 for v in od for k in range(3)]
    sld = [(lbits >> i) & 1 if i < 4 else 0 for i in range(len(sdo))]
    sld[-1] = 1
    return sld, sdo


class Decoder:
    """A target's view of SLoad / SDataOut latched at falling edges (7.3): five or more
    0s on SLoad then a 1 ends a stream; the next bit is bit 0 of the next stream.
    `streams` holds (L bits, [ODn bits per drive], number of bits) of every whole stream
    after the first sync."""

    def __init__(self):
        self.zeros, self.synced, self.bits, self.streams, self.bad = 0, False, [], [], 0

    def latch(self, sld, sdo):
        """Returns the index of the next bit (None while not in sync)."""
        if self.synced:
            self.bits.append((sld, sdo))
        if sld:
            if self.zeros >= 5:
                if self.synced:
                    self.close()
                self.synced, self.bits = True, []
            elif self.synced and len(self.bits) > 4:
                self.bad += 1           # a 1 that is neither L0..L3 nor an end
            self.zeros = 0
        else:
            self.zeros += 1
        return len(self.bits) if self.synced else None

    def close(self):
        n = len(self.bits)
        lb = sum(self.bits[i][0] << i for i in range(min(4, n)))
        od = [sum(self.bits[3 * d + k][1] << k for k in range(3)) for d in range(n // 3)]
        self.streams.append((lb, od, n))


def latch_all(eclk, esld, esdo):
    """(SLoad, SDataOut) at every falling edge of SClock, from recorded edges."""
    falls = [c for c, v in eclk.ev if v == 0]
    return falls, [(esld.level_at(c - 1), esdo.level_at(c - 1)) for c in falls]


def check_timing(eclk, data_edges, who, clock=True):
    """Table 5: SClock period, high and low times; every change of a data line at least
    TSU before the next falling edge and TH after the previous one. Returns the set of
    (period, high, low) seen and the smallest setup and hold."""
    ev = eclk.ev
    rises = [c for c, v in ev if v == 1]
    falls = [c for c, v in ev if v == 0]
    per, hi, lo = set(), set(), set()
    for a, b in zip(rises, rises[1:]):
        per.add(b - a)
    for c, v in ev:
        nxt = [d for d, w in ev if d > c]
        if not nxt:
            break
        (hi if v == 1 else lo).add(nxt[0] - c)
    if clock:
        assert min(per) >= TSCLK_MIN and max(per) <= TSCLK_MAX, f"{who}: SClock periods {sorted(per)}"
        assert min(hi) >= TH_MIN, f"{who}: SClock high {sorted(hi)}"
        assert min(lo) >= TL_MIN, f"{who}: SClock low {sorted(lo)}"
    su, ho = 10 ** 9, 10 ** 9
    for e in data_edges:
        for c, _ in e.ev:
            if c < falls[0] or c > falls[-1]:
                continue
            nf = min(f for f in falls if f >= c)
            pf = max(f for f in falls if f <= c)
            assert nf - c >= TSU_MIN, f"{who}: change at {c} only {nf - c} clocks before a fall"
            if pf != nf:
                assert c - pf >= THOLD_MIN, f"{who}: change at {c} only {c - pf} clocks after a fall"
                ho = min(ho, c - pf)
            su = min(su, nf - c)
    return per, hi, lo, su, ho


class ModelTarget:
    """Target on SDataIn: latches at falling edges, drives IDn.k (open drain) right
    after each rising edge for the bit that comes (Figure 6)."""

    def __init__(self, b, ids):
        self.b, self.ids, self.dec = b, ids, Decoder()
        self.nxt = None
        b.drive(SDI, None)
        cocotb.start_soon(self._run())

    async def _run(self):
        b = self.b
        line = b.line(CLK)
        while True:
            await line.value_change
            if int(line.value):
                i = self.nxt
                if i is None or i // 3 >= len(self.ids):
                    b.drive(SDI, None)
                else:
                    b.drive(SDI, None if (self.ids[i // 3] >> (i % 3)) & 1 else 0)
            else:
                self.nxt = self.dec.latch(b.level(SLD), b.level(SDO))


class ModelInitiator:
    """Initiator: SClock with chosen high and low times (ps), SLoad and SDataOut changed
    `chg_ps` after each rising edge, SDataIn latched at each falling edge."""

    def __init__(self, b, hi_ps=5_000_000, lo_ps=5_000_000, chg_ps=100_000):
        self.b, self.hi, self.lo, self.chg = b, hi_ps, lo_ps, chg_ps
        self.din = Decoder()      # SDataIn latched with the initiator's own SLoad
        self.sld = 1
        for p in (CLK, SLD, SDO):
            b.drive(p, None)

    def set(self, pin, v):
        self.b.drive(pin, None if v else 0)

    async def bit(self, sld, sdo):
        self.set(CLK, 1)
        await Timer(self.chg, unit="ps")
        self.set(SLD, sld)
        self.set(SDO, sdo)
        await Timer(self.hi - self.chg, unit="ps")
        din = self.b.level(SDI)
        self.set(CLK, 0)
        self.din.latch(sld, din)
        await Timer(self.lo, unit="ps")

    async def stream(self, od, lbits):
        sld, sdo = stream_bits(od, lbits)
        for a, d in zip(sld, sdo):
            await self.bit(a, d)

    async def start(self):
        """Bus in use, no stream: SClock and SLoad 0 for a while (7.2, 7.3)."""
        self.set(CLK, 0)
        self.set(SLD, 0)
        await Timer(self.lo, unit="ps")
        for _ in range(6):
            await self.bit(0, 1)


def ids_of(dec):
    return [s[1] for s in dec.streams]


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_sgpio_model(dut):
    """The model alone: a stream of 4 drives is 12 bits with SLoad 1 only in L bits and the
    last bit; the decoder needs five 0s before the first end; streams round trip."""
    sld, sdo = stream_bits([1, 2, 4, 7], 0b1010)
    assert len(sld) == 12 and sld == [0, 1, 0, 1, 0, 0, 0, 0, 0, 0, 0, 1]
    assert sdo == [1, 0, 0, 0, 1, 0, 0, 0, 1, 1, 1, 1]
    rng = random.Random(3)
    dec = Decoder()
    want = []
    for _ in range(4):                  # stream 0 only syncs
        n = rng.choice((4, 5, 8, 16))
        od, lb = [rng.randrange(8) for _ in range(n)], rng.randrange(16)
        for a, d in zip(*stream_bits(od, lb)):
            dec.latch(a, d)
        want.append((lb, od, 3 * n))
    assert dec.streams == want[1:] and dec.bad == 0
    dut._log.info("SGPIO model: 12-bit stream of 4 drives, sync on five 0s then 1, round trip of 3 streams")


async def start_initiator(dut, nd, lbits, od, ids, half=0):
    b = Bench(dut)
    await b.start()
    data = {I_ND: nd, I_LV: lbits, I_HH: half >> 8, I_HL: half & 0xFF, I_CNT: 0, I_CHG: 0}
    data.update({d: v for d, v in enumerate(od)})
    data.update({I_ID + d: 0 for d in range(16)})
    tgt = ModelTarget(b, ids)
    e = [Edges(b, p) for p in (CLK, SLD, SDO)]
    words, _ = await load(b, text(), 1, data=data)
    return b, tgt, e, words


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sgpio_initiator(dut):
    """Hart 0 alone at 100 kHz with 4 drives and L bits 0110, model target with IDn bits:
    every stream decoded as sent, Table 5 timing, SDataIn latched; host bytes change a
    drive and the L bits from a later stream on; then 6 drives."""
    od = [0b001, 0b010, 0b100, 0b111]
    ids = [0b101, 0b011, 0b000, 0b110]
    b, tgt, (ec, el, eo), words = await start_initiator(dut, 4, 0b0110, od, ids)
    h = Host(b)
    await Timer(700, unit="us")
    st = tgt.dec.streams
    assert len(st) >= 4, f"{len(st)} streams"
    assert all(s == (0b0110, od, 12) for s in st), f"streams {st[:3]}"
    per, hi, lo, su, ho = check_timing(ec, [el, eo], "initiator")
    assert per == {500} and hi == {250} and lo == {250}, (per, hi, lo)
    idmem = await h.mem(I_ID, 4)
    assert idmem == ids, f"IDn bits in data memory {idmem}"

    def last_report(d):
        r = [g & 7 for g in h.got if g >> 3 == d]
        return r[-1] if r else None

    assert [last_report(d) for d in range(4)] == ids, f"reports {h.got}"
    n0 = len(st)
    h.out += [(2 << 3) | 0b011, 0x80 | 0b1001]
    await h.wait_sent(200)
    await Timer(500, unit="us")
    new = st[n0:]
    k = next(i for i, s in enumerate(new) if s[1][2] == 0b011)
    assert all(s[1] == [0b001, 0b010, 0b011, 0b111] for s in new[k:]), new
    assert new[-1][0] == 0b1001, f"L bits {new[-1][0]}"
    tgt.ids[1] = 0b111
    await Timer(400, unit="us")
    assert (await h.mem(I_ID + 1))[0] == 0b111
    assert last_report(1) == 0b111
    await h.stop()
    assert tgt.dec.bad == 0
    assert await late(b) == (0, 0)
    dut._log.info(f"SGPIO initiator: {len(st)} streams of 12 bits as sent, SClock period {per} high {hi} "
                  f"low {lo} clocks, setup >= {su}, hold >= {ho} clocks; IDn bits {idmem}; host bytes "
                  f"took effect at stream {n0 + k + 1}; words {len(words)}")


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sgpio_initiator_6(dut):
    """Hart 0 alone, 6 drives at a half period of 250 ticks (50 kHz): 18-bit streams."""
    od = [7, 6, 5, 4, 3, 2]
    b, tgt, (ec, el, eo), _ = await start_initiator(dut, 6, 0b0001, od, [0] * 6, half=250)
    await Timer(2000, unit="us")
    st = tgt.dec.streams
    assert len(st) >= 3 and all(s == (1, od, 18) for s in st), st[:2]
    per, hi, lo, su, ho = check_timing(ec, [el, eo], "initiator")
    assert per == {1000}, per
    assert await late(b) == (0, 0)
    dut._log.info(f"SGPIO initiator 6 drives: {len(st)} streams of 18 bits, period {per} clocks (50 kHz)")


async def start_target(dut, ids, rto=0):
    b = Bench(dut)
    await b.start()
    ini = ModelInitiator(b)
    data = {T_LV: 0, T_ND: 0, T_CNT: 0, T_RST: 0, T_ERR: 0, T_RTO: rto}
    data.update({T_OD + d: 0 for d in range(16)})
    data.update({T_ID + d: v for d, v in enumerate(ids)})
    edi = Edges(b, SDI)
    ec = Edges(b, CLK)
    words, _ = await load(b, text(), 2, data=data)
    return b, ini, edi, ec, words


def gpo(b):
    return (int(b.dut.uo_out.value) >> 2) & 0x3F


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_sgpio_target(dut):
    """Hart 1 alone, model initiator at 100 kHz: streams of 4, 5, 16 and 20 drives with L
    bits; ODn bits applied at the end of each stream (data memory, gpo for drives 0 and 1,
    host reports); SDataIn bits decoded at the initiator's falling edges, released above
    drive 15; then SClock high for the Table 5 minimum of 4.4 us with SLoad and SDataOut
    changed only 200 ns (the minimum setup) before the falling edge."""
    rng = random.Random(5)
    ids = [rng.randrange(8) for _ in range(16)]
    b, ini, edi, ec, words = await start_target(dut, ids)
    h = Host(b)
    await ini.start()
    await ini.stream([0] * 4, 0)           # sync
    sent = []
    for n, lb in ((4, 0b0110), (5, 0b1111), (16, 0b0001), (20, 0b1000)):
        od = [rng.randrange(8) for _ in range(n)]
        g0 = gpo(b)
        await ini.stream(od, lb)
        await Timer(20, unit="us")
        sent.append((n, od, lb))
        tod = await h.mem(T_OD, 16)
        assert tod[:min(n, 16)] == od[:16], f"{n} drives: T_OD {tod} != {od}"
        assert gpo(b) == od[0] | (od[1] << 3), f"gpo {gpo(b):02x} (before {g0:02x})"
        nd, lv = await h.mem(T_ND), await h.mem(T_LV)
        assert nd[0] == n and lv[0] == lb, f"T_ND {nd} T_LV {lv}"
    # every stream after the first sync: SDataIn as IDn bits, drive 16.. released
    din = ini.din.streams
    assert len(din) >= len(sent), f"{len(din)} SDataIn streams decoded for {len(sent)} sent"
    for (n, od, lb), s in zip(sent, din):
        want = [ids[d] if d < 16 else 7 for d in range(n)]
        assert s[1] == want, f"{n} drives: SDataIn {s[1]} != {want}"
    cnt = (await h.mem(T_CNT))[0]
    assert cnt == 4, f"T_CNT {cnt}"
    # shortest high time (4.4 us) with SLoad / SDataOut changed 200 ns before the fall
    # (the minimum setup); the low time makes up the 10 us period (Table 5 note c)
    ini.hi, ini.lo, ini.chg = 4_400_000, 5_600_000, 4_200_000
    od = [5, 2, 7, 1]
    await ini.stream(od, 0)
    await ini.stream(od, 0)
    assert (await h.mem(T_OD, 4)) == od
    await h.wait_got(1, 100)
    # 7.1: SClock, SLoad and SDataOut at 1 for 64 ms is a reset. With the default T_RTO
    # the indicators must stay on for the 64 ms of the standard (3,200,000 clocks) and
    # then go off (the wait gives up 6 ms later, the test's own bound).
    assert gpo(b) == od[0] | (od[1] << 3)
    for p in (CLK, SLD, SDO):
        ini.set(p, 1)
    t0 = now_clk()
    while gpo(b):
        assert now_clk() - t0 < 3_500_000, "indicators still on 70 ms after the reset level"
        await with_timeout(Edge(dut.uo_out), 70, "ms")
    rto = now_clk() - t0
    assert rto >= 3_200_000, f"indicators off {rto * 20e-6:.2f} ms after the reset level, before 64 ms"
    assert (await h.mem(T_RST))[0] == 1 and (await h.mem(T_OD, 16)) == [0] * 16
    await h.stop()
    _, _, _, su, ho = check_timing(ec, [edi], "target SDataIn", clock=False)
    assert await late(b) == (0, 0)
    dut._log.info(f"SGPIO target: streams of 4/5/16/20 drives applied at their ends (T_OD, gpo, L bits, "
                  f"T_ND), SDataIn decoded as IDn bits with drives 16.. released, {len(h.got)} host "
                  f"reports; SDataIn changes >= {su} clocks before and >= {ho} after falling edges; "
                  f"4.4 us high with 200 ns setup taken; default reset time {rto * 20e-6:.2f} ms "
                  f"(7.1: 64 ms); words {len(words)}")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_sgpio_target_errors(dut):
    """Hart 1 alone: a 1 on SLoad in the middle of a stream drops it (T_ERR) and the next
    stream after five 0s and a 1 is taken; SClock, SLoad and SDataOut high for the reset
    time (T_RTO = 2 steps, about 2 ms in the test) turn every indicator off once."""
    b, ini, edi, ec, _ = await start_target(dut, [0] * 16, rto=2)
    h = Host(b)
    await ini.start()
    await ini.stream([0] * 4, 0)
    await ini.stream([7, 7, 7, 7], 0)
    assert gpo(b) == 0x3F
    sld, sdo = stream_bits([1, 1, 1, 1, 1], 0b1000)
    sld[6] = 1                          # two 0s after L3, then a 1: neither an L bit nor an end
    for a, d in zip(sld, sdo):
        await ini.bit(a, d)
    await Timer(20, unit="us")
    assert (await h.mem(T_ERR))[0] == 1
    assert (await h.mem(T_OD, 4)) == [7, 7, 7, 7], "the broken stream was applied"
    await ini.stream([2, 2, 2, 2], 0)   # the broken stream's last bit gave the sync back
    assert (await h.mem(T_OD, 4)) == [2, 2, 2, 2]
    await ini.stream([3, 4, 5, 6], 0)
    assert (await h.mem(T_OD, 4)) == [3, 4, 5, 6]
    # reset: all three released
    for p in (CLK, SLD, SDO):
        ini.set(p, 1)
    t0 = now_clk()
    while gpo(b):
        await with_timeout(Edge(dut.uo_out), 4, "ms")
    dt = now_clk() - t0
    await Timer(5, unit="ms")
    rst = (await h.mem(T_RST))[0]
    tod = await h.mem(T_OD, 16)
    await h.stop()
    assert rst == 1, f"T_RST {rst}"
    assert tod == [0] * 16
    assert 2 * 50372 <= dt <= 2 * 50372 + 100, f"indicators off {dt} clocks after the reset level"
    dut._log.info(f"SGPIO target errors: SLoad 1 in bit 6 counted (T_ERR 1), stream dropped, resync; "
                  f"reset level: indicators off after {dt} clocks (2 steps of 50,372), counted once")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_sgpio_loopback(dut):
    """Both harts on the same pins: the initiator's drives reach the target's indicators
    and the target's IDn bits reach the initiator; host bytes change a drive."""
    b = Bench(dut)
    await b.start()
    od = [1, 2, 4, 3, 6]
    ids = [7, 0, 5, 2, 1]
    data = {I_ND: 5, I_LV: 0b0101, I_HH: 0, I_HL: 0, I_CNT: 0, I_CHG: 0, T_CNT: 0, T_RTO: 0, T_ERR: 0}
    data.update({d: v for d, v in enumerate(od)})
    data.update({I_ID + d: 0 for d in range(16)})
    data.update({T_OD + d: 0 for d in range(16)})
    data.update({T_ID + d: v for d, v in enumerate(ids)})
    words, _ = await load(b, text(), 3, data=data)
    h = Host(b)
    await Timer(800, unit="us")
    assert (await h.mem(T_OD, 5)) == od
    assert (await h.mem(I_ID, 5)) == ids
    assert gpo(b) == od[0] | od[1] << 3
    h.out += [(1 << 3) | 7]
    await h.wait_sent(200)
    await Timer(600, unit="us")
    assert (await h.mem(T_OD, 2)) == [1, 7]
    assert gpo(b) == 1 | 7 << 3
    assert (await h.mem(T_LV))[0] == 0b0101
    cnt, err = (await h.mem(T_CNT))[0], (await h.mem(T_ERR))[0]
    await h.stop()
    assert err == 0
    assert await late(b) == (0, 0)
    dut._log.info(f"SGPIO loopback: target indicators {od}, initiator IDn {ids}, drive 1 changed to 7 by "
                  f"a host byte, {cnt} streams, no errors; words {len(words)}")

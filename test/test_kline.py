# ISO 9141-2:1994 원문, ISO 14230-4:2000, EU 2016/799 부록 8(fast init), ELM327 데이터시트로 쓴 독립 tester·ECU 모델로 kline.pe 의 5-baud init, fast init, 10400 baud byte, checksum, W1~W5·P1~P4 를 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/kline.pe. Run from a private run directory (docs/kline.md),
COCOTB_TEST_MODULES=test_kline; KLINE_FW selects another firmware file (controls).

The models are written from:
- ISO 9141-2:1994 (the text Public.Resource.Org posted): 4 the line idles at logic 1;
  8.3.2 10.4 kbit/s +-1 % (tester), 9.3 +-2 % (ECU); 11.1 / Figure 7 a byte is a start bit
  (0), 8 data bits LSB first, a stop bit (1); clause 6 the address 33h at 5 bit/s, 8 data
  bits, no parity; 7.2 sync 55h; 7.3 key words 08h 08h or 94h 94h; Figure 6 and Table A.1:
  W0 >= 2 ms, W1 60..300 ms, W2 5..20, W3 0..20, W4 25..50 (both the tester's inverted
  KB2 and the ECU's inverted address CCh), W5 >= 300 ms, all from the end of a stop bit to
  the next start bit; Table 1: request header 68h 6Ah F1h, response 48h 6Bh ECU; 11.2
  checksum = 8-bit sum of all bytes before it; Table A.2: P1 0..20, P2 25..50 (key words
  08h), P3 55..5000, P4 5..20 ms;
- ISO 14230-4:2000 4.2 and the ISO 14230-2 preview 4.2: format byte A1 A0 L5..L0, header
  with target and source, the same checksum; 4.4 KB2 8Fh;
- Commission Implementing Regulation (EU) 2016/799 Annex IC Appendix 8, CPR_016/017 and
  Table 3: fast init TiniL 25 +-1 ms low, the first bit of StartCommunication TWuP 50 +-1
  ms after the first falling edge, Tidle 300 ms after power on; Tables 5, 6:
  StartCommunication 81h, positive answer C1h with KB1 KB2 (KB2 8Fh);
- ELM327 data sheet (v1.4b): "C1 33 F1 3E 23", a functional TesterPresent with its sum.
Times are run at 1/50 (MSU 500 ticks, BIT 48 ticks) except test_kline_fast_realtime.
Only pins, host commands and data memory addresses come from the firmware header. Results
are printed as 'KLINE ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, Event, First, ReadOnly, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("KLINE_FW", os.path.join(HERE, "..", "firmware", "kline.pe"))
TK, EK = 0, 1
MSUH, MSUL, BITH, BITL = 0, 1, 2, 3
E_KB1, E_KB2, E_ADR, E_D0, E_D1, E_MODE = 6, 7, 8, 9, 0x0A, 0x0B
C_5B, C_FI, C_ANS, C_CS, C_LOW = range(0x10, 0x15)
SCALE = 50
MSU, BIT = 25000 // SCALE, 48           # ticks at 1/50; 1 unit = 2 * MSU clocks


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def cs(b):
    return sum(b) & 0xFF


class Wire:
    """The K-Line: pulled up; the chip pins TK, EK and the model pull it low (wired-AND).
    Settled level changes with clocks, and an event per change."""

    def __init__(self, b):
        self.b, self.dut, self.model = b, b.dut, 1
        self.level, self.ev, self.evt = 1, [], Event()
        self.chip = {TK: [], EK: []}
        self.cd = {TK: 0, EK: 0}
        self._update()
        cocotb.start_soon(self._run())

    def _update(self):
        oe, out = int(self.dut.uio_oe.value), int(self.dut.uio_out.value)
        lv = self.model
        for p in (TK, EK):
            low = (oe >> p) & 1 and not (out >> p) & 1
            if low != self.cd[p]:
                self.cd[p] = low
                self.chip[p].append((now_clk(), low))
            if low:
                lv = 0
        for p in (TK, EK):
            self.b.drive(p, lv)
        if lv != self.level:
            self.level = lv
            self.ev.append((now_clk(), lv))
            self.evt.set()
            self.evt = Event()

    async def _run(self):
        while True:
            await First(Edge(self.dut.uio_oe), Edge(self.dut.uio_out))
            await ReadOnly()
            await Timer(1, unit="ps")
            self._update()

    def set(self, v):
        self.model = v
        self._update()

    async def fall(self, timeout_ps=None):
        """The next falling edge; False on time-out."""
        t0 = get_sim_time("ps")
        while self.level:
            if timeout_ps is None:
                await self.evt.wait()
            else:
                left = timeout_ps - (get_sim_time("ps") - t0)
                if left <= 0:
                    return False
                await First(self.evt.wait(), Timer(left, unit="ps"))
        return True


class Uart:
    """10400 baud (scaled) bytes on the wire, model side."""

    def __init__(self, wire, bit_ps):
        self.w, self.bit = wire, bit_ps

    async def tx(self, byte, bit_ps=None):
        bp = bit_ps or self.bit
        for v in [0] + [(byte >> i) & 1 for i in range(8)] + [1]:
            self.w.set(v)
            await Timer(bp, unit="ps")

    async def rx(self, timeout_ps):
        """(byte, start clock, stop-end clock) or None."""
        if not await self.w.fall(timeout_ps):
            return None
        c0 = now_clk()
        await Timer(self.bit // 2, unit="ps")
        bits = []
        for _ in range(9):
            await Timer(self.bit, unit="ps")
            bits.append(self.w.level)
        assert bits[8] == 1, "stop bit 0"
        await Timer(self.bit // 2, unit="ps")
        return sum(bits[i] << i for i in range(8)), c0, now_clk()


def gaps_units(times, unit_clk):
    """Gaps from the end of each byte's stop bit to the next start, in units."""
    return [round((b[1] - a[2]) / unit_clk, 2) for a, b in zip(times, times[1:])]


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_kline_model(dut):
    """The model alone: checksums (ISO 9141-2 11.2, the ELM327 example), header bytes,
    inversions of the init."""
    assert cs([0x68, 0x6A, 0xF1, 0x01, 0x00]) == 0xC4
    assert cs([0xC1, 0x33, 0xF1, 0x3E]) == 0x23
    assert cs([0xC1, 0x33, 0xF1, 0x81]) == 0x66
    assert 0x33 ^ 0xFF == 0xCC and 0x08 ^ 0xFF == 0xF7
    dut._log.info("KLINE model: sums C4h (68 6A F1 01 00), 23h (ELM327 C1 33 F1 3E), 66h (C1 33 F1 81)")


async def start(dut, harts, scale=SCALE, data=None):
    b = Bench(dut)
    await b.start()
    wire = Wire(b)
    msu, bit = (25000 // scale, round(2404 / scale)) if scale != 1 else (0, 0)
    d = {MSUH: msu >> 8, MSUL: msu & 0xFF, BITH: bit >> 8, BITL: bit & 0xFF,
         E_KB1: 0, E_KB2: 0, E_ADR: 0, E_D0: 0x1A, E_D1: 0xF8, E_MODE: 0}
    d.update({a: 0 for a in range(C_5B, C_LOW + 1)})
    d.update(data or {})
    words, _ = await load(b, text(), harts, data=d)
    unit_ps = (msu or 25000) * 40_000
    bit_ps = (bit or 2404) * 40_000
    return b, wire, Uart(wire, bit_ps), unit_ps, bit_ps, words


async def tester_5baud(wire, u, unit_ps, addr=0x33, kb_inv=None):
    """Model tester (ISO 9141-2 clause 6, 7): W5, the address at 5 bit/s, the answers.
    Returns the bytes with their times."""
    await Timer(320 * unit_ps, unit="ps")
    for v in [0] + [(addr >> i) & 1 for i in range(8)] + [1]:
        wire.set(v)
        await Timer(200 * unit_ps, unit="ps")
    end = now_clk()
    got = []
    for to in (310, 25, 25):
        r = await u.rx(to * unit_ps)
        assert r is not None, f"no byte after {got}"
        got.append(r)
    await Timer(35 * unit_ps, unit="ps")                   # W4
    t_inv = now_clk()
    await u.tx(got[2][0] ^ 0xFF if kb_inv is None else kb_inv)
    t_inv_end = now_clk()
    r = await u.rx(60 * unit_ps)
    return end, got, (t_inv, t_inv_end), r


async def request(u, unit_ps, msg, p4=6):
    """Model tester request with P4 between bytes; returns the answer bytes with times."""
    await Timer(60 * unit_ps, unit="ps")                   # P3
    for i, x in enumerate(msg + [cs(msg)]):
        if i:
            await Timer(p4 * unit_ps, unit="ps")
        await u.tx(x)
    end = now_clk()
    out, to = [], 55
    while True:
        r = await u.rx(to * unit_ps)
        if r is None:
            return end, out
        out.append(r)
        to = 25


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_kline_ecu_5baud(dut):
    """Hart 1 alone at 1/50: 5-baud init by a model tester; W1, W2, W3 and the inverted
    address after W4 checked in units; an OBD request 68 6A F1 01 0C and its answer
    (P2, P1, checksum, header 48 6B 10)."""
    b, wire, u, unit_ps, bit_ps, words = await start(dut, 2)
    uc = unit_ps // 20_000
    h = Host(b)
    end, got, (ti, tie), inv = await tester_5baud(wire, u, unit_ps)
    w1 = (got[0][1] - end) / uc
    w2, w3 = gaps_units(got, uc)
    w4 = (inv[1] - tie) / uc
    assert [g[0] for g in got] == [0x55, 0x08, 0x08] and inv[0] == 0xCC, (got, inv)
    assert 60 <= w1 <= 300 and 5 <= w2 <= 20 and 0 <= w3 <= 20 and 25 <= w4 <= 50, (w1, w2, w3, w4)
    t0, ans = await request(u, unit_ps, [0x68, 0x6A, 0xF1, 0x01, 0x0C])
    a = [x[0] for x in ans]
    assert a == [0x48, 0x6B, 0x10, 0x41, 0x0C, 0x1A, 0xF8, cs([0x48, 0x6B, 0x10, 0x41, 0x0C, 0x1A, 0xF8])], a
    p2 = (ans[0][1] - t0) / uc
    p1 = gaps_units(ans, uc)
    assert 25 <= p2 <= 50 and all(0 <= x <= 20 for x in p1), (p2, p1)
    cnt = await h.mem(C_5B, 5)
    await h.stop()
    assert cnt[0] == 1 and cnt[2] == 1, cnt
    assert await late(b) == (0, 0)
    dut._log.info(f"KLINE ECU 5-baud (1/50): 55 08 08 then CC; W1 {w1:.1f}, W2 {w2}, W3 {w3}, W4 {w4:.1f} units; "
                  f"answer {[hex(x) for x in a]} after P2 {p2:.1f}, P1 {p1}; counters {cnt}; words {len(words)}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_kline_ecu_errors(dut):
    """Hart 1 alone at 1/50: a 5-baud address 34h and a wrong inverted KB2 are not
    answered to the end; a request with a wrong checksum gets nothing; a low of 10 units
    is no init; the key bytes 94h 94h are sent."""
    b, wire, u, unit_ps, bit_ps, _ = await start(dut, 2, data={E_KB1: 0x94, E_KB2: 0x94})
    uc = unit_ps // 20_000
    h = Host(b)
    await Timer(320 * unit_ps, unit="ps")
    for v in [0] + [(0x34 >> i) & 1 for i in range(8)] + [1]:
        wire.set(v)
        await Timer(200 * unit_ps, unit="ps")
    assert await u.rx(310 * unit_ps) is None, "answered address 34h"
    end, got, _, inv = await tester_5baud(wire, u, unit_ps, kb_inv=0x55)
    assert [g[0] for g in got] == [0x55, 0x94, 0x94] and inv is None, (got, inv)
    end, got, _, inv = await tester_5baud(wire, u, unit_ps)
    assert inv[0] == 0xCC
    msg = [0x68, 0x6A, 0xF1, 0x01, 0x0C]
    await Timer(60 * unit_ps, unit="ps")
    for i, x in enumerate(msg + [(cs(msg) + 1) & 0xFF]):
        await u.tx(x)
    assert await u.rx(80 * unit_ps) is None, "answered a wrong checksum"
    wire.set(0)
    await Timer(10 * unit_ps, unit="ps")
    wire.set(1)
    await Timer(50 * unit_ps, unit="ps")
    cnt = await h.mem(C_5B, 5)
    await h.stop()
    assert cnt[3] >= 1 and cnt[4] >= 2, cnt
    dut._log.info(f"KLINE ECU errors (1/50): address 34h and inverted KB2 55h not answered to the end; wrong "
                  f"checksum not answered; counters (5-baud, fast, answers, checksum, other lows) {cnt}")


async def tester_fast(wire, u, unit_ps, tinil=25, twup=50):
    await Timer(320 * unit_ps, unit="ps")
    wire.set(0)
    await Timer(tinil * unit_ps, unit="ps")
    wire.set(1)
    await Timer((twup - tinil) * unit_ps, unit="ps")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_kline_ecu_fast(dut):
    """Hart 1 alone at 1/50: fast init (25/50 units) and StartCommunication C1 33 F1 81 66;
    answer 83 F1 10 C1 E9 8F with its sum; then a KWP request C2 33 F1 01 0C; a fast init
    with a 24 and a 26 unit low."""
    b, wire, u, unit_ps, bit_ps, _ = await start(dut, 2)
    uc = unit_ps // 20_000
    h = Host(b)
    res = []
    for tl in (25, 24, 26):
        await tester_fast(wire, u, unit_ps, tl)
        for i, x in enumerate([0xC1, 0x33, 0xF1, 0x81, 0x66]):
            if i:
                await Timer(5 * unit_ps, unit="ps")
            await u.tx(x)
        t0 = now_clk()
        ans = []
        while True:
            r = await u.rx((55 if not ans else 25) * unit_ps)
            if r is None:
                break
            ans.append(r)
        a = [x[0] for x in ans]
        want = [0x83, 0xF1, 0x10, 0xC1, 0xE9, 0x8F]
        assert a == want + [cs(want)], (tl, a)
        p2, p1 = (ans[0][1] - t0) / uc, gaps_units(ans, uc)
        assert 25 <= p2 <= 50 and all(0 <= x <= 20 for x in p1), f"TiniL {tl}: P2 {p2}, P1 {p1} (Table A.2)"
        res.append((tl, round(p2, 1)))
    t0, ans = await request(u, unit_ps, [0xC2, 0x33, 0xF1, 0x01, 0x0C])
    a = [x[0] for x in ans]
    want = [0x84, 0xF1, 0x10, 0x41, 0x0C, 0x1A, 0xF8]
    assert a == want + [cs(want)], a
    p2, p1 = (ans[0][1] - t0) / uc, gaps_units(ans, uc)
    assert 25 <= p2 <= 50 and all(0 <= x <= 20 for x in p1), f"KWP request: P2 {p2}, P1 {p1} (Table A.2)"
    cnt = await h.mem(C_5B, 5)
    await h.stop()
    assert cnt[1] == 3, cnt
    assert await late(b) == (0, 0)
    dut._log.info(f"KLINE ECU fast init (1/50): TiniL 25, 24, 26 units all taken, answers 83 F1 10 C1 E9 8F "
                  f"after P2 {res} units; KWP request answered {[hex(x) for x in a]}; counters {cnt}")


class ModelEcu:
    """ISO 9141-2 / 14230 ECU on the wire (address 10h, key bytes kb), times in units:
    W1 70, W2 8, W3 5, W4 28, P2 28, P1 3."""

    def __init__(self, wire, u, unit_ps, kb=(0x08, 0x08)):
        self.w, self.u, self.up, self.kb = wire, u, unit_ps, kb
        self.log = []
        cocotb.start_soon(self._run())

    async def _run(self):
        w, u, up = self.w, self.u, self.up
        while True:
            await w.fall()
            t0 = now_clk()
            while not w.level:
                await w.evt.wait()
            low = (now_clk() - t0) / (up // 20_000)
            if low > 150:                                  # 5-baud start bit
                await Timer(100 * up, unit="ps")
                bits = []
                for _ in range(9):
                    bits.append(w.level)
                    await Timer(200 * up, unit="ps")
                addr = sum(bits[i] << i for i in range(8))
                self.log.append(("5baud", addr, round(low)))
                if addr != 0x33:
                    continue
                await Timer(70 * up - 100 * up + 100 * up, unit="ps")
                await u.tx(0x55)
                await Timer(8 * up, unit="ps")
                await u.tx(self.kb[0])
                await Timer(5 * up, unit="ps")
                await u.tx(self.kb[1])
                r = await u.rx(60 * up)
                self.log.append(("inv", r and r[0]))
                if r and r[0] == self.kb[1] ^ 0xFF:
                    await Timer(28 * up, unit="ps")
                    await u.tx(0xCC)
                continue
            if 20 < low < 30:                              # fast init
                self.log.append(("fast", round(low, 1)))
                msg = await self._msg(None)
            else:
                msg = await self._msg(t0)
            if not msg:
                continue
            self.log.append(("req", msg))
            if cs(msg[:-1]) != msg[-1]:
                continue
            if msg[3] == 0x81:
                body = [0xC1, 0xE9, 0x8F]
                hdr = [0x80 | len(body), msg[2], 0x10]
            else:
                body = [msg[3] + 0x40] + msg[4:-1] + [0x55, 0xAA]
                hdr = [0x48, 0x6B, 0x10] if msg[0] == 0x68 else [0x80 | len(body), msg[2], 0x10]
            await Timer(8 * up, unit="ps")                 # 20 of P2 already waited
            out = hdr + body
            for i, x in enumerate(out + [cs(out)]):
                if i:
                    await Timer(3 * up, unit="ps")
                await u.tx(x)

    async def _msg(self, started):
        """Bytes until a gap of 20 units; `started`: the first start bit was at that clock."""
        out = []
        if started is not None:
            # the start bit already passed: read the rest of the first byte by its edges
            uc = self.up // 20_000
            bitc = self.u.bit // 20_000
            await Timer(int(started * 20_000 + self.u.bit * 9.5 - get_sim_time("ps")), unit="ps")
            out.append(sum(level_at(self.w.ev, started + bitc // 2 + (k + 1) * bitc) << k for k in range(8)))
        while True:
            r = await self.u.rx(20 * self.up)
            if r is None:
                return out
            out.append(r[0])


def level_at(ev, c):
    lv = 1
    for t, v in ev:
        if t > c:
            break
        lv = v
    return lv


async def start_tester(dut, kb=(0x08, 0x08)):
    b, wire, u, unit_ps, bit_ps, words = await start(dut, 1)
    ecu = ModelEcu(wire, u, unit_ps, kb)
    return b, wire, u, unit_ps, ecu, words


def wire_bytes(ev, bit_clk, since):
    """(byte, start clock, stop-end clock) of every 10-bit character on the wire after
    `since`, each read at its bit middles from its own start edge."""
    out, free = [], since
    for c, v in ev:
        if v or c < free:
            continue
        out.append((sum(level_at(ev, c + bit_clk * (k + 1.5)) << k for k in range(8)), c, c + 10 * bit_clk))
        free = c + 9.5 * bit_clk
    return out


def tx_times(wire, unit_clk):
    """Low stretches the chip tester made, in units."""
    lows, st = [], None
    for c, v in wire.chip[TK]:
        if v and st is None:
            st = c
        elif not v and st is not None:
            lows.append((st, c))
            st = None
    return lows


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_kline_tester(dut):
    """Hart 0 alone at 1/50 with a model ECU: 5-baud init (W5, 200-unit bits, W4 before the
    inverted KB2), an OBD request (P3, P4, checksum), fast init (TiniL, TWuP) with
    StartCommunication, a KWP request."""
    b, wire, u, unit_ps, ecu, words = await start_tester(dut)
    uc = unit_ps // 20_000
    t_run = now_clk()                                      # the line has been idle since before this
    h = Host(b)
    h.out += [0x01, 0x33]
    await h.wait_got(3, 60000)
    assert h.got[:3] == [0, 0x08, 0x08], h.got
    h.out += [0x03, 4, 0x68, 0x6A, 0xF1, 0x01]
    await h.wait_got(3 + 2 + 7, 60000)
    g = h.got[3:]
    want = [0x48, 0x6B, 0x10, 0x41, 0x55, 0xAA]
    assert g[:2] == [0, 7] and g[2:] == want + [cs(want)], g
    h.out += [0x02]
    await h.wait_got(12 + 2 + 7, 60000)
    g = h.got[12:]
    want = [0x83, 0xF1, 0x10, 0xC1, 0xE9, 0x8F]
    assert g == [0, 7] + want + [cs(want)], g
    h.out += [0x03, 5, 0xC2, 0x33, 0xF1, 0x01, 0x0C]
    await h.wait_got(21 + 2 + 8, 60000)
    g = h.got[21:]
    want = [0x84, 0xF1, 0x10, 0x41, 0x0C, 0x55, 0xAA]
    assert g == [0, 8] + want + [cs(want)], g
    await h.stop()
    lows = tx_times(wire, uc)
    ch = wire.chip[TK]
    ab = [c for c, _ in ch if ch[0][0] <= c <= ch[0][0] + 2100 * uc][:9]
    bits = [(b2 - a) / uc for a, b2 in zip(ab, ab[1:])]
    assert all(abs(x / round(x / 200) - 200) <= 1 for x in bits), f"5-baud bits {bits} units (+-0.5 %)"
    fi = [l for l in lows if 20 * uc < l[1] - l[0] < 30 * uc]
    tinil = (fi[0][1] - fi[0][0]) / uc
    after = [l for l in lows if l[0] > fi[0][1]][0]
    twup = (after[0] - fi[0][0]) / uc
    assert 24 <= tinil <= 26 and 49 <= twup <= 51, (tinil, twup)
    req = [x for x in ecu.log if x[0] == "req"]
    assert req[0][1] == [0x68, 0x6A, 0xF1, 0x01, cs([0x68, 0x6A, 0xF1, 0x01])], req
    # The tester's own times (ISO 9141-2 Table A.1 and A.2, end of a stop bit to the next
    # start bit): W5 >= 300 of idle line before the address, W4 25..50 before the inverted
    # KB2, P3 >= 55 before the request, P4 5..20 between the request's bytes.
    w5 = (ch[0][0] - t_run) / uc
    by = wire_bytes(wire.ev, u.bit // 20_000, ch[0][0] + 2000 * uc)
    assert [x[0] for x in by[:10]] == [0x55, 0x08, 0x08, 0xF7, 0xCC] + req[0][1], [hex(x[0]) for x in by[:10]]
    gaps = [(q[1] - p[2]) / uc for p, q in zip(by[:10], by[1:10])]
    w4, p3, p4 = gaps[2], gaps[4], gaps[5:9]
    assert w5 >= 300, f"W5 {w5:.2f} units of idle before the 5-baud address, want >= 300"
    assert 25 <= w4 <= 50, f"W4 {w4:.2f} units before the inverted KB2, want 25..50"
    assert 55 <= p3 <= 5000, f"P3 {p3:.2f} units before the request, want 55..5000"
    assert all(5 <= x <= 20 for x in p4), f"P4 {p4} units between the request's bytes, want 5..20"
    assert await late(b) == (0, 0)
    dut._log.info(f"KLINE tester (1/50): 5-baud init 0 08 08 with address edges {bits} units apart, OBD answer, "
                  f"fast init low {tinil} units and TWuP {twup} units, StartCommunication answer, KWP answer; "
                  f"W5 {w5:.2f}, W4 {w4:.2f}, P3 {p3:.2f}, P4 {[round(x, 2) for x in p4]} units; "
                  f"model ECU log {[x[0] for x in ecu.log]}; words {len(words)}")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_kline_fast_realtime(dut):
    """Both harts on one K-Line at real time (MSU 25,000 ticks = 1 ms, BIT 2,404 ticks),
    W5 shortened to 6 ms: fast init and StartCommunication; TiniL, TWuP, the bit time, P4,
    P2 and P1 measured in clocks."""
    b, wire, u, unit_ps, bit_ps, words = await start(dut, 3, scale=1, data={0x0C: 3})
    h = Host(b)
    h.out += [0x02]
    await h.wait_got(9, 300000)
    await h.stop()
    want = [0x83, 0xF1, 0x10, 0xC1, 0xE9, 0x8F]
    assert h.got == [0, 7] + want + [cs(want)], h.got
    ms = 50_000
    tl = [(a, b2) for (a, v), (b2, _) in zip(wire.chip[TK], wire.chip[TK][1:]) if v]
    tinil = (tl[0][1] - tl[0][0]) / ms
    twup = (tl[1][0] - tl[0][0]) / ms
    ev = wire.ev
    edges = [b2 - a for (a, _), (b2, _) in zip(ev, ev[1:])]
    bitc = min(e for e in edges if e > 1000)
    assert 24 <= tinil <= 26 and 49 <= twup <= 51, (tinil, twup)
    assert bitc == 4808 and abs(1e9 / (bitc * 20) - 10400) / 10400 < 0.01, bitc
    dut._log.info(f"KLINE realtime fast init: TiniL {tinil:.4f} ms, TWuP {twup:.4f} ms, shortest run {bitc} clocks "
                  f"= {bitc * 20 / 1000:.2f} us ({1e9 / (bitc * 20):.0f} baud); answer {[hex(x) for x in h.got[2:]]}")

# SAE J1850 MAY2001 원문(8.6.2 VPW symbol, Table 5 시간, 7.4.1 CRC 와 Table 1 시험값, 8.6.2.5 IFR 정규화 bit, 8.7 중재)으로 쓴 독립 모델로 j1850.pe 송신·수신 node 를 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/j1850.pe. Run from a private run directory (docs/j1850.md),
COCOTB_TEST_MODULES=test_j1850; J1850_FW selects another firmware file (controls).

The models are written from SAE J1850 MAY2001 "Class B Data Communications Network
Interface" (the text Public.Resource.Org posted):
- 8.6.2: VPW at 10.4 kbit/s, one transition per symbol; 8.6.2.1 / Figure 14: a 1 is a
  passive Tv2 or an active Tv1, a 0 a passive Tv1 or an active Tv2; 7.3.2 MSB first;
- Table 5 (us): Tv1 tx 49..79 (nom 64) rx 34..96; Tv2 tx 112..145 (128) rx 96..163; Tv3
  (SOF, EOD) tx 182..218 (200) rx 163..239; Tv4 EOF tx >= 261 (280) rx > 239; Tv6 IFS
  >= 280 (300);
- 7.4.1: CRC-8 x^8 + x^4 + x^3 + x^2 + 1, registers all ones at SOF, the CRC byte is the
  ones complement, a receiver over the whole frame ends at C4h; Table 1 test values;
- 8.6.2.5 / Figure 18: after EOD the responder sends a normalization bit, active Tv1 for an
  IFR without CRC, then the IFR bytes (starting passive);
- 8.7: an active symbol overrides a passive one; arbitration bit by bit;
- Figure 4: the consolidated header byte P P P H K Y Z Z (K = 0: IFR required, Y = 1:
  physical addressing), then target and source.
Cross-checks: the Freescale S12 BDLC block guide (receive windows, C4h), the RevEng
catalogue (CRC-8/SAE-J1850 check 4Bh). Only pins, host bytes and data memory addresses
come from the firmware header. Results are printed as 'J1850 ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, Event, First, ReadOnly, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("J1850_FW", os.path.join(HERE, "..", "firmware", "j1850.pe"))
JT, JR = 0, 1
R_ADR, R_CNT, R_BAD, R_IFR, R_SYM, T_LOST = range(6)
US = 50                         # clocks per us
TX_WIN = ((49, 79), (112, 145), (182, 218))   # Table 5 transmit limits of Tv1, Tv2, Tv3 (us)
# The pad rule (docs/dual_role.md, Pad timing) enables a push-pull high from release one
# clock after the instruction. This bus idles low, so the line shows it: an active symbol
# of the chip starts one clock late and the passive one before it lasts one clock longer.
PAD = 1


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def crc8(data):
    c = 0xFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x1D) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c ^ 0xFF


def residue(data):
    c = 0xFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x1D) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def symbols(data, short=64, long=128):
    """(level, us) for the bytes: alternating, the first passive; 8.6.2.1."""
    out, lv = [], 0
    for b in data:
        for i in range(7, -1, -1):
            bit = (b >> i) & 1
            ln = long if (bit == 1) != (lv == 1) else short
            out.append((lv, ln))
            lv ^= 1
    return out


class Wire:
    """The VPW bus: active when the chip's JT or JR drives high or the model drives it."""

    def __init__(self, b):
        self.b, self.dut, self.model = b, b.dut, 0
        self.level, self.ev, self.evt = 0, [], Event()
        self.chip = {JT: [], JR: []}
        self.cd = {JT: 0, JR: 0}
        self._update()
        cocotb.start_soon(self._run())

    def _update(self):
        oe, out = int(self.dut.uio_oe.value), int(self.dut.uio_out.value)
        lv = self.model
        for p in (JT, JR):
            d = (oe >> p) & 1 and (out >> p) & 1
            if d != self.cd[p]:
                self.cd[p] = d
                self.chip[p].append((now_clk(), d))
            lv |= d
        for p in (JT, JR):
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


async def send_frame(wire, data, sof=200, short=64, long=128, eod=None):
    """Model transmitter: SOF, the symbols, then passive (EOD and on)."""
    wire.set(1)
    await Timer(sof * 1_000_000, unit="ps")
    for lv, us in symbols(data, short, long):
        wire.set(lv)
        await Timer(us * 1_000_000, unit="ps")
    wire.set(0)


def runs(ev, since=0):
    """(start clock, level, length in us) of every run on the bus after `since`."""
    e = [x for x in ev if x[0] >= since]
    return [(a[0], a[1], (b[0] - a[0]) / US) for a, b in zip(e, e[1:])]


def decode(ev, since=0):
    """Frames from the bus with the receive windows of Table 5: list of dict(bytes, ifr,
    nb). Every run is classified; a frame ends at a passive run over 239 us."""
    frames, r = [], runs(ev, since) + [(None, 0, 10_000)]
    i = 0
    while i < len(r):
        st, lv, us = r[i]
        i += 1
        if not (lv == 1 and 163 < us <= 239):
            continue
        bits, data, ifr, nb, in_ifr = [], [], [], None, False
        while i < len(r):
            st, lv, us = r[i]
            i += 1
            if lv == 0 and 163 < us <= 239 and not bits:   # EOD
                if i < len(r) and r[i][1] == 1 and r[i][2] <= 163:
                    nb = r[i][2]
                    in_ifr = True
                    i += 1
                    continue
                break
            if lv == 0 and us > 239:
                break
            assert 34 < us <= 163, f"symbol of {us} us at {st}"
            long_ = us > 96
            bits.append(int(long_ != (lv == 1)))
            if len(bits) == 8:
                (ifr if in_ifr else data).append(sum(b << (7 - k) for k, b in enumerate(bits)))
                bits = []
        frames.append(dict(bytes=data, ifr=ifr, nb=nb))
    return frames


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_j1850_model(dut):
    """The model alone: Table 1 CRC values, the residue C4h, symbol rules."""
    tab = [([0, 0, 0, 0], 0x59), ([0xF2, 0x01, 0x83], 0x37), ([0x0F, 0xAA, 0x00, 0x55], 0x79),
           ([0x00, 0xFF, 0x55, 0x11], 0xB8), ([0x33, 0x22, 0x55, 0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0xFF], 0xCB),
           ([0x92, 0x6B, 0x55], 0x8C), ([0xFF] * 4, 0x74)]
    for d, c in tab:
        assert crc8(d) == c, (d, hex(crc8(d)))
        assert residue(d + [c]) == 0xC4
    assert crc8(b"123456789") == 0x4B
    assert symbols([0x80])[:2] == [(0, 128), (1, 128)]
    dut._log.info("J1850 model: the 7 values of Table 1 and 4Bh for '123456789'; residue C4h; symbols")


async def start(dut, harts, adr=0x10):
    b = Bench(dut)
    await b.start()
    wire = Wire(b)
    words, _ = await load(b, text(), harts, data={R_ADR: adr, R_CNT: 0, R_BAD: 0, R_IFR: 0, R_SYM: 0,
                                                  T_LOST: 0})
    return b, wire, words


def chip_runs(wire, pin):
    """Lengths in clocks of the chip's own drives (high) on a pin and of the gaps."""
    e = wire.chip[pin]
    return [(a[1], b[0] - a[0]) for a, b in zip(e, e[1:])]


async def responder(wire, adr, nb=64):
    """Model IFR responder (8.6.2.5): at 200 us of passive after a frame's last byte, a
    normalization bit and its address byte."""
    while True:
        await wire.evt.wait()
        if wire.level:
            continue
        t0 = now_clk()
        r = await First(wire.evt.wait(), Timer(200_000_000, unit="ps"))
        if wire.level or now_clk() - t0 < 199 * US:
            continue
        wire.set(1)
        await Timer(nb * 1_000_000, unit="ps")
        for lv, us in symbols([adr]):
            wire.set(lv)
            await Timer(us * 1_000_000, unit="ps")
        wire.set(0)
        return


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_j1850_tx(dut):
    """Hart 0 alone: a frame with K = 1 (no IFR) decoded from the bus with its CRC, every
    chip symbol inside the Table 5 transmit limits and exact to the clock (64, 128, 200 us
    on the firmware's grid, an active one a clock shorter and a passive one a clock longer
    by the pad rule), IFS before SOF; a frame with K = 0 answered by a model responder (IFR
    byte reported); the same without a responder (status 3)."""
    b, wire, words = await start(dut, 1)
    h = Host(b)
    f1 = [0x68, 0x6A, 0xF1, 0x01, 0x00]                  # K = 1
    h.out += [len(f1)] + f1
    await h.wait_got(1, 20000)
    assert h.got == [0], h.got
    fr = decode(wire.ev)
    assert fr[0]["bytes"] == f1 + [crc8(f1)], fr
    act = sorted({n for v, n in chip_runs(wire, JT) if v})
    pas = sorted({n for v, n in chip_runs(wire, JT)[1:] if not v and n < 150 * US})
    for n in act + pas:
        assert any(lo * US <= n <= hi * US for lo, hi in TX_WIN), f"symbol of {n / US} us outside Table 5"
    assert set(act) <= {64 * US - PAD, 128 * US - PAD, 200 * US - PAD}, f"active runs {act} clocks"
    assert set(pas) <= {64 * US + PAD, 128 * US + PAD}, f"passive runs {pas} clocks"
    lens = [round(n / US, 2) for n in act]
    pas = [round(n / US, 2) for n in pas]
    resp = cocotb.start_soon(responder(wire, 0x10))
    f2 = [0x64, 0x10, 0xF1, 0x3E]                        # K = 0, Y = 1, target 10h
    t1 = now_clk()
    h.out += [len(f2)] + f2
    await h.wait_got(3, 20000)
    assert h.got[1:3] == [1, 0x10], h.got
    fr2 = decode(wire.ev, t1)
    assert fr2[0]["bytes"] == f2 + [crc8(f2)] and fr2[0]["ifr"] == [0x10], fr2
    h.out += [len(f2)] + f2                              # no responder now
    await h.wait_got(4, 20000)
    assert h.got[3] == 3, h.got
    # Two frames queued together: the second SOF may come only after the bus has been
    # passive for the inter-frame separation, Table 5 Tv6 >= 280 us.
    t2 = now_clk()
    h.out += ([len(f1)] + f1) * 2
    await h.wait_got(6, 30000)
    assert h.got[4:6] == [0, 0], h.got
    await h.stop()
    fr3 = decode(wire.ev, t2)
    assert [f["bytes"] for f in fr3] == [f1 + [crc8(f1)]] * 2, fr3
    sofs = [x[0] for x in runs(wire.chip[JT], t2) if x[1] == 1 and x[2] > 163]
    assert len(sofs) == 2, sofs
    ifs = max(x[2] for x in runs(wire.ev, t2) if x[1] == 0 and sofs[0] < x[0] < sofs[1])
    assert ifs >= 280, f"IFS of {ifs} us before the second SOF, Table 5 Tv6 >= 280"
    assert await late(b) == (0, 0)
    dut._log.info(f"J1850 tx: frame 68 6A F1 01 00 + CRC {crc8(f1):02X} decoded; chip active runs {lens} us, "
                  f"passive {pas} us; IFR from the model reported as 10h; no responder: status 3; "
                  f"IFS before a queued second frame {ifs} us; "
                  f"words {len(words)}")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_j1850_arbitration(dut):
    """Hart 0 and a model transmitter start in the same instant; the model's header is
    lower (dominant 0 first), so the chip stops and reports the byte it lost in; the
    model's frame goes on intact. Then the chip wins against a higher header."""
    b, wire, _ = await start(dut, 1)
    h = Host(b)
    chip = [0x68, 0x6A, 0xF1, 0x01, 0x05]
    model = [0x68, 0x6A, 0xF1, 0x01, 0x04]
    h.out += [len(chip)] + chip

    async def model_tx():
        while not wire.level:
            await wire.evt.wait()
        await send_frame(wire, model + [crc8(model)], sof=200)
    t0 = now_clk()
    cocotb.start_soon(model_tx())
    await h.wait_got(2, 20000)
    assert h.got == [2, 5], h.got
    await Timer(2, unit="ms")
    fr = decode(wire.ev, t0)
    assert fr[0]["bytes"] == model + [crc8(model)], fr
    lost = (await h.mem(T_LOST))[0]
    await h.stop()
    assert lost == 1
    dut._log.info(f"J1850 arbitration: the chip lost in byte {h.got[1]} (05h against 04h), the model's frame "
                  f"{[hex(x) for x in fr[0]['bytes']]} went on intact")


async def rx_frames(dut, wire, h, cases):
    out = []
    for data, kw in cases:
        await Timer(400, unit="us")
        n0 = len(h.got)
        await send_frame(wire, data, **kw)
        await Timer(1500, unit="us")                     # EOD, an IFR if any, the report
        out.append(h.got[n0:])
    return out


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_j1850_rx(dut):
    """Hart 1 alone (address 10h): frames at nominal times, with every symbol at the Table 5
    transmit limits (Tv1 49 and 79, Tv2 112 and 145, SOF 182 and 218), a wrong CRC, and a
    frame for it with K = 0, Y = 1: the chip's IFR (NB 64 us, byte 10h) at 200 us of EOD."""
    b, wire, words = await start(dut, 2)
    h = Host(b)
    f = [0x68, 0x6A, 0xF1, 0x01, 0x0C]
    good = f + [crc8(f)]
    cases = [(good, {}), (good, dict(short=49, long=112, sof=182)), (good, dict(short=79, long=145, sof=218)),
             (f + [crc8(f) ^ 1], {})]
    got = await rx_frames(dut, wire, h, cases)
    assert got[0] == [6] + good + [1] and got[1] == got[0] and got[2] == got[0], got
    assert got[3] == [6] + f + [crc8(f) ^ 1] + [0], got[3]
    g = [0x64, 0x10, 0xF1, 0x3E]
    t0 = now_clk()
    got2 = await rx_frames(dut, wire, h, [(g + [crc8(g)], {})])
    assert got2[0] == [5] + g + [crc8(g)] + [3], got2
    fr = decode(wire.ev, t0)
    assert fr[0]["ifr"] == [0x10] and 60 <= fr[0]["nb"] <= 68, fr
    r = runs(wire.ev, t0)
    eod = [x for x in r if x[1] == 0 and 163 < x[2] <= 239][0][2]
    ifr = [round(n / US, 2) for v, n in chip_runs(wire, JR)]
    cnt = await h.mem(R_CNT, 5)
    # Symbols inside the Table 5 receive limits (Tv1 34..96, Tv2 96..163, Tv3 163..239 us),
    # nearer to them than a transmitter may be, one symbol kind per frame; judged at the end
    # of the test.
    # A SOF of 170 us is left out: the receiver takes a SOF from 180 us (docs/j1850.md,
    # Timing and Limits), which is inside the 163..239 us of Table 5 but not all of it.
    rx_lim = [dict(sof=232), dict(short=40), dict(short=92), dict(long=100), dict(long=158)]
    got3 = await rx_frames(dut, wire, h, [(good, kw) for kw in rx_lim])
    await h.stop()
    assert 195 <= eod <= 205, eod
    assert cnt[:4] == [5, 1, 1, 0], cnt
    assert await late(b) == (0, 0)
    dut._log.info(f"J1850 rx: frames at nominal and both Table 5 limits reported with CRC good, a wrong CRC "
                  f"flagged; the addressed frame answered after EOD {eod} us with NB {fr[0]['nb']} us and "
                  f"10h (chip runs {ifr[:6]} us); counters {cnt}; words {len(words)}")
    lost = [(kw, g3) for kw, g3 in zip(rx_lim, got3) if g3 != [6] + good + [1]]
    assert not lost, f"frames with one symbol time inside the Table 5 receive limits not reported right: {lost}"


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_j1850_loopback(dut):
    """Both harts on the one bus: the transmitter sends a frame to the receiver's address
    with K = 0; the receiver answers the IFR; both report."""
    b, wire, words = await start(dut, 3)
    h = Host(b)
    g = [0x64, 0x10, 0xF1, 0x22, 0x01, 0x02]
    h.out += [len(g)] + g
    await h.wait_got(2 + 1 + len(g) + 1 + 1, 20000)
    await h.stop()
    got = h.got
    fr = decode(wire.ev)
    assert fr[0]["bytes"] == g + [crc8(g)] and fr[0]["ifr"] == [0x10], fr
    rx = [7] + g + [crc8(g)] + [3]
    assert sorted(got) == sorted(rx + [1, 0x10]), got    # the two harts share the FIFO
    # each hart's bytes keep their order: the host bytes are the receiver's report and the
    # transmitter's 1, 10h interleaved
    def merged(x, p, q):
        if not x:
            return not p and not q
        return bool(p and x[0] == p[0] and merged(x[1:], p[1:], q)) or \
            bool(q and x[0] == q[0] and merged(x[1:], p, q[1:]))
    assert merged(got, rx, [1, 0x10]), f"host bytes {got}: not the report {rx} with 1, 10h in between"
    assert await late(b) == (0, 0)
    dut._log.info(f"J1850 loopback: host bytes {got} (receiver report and transmitter 1, 10h); bus frame "
                  f"{[hex(x) for x in fr[0]['bytes']]} IFR {fr[0]['ifr']}; words {len(words)}")

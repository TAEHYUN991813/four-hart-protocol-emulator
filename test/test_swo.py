# Arm ARMv7-M ARM 부록 D4(ITM packet)와 CoreSight Components TRM 11.11(SWO NRZ·Manchester)로 쓴 독립 모델로 swo.pe 의 송신 파형과 수신·ITM 해독을 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/swo.pe. Run from a private run directory (docs/swo.md),
COCOTB_TEST_MODULES=test_swo; SWO_FW selects another firmware file (controls).

The models are written from:
- ARMv7-M Architecture Reference Manual DDI 0403E.b, appendix D4: bytes go out header
  first, each LSB first, payloads little endian (D4.1.3); synchronization = at least 47
  zero bits then a 1 (00 00 00 00 00 80, D4.2.1); overflow 70h; source packets: bits 1..0
  SS = 01, 10, 11 for 1, 2, 4 payload bytes, bit 2 = 0 instrumentation with the port in
  bits 7..3, bit 2 = 1 hardware (DWT: 05h event counter 1 byte, 0Eh exception trace 2,
  17h PC sample 4); local timestamp format 2 = 0bxTTT0000 (10h..60h), format 1 = 0b11TC0000
  with payload bytes whose bit 7 says more follow; global timestamp 94h and B4h; extension
  0bCDDD1S00 (the stimulus page 08h + page << 4);
- CoreSight Components TRM DDI 0314H, 11.11.2, Tables 11-11 and 11-12, Figures 11-9 to
  11-11: NRZ = 10 bits, a 0, 8 data bits LSB first, a 1, idle high; Manchester = logic 0
  LOW-HIGH, logic 1 HIGH-LOW, idle LOW, a start bit HIGH-LOW, 1 to 8 bytes, a stop with the
  line low; Figure 11-10 shows idle, start, 0,1,1,0,0,1,0,1 and stop as 00 10 01 10 10 01
  01 10 01 10 00 (byte A6h LSB first). Arm TPIU-M TRM 2.6: Manchester data LSB first, the
  bit rate is half the symbol rate.
Only the pin, the host bytes and the data memory addresses come from the firmware header.
Results are printed as 'SWO ...' lines.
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
from fw_host import Edges, Host, late, load, mem  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("SWO_FW", os.path.join(HERE, "..", "firmware", "swo.pe"))
SWO = 0
M_MODE, M_TH, M_TL = 0, 1, 2
C_SYNC, C_OVF, C_STIM, C_HW, C_TS, C_EXT, C_HERR, C_FERR, C_BYTES = range(0x10, 0x19)


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


# ---------------------------------------------------------------- ITM model (D4)
SYNC = [0, 0, 0, 0, 0, 0x80]
OVF = [0x70]


def stim(port, data, size):
    ss = {1: 1, 2: 2, 4: 3}[size]
    return [(port << 3) | ss] + [(data >> (8 * i)) & 0xFF for i in range(size)]


def hw(disc, data, size):
    ss = {1: 1, 2: 2, 4: 3}[size]
    return [(disc << 3) | 4 | ss] + [(data >> (8 * i)) & 0xFF for i in range(size)]


def lts2(t):
    return [t << 4]


def lts1(tc, ts):
    out, v = [0xC0 | (tc << 4)], ts
    while True:
        b = v & 0x7F
        v >>= 7
        out.append(b | (0x80 if v else 0))
        if not v:
            return out


def gts1(ts):
    return [0x94] + lts1(0, ts)[1:]


def page(p):
    return [0x08 | (p << 4)]


def decode(stream):
    """Reference decoder: the instrumentation packets (port, size, payload) and counts."""
    out, cnt, i, synced, zeros = [], dict(sync=0, ovf=0, hw=0, ts=0, ext=0, err=0), 0, True, 0
    while i < len(stream):
        b = stream[i]
        i += 1
        if b == 0:
            zeros += 1
            continue
        if b == 0x80 and zeros >= 5:
            cnt["sync"] += 1
            zeros, synced = 0, True
            continue
        zeros = 0
        if not synced:
            continue
        if b == 0x70:
            cnt["ovf"] += 1
        elif b & 3:
            n = {1: 1, 2: 2, 3: 4}[b & 3]
            pay = stream[i:i + n]
            i += n
            if b & 4:
                cnt["hw"] += 1
            else:
                out.append((b >> 3, n, sum(x << (8 * k) for k, x in enumerate(pay))))
        elif b & 0x0F == 0 and not b & 0x80:
            cnt["ts"] += 1
        elif b & 0xCF == 0xC0 or b in (0x94, 0xB4):
            cnt["ts"] += 1
            while stream[i] & 0x80:
                i += 1
            i += 1
        elif b & 0x0B == 0x08:
            cnt["ext"] += 1
            if b & 0x80:
                while stream[i] & 0x80:
                    i += 1
                i += 1
        else:
            cnt["err"] += 1
            synced = False
    return out, cnt


def reports(out):
    """The firmware's host bytes for instrumentation packets: the header, the payload."""
    r = []
    for port, n, v in out:
        r += stim(port, v, n)
    return r


# ---------------------------------------------------------------- line model (DDI 0314H)
def nrz_levels(byte):
    return [0] + [(byte >> i) & 1 for i in range(8)] + [1]


def manchester_symbols(frame):
    """Symbols (half bits) of one frame: start (HIGH-LOW), the bits (1 = HL, 0 = LH),
    stop (LOW, LOW)."""
    s = [1, 0]
    for byte in frame:
        for i in range(8):
            s += [1, 0] if (byte >> i) & 1 else [0, 1]
    return s + [0, 0]


class Line:
    """Drives SWO from the test side: NRZ bytes or Manchester frames."""

    def __init__(self, b):
        self.b = b

    async def nrz(self, data, bit_ps, gap_ps=0, bad_stop=None):
        b = self.b
        for k, byte in enumerate(data):
            lv = nrz_levels(byte)
            if bad_stop == k:
                lv[-1] = 0
            for v in lv:
                b.drive(SWO, v)
                await Timer(bit_ps, unit="ps")
            b.drive(SWO, 1)
            if gap_ps:
                await Timer(gap_ps, unit="ps")

    async def manchester(self, frames, sym_ps, gap_ps=None, cut=None):
        b = self.b
        for k, fr in enumerate(frames):
            s = manchester_symbols(fr)
            if cut is not None and k == cut[0]:
                s = s[:cut[1]] + [0] * 4          # the line drops in the middle of a byte
            for v in s:
                b.drive(SWO, v)
                await Timer(sym_ps, unit="ps")
            b.drive(SWO, 0)
            await Timer(gap_ps if gap_ps is not None else 2 * sym_ps, unit="ps")


def chunks(stream, rng):
    out, i = [], 0
    while i < len(stream):
        n = rng.randint(1, 8)
        out.append(stream[i:i + n])
        i += n
    return out


def demo_stream(rng):
    s = SYNC + stim(0, ord("H"), 1) + stim(1, 0x1234, 2) + stim(31, 0xDEADBEEF, 4) + OVF
    s += lts2(1) + lts1(0, 0x1234) + gts1(0x55AA) + hw(2, 0x08001234, 4) + hw(0, 0x21, 1) + page(1)
    s += stim(5, 0x77, 1) + [0x90] + stim(6, 0x66, 1) + SYNC + stim(7, 0xABCD, 2)
    s += [x for _ in range(4) for x in stim(rng.randrange(32), rng.randrange(1 << 16), 2)]
    return s


async def start_rx(dut, mode, unit_ticks=0):
    b = Bench(dut)
    await b.start()
    b.drive(SWO, 1 if mode == 0 else 0)
    data = {M_MODE: mode, M_TH: unit_ticks >> 8, M_TL: unit_ticks & 0xFF}
    data.update({a: 0 for a in range(C_SYNC, C_BYTES + 1)})
    words, _ = await load(b, text(), 2, data=data)
    await Timer(50, unit="us")
    return b, Line(b), words


async def counters(h):
    c = await h.mem(C_SYNC, 9)
    return dict(zip(("sync", "ovf", "stim", "hw", "ts", "ext", "herr", "ferr", "bytes"), c))


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_swo_model(dut):
    """The model alone: Figure 11-10 (A6h as Manchester symbols), packet layouts, the
    reference decoder on the demonstration stream."""
    fig = [0, 0, 1, 0, 0, 1, 1, 0, 1, 0, 0, 1, 0, 1, 1, 0, 0, 1, 1, 0, 0, 0]
    assert [0, 0] + manchester_symbols([0xA6]) == fig
    assert stim(31, 0xDEADBEEF, 4) == [0xFB, 0xEF, 0xBE, 0xAD, 0xDE]
    assert hw(2, 0x08001234, 4)[0] == 0x17
    out, cnt = decode(demo_stream(random.Random(1)))
    assert out[:4] == [(0, 1, 0x48), (1, 2, 0x1234), (31, 4, 0xDEADBEEF), (5, 1, 0x77)]
    assert out[4] == (7, 2, 0xABCD) and cnt["err"] == 1 and cnt["sync"] == 2 and cnt["ts"] == 3
    dut._log.info(f"SWO model: Figure 11-10 symbols of A6h reproduced; demo stream decodes to {len(out)} "
                  f"stimulus packets, counts {cnt}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_swo_rx_nrz(dut):
    """Hart 1 alone, NRZ at 250 kbit/s (4 us bits) and at 2 % faster and slower: the
    demonstration stream (sync, stimulus 1/2/4 bytes on ports 0, 1, 31, overflow, local
    and global timestamps, hardware packets, a page extension, a bad header 90h with the
    out-of-sync stimulus after it, a new sync); then a byte whose stop bit is 0."""
    b, ln, words = await start_rx(dut, 0)
    h = Host(b)
    rng = random.Random(2)
    s = demo_stream(rng)
    out, cnt = decode(s)
    await ln.nrz(s[:30], 4_000_000)
    await ln.nrz(s[30:45], 3_920_000)
    await ln.nrz(s[45:], 4_080_000, gap_ps=1_000_000)
    want = reports(out)
    try:
        await h.wait_got(len(want), 2000)
    except AssertionError:
        raise AssertionError(f"got {h.got}; counters {await counters(h)}")
    assert h.got == want, f"{h.got} != {want}"
    c = await counters(h)
    assert (c["sync"], c["ovf"], c["hw"], c["ts"], c["ext"], c["herr"]) == \
        (cnt["sync"], cnt["ovf"], cnt["hw"], cnt["ts"], cnt["ext"], cnt["err"]), (c, cnt)
    await ln.nrz([0x55], 4_000_000, bad_stop=0)
    await ln.nrz([0xFF] * 2, 4_000_000)
    c2 = await counters(h)
    await h.stop()
    assert c2["ferr"] == 1, c2
    assert await late(b) == (0, 0)
    dut._log.info(f"SWO rx NRZ: {len(out)} stimulus packets reported as the model decodes them at 250 kbit/s "
                  f"and +-2 %, counters {c}; a 0 stop bit counted; words {len(words)}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_swo_rx_manchester(dut):
    """Hart 1 alone, Manchester at 250 kbit/s (2 us symbols) and 2 % off: the stream in
    frames of 1 to 8 bytes; then a frame that stops in the middle of a byte."""
    b, ln, words = await start_rx(dut, 1)
    h = Host(b)
    rng = random.Random(3)
    s = demo_stream(rng)
    out, cnt = decode(s)
    fr = chunks(s, rng)
    await ln.manchester(fr[:4], 2_000_000)
    await ln.manchester(fr[4:8], 1_960_000)
    await ln.manchester(fr[8:], 2_040_000, gap_ps=10_000_000)
    want = reports(out)
    try:
        await h.wait_got(len(want), 2000)
    except AssertionError:
        raise AssertionError(f"got {h.got}; counters {await counters(h)}")
    assert h.got == want, f"{h.got} != {want}"
    c = await counters(h)
    assert (c["sync"], c["ovf"], c["hw"], c["ts"], c["ext"], c["herr"], c["ferr"]) == \
        (cnt["sync"], cnt["ovf"], cnt["hw"], cnt["ts"], cnt["ext"], cnt["err"], 0), (c, cnt)
    await ln.manchester([stim(3, 0x4242, 2)], 2_000_000, cut=(0, 2 + 2 * 12))
    await ln.manchester([stim(4, 0x11, 1)], 2_000_000)
    await Timer(100, unit="us")
    c2 = await counters(h)
    await h.stop()
    assert c2["ferr"] == 1, c2
    assert await late(b) == (0, 0)
    dut._log.info(f"SWO rx Manchester: {len(fr)} frames, {len(out)} stimulus packets reported as the model "
                  f"decodes them at 250 kbit/s and +-2 %, counters {c}; a frame cut inside a byte counted")


def nrz_decode(edges, bit_clk):
    """Bytes from recorded NRZ edges, and the set of all high/low run lengths."""
    out, runs = [], set()
    ev = edges.ev
    for (c0, v0), (c1, v1) in zip(ev, ev[1:]):
        runs.add(c1 - c0)
    i = 0
    starts = [c for c, v in ev if v == 0]
    t = 0
    for s in starts:
        if s < t:
            continue
        lv = [edges.level_at(s + bit_clk // 2 + k * bit_clk) for k in range(10)]
        assert lv[0] == 0 and lv[9] == 1, f"frame at {s}: {lv}"
        out.append(sum(lv[1 + k] << k for k in range(8)))
        t = s + 9 * bit_clk
        i += 1
    return out, runs


def manchester_decode(edges, sym_clk):
    """Frames from recorded Manchester edges: each starts with a rise after idle low."""
    frames, ev, starts = [], edges.ev, []
    rises = [c for c, v in ev if v == 1]
    t = 0
    for r in rises:
        if r < t:
            continue
        sym = lambda k: edges.level_at(r + sym_clk // 2 + k * sym_clk)  # noqa: E731
        assert (sym(0), sym(1)) == (1, 0), f"start bit at {r}"
        k, fr, cur, nb = 2, [], 0, 0
        starts.append(r)
        while True:
            a, c = sym(k), sym(k + 1)
            if a == c == 0:
                break
            assert a != c, f"symbols {a}{c} at {r + k * sym_clk}"
            cur |= a << nb
            nb += 1
            if nb == 8:
                fr.append(cur)
                cur, nb = 0, 0
            k += 2
        assert nb == 0
        frames.append(fr)
        t = r + k * sym_clk
    return frames, starts


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_swo_tx(dut):
    """Hart 0 alone: NRZ at its default (100 ticks a bit) then Manchester (50 ticks a
    symbol): the recorded line decodes to the host bytes, every bit or symbol is exactly
    one unit, Manchester frames hold at most 8 bytes and end low for 2 symbols."""
    res = []
    for mode in (0, 1):
        b = Bench(dut)
        await b.start()
        e = Edges(b, SWO)
        await load(b, text(), 1, data={M_MODE: mode, M_TH: 0, M_TL: 0})
        h = Host(b)
        data = list(range(0x30, 0x30 + 20))
        h.out += data
        await h.wait_sent(3000)
        await Timer(600 if mode == 0 else 900, unit="us")
        await h.stop()
        if mode == 0:
            got, runs = nrz_decode(e, 200)
            assert got == data, got
            assert all(r % 200 == 0 for r in runs if r < 2000), sorted(runs)
            res.append(f"NRZ {len(got)} bytes, runs {sorted(r for r in runs if r < 2000)} clocks")
        else:
            fr, st = manchester_decode(e, 100)
            assert sum(fr, []) == data and max(len(f) for f in fr) <= 8, fr
            runs, idle = set(), set()
            for a, b2 in zip(e.ev[1:], e.ev[2:]):
                if a[1] == 0 and b2[0] in st:
                    idle.add(b2[0] - a[0])       # stop and idle before a start bit
                else:
                    runs.add(b2[0] - a[0])
            assert runs <= {100, 200} and min(idle) >= 200, (sorted(runs), sorted(idle))
            res.append(f"Manchester {len(fr)} frames of {[len(f) for f in fr]} bytes, runs {sorted(runs)} "
                       f"clocks, stop and idle at least {min(idle)}")
        assert await late(b) == (0, 0)
    dut._log.info(f"SWO tx: {'; '.join(res)}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_swo_loopback(dut):
    """Both harts on P0, Manchester: ITM packets from the host go out on hart 0 and come
    back decoded from hart 1."""
    b = Bench(dut)
    await b.start()
    data = {M_MODE: 1, M_TH: 0, M_TL: 0}
    data.update({a: 0 for a in range(C_SYNC, C_BYTES + 1)})
    words, _ = await load(b, text(), 3, data=data)
    h = Host(b)
    s = SYNC + stim(0, 0x41, 1) + stim(2, 0xBEEF, 2) + lts2(3) + stim(9, 0x01020304, 4) + OVF
    h.out += s
    out, cnt = decode(s)
    want = reports(out)
    await h.wait_got(len(want), 4000)
    c = await counters(h)
    await h.stop()
    assert h.got == want, h.got
    assert c["sync"] == 1 and c["ovf"] == 1 and c["ts"] == 1 and c["ferr"] == 0, c
    # the other counters, against the reference decoder of the bytes sent
    assert (c["stim"], c["hw"], c["ext"], c["herr"]) == (len(out), cnt["hw"], cnt["ext"], cnt["err"]), (c, cnt)
    assert await late(b) == (0, 0)
    dut._log.info(f"SWO loopback Manchester: {len(s)} bytes out, {h.got} back; counters {c}; words {len(words)}")




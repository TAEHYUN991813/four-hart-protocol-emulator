# RFC 1662 5장과 부록 C 로 쓴 독립 HDLC 모델(부호기, 복호기, FCS-16/FCS-32 표, NRZI)로 hdlc.pe 의 송신기와 수신기를 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/hdlc.md), COCOTB_TEST_MODULES=test_hdlc.

The models are written from RFC 1662 (PPP in HDLC-like Framing, July 1994), not from the
firmware:
- 3.1: a frame begins and ends with the flag 01111110 (0x7e); one flag between two frames
  is enough, two flags in a row are an empty frame, silently discarded. The FCS is sent
  least significant octet first and covers every octet between the flags except the FCS.
- 5.1: the receiver examines the bit stream bit by bit for 0x7e.
- 5.2: after the FCS is computed the transmitter inserts a 0 after every five contiguous
  1 bits of the frame (the last five bits of the FCS included); the receiver discards a 0
  that follows five 1 bits.
- 5.3: frames shorter than 4 octets (16-bit FCS), or ending with more than six 1 bits
  (an abort), are silently discarded and not counted as FCS errors.
- 5.4: flags are sent as inter-frame time fill.
- 5.5: octets are sent least significant bit first.
- Appendix C.1 and C.2: the FCS-16 table (P = 0x8408), PPPINITFCS16 = 0xffff, the
  complement is sent, PPPGOODFCS16 = 0xf0b8 over a frame and its FCS.
- Appendix C.3: the FCS-32 table, PPPINITFCS32 = 0xffffffff, the complement sent least
  significant octet first, PPPGOODFCS32 = 0xdebb20e3.
- 5.3 states the 4-octet minimum for the 16-bit FCS only; for the 32-bit FCS the model
  takes the same two data octets (6 octets in all), as docs/hdlc.md says.
- 5.5 leaves the encoding to the DTE/DCE and recommends NRZI as the alternative; NRZI
  as in the Zilog SCC/ESCC user manual: a 0 is a change of the line level, a 1 none.
The model also takes one physical convention that RFC 1662 leaves to the DTE/DCE (5.5):
the sender changes data after the falling clock edge and the receiver samples it at the
rising edge. Only the host interface (command bytes, report byte, data memory addresses
of the receive buffers and counters, assembler constants for the pins and the bit time)
is taken from docs/hdlc.md. Results are printed as 'HDLC ...' lines.
"""
import os
import random
import re
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench, CLK_PS  # noqa: E402

FW = os.environ.get("HDLC_FW", os.path.join(HERE, "..", "firmware", "hdlc.pe"))
TXC, TXD, RXC, RXD = 0, 1, 2, 3
# Host interface of hdlc.pe (docs/hdlc.md)
BUFA, BUFB, BUFSZ = 0xA0, 0xD0, 48
RGOOD, RFCS, RABT, RINV, ROVR, TFRM, TABT = range(0x10, 0x17)
FLAG = [0, 1, 1, 1, 1, 1, 1, 0]
MODE = 0x0C
NRZI, FCS32, LONG = 1, 2, 4


# ---------------------------------------------------------------- RFC 1662 model
def fcstab():
    """Appendix C.1, the table generator."""
    tab = []
    for b in range(256):
        v = b
        for _ in range(8):
            v = (v >> 1) ^ 0x8408 if v & 1 else v >> 1
        tab.append(v & 0xFFFF)
    return tab


FCSTAB = fcstab()


def pppfcs16(fcs, data):
    """Appendix C.2."""
    for c in data:
        fcs = (fcs >> 8) ^ FCSTAB[(fcs ^ c) & 0xFF]
    return fcs


def fcstab32():
    """Appendix C.3: the table, generated with the reflected polynomial."""
    tab = []
    for b in range(256):
        v = b
        for _ in range(8):
            v = (v >> 1) ^ 0xEDB88320 if v & 1 else v >> 1
        tab.append(v)
    return tab


FCSTAB32 = fcstab32()


def pppfcs32(fcs, data):
    """Appendix C.3."""
    for c in data:
        fcs = (fcs >> 8) ^ FCSTAB32[(fcs ^ c) & 0xFF]
    return fcs


def with_fcs(data, fcs_xor=0, fcs32=False):
    """Frame octets followed by the complemented FCS, least significant octet first."""
    if fcs32:
        fcs = (pppfcs32(0xFFFFFFFF, data) ^ 0xFFFFFFFF) ^ fcs_xor
        return list(data) + [fcs >> (8 * k) & 0xFF for k in range(4)]
    fcs = (pppfcs16(0xFFFF, data) ^ 0xFFFF) ^ fcs_xor
    return list(data) + [fcs & 0xFF, fcs >> 8]


def nrzi(bits, level=1):
    """Line levels for NRZI: a 0 changes the level, a 1 keeps it."""
    out = []
    for v in bits:
        if not v:
            level ^= 1
        out.append(level)
    return out


def un_nrzi(levels, level=1):
    out = []
    for v in levels:
        out.append(1 if v == level else 0)
        level = v
    return out


def lsb_bits(octets):
    """5.5: least significant bit first."""
    return [(v >> i) & 1 for v in octets for i in range(8)]


def stuff(bits):
    """5.2: a 0 after every five contiguous 1 bits."""
    out, ones = [], 0
    for v in bits:
        out.append(v)
        ones = ones + 1 if v else 0
        if ones == 5:
            out.append(0)
            ones = 0
    return out


def frame_bits(data, fcs_xor=0, extra=(), fcs32=False):
    """Stuffed bits of one frame between flags (no flags). extra: bits added after the
    data octets before the FCS, to break the octet alignment on purpose."""
    octets = with_fcs(data, fcs_xor, fcs32)
    k = 4 if fcs32 else 2
    raw = lsb_bits(octets[:-k]) + list(extra) + lsb_bits(octets[-k:])
    return stuff(raw)


def abort_bits(data, ones=8):
    """The frame's data, then more than six 1 bits (5.3)."""
    return stuff(lsb_bits(data)) + [1] * ones


def decode(bits, fcs32=False, spans=None):
    """5.1 to 5.3: events in the order they end. ('frame', data without FCS), ('fcs',
    octets), ('short', octets), ('misaligned', nbits), ('abort',) when more than six 1
    bits come after an opening flag. Empty frames (two flags) are dropped silently.
    spans: a list that gets (first bit, last bit) of every frame or abort."""
    events, ones, cur = [], 0, None
    first = None
    for i, v in enumerate(bits):
        if v:
            ones += 1
            if ones <= 5 and cur is not None:
                cur.append(1)
            if ones == 7:
                if cur is not None:
                    events.append(("abort",))
                    if spans is not None and first is not None:
                        spans.append((first, i))
                cur = None  # hunt for the next flag
            continue
        if ones == 6:  # a flag
            if cur is not None:
                body = cur[:-6]  # the flag's 0 and five 1 bits went in as data
                if body:
                    events.append(classify(body, fcs32))
                    if spans is not None:
                        spans.append((first, i))
            cur = []
            first = i + 1
        elif ones == 5:
            pass  # inserted 0
        elif cur is not None:
            cur.append(0)
        ones = 0
    return events


def classify(body, fcs32=False):
    if len(body) % 8:
        return ("misaligned", len(body))
    octets = [sum(body[8 * k + i] << i for i in range(8)) for k in range(len(body) // 8)]
    k = 4 if fcs32 else 2
    if len(octets) < k + 2:
        return ("short", octets)
    if fcs32 and pppfcs32(0xFFFFFFFF, octets) != 0xDEBB20E3:
        return ("fcs", octets)
    if not fcs32 and pppfcs16(0xFFFF, octets) != 0xF0B8:
        return ("fcs", octets)
    return ("frame", octets[:-k])


# ---------------------------------------------------------------- bench helpers
def now():
    return get_sim_time("ps")


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def fw_equ(name):
    return int(re.search(rf"^\.equ\s+{name},\s*(\w+)", fw_text(), re.M).group(1), 0)


async def start(dut, harts, defines=None, mode=None, b=None):
    """Load and run hdlc.pe; mode: the MODE byte written while both harts are stopped.
    b: an already started bench (load again without a second clock)."""
    if b is None:
        b = Bench(dut)
        await b.start()
    words, labels = assemble(fw_text(), defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x12, MODE, mode or 0])
    h1 = labels["hart1"]
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    await ClockCycles(dut.clk, 40)
    return b, len(words)


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def counters(b):
    """(good, fcs, abort, invalid, overrun, sent, aborts sent)."""
    return tuple(await mem(b, RGOOD, 7))


async def late_flags(b):
    st = (await b.status())[3]
    return (st >> 3) & 1, (st >> 7) & 1


class Recorder:
    """Every edge of a pin with its clock number (one clock = 20 ns, rounded)."""

    def __init__(self, b, pin):
        self.line = b.line(pin)
        self.edges = []
        self.init = int(self.line.value)
        cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.line)
            self.edges.append((round(now() / CLK_PS), int(self.line.value)))

    def level_at(self, clock):
        lv = self.init
        for c, v in self.edges:
            if c > clock:
                break
            lv = v
        return lv


def tx_bits(clk, dat):
    """Data sampled at every rising edge of the clock (the receiver's view, 5.5 aside)."""
    return [dat.level_at(c) for c, v in clk.edges if v == 1]


def tx_timing(clk, dat, half, spans=None):
    """Clock-exact checks of the transmitter: every clock half is half ticks (2 * half
    clocks), and every data edge is 2 clocks (one tick) after a falling clock edge.
    spans (32-bit FCS): longer halves are allowed outside the frames, bit indices
    counted in rising edges; returns also the longer halves seen."""
    iv = [b[0] - a[0] for a, b in zip(clk.edges, clk.edges[1:])]
    longer = []
    if spans is not None:
        rises = 0
        for (c0, v0), (c1, v1) in zip(clk.edges, clk.edges[1:]):
            if v0 == 1:
                rises += 1
            if c1 - c0 != 2 * half:
                bit = rises - 1
                inside = [sp for sp in spans if sp[0] - 1 <= bit <= sp[1]]
                assert not inside, f"half period of {c1 - c0} clocks at bit {bit}, inside a frame {inside}"
                longer.append(c1 - c0)
        iv = [x for x in iv if x == 2 * half] + ([2 * half] if longer else [])
    assert iv and set(iv) == {2 * half}, f"TXC half periods {sorted(set(iv))} clocks"
    falls = {c for c, v in clk.edges if v == 0}
    off = [c - 2 for c, _ in dat.edges]
    bad = [c for c in off if c not in falls]
    assert not bad, f"TXD edges not 2 clocks after a TXC fall at clocks {bad[:5]}"
    if spans is not None:
        return len(iv), len(dat.edges), longer
    return len(iv), len(dat.edges)


class Sender:
    """Model DCE on RXC/RXD: data changes at the falling clock edge, the chip samples at
    the rising edge. Push-pull, period in ps. nrzi: send the line levels of NRZI."""

    def __init__(self, b, period_ps, clk=RXC, dat=RXD, nrzi=False):
        self.b, self.p, self.clk, self.dat = b, period_ps, clk, dat
        self.nrzi, self.level = nrzi, 1
        b.drive(clk, 1)
        b.drive(dat, 1)

    async def send(self, bits):
        half = self.p // 2
        if self.nrzi:
            bits = nrzi(bits, self.level)
            if bits:
                self.level = bits[-1]
        for v in bits:
            self.b.drive(self.clk, 0)
            self.b.drive(self.dat, v)
            await Timer(half, unit="ps")
            self.b.drive(self.clk, 1)
            await Timer(self.p - half, unit="ps")

    async def flags(self, n):
        await self.send(FLAG * n)


async def events(b, n, timeout_ms=10):
    return await b.recv(n, timeout_ms)


async def no_event(b):
    st = await b.status()
    assert st[3] & 7 == 0, "unexpected report byte"


async def frame_of(b, ev):
    base = BUFB if ev & 0x40 else BUFA
    return await mem(b, base, ev & 0x3F)


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_hdlc_model(dut):
    """The model against the RFC itself: table entries printed in C.2, the good FCS."""
    assert FCSTAB[:8] == [0x0000, 0x1189, 0x2312, 0x329B, 0x4624, 0x57AD, 0x6536, 0x74BF]
    assert FCSTAB[-8:] == [0x7BC7, 0x6A4E, 0x58D5, 0x495C, 0x3DE3, 0x2C6A, 0x1EF1, 0x0F78]
    assert FCSTAB[0x80] == 0x8408
    rng = random.Random(1)
    for n in range(2, 40):  # 5.3: at least 4 octets with the FCS
        data = [rng.randrange(256) for _ in range(n)]
        assert pppfcs16(0xFFFF, with_fcs(data)) == 0xF0B8
        bits = FLAG + frame_bits(data) + FLAG
        assert decode(bits) == [("frame", data)]
        s = frame_bits(data)
        assert all(s[i:i + 6] != [1] * 6 for i in range(len(s)))
    # CRC-16/X-25 catalogue check value: the complemented FCS of "123456789" is 0x906E
    assert pppfcs16(0xFFFF, b"123456789") ^ 0xFFFF == 0x906E
    assert decode(FLAG + abort_bits([1, 2, 3]) + FLAG) == [("abort",)]
    assert decode(FLAG + FLAG + FLAG) == []
    dut._log.info("HDLC model: FCS table and check value as in RFC 1662, encoder and decoder agree")


TX_FRAMES = [
    [0xFF, 0x03, 0xC0, 0x21, 0x01, 0x01, 0x00, 0x0A, 0x05, 0x06, 0x12, 0x34, 0x56, 0x78],
    [0x7E, 0x7E, 0x7D, 0x7E],
    [0xFF] * 9,
    [0x3E, 0x7C],
    [0x00, 0xF8, 0x1F, 0x7C, 0xFF, 0x80, 0x01],
]


async def tx_frames(dut, b, cmds, half, timeout_ms=20):
    """Send host commands one after another, waiting for the frame counters to move."""
    for cmd in cmds:
        before = await counters(b)
        await b.send(cmd)
        if cmd[0] & 0x7F == 0:
            await Timer(200 * 2 * half * 40, unit="ns")
            continue
        idx = 5 if cmd[0] < 0x80 else 6
        t0 = get_sim_time("us")
        while (await counters(b))[idx] == before[idx]:
            assert get_sim_time("us") - t0 < timeout_ms * 1000, "frame not sent"
            await Timer(20, unit="us")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_hdlc_tx(dut):
    """Hart 0 alone: frames from the host, an abort, an ignored n = 0, a 127-byte frame of
    0xFF (a 0 after every five data bits). The line is decoded by the model."""
    b, words = await start(dut, 1)
    half = fw_equ("HALF")
    clk, dat = Recorder(b, TXC), Recorder(b, TXD)
    rng = random.Random(7)
    longest = [0xFF] * 127
    rand = [rng.randrange(256) for _ in range(60)]
    cmds = [[len(f)] + f for f in TX_FRAMES]
    cmds += [[0x80 | 3, 0x11, 0x22, 0x33], [0], [0x80], [len(rand)] + rand, [127] + longest]
    await tx_frames(dut, b, cmds, half)
    await Timer(40, unit="us")
    ev = decode(tx_bits(clk, dat))
    want = [("frame", f) for f in TX_FRAMES] + [("abort",), ("frame", rand), ("frame", longest)]
    assert ev == want, f"decoded {ev}"
    nhalf, ndat = tx_timing(clk, dat, half)
    bits = tx_bits(clk, dat)
    # 5.4: only flags between frames; count bits that are flags in the decoded stream
    c = await counters(b)
    assert c[5:7] == (len(TX_FRAMES) + 2, 1), f"counters {c}"
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"HDLC tx: {len(want)} events as sent ({len(TX_FRAMES) + 2} frames, 1 abort), "
                  f"{len(bits)} bits, {nhalf} TXC half periods all {2 * half} clocks, {ndat} TXD edges "
                  f"each 2 clocks after a TXC fall, words {words}, late flags 0")


@cocotb.test(timeout_time=300, timeout_unit="ms")
# the sweep goes on to settings that are late on purpose; the test reads the flag per setting
@late_on_purpose
async def test_hdlc_tx_fastest(dut):
    """The smallest HALF at which hart 0 is never late, for NRZ and NRZI with the 16-bit
    FCS: a frame whose FCS ends in five 1 bits (a 0 is inserted before the closing flag),
    two 0xFF octets, an abort, a frame after it. Lowered one tick at a time from 25 until
    the late flag is set; at every HALF that passes, the frames decode right and every
    half period is exactly 2 x HALF clocks."""
    rng = random.Random(3)
    while True:
        tail = [rng.randrange(256) for _ in range(5)]
        s = stuff(lsb_bits(with_fcs(tail)))
        if s[-6:] == [1, 1, 1, 1, 1, 0] and lsb_bits(with_fcs(tail))[-5:] == [1] * 5:
            break
    cmds = [[len(tail)] + tail, [2, 0xFF, 0xFF], [0x82, 0x7E, 0xFF], [2, 0x7E, 0x00]]
    want = [("frame", tail), ("frame", [0xFF, 0xFF]), ("abort",), ("frame", [0x7E, 0x00])]
    b, found = None, {}
    for mode in (0, NRZI):
        best = None
        for half in range(25, 14, -1):
            b, _ = await start(dut, 1, {"HALF": half}, mode=mode, b=b)
            clk, dat = Recorder(b, TXC), Recorder(b, TXD)
            await tx_frames(dut, b, cmds, half)
            await Timer(20, unit="us")
            if await late_flags(b) != (0, 0):
                break
            levels = tx_bits(clk, dat)
            ev = decode(un_nrzi(levels) if mode & NRZI else levels)
            assert ev == want, f"mode {mode} HALF {half}: {ev}"
            tx_timing(clk, dat, half)
            best = half
        found[mode] = (best, half)
        assert best is not None and best <= 25, f"mode {mode}: late at HALF 25"
        dut._log.info(f"HDLC tx fastest mode {mode}: no late twait down to HALF {best} "
                      f"({50e6 / (4 * best) / 1e3:.0f} kbit/s), late at {half}")
    assert found[0][0] <= 23 and found[NRZI][0] <= 24, found


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_hdlc_rx(dut):
    """Hart 1 alone, model sender at 500 kbit/s: good frames (one with every octet 0x7E,
    one of 0xFF), three frames with one shared flag each, an FCS error, an abort, a frame
    of 3 octets, one 3 bits off the octet grid, an empty frame, 49 octets, 15 ones of mark
    idle (5.4) between flags, a paused clock."""
    b, words = await start(dut, 2)
    tx = Sender(b, 2_000_000)
    await tx.flags(3)
    rng = random.Random(11)
    nev = 0

    async def good(data, pre=1, post=2):
        nonlocal nev
        await tx.send(FLAG * pre + frame_bits(data) + FLAG * post)
        ev = (await events(b, 1))[0]
        want_buf = 0x40 if nev % 2 else 0
        nev += 1
        assert ev == len(data) | want_buf, f"report 0x{ev:02x} for {len(data)} octets"
        got = await frame_of(b, ev)
        assert got == list(data), f"buffer {got} != {data}"

    async def bad(bits, idx, name):
        before = await counters(b)
        await tx.send(bits)
        await tx.flags(2)
        after = await counters(b)
        await no_event(b)
        diff = [a - c for a, c in zip(after, before)]
        want = [0] * 7
        if idx is not None:
            want[idx - RGOOD] = 1
        assert diff == want, f"{name}: counter change {diff}"
        dut._log.info(f"HDLC rx {name}: not reported, counters moved {diff[:5]}")

    lcp = [0xFF, 0x03, 0xC0, 0x21, 0x01, 0x07, 0x00, 0x04]
    await good(lcp)
    await good([0x7E] * 10)
    await good([0xFF] * 46)
    await good([0x01, 0x02])
    # three frames, one flag between each
    f1, f2, f3 = ([rng.randrange(256) for _ in range(n)] for n in (12, 30, 5))
    await tx.send(FLAG + frame_bits(f1) + FLAG + frame_bits(f2) + FLAG + frame_bits(f3) + FLAG * 2)
    ev = await events(b, 3)
    assert ev == [12 | 0x40 * (nev % 2), 30 | 0x40 * ((nev + 1) % 2), 5 | 0x40 * (nev % 2)], ev
    nev += 3
    assert await frame_of(b, ev[2]) == f3 and await frame_of(b, ev[1]) == f2
    dut._log.info("HDLC rx: back-to-back frames with one shared flag all reported, buffers alternate")
    await bad(FLAG + frame_bits([1, 2, 3, 4, 5], fcs_xor=0x0100), RFCS, "FCS one bit off")
    await bad(FLAG + abort_bits([0x55] * 6, ones=7), RABT, "abort (7 ones)")
    await bad(FLAG + abort_bits([0xA5] * 3, ones=14), RABT, "abort (14 ones)")
    await bad(FLAG + frame_bits([0x42]), RINV, "3 octets")
    await bad(FLAG + frame_bits([1, 2, 3, 4], extra=[0, 1, 0]), RINV, "3 bits off the octet grid")
    await bad(FLAG + frame_bits([rng.randrange(256) for _ in range(47)]), RINV, "49 octets")
    await bad(FLAG + FLAG, None, "empty frame (two flags)")
    await bad(FLAG + [1] * 15 + FLAG + [1] * 20, None, "mark idle between flags")
    await good([0x10, 0x20, 0x30, 0x40], pre=2)  # after an idle hunt
    # paused clock in the middle of a frame (no edges for 300 us)
    data = [rng.randrange(256) for _ in range(20)]
    bits = FLAG + frame_bits(data) + FLAG * 2
    await tx.send(bits[:70])
    await Timer(300, unit="us")
    await tx.send(bits[70:])
    ev = (await events(b, 1))[0]
    assert await frame_of(b, ev) == data
    nev += 1
    c = await counters(b)
    assert c[:5] == (nev, 1, 2, 3, 0), f"counters {c}"
    dut._log.info(f"HDLC rx: {nev} good frames with the right data, counters (good, fcs, abort, "
                  f"invalid, overrun) {c[:5]}, words {words}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_hdlc_rx_rates(dut):
    """Hart 1 alone: back-to-back frames (one shared flag) at rising bit rates, the clock's
    duty cycle 50 %, in NRZ, NRZI (16-bit FCS), NRZ with the 32-bit FCS and NRZI with
    it. Finds the fastest rate at which every frame is right."""
    rng = random.Random(5)
    b, result = None, {}
    for mode, rates in ((0, (500, 625, 714, 769, 800, 833, 870, 909, 1000)),
                        (NRZI, (500, 625, 714, 769, 800, 833, 870, 909)),
                        (FCS32, (250, 312, 357, 385, 400, 417, 435, 455, 500)),
                        (NRZI | FCS32, (250, 278, 312, 357))):
        b, _ = await start(dut, 2, mode=mode, b=b)
        f32 = bool(mode & FCS32)
        ok_rates = []
        for kbps in rates:
            period = round(1e9 / kbps)  # ps
            tx = Sender(b, period, nrzi=bool(mode & NRZI))
            frames = [[rng.randrange(256) for _ in range(n)] for n in (6, 9, 7)]
            bits = FLAG * 2
            for f in frames:
                bits += frame_bits(f, fcs32=f32) + FLAG
            before = (await counters(b))[0]
            await tx.send(bits + FLAG * 3)
            await Timer(20, unit="us")
            n = (await counters(b))[0] - before
            cnt = (await b.status())[3] & 7
            got = await b.recv(cnt) if cnt else []
            good = n == 3 and [g & 0x3F for g in got] == [6, 9, 7]
            if good:
                good = await frame_of(b, got[2]) == frames[2] and await frame_of(b, got[1]) == frames[1]
            if good:
                ok_rates.append(kbps)
            while (await b.status())[3] & 7:
                await b.xfer([0x21, 0])
            await Sender(b, 4_000_000, nrzi=bool(mode & NRZI)).flags(4)
            while (await b.status())[3] & 7:
                await b.xfer([0x21, 0])
        result[mode] = ok_rates
        dut._log.info(f"HDLC rx rates mode {mode}: right at {ok_rates} kbit/s")
    assert result[0][:2] == [500, 625] and result[NRZI][:1] == [500], result
    assert result[FCS32][:2] == [250, 312] and result[NRZI | FCS32][:1] == [250], result


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_hdlc_loopback(dut):
    """Both harts, assembled with RXC = TXC and RXD = TXD: hart 1 receives what hart 0
    sends, frames from the host compared with the frames reported."""
    b, words = await start(dut, 3, {"RXC": TXC, "RXD": TXD})
    rng = random.Random(21)
    frames = TX_FRAMES[:3] + [[rng.randrange(256) for _ in range(46)], [0x7E] * 46]
    for k, f in enumerate(frames):
        await b.send([len(f)] + f)
        ev = (await events(b, 1, 20))[0]
        assert ev == len(f) | (0x40 if k % 2 else 0), f"report 0x{ev:02x}"
        got = await frame_of(b, ev)
        assert got == f, f"frame {k}: {got}"
    await b.send([0x82, 0xAA, 0x55])
    await Timer(200, unit="us")
    await b.send([2, 0xAA, 0x55])
    ev = (await events(b, 1, 20))[0]
    assert await frame_of(b, ev) == [0xAA, 0x55]
    c = await counters(b)
    assert c == (len(frames) + 1, 0, 1, 0, 0, len(frames) + 1, 1), f"counters {c}"
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"HDLC loopback: {len(frames) + 1} frames received as sent, the abort counted, "
                  f"counters {c}, words {words}, late flags 0")


# ---------------------------------------------------------------- modes (MODE byte)
async def fbuf_read(b, n):
    """The long receive buffer: the frame buffer, read with CAP_R (byte 2k = hi of word k)."""
    nw = (n + 1) // 2
    r = await b.xfer([0x32, 0] + [0] * (2 * nw))
    return list(r[2:2 + 2 * nw])[:n]


def two_pass32(c, d):
    """The method of hdlc.pe's c32t/c32r, written from its header, on Python integers:
    two passes of a 16-bit LSB-first CRC unit as pe_core.v computes it."""
    def unit(crc, poly, data):
        for i in range(8):
            fb = (crc ^ (data >> i)) & 1
            crc = (crc >> 1) ^ (poly if fb else 0)
        return crc
    lo, hi = c & 0xFFFF, c >> 16
    idx = (lo & 0xFF) ^ d
    x = idx & 15
    x4, x5, x6 = (x << 4) & 0xFF, (x << 5) & 0xFF, (x << 6) & 0xFF
    hinj = (hi & 0xFF) ^ x4 ^ x5 ^ x6
    u = idx ^ (hi & 0xFF) ^ x4 ^ x5
    return unit(hi, 0xEDB8, u) << 16 | (unit(lo, 0x8320, d) ^ hinj << 8)


@cocotb.test(timeout_time=5, timeout_unit="ms")
@no_late_at_end
async def test_hdlc_model32(dut):
    """The 32-bit FCS and NRZI parts of the model against the RFC: the first and last
    entries of the C.3 table, the CRC-32 check value 0xCBF43926 of "123456789", the good
    FCS 0xDEBB20E3 over frames, NRZI round trips; and the firmware's two-pass method
    against the C.3 table method for 20000 random steps."""
    assert FCSTAB32[:8] == [0x00000000, 0x77073096, 0xEE0E612C, 0x990951BA,
                            0x076DC419, 0x706AF48F, 0xE963A535, 0x9E6495A3]
    assert FCSTAB32[-4:] == [0xB40BBE37, 0xC30C8EA1, 0x5A05DF1B, 0x2D02EF8D]
    assert pppfcs32(0xFFFFFFFF, b"123456789") ^ 0xFFFFFFFF == 0xCBF43926
    rng = random.Random(32)
    for n in range(2, 40):
        data = [rng.randrange(256) for _ in range(n)]
        assert pppfcs32(0xFFFFFFFF, with_fcs(data, fcs32=True)) == 0xDEBB20E3
        bits = FLAG + frame_bits(data, fcs32=True) + FLAG
        assert decode(bits, fcs32=True) == [("frame", data)]
        assert un_nrzi(nrzi(bits)) == bits
    for _ in range(20000):
        c, d = rng.getrandbits(32), rng.randrange(256)
        assert two_pass32(c, d) == (c >> 8) ^ FCSTAB32[(c ^ d) & 0xFF]
    dut._log.info("HDLC model32: C.3 table, check value 0xCBF43926, good FCS 0xDEBB20E3, NRZI round "
                  "trip; the two-pass method equals the table for 20000 random steps")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_hdlc_tx_modes(dut):
    """Hart 0 alone in NRZI, FCS-32, both, and long receive mode (transmit buffer in the
    data memory, 95 octets): frames, an abort, a frame after it; the line is NRZI-decoded
    when needed and decoded by the model. Every clock half is 2 x HALF clocks (FCS-16),
    or longer only outside the frames (FCS-32, the CRC-32 is computed in the time fill).
    In long mode n = 100 is dropped with its octets, then 95 octets go out."""
    b = None
    rng = random.Random(9)
    for mode in (NRZI, FCS32, NRZI | FCS32, LONG):
        b, words = await start(dut, 1, mode=mode, b=b)
        half = fw_equ("HALF")
        clk, dat = Recorder(b, TXC), Recorder(b, TXD)
        fr = TX_FRAMES[:3] + [[rng.randrange(256) for _ in range(40)]]
        cmds = [[len(f)] + f for f in fr] + [[0x83, 0x11, 0x22, 0x33], [2, 0x7E, 0x00]]
        want = [("frame", f) for f in fr] + [("abort",), ("frame", [0x7E, 0x00])]
        await tx_frames(dut, b, cmds, half)
        if mode & LONG:
            await b.send([100] + [0xEE] * 100)        # too long: dropped
            big = [rng.randrange(256) for _ in range(95)]
            await tx_frames(dut, b, [[95] + big], half)
            want.append(("frame", big))
        await Timer(60, unit="us")
        levels = tx_bits(clk, dat)
        bits = un_nrzi(levels) if mode & NRZI else levels
        spans = []
        ev = decode(bits, fcs32=bool(mode & FCS32), spans=spans)
        assert ev == want, f"mode {mode}: decoded {ev}"
        res = tx_timing(clk, dat, half, spans if mode & FCS32 else None)
        assert await late_flags(b) == (0, 0)
        extra = (f", {len(res[2])} longer halves outside frames ({min(res[2])} to {max(res[2])} clocks)"
                 if mode & FCS32 and res[2] else "")
        dut._log.info(f"HDLC tx mode {mode}: {len(want)} events as sent, {res[0]} TXC half periods "
                      f"{2 * half} clocks{extra}, {res[1]} TXD edges 2 clocks after a TXC fall, words {words}")


@cocotb.test(timeout_time=250, timeout_unit="ms")
@no_late_at_end
async def test_hdlc_rx_modes(dut):
    """Hart 1 alone in NRZI, FCS-32, both, long receive and all three (500 kbit/s, or
    250 kbit/s with the 32-bit FCS, see test_hdlc_rx_rates): good frames (the
    longest the buffer takes), an FCS error, an abort, a frame too short (4 octets with the
    16-bit FCS, 6 with the 32-bit one) and one too long; reports and buffers checked,
    and each bad frame moves its counter only."""
    b = None
    rng = random.Random(13)
    for mode in (NRZI, FCS32, NRZI | FCS32, LONG, LONG | FCS32 | NRZI):
        b, words = await start(dut, 2, mode=mode, b=b)
        f32, lng = bool(mode & FCS32), bool(mode & LONG)
        k = 4 if f32 else 2
        tx = Sender(b, 4_000_000 if f32 else 2_000_000, nrzi=bool(mode & NRZI))
        await tx.flags(3)
        cap = (128 if lng else 48) - k
        nev = 0
        for data in ([0xFF, 0x03, 0xC0, 0x21], [0x7E] * 10, [0xFF] * 20,
                     [rng.randrange(256) for _ in range(cap)]):
            await tx.send(FLAG + frame_bits(data, fcs32=f32) + FLAG * 2)
            ev = (await events(b, 1))[0]
            if lng:
                assert ev == len(data), f"mode {mode}: report {ev} for {len(data)}"
                got = await fbuf_read(b, len(data))
            else:
                assert ev == len(data) | (0x40 if nev % 2 else 0), f"mode {mode}: report 0x{ev:02x}"
                got = await frame_of(b, ev)
            assert got == data, f"mode {mode}: {len(data)} octets: buffer differs"
            nev += 1
        before = await counters(b)
        bad = [(FLAG + frame_bits([1, 2, 3, 4, 5], fcs_xor=0x0100, fcs32=f32), RFCS),
               (FLAG + abort_bits([0x55] * 6, ones=7), RABT),
               (FLAG + frame_bits([0x42], fcs32=f32), RINV),
               (FLAG + frame_bits([rng.randrange(256) for _ in range(cap + 1)], fcs32=f32), RINV)]
        for bits, idx in bad:
            c0 = await counters(b)
            await tx.send(bits)
            await tx.flags(2)
            c1 = await counters(b)
            diff = [x - y for x, y in zip(c1, c0)]
            want = [0] * 7
            want[idx - RGOOD] = 1
            assert diff == want, f"mode {mode}: counter change {diff} for counter 0x{idx:02x}"
            await no_event(b)
        dut._log.info(f"HDLC rx mode {mode}: {nev} good frames (longest {cap} data octets) right, FCS error, "
                      f"abort, too short ({k + 1} octets), too long ({cap + 1 + k}) not reported, each moving "
                      f"its counter; words {words}")


@cocotb.test(timeout_time=150, timeout_unit="ms")
@no_late_at_end
async def test_hdlc_loopback_modes(dut):
    """Both harts (RXC = TXC, RXD = TXD): NRZI with the 16-bit FCS at HALF 25, and NRZI,
    FCS-32 and long receive together at HALF 50 (frames of up to 95 octets, the long
    transmit limit, read back from the frame buffer)."""
    rng = random.Random(23)
    b = None
    for mode, half, sizes in ((NRZI, 25, (8, 46, 3)), (NRZI | FCS32 | LONG, 50, (8, 95, 60))):
        b, words = await start(dut, 3, {"RXC": TXC, "RXD": TXD, "HALF": half}, mode=mode, b=b)
        for n in sizes:
            f = [rng.randrange(256) for _ in range(n)]
            await b.send([n] + f)
            ev = (await events(b, 1, 30))[0]
            if mode & LONG:
                assert ev == n, f"report {ev}"
                got = await fbuf_read(b, n)
            else:
                got = await frame_of(b, ev)
            assert got == f, f"mode {mode}: frame of {n} differs"
        assert await late_flags(b) == (0, 0)
        dut._log.info(f"HDLC loopback mode {mode} HALF {half}: frames of {sizes} octets received as sent")

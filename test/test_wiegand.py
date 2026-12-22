# Wiegand 26/34 bit 형식과 SIA AC-01 시간 범위로 쓴 독립 리더 모델과 패널 모델로 wiegand.pe 를 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/wiegand.md), COCOTB_TEST_MODULES=test_wiegand.

The models are written from these sources, not from the firmware:
- Interface (SIA AC-01-1996.10, Access Control Standard Protocol for the 26-Bit Wiegand
  Reader Interface, as quoted by reader data sheets; the standard itself was not read):
  two lines DATA0 and DATA1, idle high; a 0 is a low pulse on DATA0, a 1 a low pulse on
  DATA1; pulse width 20 to 100 us, pulse interval 200 us to 20 ms. Taken here as the time
  from one leading edge to the next.
- Formats (AEI DK-2822 manual, "Wiegand output formats"; HID H10301 for 26 bits), bit 1
  sent first:
  26 bits: bit 1 even parity over bits 2 to 13, bits 2 to 25 the 24-bit ID (facility code
  8 bits, card number 16 bits), bit 26 odd parity over bits 14 to 25.
  34 bits: bit 1 even parity over bits 2 to 17, bits 2 to 33 the 32-bit ID, bit 34 odd
  parity over bits 18 to 33.
Only the host interface (reader command and answer bytes, panel result addresses, the
assembler constants for pins and times) is taken from docs/wiegand.md. Results are printed
as 'WIEG ...' lines.
"""
import os
import random
import re
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench, CLK_PS  # noqa: E402

FW = os.environ.get("WIEGAND_FW", os.path.join(HERE, "..", "firmware", "wiegand.pe"))
D0, D1, D0IN, D1IN = 0, 1, 2, 3
WCNT, WN, WST, WERR, WDAT = 0x08, 0x09, 0x0A, 0x0B, 0x0C
US = 1_000_000  # ps
# Format: (even parity bit, the bits it covers first..last, odd parity bit, its range), 1-based
FORMATS = {26: (1, 2, 13, 26, 14, 25), 34: (1, 2, 17, 34, 18, 33)}
FAST = {"PER": 4, "GAP": 8, "TEND": 4}  # 200 us interval, 1.75 ms silence, 1 ms panel timeout


# ---------------------------------------------------------------- format model
def message(nbits, ident):
    """Bits of a 26- or 34-bit message, bit 1 first, ident = the (n - 2)-bit ID."""
    pe, e0, e1, po, o0, o1 = FORMATS[nbits]
    bits = [0] * (nbits + 1)  # 1-based
    for i in range(2, nbits):
        bits[i] = (ident >> (nbits - 1 - i)) & 1
    bits[pe] = sum(bits[e0:e1 + 1]) % 2  # even: the covered bits and the parity bit together even
    bits[po] = 1 - sum(bits[o0:o1 + 1]) % 2  # odd
    return bits[1:]


def check_message(bits):
    """(ok, ident) for a 26- or 34-bit message."""
    pe, e0, e1, po, o0, o1 = FORMATS[len(bits)]
    b = [None] + list(bits)
    ok = (b[pe] + sum(b[e0:e1 + 1])) % 2 == 0 and (b[po] + sum(b[o0:o1 + 1])) % 2 == 1
    ident = 0
    for i in range(2, len(bits)):
        ident = ident << 1 | b[i]
    return ok, ident


def ident_bytes(nbits, ident):
    k = (nbits - 2) // 8
    return [(ident >> (8 * (k - 1 - j))) & 0xFF for j in range(k)]


# ---------------------------------------------------------------- bench
def now():
    return get_sim_time("ps")


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def fw_equ(name):
    return int(re.search(rf"^\.equ\s+{name},\s*(\w+)", fw_text(), re.M).group(1), 0)


async def start(dut, harts, defines=None):
    b = Bench(dut)
    await b.start()
    words, labels = assemble(fw_text(), defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels["hart1"]
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    await ClockCycles(dut.clk, 40)
    return b, len(words)


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late_flags(b):
    st = (await b.status())[3]
    return (st >> 3) & 1, (st >> 7) & 1


class PanelModel:
    """Watches DATA0/DATA1 (open drain, pulled up): every low pulse with its clocks."""

    def __init__(self, b, p0=D0, p1=D1):
        self.lines = (b.line(p0), b.line(p1))
        self.pulses = []  # (bit, fall clock, rise clock)
        self.both_low = 0
        self._fall = [None, None]
        for k in (0, 1):
            cocotb.start_soon(self._run(k))

    async def _run(self, k):
        line = self.lines[k]
        while True:
            await Edge(line)
            c = round(now() / CLK_PS)
            if int(line.value) == 0:
                self._fall[k] = c
                if int(self.lines[1 - k].value) == 0:
                    self.both_low += 1
            elif self._fall[k] is not None:
                self.pulses.append((k, self._fall[k], c))
                self._fall[k] = None

    def messages(self, gap_clocks):
        """Split the pulses where the silence exceeds gap_clocks."""
        msgs, cur, last = [], [], None
        for p in sorted(self.pulses, key=lambda p: p[1]):
            if last is not None and p[1] - last > gap_clocks:
                msgs.append(cur)
                cur = []
            cur.append(p)
            last = p[2]
        if cur:
            msgs.append(cur)
        return msgs


def judge_message(msg, pw_clocks, iv_clocks):
    """Spec windows and the firmware's exact clocks for one message."""
    widths = {p[2] - p[1] for p in msg}
    ivs = {b[1] - a[1] for a, b in zip(msg, msg[1:])}
    for w in widths:
        assert 20 * 50 <= w <= 100 * 50, f"pulse width {w / 50} us outside 20 to 100 us"
    for iv in ivs:
        assert 200 * 50 <= iv <= 20000 * 50, f"pulse interval {iv / 50} us outside 200 us to 20 ms"
    assert widths == {pw_clocks}, f"widths {widths} clocks, want {pw_clocks}"
    assert not ivs or ivs == {iv_clocks}, f"intervals {ivs} clocks, want {iv_clocks}"
    return [p[0] for p in msg]


class ReaderModel:
    """Model reader on DATA0/DATA1 (open drain): pulses of width_us, leading edges
    interval_us apart."""

    def __init__(self, b, p0=D0IN, p1=D1IN):
        self.b, self.p = b, (p0, p1)

    async def send(self, bits, width_us=50, interval_us=200, widths=None):
        for i, v in enumerate(bits):
            w = widths[i] if widths else width_us
            if v == 2:  # both lines at once
                self.b.drive(self.p[0], 0)
                self.b.drive(self.p[1], 0)
            else:
                self.b.drive(self.p[v], 0)
            await Timer(round(w * US), unit="ps")
            self.b.drive(self.p[0], None)
            self.b.drive(self.p[1], None)
            await Timer(round((interval_us - w) * US), unit="ps")


async def panel_result(b, before, timeout_us=5000):
    t0 = get_sim_time("us")
    while (await mem(b, WCNT))[0] == before:
        assert get_sim_time("us") - t0 < timeout_us, "no message reported"
        await Timer(50, unit="us")
    n, st, err = await mem(b, WN, 3)
    data = await mem(b, WDAT, 8)
    return n, st, err, data


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_wiegand_model(dut):
    """The format model against the parity rules of the sources and an H10301 example."""
    # H10301: facility 1, card 1: 1 bit pattern from the ranges above
    bits = message(26, 1 << 16 | 1)
    assert bits == [1] + [0, 0, 0, 0, 0, 0, 0, 1] + [0] * 15 + [1] + [0], bits
    rng = random.Random(1)
    for nb in (26, 34):
        for _ in range(200):
            ident = rng.randrange(1 << (nb - 2))
            m = message(nb, ident)
            assert check_message(m) == (True, ident)
            for k in range(nb):
                bad = list(m)
                bad[k] ^= 1
                assert not check_message(bad)[0]
    dut._log.info("WIEG model: 26 and 34 bit messages, every single bit error caught")


async def reader_cards(dut, defines, cards, timing):
    b, words = await start(dut, 1, defines)
    pm = PanelModel(b)
    pw = fw_equ("PW") if "PW" not in (defines or {}) else defines["PW"]
    per = (defines or {}).get("PER", fw_equ("PER"))
    answers, t_ans = [], []
    for nb, ident in cards:
        # a refused k is sent alone: the reader answers it without taking data bytes
        await b.send([(nb - 2) // 8] + ident_bytes(nb, ident) if nb in FORMATS else [nb])
        answers += await b.recv(1, timeout_ms=200)
        t_ans.append(round(now() / CLK_PS))
    msgs = pm.messages(gap_clocks=2 * per * pw * 2)
    want = [(nb, ident) for nb, ident in cards if nb in FORMATS]
    assert len(msgs) == len(want), f"{len(msgs)} messages on the lines, want {len(want)}"
    for (nb, ident), msg in zip(want, msgs):
        bits = judge_message(msg, 2 * pw, 2 * pw * per)
        assert len(bits) == nb, f"{len(bits)} bits, want {nb}"
        ok, got = check_message(bits)
        assert ok and got == ident, f"{nb}-bit message: parity {ok}, ID {got:#x} want {ident:#x}"
    assert answers == [0 if nb in FORMATS else 1 for nb, _ in cards], f"answers {answers}"
    assert pm.both_low == 0
    assert await late_flags(b) == (0, 0)
    # silence after each message until its answer
    sil = []
    for msg, ta in zip(msgs, [t for (nb, _), t in zip(cards, t_ans) if nb in FORMATS]):
        sil.append((ta - msg[-1][2]) / 50)
    dut._log.info(f"WIEG reader {timing}: {len(msgs)} messages right, every pulse {pw / 25:.2f} us "
                  f"({2 * pw} clocks), every interval {2 * pw * per / 50:.1f} us ({2 * pw * per} clocks), "
                  f"silence before the answer {min(sil):.0f} to {max(sil):.0f} us, answers {answers}, "
                  f"words {words}, late flags 0")
    return b


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_wiegand_reader(dut):
    """Hart 0 alone, 200 us interval: 26-bit and 34-bit cards (all zeros, all ones,
    random), k = 5 refused."""
    rng = random.Random(4)
    cards = [(26, 0), (26, (1 << 24) - 1), (26, 0x01_0001), (34, 0), (34, (1 << 32) - 1),
             (5, 0), (26, rng.randrange(1 << 24)), (34, rng.randrange(1 << 32))]
    await reader_cards(dut, FAST, cards, "200 us interval")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_wiegand_reader_default(dut):
    """Hart 0 alone with the default times (50 us pulses, 1 ms interval, 30 ms silence):
    one 26-bit card, facility 123, card 45678."""
    await reader_cards(dut, None, [(26, 123 << 16 | 45678)], "default")


async def panel_case(dut, b, rm, name, bits, want_st, want_bytes=None, want_n=None, **kw):
    before = (await mem(b, WCNT))[0]
    await rm.send(bits, **kw)
    n, st, err, data = await panel_result(b, before)
    nb = want_n if want_n is not None else sum(1 for v in bits if v != 2)
    assert n == nb, f"{name}: {n} bits, want {nb}"
    assert st == want_st, f"{name}: status {st}, want {want_st}"
    if want_bytes is not None:
        assert data[:len(want_bytes)] == want_bytes, f"{name}: data {data}"
    dut._log.info(f"WIEG panel {name}: {n} bits, status {st}, data {[hex(x) for x in data[:5]]}")
    return n, st, err, data


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_wiegand_panel(dut):
    """Hart 1 alone, panel timeout shortened to 1 ms: good 26 and 34 bit messages,
    pulses of 20 and 100 us, a parity error in each half, a 37-bit message, a 5 us
    glitch, both lines low, an interval just over the timeout splitting a message."""
    b, words = await start(dut, 2, FAST)
    rm = ReaderModel(b)
    rng = random.Random(9)
    ids = [rng.randrange(1 << 24) for _ in range(3)]
    for ident in ids:
        await panel_case(dut, b, rm, f"26-bit {ident:#08x}", message(26, ident), 0, ident_bytes(26, ident))
    i34 = rng.randrange(1 << 32)
    await panel_case(dut, b, rm, "34-bit", message(34, i34), 0, ident_bytes(34, i34))
    await panel_case(dut, b, rm, "26-bit, 20 us pulses", message(26, ids[0]), 0, ident_bytes(26, ids[0]),
                     width_us=20)
    await panel_case(dut, b, rm, "34-bit, 100 us pulses, 900 us interval", message(34, i34), 0,
                     ident_bytes(34, i34), width_us=100, interval_us=900)
    m = message(26, ids[1])
    m[0] ^= 1
    await panel_case(dut, b, rm, "26-bit, even parity wrong", m, 1)
    m = message(34, i34)
    m[-1] ^= 1
    await panel_case(dut, b, rm, "34-bit, odd parity wrong", m, 1)
    m = message(26, ids[2])
    m[5] ^= 1
    await panel_case(dut, b, rm, "26-bit, data bit 6 flipped", m, 1)
    m37 = [rng.randrange(2) for _ in range(37)]
    n, st, err, data = await panel_case(dut, b, rm, "37 bits", m37, 2)
    v = 0
    for x in m37[1:-1]:
        v = v << 1 | x
    want = [(v >> (35 - 8 * (j + 1))) & 0xFF for j in range(4)] + [v & 0x7]
    assert data[:5] == want, f"37-bit data {data[:5]} want {want}"
    # a 5 us glitch on DATA1 between bits 3 and 4 of a good message
    m = message(26, ids[0])
    widths = [50] * 26
    glitch = m[:3] + [1] + m[3:]
    widths = widths[:3] + [5] + widths[3:]
    await panel_case(dut, b, rm, "26-bit with a 5 us glitch", glitch, 0, ident_bytes(26, ids[0]), want_n=26,
                     widths=widths)
    # both lines low in the middle: counted as an error, not a bit
    m = message(26, ids[1])
    both = m[:10] + [2] + m[10:]
    n, st, err, _ = await panel_case(dut, b, rm, "26-bit with both lines low once", both, 0,
                                     ident_bytes(26, ids[1]))
    assert err == 1, f"both-low counter {err}"
    # a pause of 1.2 ms (over the 1 ms timeout) splits a message in two
    before = (await mem(b, WCNT))[0]
    m = message(26, ids[2])
    await rm.send(m[:10])
    await Timer(1000, unit="us")
    await rm.send(m[10:])
    await Timer(1500, unit="us")
    cnt = (await mem(b, WCNT))[0]
    n, st, _ = await mem(b, WN, 3)
    assert cnt == before + 2 and n == 16 and st == 2, f"split: count {cnt - before}, last {n} bits status {st}"
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"WIEG panel: a 1.2 ms pause split the message (10 + 16 bits), words {words}, late flags 0")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_wiegand_panel_timeout(dut):
    """Hart 1 alone, TEND = 4 and 8: the time from the end of the last pulse to the report,
    which gives the default timeout (TEND = 100) by proportion."""
    res = {}
    for tend in (4, 8):
        b, _ = await start(dut, 2, {"TEND": tend})
        rm = ReaderModel(b)
        m = message(26, 0x123456)
        await rm.send(m, interval_us=200)
        t_end = now() - (200 - 50) * US  # the end of the last pulse
        while (await mem(b, WCNT))[0] == 0:
            await Timer(2, unit="us")
        res[tend] = (now() - t_end) / US
        n, st, _ = await mem(b, WN, 3)
        assert (n, st) == (26, 0)
    per_unit = (res[8] - res[4]) / 4
    default = res[4] + (100 - 4) * per_unit
    assert 20000 < default < 30000
    dut._log.info(f"WIEG panel timeout: TEND 4 -> {res[4]:.1f} us, 8 -> {res[8]:.1f} us after the last pulse "
                  f"(SPI polling every 2 us included); {per_unit:.2f} us per unit, default TEND 100 -> "
                  f"{default / 1000:.2f} ms (over the 20 ms longest interval)")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_wiegand_loopback(dut):
    """Both harts, assembled with D0IN = D0 and D1IN = D1: the panel decodes what the
    reader sends."""
    b, words = await start(dut, 3, dict(FAST, D0IN=D0, D1IN=D1))
    rng = random.Random(13)
    cards = [(26, rng.randrange(1 << 24)) for _ in range(2)] + [(34, rng.randrange(1 << 32)) for _ in range(2)]
    for k, (nb, ident) in enumerate(cards):
        await b.send([(nb - 2) // 8] + ident_bytes(nb, ident))
        assert await b.recv(1, timeout_ms=50) == [0]
        n, st, err = await mem(b, WN, 3)
        data = await mem(b, WDAT, 8)
        cnt = (await mem(b, WCNT))[0]
        assert (cnt, n, st, err) == (k + 1, nb, 0, 0), f"card {k}: count {cnt}, {n} bits, status {st}"
        assert data[:(nb - 2) // 8] == ident_bytes(nb, ident)
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"WIEG loopback: {len(cards)} cards (26 and 34 bit) decoded as sent, words {words}, "
                  f"late flags 0")

# ARINC 429 규격 설명서로 쓴 독립 모델(bit 번호, label 역순, 홀수 parity, RZ 폭, word 간격)로 arinc429.pe 송수신을 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/arinc429.pe. Run from a private run directory (docs/arinc429.md),
COCOTB_TEST_MODULES=test_arinc429; ARINC_FW selects another firmware file (controls).

The model is written from public descriptions of ARINC Specification 429 Part 1 (the
specification itself, a paid document, was not read; see the source table in
docs/arinc429.md):
- a word is 32 bits numbered 1 to 32 and sent bit 1 first; bits 1-8 are the label, sent
  with the label's most significant bit first; bit 32 is set so that the number of 1
  bits in the word is odd;
- bipolar return to zero: a 1 is HI and a 0 is LO for the first half of the bit, the
  second half is NULL; on the logic side of a line driver or receiver, HI and LO are two
  separate lines and NULL is both low;
- high speed 100 kbit/s +-1 %, low speed 12.0 to 14.5 kbit/s; bit time +-2.5 % and high
  time (half the bit) +-5 %;
- at least 4 bit times of NULL between words.
Only the host byte layout (label, bits 9-16, 17-24, 25-32) and the data memory addresses
come from the firmware header. Results are printed as 'ARINC ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("ARINC_FW", os.path.join(HERE, "..", "firmware", "arinc429.pe"))
TXA, TXB, RXA, RXB = 0, 1, 2, 3
TCNT, ROK, RPAR, RBIT, RSHT, RGAP = range(0x10, 0x16)
TSPD, RSPD = 0x1E, 0x1F
LOOP = {"RXA": TXA, "RXB": TXB, "RXM": 3, "RXAM": 1}
# Spec windows in clocks of 20 ns
HS_BIT = 500                  # 10 us
HS_RATE = (495, 505)          # 100 kbit/s +-1 %
LS_RATE = (3449, 4166)        # 14.5 to 12.0 kbit/s


# ---------------------------------------------------------------- ARINC 429 model
def word_bits(label, b1, b2, b3):
    """Bits 1..32 in the order sent. label: the octal label; b1..b3: bits 9-16, 17-24,
    25-31 (bit 9 in b1 bit 0). Bit 1 is the label's most significant bit."""
    bits = [(label >> (7 - i)) & 1 for i in range(8)]
    bits += [(v >> i) & 1 for v in (b1, b2, b3) for i in range(8)][:23]
    bits.append(1 - sum(bits) % 2)  # bit 32: odd parity
    return bits


def host_bytes(bits):
    """The 32 received bits as host bytes: label, bits 9-16, 17-24, 25-32."""
    label = sum(bits[i] << (7 - i) for i in range(8))
    return (label,) + tuple(sum(bits[8 * k + i] << i for i in range(8)) for k in (1, 2, 3))


def tx_words(ea, eb):
    """Pulses on the HI and LO lines grouped into words: [[(rise, fall, bit), ...], ...].
    A new word starts when a pulse begins more than 1.5 bit times after the previous."""
    ps = sorted([(s, e, 1) for s, e in ea.pulses()] + [(s, e, 0) for s, e in eb.pulses()])
    for p, q in zip(ps, ps[1:]):
        assert q[0] >= p[1], f"HI and LO overlap at clocks {p} {q}"
    words = []
    for p in ps:
        if not words or p[0] - words[-1][-1][0] > 3 * (words[-1][-1][1] - words[-1][-1][0]):
            words.append([])
        words[-1].append(p)
    return words


def check_tx(words, bit_clk, high_clk, rate):
    """Every word 32 bits, rise to rise exactly bit_clk, high exactly high_clk, both in
    the spec windows; NULL after bit 32 at least 4 bit times. Returns the gaps in bits."""
    assert rate[0] <= bit_clk <= rate[1], "nominal bit time outside the rate window"
    assert abs(bit_clk / 2 - high_clk) <= 0.05 * bit_clk / 2, "high time outside +-5 %"
    gaps = []
    for w in words:
        assert len(w) == 32, f"word of {len(w)} bits"
        per = {b[0] - a[0] for a, b in zip(w, w[1:])}
        assert per == {bit_clk}, f"bit times {sorted(per)} clocks"
        hi = {p[1] - p[0] for p in w}
        assert hi == {high_clk}, f"high times {sorted(hi)} clocks"
    for a, b in zip(words, words[1:]):
        gap = b[0][0] - a[-1][0] - bit_clk  # NULL from the end of bit 32 to bit 1
        assert gap >= 4 * bit_clk, f"gap {gap} clocks < 4 bit times"
        gaps.append(gap / bit_clk)
    return gaps


class Sender:
    """Model line receiver outputs on RXA/RXB: drives HI/LO/NULL with any timing (ps)."""

    def __init__(self, b, a=RXA, l=RXB):
        self.b, self.a, self.l = b, a, l
        b.drive(a, 0)
        b.drive(l, 0)

    async def word(self, bits, bit_ps, high_ps, both=None, jitter_ps=0, rng=None):
        for i, v in enumerate(bits):
            j = rng.randint(-jitter_ps, jitter_ps) if jitter_ps else 0
            self.b.drive(self.a if v else self.l, 1)
            if both == i:
                self.b.drive(self.l if v else self.a, 1)
            await Timer(high_ps + j, unit="ps")
            self.b.drive(self.a, 0)
            self.b.drive(self.l, 0)
            await Timer(bit_ps - high_ps - j, unit="ps")

    async def null(self, ps):
        await Timer(ps, unit="ps")


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


async def counters(b):
    """(sent, reported, parity, bit, short, gap). b: a Bench, or the Host while it runs."""
    return tuple(await b.mem(TCNT, 6)) if isinstance(b, Host) else tuple(await mem(b, TCNT, 6))


async def clear(b):
    await b.xfer([0x12, TCNT] + [0] * 6)


def rand_word(rng):
    return (rng.randrange(256), rng.randrange(256), rng.randrange(256), rng.randrange(128))


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_arinc_model(dut):
    """The model alone: label 0o310 (0xC8) goes out 1,1,0,0,1,0,0,0; parity is odd for
    random words; host bytes round trip."""
    assert word_bits(0o310, 0, 0, 0)[:8] == [1, 1, 0, 0, 1, 0, 0, 0]
    assert word_bits(0o001, 0, 0, 0)[:8] == [0, 0, 0, 0, 0, 0, 0, 1]
    assert word_bits(0, 1, 0, 0)[8] == 1  # bit 9 is the first data bit
    assert word_bits(0, 0, 0, 0)[31] == 1  # no 1 bits: the parity bit is 1
    assert word_bits(0o001, 0, 0, 0)[31] == 0
    rng = random.Random(1)
    for _ in range(200):
        w = rand_word(rng)
        bits = word_bits(*w)
        assert sum(bits) % 2 == 1
        hb = host_bytes(bits)
        assert hb[:3] == w[:3] and hb[3] & 0x7F == w[3]
    dut._log.info("ARINC model: label MSB first, odd parity, round trip of host bytes")


async def tx_run(dut, spd, words):
    b = Bench(dut)
    await b.start()
    nw, _ = await load(b, fw_text(), 1, data={TSPD: spd, TCNT: 0})
    ea, eb = Edges(b, TXA), Edges(b, TXB)
    h = Host(b)
    for w in words:
        h.out += list(w)
    per_us = 10 if spd == 0 else 80
    await h.wait_sent(len(words) * 40 * per_us + 500)
    t0 = get_sim_time("us")
    while (await counters(h))[0] < len(words):
        assert get_sim_time("us") - t0 < len(words) * 40 * per_us + 500, "words not sent"
        await Timer(20 * per_us, unit="us")
    await h.stop()
    return b, nw, ea, eb


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_arinc_tx_hs(dut):
    """Hart 0 alone at high speed: 10 words from the host, back to back; the HI and LO
    lines are decoded by the model and timed to the clock."""
    rng = random.Random(7)
    words = [(0o310, 0, 0, 0), (0o001, 0xFF, 0xFF, 0x7F), (0o377, 0x55, 0xAA, 0x2A),
             (0o205, 0x01, 0x00, 0x40), (0o000, 0, 0, 0)] + [rand_word(rng) for _ in range(5)]
    b, nw, ea, eb = await tx_run(dut, 0, words)
    got = tx_words(ea, eb)
    want = [word_bits(*w) for w in words]
    seen = [[p[2] for p in w] for w in got]
    bad = [k for k in range(max(len(seen), len(want))) if seen[k:k + 1] != want[k:k + 1]]
    assert not bad, f"{len(seen)} words decoded; word {bad[0]}: {seen[bad[0]:bad[0] + 1]} != {want[bad[0]:bad[0] + 1]}"
    gaps = check_tx(got, HS_BIT, HS_BIT // 2, HS_RATE)
    assert min(gaps) == 4, f"gaps {gaps}"
    assert (await counters(b))[0] == len(words)
    assert await late(b) == (0, 0)
    dut._log.info(f"ARINC tx hs: {len(got)} words as sent (label MSB first, odd parity), every bit "
                  f"{HS_BIT} clocks, every HI/LO {HS_BIT // 2} clocks, gaps {sorted(set(gaps))} bit times, "
                  f"words {len(nw)}, late flags 0")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_arinc_tx_ls(dut):
    """Hart 0 alone at low speed (TSPD = 1): 3 words, 12.5 kbit/s."""
    rng = random.Random(8)
    words = [(0o310, 0x12, 0x34, 0x56), rand_word(rng), (0o377, 0, 0, 0)]
    b, _, ea, eb = await tx_run(dut, 1, words)
    got = tx_words(ea, eb)
    assert [[p[2] for p in w] for w in got] == [word_bits(*w) for w in words]
    gaps = check_tx(got, 8 * HS_BIT, 4 * HS_BIT, LS_RATE)
    assert await late(b) == (0, 0)
    dut._log.info(f"ARINC tx ls: {len(got)} words as sent, every bit {8 * HS_BIT} clocks "
                  f"(12.5 kbit/s), every HI/LO {4 * HS_BIT} clocks, gaps {gaps} bit times")


async def rx_case(b, h, tx, bits, bit_ps, high_ps, gap_ps, **kw):
    await tx.word(bits, bit_ps, high_ps, **kw)
    await tx.null(gap_ps)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_arinc_rx_hs(dut):
    """Hart 1 alone at high speed, model transmitter on RXA/RXB: words at 100, 99 and
    101 kbit/s with the high time at its -5 % and +5 % limits and +-100 ns jitter; a word
    with even parity, one with HI and LO at once, a 31-bit word, a pulse of 9 us, two words
    with a 1-bit gap; a good word after each."""
    b = Bench(dut)
    await b.start()
    tx = Sender(b)
    nw, _ = await load(b, fw_text(), 2, data={RSPD: 0, TCNT: 0, ROK: 0, RPAR: 0, RBIT: 0, RSHT: 0, RGAP: 0})
    h = Host(b)
    rng = random.Random(11)
    await tx.null(60_000_000)
    good = []
    G = 40_000_000  # NULL from the end of bit 32 to the next bit 1: 4 bit times, the minimum
    for bit_ps, high_ps in ((10_000_000, 5_000_000), (10_101_010, 5_303_030),
                            (9_900_990, 4_702_970), (10_000_000, 5_000_000)):
        w = rand_word(rng)
        good.append(host_bytes(word_bits(*w)))
        await rx_case(b, h, tx, word_bits(*w), bit_ps, high_ps, G, jitter_ps=100_000, rng=rng)
    await h.wait_got(4 * len(good), 500)
    assert [tuple(h.got[i:i + 4]) for i in range(0, len(h.got), 4)] == good, "reports differ"
    dut._log.info(f"ARINC rx hs: 4 words at 100/99/101/100 kbit/s, high time -5/+5 %, jitter reported right")
    # errors, each followed by a good word
    errs = []
    w = rand_word(rng)
    bad = word_bits(*w)
    bad[31] ^= 1
    errs.append(("even parity", bad, {}, RPAR))
    errs.append(("HI and LO at once", word_bits(*rand_word(rng)), {"both": 12}, RBIT))
    errs.append(("31 bits", word_bits(*rand_word(rng))[:31], {}, RSHT))
    for name, bits, kw, idx in errs:
        before = await counters(h)
        n0 = len(h.got)
        await rx_case(b, h, tx, bits, 10_000_000, 5_000_000, G, **kw)
        w = rand_word(rng)
        await rx_case(b, h, tx, word_bits(*w), 10_000_000, 5_000_000, G)
        await h.wait_got(n0 + 4, 500)
        after = await counters(h)
        diff = [a - c for a, c in zip(after, before)]
        want = [0, 1, 0, 0, 0, 0]
        want[idx - TCNT] += 1
        assert diff == want, f"{name}: counters moved {diff}"
        assert tuple(h.got[n0:n0 + 4]) == host_bytes(word_bits(*w)), f"{name}: next word wrong"
        dut._log.info(f"ARINC rx hs {name}: dropped, counters moved {diff}, next word right")
    # a 9 us pulse (bit 5)
    before = await counters(h)
    n0 = len(h.got)
    bits = word_bits(*rand_word(rng))
    await tx.word(bits[:4], 10_000_000, 5_000_000)
    tx.b.drive(RXA, 1)
    await Timer(9_000_000, unit="ps")
    tx.b.drive(RXA, 0)
    await tx.null(60_000_000)
    w = rand_word(rng)
    await rx_case(b, h, tx, word_bits(*w), 10_000_000, 5_000_000, G)
    await h.wait_got(n0 + 4, 500)
    after = await counters(h)
    assert [a - c for a, c in zip(after, before)] == [0, 1, 0, 1, 0, 0]
    assert tuple(h.got[n0:n0 + 4]) == host_bytes(word_bits(*w))
    dut._log.info("ARINC rx hs 9 us pulse: dropped (RBIT), next word right")
    # two words 1 bit apart: no gap; both lost, the next word with a gap is right
    before = await counters(h)
    n0 = len(h.got)
    await rx_case(b, h, tx, word_bits(*rand_word(rng)), 10_000_000, 5_000_000, 10_000_000)
    await rx_case(b, h, tx, word_bits(*rand_word(rng)), 10_000_000, 5_000_000, G)
    w = rand_word(rng)
    await rx_case(b, h, tx, word_bits(*w), 10_000_000, 5_000_000, G)
    await h.wait_got(n0 + 4, 500)
    after = await counters(h)
    diff = [a - c for a, c in zip(after, before)]
    assert diff == [0, 1, 0, 0, 0, 1], f"1-bit gap: counters moved {diff}"
    assert tuple(h.got[n0:n0 + 4]) == host_bytes(word_bits(*w))
    await h.stop()
    c = await counters(b)
    assert await late(b) == (0, 0)
    dut._log.info(f"ARINC rx hs: counters (sent, ok, parity, bit, short, gap) {c}, words {len(nw)}")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_arinc_rx_ls(dut):
    """Hart 1 alone at low speed (RSPD = 1): words at 12.0, 12.5 and 14.5 kbit/s with the
    high time at -5 %, 0 and +5 %, and a word with even parity."""
    b = Bench(dut)
    await b.start()
    tx = Sender(b)
    await load(b, fw_text(), 2, data={RSPD: 1, ROK: 0, RPAR: 0, RBIT: 0, RSHT: 0, RGAP: 0})
    h = Host(b)
    rng = random.Random(12)
    await tx.null(400_000_000)
    good = []
    for kbps, hi in ((12.0, 0.95), (12.5, 1.0), (14.5, 1.05), (12.0, 1.05), (14.5, 0.95)):
        bit_ps = round(1e9 / kbps)
        w = rand_word(rng)
        good.append(host_bytes(word_bits(*w)))
        await rx_case(b, h, tx, word_bits(*w), bit_ps, round(bit_ps / 2 * hi), 5 * bit_ps)
    bad = word_bits(*rand_word(rng))
    bad[31] ^= 1
    await rx_case(b, h, tx, bad, 80_000_000, 40_000_000, 400_000_000)
    await h.wait_got(4 * len(good), 2000)
    await Timer(100, unit="us")
    await h.stop()
    assert [tuple(h.got[i:i + 4]) for i in range(0, len(h.got), 4)] == good, "reports differ"
    c = await counters(b)
    assert c[1:] == (len(good), 1, 0, 0, 0), f"counters {c}"
    dut._log.info(f"ARINC rx ls: 5 words at 12.0/12.5/14.5 kbit/s reported right, the even-parity "
                  f"word dropped; counters {c}")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_arinc_loopback(dut):
    """Both harts, receiver on the transmitter's lines: 8 high-speed words back to back,
    each reported as sent."""
    b = Bench(dut)
    await b.start()
    _, _ = await load(b, fw_text(), 3, LOOP, data={TSPD: 0, RSPD: 0, TCNT: 0, ROK: 0, RPAR: 0,
                                                   RBIT: 0, RSHT: 0, RGAP: 0})
    h = Host(b)
    rng = random.Random(21)
    words = [(0o310, 0xA5, 0x5A, 0x7F)] + [rand_word(rng) for _ in range(7)]
    for w in words:
        h.out += list(w)
    await h.wait_got(4 * len(words), 8000)
    await h.stop()
    got = [tuple(h.got[i:i + 4]) for i in range(0, len(h.got), 4)]
    assert got == [host_bytes(word_bits(*w)) for w in words], "loopback words differ"
    c = await counters(b)
    assert c == (len(words), len(words), 0, 0, 0, 0), f"counters {c}"
    assert await late(b) == (0, 0)
    dut._log.info(f"ARINC loopback: {len(words)} words received as sent, counters {c}, late flags 0")

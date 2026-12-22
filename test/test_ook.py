# EV1527/PT2262 형 리모컨 부호(2차 자료)와 IEEE 802.3 방향 Manchester 로 쓴 독립 모델로 ook.pe 의 송신 펄스 폭, 수신 판정, 반복 확인, 오류 처리를 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/ook.pe. Run from a private run directory (docs/ook.md),
COCOTB_TEST_MODULES=test_ook; OOK_FW selects another firmware file (controls).

The models are written from these sources, not from the firmware:
- The 1:3 / 3:1 pulse code of EV1527 and PT2262 encoders, as the open rc-switch library
  implements it (protocol 1: pulse length 350 us, sync 1 high + 31 low, 0 = 1 high +
  3 low, 1 = 3 high + 1 low, bits most significant first, the sync after each word;
  PT2262 tri-state digits as two pulse bits: 0 = 00, F = 01, 1 = 11). The EV1527 and
  PT2262 data sheets were not available in full (secondary source).
- Manchester in the IEEE 802.3 direction (Clause 7.3.1.1, as quoted in
  docs/architecture.md: the first half of a cell is the complement of the bit, the
  second half the bit).
- The Manchester frame (16 ones, a 0, length, bytes least significant bit first, 8-bit
  sum) is this firmware's own format, taken from its header.
Results are printed as 'OOK ...' lines.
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
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("OOK_FW", os.path.join(HERE, "..", "firmware", "ook.pe"))
TX, RX = 0, 1
TMODE, RMODE, TCNT, RCNT, RERR, RWRD = range(6)
# scaled times (1/10): T 35 us, U 2.48 us, Manchester 10,240 bit/s
SCALED = {"TH": 0x03, "TL": 0x6B, "U": 62, "MHH": 0x04, "MHL": 0xC5, "MQH": 0x07, "MQL": 0x27}


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


# ---------------------------------------------------------------- models
def code_pulses(code, t):
    """(level, duration) of one word and the sync after it, rc-switch protocol 1 style."""
    out = []
    for i in range(23, -1, -1):
        out += [(1, 3 * t), (0, t)] if (code >> i) & 1 else [(1, t), (0, 3 * t)]
    return out + [(1, t), (0, 31 * t)]


def tristate(s):
    """PT2262 tri-state digits to 24 pulse bits: 0 -> 00, F -> 01, 1 -> 11."""
    v = 0
    for ch in s:
        v = v << 2 | {"0": 0, "F": 1, "1": 3}[ch]
    return v


def manch_bits(data):
    body = [len(data)] + list(data) + [(len(data) + sum(data)) & 0xFF]
    return [1] * 16 + [0] + [(x >> i) & 1 for x in body for i in range(8)]


def manch_levels(bits):
    """IEEE 802.3 direction: (complement, bit) for every cell."""
    return [v for b in bits for v in (1 - b, b)]


def segments(e, since, until, tail=False):
    """(level, start, length) of every stretch between edges after `since`; with tail, the
    last stretch up to `until` too."""
    ev = [(c, v) for c, v in e.ev if since <= c <= until]
    out = [(v, c, n - c) for (c, v), (n, _) in zip(ev, ev[1:])]
    if tail and ev:
        out.append((ev[-1][1], ev[-1][0], until - ev[-1][0]))
    return out


class Sender:
    def __init__(self, b, pin):
        self.b, self.pin = b, pin
        b.drive(pin, 0)

    async def pulses(self, seq, jitter=0.0, rng=None):
        for lv, ps in seq:
            self.b.drive(self.pin, lv)
            j = 1 + rng.uniform(-jitter, jitter) if jitter else 1
            await Timer(round(ps * j), unit="ps")
        self.b.drive(self.pin, 0)

    async def idle(self, us):
        await Timer(round(us * 1e6), unit="ps")


async def start(dut, data, harts, defines):
    b = Bench(dut)
    await b.start()
    words, labels = await load(b, fw_text(), harts, defines, data)
    return b, len(words), labels


def code_words(segs, tclk):
    """Words decoded from a recorded line. Every high is exactly 1 or 3 T; inside a word
    every pulse is 1 + 3 or 3 + 1 T; a sync is T high and 31 T low, or longer for the
    last sync of a transmission (the line then stays idle). Returns (words, syncs longer
    than 31 T)."""
    words, cur, longer = [], None, 0
    for i in range(0, len(segs) - 1):
        lv, s, n = segs[i]
        if lv != 1:
            continue
        lo = segs[i + 1][2]
        assert n in (tclk, 3 * tclk), f"high of {n} clocks"
        if n == tclk and lo >= 31 * tclk:
            longer += lo > 31 * tclk
            if cur is not None and len(cur) == 24:
                words.append(sum(bit << (23 - k) for k, bit in enumerate(cur)))
            cur = []
            continue
        assert lo in (tclk, 3 * tclk) and n + lo == 4 * tclk, f"pulse {n}/{lo} clocks"
        if cur is not None:
            cur.append(1 if n == 3 * tclk else 0)
    return words, longer


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_ook_model(dut):
    """Models: tri-state digits, pulse ratios, Manchester cells."""
    assert tristate("0F1") == 0b000111
    p = code_pulses(0x800001, 1)
    assert p[:2] == [(1, 3), (0, 1)] and p[2:4] == [(1, 1), (0, 3)] and p[-2:] == [(1, 1), (0, 31)]
    assert manch_levels([1, 0]) == [0, 1, 1, 0]
    assert manch_bits([5])[16:18] == [0, 1]
    dut._log.info("OOK model: tri-state, 1:3/3:1, sync 1:31, Manchester cells")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_ook_code_tx(dut):
    """Hart 0, remote code at T = 35 us (1/10): code A53C0F three times and tri-state
    0F1F0F1F0F1F once; every high and low exactly 1, 3 or 31 T; most significant first."""
    b, nw, _ = await start(dut, {TMODE: 0, TCNT: 0}, 1, SCALED)
    e = Edges(b, TX)
    h = Host(b)
    ts = tristate("0F1F0F1F0F1F")
    h.out += [0xA5, 0x3C, 0x0F, 3, ts >> 16, (ts >> 8) & 0xFF, ts & 0xFF, 1]
    await Timer(24, unit="ms")
    await h.stop()
    tclk = 2 * 875
    words, longer = code_words(segments(e, 0, now_clk(), tail=True), tclk)
    assert words == [0xA53C0F] * 3 + [ts], f"words {[hex(w) for w in words]}"
    assert longer <= 2, f"{longer} syncs longer than 31 T"   # only the ends of the two transmissions
    assert (await mem(b, TCNT))[0] == 2 and await late(b) == (0, 0)
    dut._log.info(f"OOK code tx: A53C0F x3 and 0F1F0F1F0F1F ({ts:06x}) decoded; every high/low "
                  f"{tclk}, {3 * tclk} or {31 * tclk} clocks (1, 3, 31 T of 35.00 us); words {nw}")


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_ook_code_rx(dut):
    """Hart 1, remote code at T = 35 us with +-10 % jitter on every pulse: three words
    (reported once); one word of another code (not reported); two words of it
    (reported); a long pause and the first code twice (reported again); a word with a
    1:1 pulse (error); T at 0.7 and 1.4 x (ratios still right: reported)."""
    b, _, _ = await start(dut, {RMODE: 0, RCNT: 0, RERR: 0, RWRD: 0}, 2, SCALED)
    h = Host(b)
    tx = Sender(b, RX)
    rng = random.Random(12)
    T = 35_000_000

    async def send(code, n, t=T, jitter=0.1, bad=None):
        seq = [(1, t), (0, 31 * t)]
        for _ in range(n):
            p = code_pulses(code, t)
            if bad is not None:
                p[2 * bad] = (1, 2 * t)
                p[2 * bad + 1] = (0, 2 * t)
            seq += p
        await tx.pulses(seq, jitter, rng)
        await tx.idle(2000)

    async def expect(want, name):
        await Timer(200, unit="us")
        assert h.got == want, f"{name}: host got {[hex(x) for x in h.got]}"
        dut._log.info(f"OOK code rx {name}: reports {bytes(h.got).hex()}")

    await send(0x5A0F31, 3)
    await expect([0x5A, 0x0F, 0x31], "3 words of 5A0F31")
    await send(0x123456, 1)
    await expect([0x5A, 0x0F, 0x31], "1 word of 123456")
    await send(0x123456, 2)
    await expect([0x5A, 0x0F, 0x31, 0x12, 0x34, 0x56], "2 more words of 123456")
    await tx.idle(2000)
    await send(0x5A0F31, 2)
    await expect([0x5A, 0x0F, 0x31, 0x12, 0x34, 0x56, 0x5A, 0x0F, 0x31], "after a pause, 5A0F31 again")
    e0 = (await h.mem(RERR))[0]
    await send(0xFFFFFF, 2, bad=5)
    assert (await h.mem(RERR))[0] > e0
    await expect([0x5A, 0x0F, 0x31, 0x12, 0x34, 0x56, 0x5A, 0x0F, 0x31], "1:1 pulse in bit 5")
    await send(0x0F0F0F, 2, t=round(T * 0.7))
    await send(0x707070, 2, t=round(T * 1.4))
    await expect([0x5A, 0x0F, 0x31, 0x12, 0x34, 0x56, 0x5A, 0x0F, 0x31, 0x0F, 0x0F, 0x0F, 0x70, 0x70, 0x70],
                 "T x 0.7 and x 1.4")
    await h.stop()
    assert await late(b) == (0, 0)


async def manch_tx_run(dut, defines, half_clk, frames, ms):
    b, nw, _ = await start(dut, {TMODE: 1, TCNT: 0}, 1, defines)
    e = Edges(b, TX)
    h = Host(b)
    for f in frames:
        h.out += [len(f)] + f
    await Timer(ms, unit="ms")
    await h.stop()
    segs = segments(e, 0, now_clk())
    assert all(n % half_clk == 0 for _, _, n in segs), f"edges off the half-bit grid {sorted({n % half_clk for _, _, n in segs})}"
    # cells from the line: sample the middle of each half cell
    start0 = [c for c, v in e.ev if v == 1][0] - half_clk   # first 1: low, then high
    lv = [e.level_at(start0 + half_clk * k + half_clk // 2) for k in range(sum(2 * len(manch_bits(f)) for f in frames) + 400)]
    return b, nw, lv


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_ook_manch_tx(dut):
    """Hart 0, Manchester at 1/10 of the times (10,240 bit/s): a frame of 3 bytes; every
    edge on the half-bit grid (1221 ticks); cells as the model makes them."""
    data = [0x12, 0xAB, 0xFF]
    b, nw, lv = await manch_tx_run(dut, SCALED, 2 * 1221, [data], 10)
    want = manch_levels(manch_bits(data))
    assert lv[:len(want)] == want, "Manchester cells differ"
    assert await late(b) == (0, 0)
    dut._log.info(f"OOK manch tx: 16 ones, start 0, 03 12 AB FF and the sum {(3 + sum(data)) & 0xFF:02X} in IEEE "
                  f"802.3 cells, every edge on the {2 * 1221}-clock half-bit grid; words {nw}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_ook_manch_rx(dut):
    """Hart 1, Manchester at 1/10 (10,240 bit/s) and +-5 %: frames reported; a wrong sum
    (error); a preamble of 5 ones (not taken); a cell without its middle edge (error)."""
    b, _, _ = await start(dut, {RMODE: 1, RCNT: 0, RERR: 0}, 2, SCALED)
    h = Host(b)
    tx = Sender(b, RX)
    half = round(1e12 / 10240 / 2)

    async def frame(data, k=1.0, bits=None, cut=None):
        lv = manch_levels(bits or manch_bits(data))
        if cut is not None:
            lv[2 * cut + 1] = lv[2 * cut]          # no middle edge in cell `cut`
        await tx.pulses([(v, round(half * k)) for v in lv])
        await tx.idle(500)

    await frame([1, 2, 3])
    await frame([0xDE, 0xAD], k=1.05)
    await frame([0xBE, 0xEF], k=0.95)
    assert h.got == [3, 1, 2, 3, 2, 0xDE, 0xAD, 2, 0xBE, 0xEF], f"frames {h.got}"
    bad = manch_bits([9, 9])
    bad[-1] ^= 1
    await frame(None, bits=bad)
    assert (await h.mem(RERR))[0] == 1
    await frame(None, bits=[1] * 5 + manch_bits([7])[16:])
    await frame([0x55], cut=30)
    await frame([0x66])
    await Timer(200, unit="us")
    assert h.got[10:] == [1, 0x66], f"after the errors {h.got[10:]}"
    e = (await h.mem(RERR))[0]
    assert e == 2, f"errors {e}"
    await h.stop()
    assert await late(b) == (0, 0)
    dut._log.info("OOK manch rx: 3 frames at x1, x1.05, x0.95 reported; a wrong sum and a cell without its middle "
                  "edge counted (RERR 2); a preamble of 5 ones not taken; the next frame reported")


@cocotb.test(timeout_time=150, timeout_unit="ms")
@no_late_at_end
async def test_ook_realtime(dut):
    """Both harts at the default times, the receiver on the sender's pin (RX = 0): the
    remote code with T = 350 us, two words, reported once; every pulse 1, 3 or 31 T."""
    b, nw, labels = await start(dut, {TMODE: 0, RMODE: 0, TCNT: 0, RCNT: 0, RERR: 0}, 3, {"RX": 0})
    e = Edges(b, TX)
    h = Host(b)
    h.out += [0xC3, 0x96, 0x5A, 2]
    await h.wait_got(3, 140000)
    await Timer(12, unit="ms")      # the receiver reports 8 T into the last sync: let it end
    await h.stop()
    words, _ = code_words(segments(e, 0, now_clk(), tail=True), 17500)
    assert words == [0xC3965A] * 2 and h.got == [0xC3, 0x96, 0x5A]
    assert await late(b) == (0, 0)
    dut._log.info(f"OOK realtime: C3965A twice at T = 350 us (17,500 clocks) sent and reported once; "
                  f"{nw} words (hart 1 from {labels['hart1']})")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_ook_manch_realtime(dut):
    """Both harts at 1024 bit/s, the receiver on the sender's pin: a frame of 2 bytes."""
    b, _, _ = await start(dut, {TMODE: 1, RMODE: 1, TCNT: 0, RCNT: 0, RERR: 0}, 3, {"RX": 0})
    e = Edges(b, TX)
    h = Host(b)
    h.out += [2, 0x4F, 0xC0]
    await h.wait_got(3, 70000)
    await h.stop()
    assert h.got == [2, 0x4F, 0xC0]
    segs = segments(e, 0, now_clk())
    assert all(n % 24414 == 0 for _, _, n in segs), "edges off the half-bit grid"
    assert await late(b) == (0, 0)
    dut._log.info("OOK manch realtime: 02 4F C0 at 1024 bit/s (half bit 24,414 clocks) sent and taken back")

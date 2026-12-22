# RFC 1055(SLIP)과 RFC 1662(PPP 비동기 틀, octet stuffing, ACCM, FCS-16)로 쓴 독립 모델로 slip_ppp.pe 송수신을 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/slip_ppp.pe. Run from a private run directory (docs/slip_ppp.md),
COCOTB_TEST_MODULES=test_slip_ppp; SP_FW selects another firmware file (controls).

The models are written from the RFCs, not from the firmware:
- RFC 1055: END = octal 300 (0xC0), ESC = 333 (0xDB), ESC_END = 334, ESC_ESC = 335; the
  sender may start a packet with END and ends it with END; a receiver ignores an END
  with no data before it; after ESC, an octet other than ESC_END and ESC_ESC is a
  protocol violation and the sample code keeps it as it is.
- RFC 1662: flag 0x7E (4.1); 4.2 transparency: after the FCS is computed every flag,
  control escape 0x7D and octet flagged in the sending ACCM is sent as 0x7D and the
  octet XOR 0x20, with the examples 7E -> 7D 5E, 7D -> 7D 5D, 03 -> 7D 23; on reception
  octets below 0x20 flagged in the receiving ACCM are removed before the FCS, 0x7D 0x7E
  aborts the frame; the 16-bit FCS of appendix C (0x8408, preset 0xFFFF, complemented,
  least significant octet first, good residue 0xF0B8); frames shorter than 4 octets
  with the 16-bit FCS are discarded (4.3); 7.1: default ACCM 0xFFFFFFFF, bit 0 maps NUL.
- The UART: start, 8 data bits LSB first ("all octets are transmitted least significant
  bit first", RFC 1662 section 5), stop.
Only the host interface and data memory addresses come from the firmware header.
Results are printed as 'SP ...' lines.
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

FW = os.environ.get("SP_FW", os.path.join(HERE, "..", "firmware", "slip_ppp.pe"))
TX, RX = 0, 1
TMODE, RMODE, TACC, RACC, TCNT, RCNT, RFCS, RSHT, RABT, RLNG, ROVR = 0, 1, 2, 6, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x10
BITCLK = 434
BIT_PS = BITCLK * 20000


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


# ---------------------------------------------------------------- models
END, ESC, ESC_END, ESC_ESC = 0xC0, 0xDB, 0xDC, 0xDD


def slip_encode(data):
    out = [END]
    for x in data:
        out += [ESC, ESC_END] if x == END else [ESC, ESC_ESC] if x == ESC else [x]
    return out + [END]


def fcs16(data, crc=0xFFFF):
    for x in data:
        crc ^= x
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc


def with_fcs(frame):
    f = fcs16(frame) ^ 0xFFFF
    return list(frame) + [f & 0xFF, f >> 8]


def ppp_encode(frame, accm=0xFFFFFFFF, fcs=True):
    body = with_fcs(frame) if fcs else list(frame)
    out = [0x7E]
    for x in body:
        if x in (0x7E, 0x7D) or (x < 0x20 and (accm >> x) & 1):
            out += [0x7D, x ^ 0x20]
        else:
            out.append(x)
    return out + [0x7E]


def accm_bytes(accm):
    return [(accm >> (8 * j)) & 0xFF for j in range(4)]


def decode(e, since, until):
    out, t = [], since
    while True:
        falls = [c for c, v in e.ev if v == 0 and c > t]
        if not falls or falls[0] + 10 * BITCLK > until:
            return out
        s = falls[0]
        lv = [e.level_at(s + i * BITCLK + BITCLK // 2) for i in range(10)]
        assert lv[0] == 0 and lv[9] == 1, f"framing at {s}: {lv}"
        out.append((s, sum(lv[1 + i] << i for i in range(8))))
        t = s + 9 * BITCLK + BITCLK // 2


class Line:
    def __init__(self, b, pin):
        self.b, self.pin = b, pin
        b.drive(pin, 1)

    async def send(self, octets, bad_stop_at=None):
        for k, x in enumerate(octets):
            for v in [0] + [(x >> i) & 1 for i in range(8)] + [0 if bad_stop_at == k else 1]:
                self.b.drive(self.pin, v)
                await Timer(BIT_PS, unit="ps")
            self.b.drive(self.pin, 1)
            if bad_stop_at == k:
                await Timer(2 * BIT_PS, unit="ps")   # idle after the bad stop bit


async def start(dut, data, harts, defines=None):
    b = Bench(dut)
    await b.start()
    words, labels = await load(b, fw_text(), harts, defines, data)
    return b, len(words), labels


def frames_of(got):
    out, k = [], 0
    while k < len(got):
        n = got[k]
        out.append(got[k + 1:k + 1 + n])
        k += 1 + n
    return out


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_sp_model(dut):
    """RFC examples: SLIP escapes; PPP 7E -> 7D 5E, 7D -> 7D 5D, 03 -> 7D 23; FCS-16 check
    value 0x906E ('123456789'), residue 0xF0B8 over a frame and its FCS."""
    assert slip_encode([1, END, 2, ESC]) == [END, 1, ESC, ESC_END, 2, ESC, ESC_ESC, END]
    assert ppp_encode([0x7E, 0x7D, 0x03], fcs=False) == [0x7E, 0x7D, 0x5E, 0x7D, 0x5D, 0x7D, 0x23, 0x7E]
    assert fcs16(b"123456789") ^ 0xFFFF == 0x906E
    rng = random.Random(1)
    for n in range(1, 40):
        assert fcs16(with_fcs(rng.randbytes(n))) == 0xF0B8
    dut._log.info("SP model: RFC 1055 and RFC 1662 escapes, FCS-16 check value 906E and residue F0B8")


async def tx_case(dut, mode, accm, frames):
    data = {TMODE: mode, TCNT: 0}
    data.update({TACC + j: v for j, v in enumerate(accm_bytes(accm))})
    b, nw, _ = await start(dut, data, 1)
    e = Edges(b, TX)
    h = Host(b)
    for f in frames:
        h.out += [len(f)] + list(f)
    want = [x for f in frames for x in (slip_encode(f) if mode == 0 else ppp_encode(f, accm))]
    t0 = now_clk()
    while (await h.mem(TCNT))[0] < len(frames):     # the sender counts a frame after its last octet
        assert now_clk() - t0 < 100 * BITCLK * len(want), "frames not sent"
        await Timer(200, unit="us")
    await Timer(100, unit="us")
    await h.stop()
    chars = decode(e, 0, now_clk())
    got = [x for _, x in chars]
    assert got == want, f"line {bytes(got).hex()} want {bytes(want).hex()}"
    for s0, _ in chars:      # every edge of a character on the bit grid of its start bit
        off = {(c - s0) % BITCLK for c, _ in e.ev if s0 <= c < s0 + 10 * BITCLK}
        assert off == {0}, f"edges off the bit grid in the character at {s0}"
    b2b = sum(1 for (a, _), (c, _) in zip(chars, chars[1:]) if c - a == 10 * BITCLK)
    assert await late(b) == (0, 0)
    return got, nw, b2b, len(chars)


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_slip_tx(dut):
    """Hart 0, SLIP: packets with END and ESC inside, at the start and at the end."""
    frames = [[0x45, 0x00, END, 0x10], [END, ESC, ESC_END, ESC_ESC], [1, 2, 3, ESC]]
    got, nw, b2b, n = await tx_case(dut, 0, 0, frames)
    dut._log.info(f"SP slip tx: {bytes(got).hex()} as RFC 1055 encodes it, every edge on the "
                  f"{BITCLK}-clock grid of its character; {b2b} of {n - 1} characters right after the one "
                  f"before; words {nw}")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_ppp_tx(dut):
    """Hart 0, PPP with the default ACCM (all of 0x00..0x1F escaped): an LCP frame with
    7E, 7D, 03, 11, 13, 20, 91 in it and an FCS that needs escaping."""
    rng = random.Random(3)
    frames = [[0xFF, 0x03, 0xC0, 0x21, 0x01, 0x01, 0x00, 0x0A, 0x7E, 0x7D, 0x03, 0x11, 0x13, 0x20, 0x91],
              [0xFF, 0x03, 0x00, 0x21] + list(rng.randbytes(12))]
    got, nw, b2b, n = await tx_case(dut, 1, 0xFFFFFFFF, frames)
    dut._log.info(f"SP ppp tx ACCM ffffffff: {bytes(got).hex()} as RFC 1662 encodes it; {b2b} of {n - 1} "
                  f"characters back to back; words {nw}")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_ppp_tx_accm(dut):
    """Hart 0, PPP with the sending ACCM 0x000A0000 (only XON 0x11 and XOFF 0x13, plus
    7E and 7D): 0x03 now goes in the clear."""
    frames = [[0xFF, 0x03, 0xC0, 0x21, 0x03, 0x11, 0x13, 0x7E, 0x00, 0x1F, 0x7D]]
    got, _, _, _ = await tx_case(dut, 1, 0x000A0000, frames)
    dut._log.info(f"SP ppp tx ACCM 000a0000: {bytes(got).hex()}")


async def rx_start(dut, mode, accm=0xFFFFFFFF):
    data = {RMODE: mode, RCNT: 0, RFCS: 0, RSHT: 0, RABT: 0, RLNG: 0, ROVR: 0}
    data.update({RACC + j: v for j, v in enumerate(accm_bytes(accm))})
    b, nw, _ = await start(dut, data, 2)
    h = Host(b)
    return b, h, Line(b, RX), nw


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_ppp_rx(dut):
    """Hart 1, PPP: frames with escapes; a 0x11 inserted on the line (flagged in the
    receiving ACCM, removed); two frames sharing one flag; a wrong FCS; an abort (7D 7E);
    a 3-octet frame; 130 octets; a stop bit low; good frames reported without the FCS;
    a 4-octet frame right after a 50-octet one (dropped while the 50 are handed over)."""
    b, h, line, nw = await rx_start(dut, 1)
    rng = random.Random(4)
    good = [[0xFF, 0x03, 0xC0, 0x21, 0x09, 0x7E, 0x7D, 0x00, 0x1F, 0x20],
            [0xFF, 0x03, 0x00, 0x21] + list(rng.randbytes(20))]
    await line.send(ppp_encode(good[0]))
    enc = ppp_encode(good[1])
    await line.send(enc[:6] + [0x11] + enc[6:])
    a, c = ppp_encode(good[0]), ppp_encode(good[1])
    await line.send(a[:-1] + c)              # one flag between the two
    bad = ppp_encode(good[0])
    bad[3] ^= 0x01
    await line.send(bad)
    await line.send(ppp_encode(good[1])[:8] + [0x7D, 0x7E])
    await line.send([0x7E, 0x41, 0x42, 0x43, 0x7E])   # (octets below 0x20 would be removed by the ACCM)
    await line.send(ppp_encode(list(rng.randbytes(130))))
    await line.send(ppp_encode(good[0]), bad_stop_at=4)
    await line.send(ppp_encode(good[1]))
    big = [0xFF, 0x03, 0x00, 0x21] + list(rng.randbytes(46))
    await line.send(ppp_encode(big)[:-1] + ppp_encode([0xFF, 0x03, 0x00, 0x21]))
    await Timer(300, unit="us")
    await h.wait_got(2 * (len(good[0]) + 1) + 3 * (len(good[1]) + 1) + len(big) + 1, 3000)
    await h.stop()
    got = frames_of(h.got)
    assert got == [good[0], good[1], good[0], good[1], good[1], big], f"frames {got}"
    c = tuple(await mem(b, RCNT, 6))
    assert c == (6, 1, 1, 1, 2, 1), f"counters (ok, fcs, short, abort, long, overrun) {c}"
    assert await late(b) == (0, 0)
    dut._log.info(f"SP ppp rx: 6 good frames reported (one with an inserted 0x11 removed, two sharing a "
                  f"flag, all sent back to back); a 4-octet frame right after a 50-octet one dropped while "
                  f"the 50 were handed over; counters (ok, fcs, short, abort, long/framing, overrun) {c}; "
                  f"words {nw}")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_slip_rx(dut):
    """Hart 1, SLIP: packets with escapes, empty packets between ENDs, ESC followed by
    another octet (kept), a stop bit low (dropped)."""
    b, h, line, _ = await rx_start(dut, 0)
    pk = [[0x45, END, 0x00, ESC], [ESC_END, ESC_ESC, 7]]
    await line.send(slip_encode(pk[0]) + [END, END] + slip_encode(pk[1]))
    await line.send([END, 1, ESC, 0x41, 2, END])
    await line.send(slip_encode(pk[0]), bad_stop_at=2)
    await line.send(slip_encode(pk[1]))
    await Timer(300, unit="us")
    await h.wait_got(sum(len(f) + 1 for f in pk) + 4 + len(pk[1]) + 1, 2000)
    await h.stop()
    got = frames_of(h.got)
    assert got == [pk[0], pk[1], [1, 0x41, 2], pk[1]], f"packets {got}"
    c = tuple(await mem(b, RCNT, 6))
    # Every counter: SLIP has no FCS, short frame or abort, and nothing was overrun.
    assert c == (4, 0, 0, 0, 1, 0), f"counters (ok, fcs, short, abort, long/framing, overrun) {c}"
    dut._log.info(f"SP slip rx: packets as sent, empty END pairs ignored, ESC 0x41 kept as 0x41, a framing "
                  f"error dropped the packet; counters {c}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_sp_loop(dut):
    """Both harts, the receiver on the sender's pin (RX = 0): PPP with ACCM 0, then the
    frames come back to the host as sent."""
    data = {TMODE: 1, RMODE: 1, TCNT: 0, RCNT: 0, RFCS: 0, RSHT: 0, RABT: 0, RLNG: 0, ROVR: 0}
    b, nw, labels = await start(dut, data, 3, {"RX": 0})
    h = Host(b)
    rng = random.Random(5)
    frames = [[0xFF, 0x03, 0x00, 0x21] + list(rng.randbytes(rng.randrange(1, 40))) for _ in range(5)]
    frames[0][6:6] = [0x7E, 0x7D, 0x7E]
    for f in frames:
        h.out += [len(f)] + f
    await h.wait_got(sum(len(f) + 1 for f in frames), 20000)
    await h.stop()
    assert frames_of(h.got) == frames
    assert tuple(await mem(b, RCNT, 5)) == (5, 0, 0, 0, 0)
    assert await late(b) == (0, 0)
    dut._log.info(f"SP loop: 5 PPP frames out on P0 and back through hart 1 as sent; {nw} words "
                  f"(hart 1 from {labels['hart1']})")

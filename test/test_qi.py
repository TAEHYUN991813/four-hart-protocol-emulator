# Qi Power Class 0 규격 v1.2.3(Parts 1 and 2) 5.2.2 절로 쓴 독립 PTx 해독 모델과 PRx 부호 모델로 qi.pe 의 송신(hart 0)과 해독(hart 1)을 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/qi.md), COCOTB_TEST_MODULES=test_qi;
QI_FW selects another firmware file (controls).

The models are written from the Qi Wireless Power Transfer System Power Class 0
Specification, Parts 1 and 2: Interface Definitions, Version 1.2.3 (WPC, February 2017),
not from the firmware:
- 5.2.2.2: differential bi-phase, every bit aligned to a period tCLK of fCLK = 2 kHz +-4 %;
  a ONE has transitions at the rising and the falling edge of the clock (start and
  middle of the bit), a ZERO one transition at the rising edge.
- 5.2.2.3: 11 bits per byte: start bit ZERO, 8 data bits LSB first, odd parity (ONE when
  the byte has an even number of ONEs), stop bit ONE.
- 5.2.2.4: a Packet is a preamble of 11 to 25 ONEs, the header, the message, the
  checksum; the Power Transmitter takes a Packet only after at least 4 preamble bits
  followed by a start bit, without parity errors, with the stop bit of the checksum and a
  consistent checksum. Table 25: message size from the header. 5.2.2.4.3: checksum =
  header XOR all message bytes.
- Table 26: 0x03 Control Error (1 byte), 0x51 Configuration (5), 0x71 Identification (7),
  0x31 24-bit Received Power (3).
The pin, the host bytes, the status codes and the data memory addresses come from the
firmware header. Results are printed as 'QI ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("QI_FW", os.path.join(HERE, "..", "firmware", "qi.pe"))
PIN = 0
HBH, HBL, PRE, C_TX, C_RX, C_BAD = 0, 1, 2, 3, 4, 5


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def msize(h):
    """Table 25."""
    if h < 0x20:
        return 1
    if h < 0x80:
        return 2 + (h - 32) // 16
    if h < 0xE0:
        return 8 + (h - 128) // 8
    return 20 + (h - 224) // 4


def packet_bits(header, msg, preamble=11, parity_err_at=None, checksum_xor=0, stop_zero_at=None):
    """5.2.2.3, 5.2.2.4: the bit stream of a Packet."""
    cs = header
    for b in msg:
        cs ^= b
    out = [1] * preamble
    for k, byte in enumerate([header] + list(msg) + [cs ^ checksum_xor]):
        d = [byte >> i & 1 for i in range(8)]
        p = 1 if sum(d) % 2 == 0 else 0
        if k == parity_err_at:
            p ^= 1
        out += [0] + d + [p, 0 if k == stop_zero_at else 1]
    return out


def decode(edges, bit_clk):
    """Power Transmitter model: transition times -> bits; a transition about half a bit
    after a bit start is the middle of a ONE."""
    ts = [t for t, _ in edges]
    bits, i = [], 0
    while i < len(ts) - 1:
        d = ts[i + 1] - ts[i]
        if d < 0.75 * bit_clk:
            bits.append(1)
            i += 2
        else:
            bits.append(0)
            i += 1
    return bits


def parse(bits):
    """At least 4 ONEs, a start bit, bytes; returns (preamble, bytes, parity ok, stops ok)."""
    n = 0
    while n < len(bits) and bits[n] == 1:
        n += 1
    k, out, par, stop = n, [], True, True
    need = None
    while k + 11 <= len(bits) + 1 and (need is None or len(out) < need):
        fr = bits[k:k + 11]
        if len(fr) < 11:
            fr = fr + [1]                       # the last stop bit has no transition after it
        if fr[0] != 0:
            break
        v = sum(fr[1 + i] << i for i in range(8))
        par &= (sum(fr[1:10]) % 2 == 1)
        stop &= fr[10] == 1
        out.append(v)
        if len(out) == 1:
            need = msize(v) + 2
        k += 11
    return n, out, par, stop


async def boot(dut, harts, data=None):
    b = Bench(dut)
    await b.start()
    b.drive(PIN, None)
    words, _ = await load(b, text(), harts, data=data)
    await ClockCycles(dut.clk, 400)
    return b, len(words)


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_qi_sender(dut):
    """2 kHz: Control Error and 24-bit Received Power packets from the host; every
    transition on the 250 us half-bit grid, 500 us bits, preamble 11 and 25, parity and
    checksum per the model."""
    b, words = await boot(dut, 1)
    ev = Edges(b, PIN)
    h = Host(b)
    sent = []
    for hdr, msg, pre in ((0x03, [0xF6], 11), (0x31, [0x12, 0x34, 0x56], 11), (0x03, [0x05], 25)):
        if pre != 11:
            await h.stop()
            await b.xfer([0x01, 0])
            await b.xfer([0x12, PRE, pre])
            await b.xfer([0x01, 1])
            h = Host(b)
        t0 = now_clk()
        h.out += [hdr] + msg
        nbits = pre + 11 * (len(msg) + 2)
        await Timer(round((nbits + 6) * 500), unit="us")
        e = [x for x in ev.ev if x[0] >= t0]
        bits = decode(e, 25000)
        n, by, par, stop = parse(bits)
        cs = hdr
        for x in msg:
            cs ^= x
        assert n == pre and by == [hdr] + msg + [cs] and par and stop, f"packet {hdr:#x}: pre {n}, {by}"
        grid = {(t - e[0][0]) % 12500 for t, _ in e}
        assert grid == {0}, f"transitions off the half-bit grid {sorted(grid)[:4]}"
        sent.append((hdr, n))
    cnt = (await h.mem(C_TX))[0]
    await h.stop()
    assert cnt == 3
    assert await late(b) == (0, 0)
    dut._log.info(f"QI sender: packets {[(f'{x:#04x}', n) for x, n in sent]} (header, preamble) decoded by the model "
                  f"with odd parity and the XOR checksum; every transition on the 12500-clock (250 us) grid from the "
                  f"first, bits of 25000 clocks (500 us, fCLK 2.000 kHz); words {words}")


class Prx:
    """Power Receiver model driving the pin at logic level, bit time in us."""

    def __init__(self, b):
        self.b, self.level = b, 0
        b.drive(PIN, 0)

    async def send(self, bits, bit_us=500.0):
        half = round(bit_us * 500)        # ns
        for x in bits:
            self.level ^= 1
            self.b.drive(PIN, self.level)
            await Timer(half, unit="ns")
            if x:
                self.level ^= 1
                self.b.drive(PIN, self.level)
            await Timer(half, unit="ns")


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_qi_decoder(dut):
    """The decoder against the PRx model at fCLK 1.92, 2.00 and 2.08 kHz; preambles of 4
    and 25 bits; a parity error, a bad checksum, a checksum byte without its stop bit, a
    Packet that breaks off; 3 preamble bits are not enough."""
    b, words = await boot(dut, 2)
    p = Prx(b)
    h = Host(b)
    got = []

    async def one(bits, n, bit_us=500.0):
        await p.send(bits, bit_us)
        await Timer(2, unit="ms")
        await h.wait_got(n, 5000)
        r = h.got[:n]
        del h.got[:n]
        got.append(r)
        return r

    for f in (2.0, 1.92, 2.08):
        r = await one(packet_bits(0x03, [0x7F]), 3, 1000 / f)
        assert r == [0, 0x03, 0x7F], f"{f} kHz: {r}"
    r = await one(packet_bits(0x51, [0x01, 0x02, 0x03, 0x04, 0x05], preamble=4), 7)
    assert r == [0, 0x51, 1, 2, 3, 4, 5], f"preamble 4 {r}"
    r = await one(packet_bits(0x04, [0x80], preamble=25), 3)
    assert r == [0, 0x04, 0x80], f"preamble 25 {r}"
    r = await one(packet_bits(0x03, [0x10], parity_err_at=1), 1)
    assert r == [1], f"parity {r}"
    r = await one(packet_bits(0x03, [0x10], checksum_xor=0x40), 1)
    assert r == [3], f"checksum {r}"
    # 5.2.2.4: a Packet is taken only with the stop bit of the checksum; and one that breaks off
    r = await one(packet_bits(0x03, [0x10], stop_zero_at=2), 1)
    assert r == [2], f"checksum byte without its stop bit {r}"
    r = await one(packet_bits(0x03, [0x10])[:11 + 16], 1)
    assert r == [4], f"a Packet that stops inside its message byte {r}"
    assert not h.got, h.got
    before = await h.mem(C_RX, 2)
    await p.send(packet_bits(0x03, [0x22], preamble=3))
    await Timer(3, unit="ms")
    short = list(h.got)
    assert [0, 0x03, 0x22] != short[:3], f"taken after 3 preamble bits: {short}"
    h.got.clear()
    cnt = await h.mem(C_RX, 2)
    # 5.2.2.4: fewer than 4 preamble bits, the Packet is discarded: nothing to the host, no counter moves
    assert short == [] and cnt == before, f"3 preamble bits: host bytes {short}, counters {before} -> {cnt}"
    await h.stop()
    assert await late(b) == (0, 0)
    dut._log.info(f"QI decoder: Control Error at 2.00, 1.92 and 2.08 kHz; Configuration after 4 preamble bits; "
                  f"8-bit Received Power after 25; parity error status 1, checksum status 3; 3 preamble bits not taken "
                  f"({short}); counters {cnt}; words {words}")


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_qi_loopback(dut):
    """Both harts at 1/10 of the bit time (HB 625 ticks): Identification and Configuration
    packets sent by hart 0 and decoded by hart 1."""
    b, words = await boot(dut, 3, {HBH: 0x02, HBL: 0x71})
    h = Host(b)
    ident = [0x71, 0x12, 0x00, 0x45, 0x67, 0x89, 0xAB, 0x00]
    conf = [0x51, 0x05, 0x00, 0x00, 0x14, 0x00]
    out = []
    for pk in (ident, conf):
        h.out += pk
        await h.wait_got(len(pk) + 1, 20000)
        out.append(h.got[:len(pk) + 1])
        del h.got[:len(pk) + 1]
    await h.stop()
    assert out == [[0] + ident, [0] + conf], f"{out}"
    dut._log.info(f"QI loopback at 20 kHz: {out}; words {words}")

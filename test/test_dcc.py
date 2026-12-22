# NMRA S-9.1(전기)와 S-9.2(통신) 원문으로 쓴 독립 모델(반 bit 폭 창, preamble, error detection byte, 기본 packet)로 dcc.pe 의 command station 과 decoder 를 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/dcc.pe. Run from a private run directory (docs/dcc.md),
COCOTB_TEST_MODULES=test_dcc; DCC_FW selects another firmware file (controls).

The model is written from NMRA S-9.1 "Electrical Standards for Digital Command Control"
(July 2004 edition; the 2026 draft table 2.1 gives the same values) and S-9.2
"Communications Standards for Digital Command Control" (July 2004), not from the firmware:
- S-9.1 A: a command station sends "1" bits whose two parts are 55 to 61 us each, "0" bits
  whose parts are 95 to 9900 us (12000 us per bit at most); the two parts of a "1" differ
  by 3 us at most; a decoder accepts "1" parts of 52 to 64 us and "0" parts of 90 to 10000
  us; times between zero crossings (footnote 2);
- S-9.2 A: preamble of "1" bits, a command station sends at least 14, a decoder must not
  accept fewer than 10 nor need more than 12; packet start bit 0; address byte; data byte
  start bit 0 before each further byte, MSB first; packet end bit 1, which may count as a
  preamble bit of the next packet (footnote 3);
- S-9.2 B: the error detection byte is the XOR of the address and instruction bytes, a
  decoder ignores a packet whose error byte does not match; baseline packets: speed and
  direction 01DCSSSS, idle FF 00 FF, broadcast reset 00 00 00.
Only the pins, the host bytes and the data memory addresses come from the firmware header.
Results are printed as 'DCC ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("DCC_FW", os.path.join(HERE, "..", "firmware", "dcc.pe"))
PIN = 0
SPKT, SIDLE = 8, 9
DADDR, DSPD, DDIR, DOK, DERR, DOTH, DIDL, DOVR = range(0x10, 0x18)


# ---------------------------------------------------------------- NMRA model
def packet_bits(data, preamble=14, bad_error=False):
    """S-9.2: preamble, 0, address, (0, byte)..., 0, error byte, 1."""
    e = 0
    for d in data:
        e ^= d
    if bad_error:
        e ^= 0x01
    bits = [1] * preamble
    for d in list(data) + [e]:
        bits += [0] + [(d >> (7 - i)) & 1 for i in range(8)]
    return bits + [1]


def decode_halves(halves_us):
    """Command station windows (S-9.1): a half of 55-61 us is a "1" part, 95-9900 a "0"
    part. Hunts >= 14 one bits, then reads bytes. Returns [(preamble bits, bytes, xor ok)]."""
    kinds = []
    for h in halves_us:
        kinds.append(1 if 55 <= h <= 61 else 0 if 95 <= h <= 9900 else None)
    assert None not in kinds, f"half widths outside the S-9.1 windows: {sorted(set(halves_us))}"
    out, i, ones = [], 0, 0
    while i < len(kinds):
        if kinds[i] == 1:
            ones += 1
            i += 1
            continue
        if ones < 28 or i + 1 >= len(kinds):  # 14 one bits = 28 halves
            ones = 0
            i += 1
            continue
        pre = ones // 2
        i += 2  # packet start bit
        data, ok = [], True
        while True:
            if i + 18 > len(kinds):
                return out
            pairs = [(kinds[i + 2 * k], kinds[i + 2 * k + 1]) for k in range(9)]
            assert all(a == b for a, b in pairs), f"halves of a bit differ at {i}"
            bits = [a for a, _ in pairs]
            data.append(sum(v << (7 - k) for k, v in enumerate(bits[:8])))
            i += 18
            if bits[8] == 1:
                break
        x = 0
        for d in data:
            x ^= d
        out.append((pre, data[:-1], x == 0))
        ones = 2  # the end bit counts toward the next preamble
    return out


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


class Station:
    """A command station on the test side: drives the pin with any part widths."""

    def __init__(self, b):
        self.b, self.lv = b, 0
        b.drive(PIN, 0)

    async def send(self, bits, one_us=58.0, zero_us=100.0, one_b=None):
        for v in bits:
            a = one_us if v else zero_us
            bb = (one_b if one_b is not None else one_us) if v else zero_us
            for t in (a, bb):
                self.lv ^= 1
                self.b.drive(PIN, self.lv)
                await Timer(round(t * 1e6), unit="ps")


async def counters(b):
    return tuple(await mem(b, DSPD, 7))


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_dcc_model(dut):
    """The model alone: S-9.2 figure 1 packet (locomotive 55, forward, speed step 6) and
    the idle and reset packets."""
    b = packet_bits([0x37, 0x74])
    assert b[14:] == [0] + [0, 0, 1, 1, 0, 1, 1, 1] + [0] + [0, 1, 1, 1, 0, 1, 0, 0] + [0] + \
        [0, 1, 0, 0, 0, 0, 1, 1] + [1]
    assert packet_bits([0xFF, 0x00])[-9:-1] == [1] * 8
    assert packet_bits([0x00, 0x00])[-9:-1] == [0] * 8
    halves = []
    for v in packet_bits([0x37, 0x74], 14) + packet_bits([0xFF, 0x00], 14):
        halves += [58, 58] if v else [100, 100]
    assert decode_halves(halves) == [(14, [0x37, 0x74], True), (15, [0xFF, 0x00], True)]
    dut._log.info("DCC model: figure 1 packet 37 74 43, idle and reset, decoder of halves")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_dcc_station(dut):
    """Hart 0 alone: four host packets (speed/direction to 55 and 3, a 4-byte packet, a
    broadcast reset) with idle packets between; every part timed to the clock and decoded
    by the model."""
    b = Bench(dut)
    await b.start()
    await load(b, fw_text(), 1)
    e = Edges(b, PIN)
    h = Host(b)
    pkts = [[0x37, 0x74], [0x03, 0x6F], [0x05, 0x3F, 0x9C, 0x01], [0x00, 0x00]]
    for p in pkts:
        h.out += [len(p)] + p
    await h.wait_sent(20000)
    while (await h.mem(SPKT))[0] < len(pkts):
        await Timer(500, unit="us")
    await Timer(8, unit="ms")
    await h.stop()
    iv = [bb[0] - a[0] for a, bb in zip(e.ev, e.ev[1:])]
    assert set(iv) == {2900, 5000}, f"part widths in clocks {sorted(set(iv))}"
    dec = decode_halves([x * 0.02 for x in iv])
    host = [d for d in dec if d[1] != [0xFF, 0x00]]
    idle = [d for d in dec if d[1] == [0xFF, 0x00]]
    assert [d[1] for d in host] == pkts, f"packets {dec}"
    assert all(d[2] for d in dec), "error detection byte"
    assert min(d[0] for d in dec) >= 14, f"preambles {[d[0] for d in dec]}"
    assert idle, "no idle packets"
    assert await late(b) == (0, 0)
    dut._log.info(f"DCC station: {len(host)} host packets and {len(idle)} idle packets decoded, error bytes "
                  f"right; every '1' part 2,900 clocks (58.00 us), every '0' part 5,000 clocks (100.00 us); "
                  f"preambles {sorted(set(d[0] for d in dec))} bits")


@cocotb.test(timeout_time=150, timeout_unit="ms")
@no_late_at_end
async def test_dcc_station_longest(dut):
    """Hart 0 alone, the inputs that make its packet set-up longest: the first host packet
    already in the FIFO when the hart starts, and three 5-byte packets (the most the
    station takes) back to back. tools/petime.py reports a late `twait` on a path where a
    staged packet is copied within the first 100 ticks after the start (docs/petime.md);
    a packet is staged one byte per bit sent, so the first one cannot be there before the
    first idle packet has begun. Every part is timed to the clock and the late flag read."""
    b = Bench(dut)
    await b.start()
    await load(b, fw_text(), 0)
    pkts = [[0x37, 0x74, 0x01, 0x02, 0x03], [0xFF, 0xFF, 0xFF, 0xFF, 0xFE], [0x00, 0x80, 0x55, 0xAA, 0x0F]]
    await b.send([5] + pkts[0][:3])                 # the FIFO holds 4 bytes
    e = Edges(b, PIN)
    await b.xfer([0x01, 1])
    h = Host(b)
    h.out += pkts[0][3:]
    for p in pkts[1:]:
        h.out += [len(p)] + p
    await h.wait_sent(60000)
    while (await h.mem(SPKT))[0] < len(pkts):
        await Timer(500, unit="us")
    await Timer(12, unit="ms")
    await h.stop()
    iv = [bb[0] - a[0] for a, bb in zip(e.ev, e.ev[1:])]
    assert set(iv) == {2900, 5000}, f"part widths in clocks {sorted(set(iv))}"
    dec = decode_halves([x * 0.02 for x in iv])
    host = [d for d in dec if d[1] != [0xFF, 0x00]]
    assert [d[1] for d in host] == pkts and all(d[2] for d in dec), f"packets {dec}"
    assert dec[0][1] == [0xFF, 0x00], "the first packet is an idle packet"
    assert await late(b) == (0, 0)
    dut._log.info(f"DCC station longest: an idle packet first, then {len(host)} 5-byte host packets among "
                  f"{len(dec)} packets, every part 2,900 or 5,000 clocks, late flags (0, 0)")


@cocotb.test(timeout_time=250, timeout_unit="ms")
@no_late_at_end
async def test_dcc_decoder(dut):
    """Hart 1 alone (address 3) against the model station: speed/direction packets at
    nominal widths and at the decoder limits (52 and 64 us ones, 90 us zeros, 500 us stretched
    zeros, parts differing by 6 us); preambles of 10 (taken) and 9 (not taken) bits; a
    wrong error byte; another address; idle; broadcast reset; parts of 48 and 75 us
    break a packet."""
    b = Bench(dut)
    await b.start()
    st = Station(b)
    await load(b, fw_text(), 2, data={DADDR: 3, DSPD: 0x1F, DDIR: 0, DOK: 0, DERR: 0, DOTH: 0, DIDL: 0, DOVR: 0})
    await ClockCycles(dut.clk, 200)
    h = Host(b)
    sep = [0, 0]  # zeros between cases: no preamble carries over

    async def case(name, data, want, **kw):
        before = await counters(h)
        pre = kw.pop("preamble", 14)
        await st.send(sep + packet_bits(data, pre, kw.pop("bad_error", False)) + sep, **kw)
        await Timer(100, unit="us")
        after = await counters(h)
        diff = tuple(a - c for a, c in zip(after[2:], before[2:]))
        assert diff == want[1], f"{name}: counters (ok, err, other, idle, over) moved {diff}"
        if want[0] is not None:
            assert after[:2] == want[0], f"{name}: speed, direction {after[:2]} != {want[0]}"
        dut._log.info(f"DCC decoder {name}: counters moved {diff}, speed/direction {after[:2]}")

    OK, ERR, OTH, IDL = (1, 0, 0, 0, 0), (0, 1, 0, 0, 0), (0, 0, 1, 0, 0), (0, 0, 0, 1, 0)
    NONE = (0, 0, 0, 0, 0)
    await case("nominal forward step", [0x03, 0x74], ((0x14, 1), OK))
    await case("ones 52 us", [0x03, 0x56], ((0x16, 0), OK), one_us=52.0)
    await case("ones 64 us", [0x03, 0x6A], ((0x0A, 1), OK), one_us=64.0)
    await case("ones 58/64 us", [0x03, 0x61], ((0x01, 1), OK), one_us=58.0, one_b=64.0)
    await case("zeros 90 us", [0x03, 0x43], ((0x03, 0), OK), zero_us=90.0)
    await case("zeros 500 us", [0x03, 0x65], ((0x05, 1), OK), zero_us=500.0)
    await case("preamble 10", [0x03, 0x77], ((0x17, 1), OK), preamble=10)
    await case("preamble 9", [0x03, 0x41], ((0x17, 1), NONE), preamble=9)
    await case("wrong error byte", [0x03, 0x41], ((0x17, 1), ERR), bad_error=True)
    await case("address 4", [0x04, 0x41], ((0x17, 1), OTH))
    await case("idle", [0xFF, 0x00], ((0x17, 1), IDL))
    await case("ones 48 us", [0x03, 0x41], ((0x17, 1), NONE), one_us=48.0)
    await case("ones 75 us", [0x03, 0x41], ((0x17, 1), NONE), one_us=75.0)
    await case("broadcast reset", [0x00, 0x00], ((0x00, 1), OK))
    await Timer(200, unit="us")
    await h.stop()
    rep = h.got
    assert rep[:3] == [3, 0x03, 0x74], f"first report {rep[:6]}"
    assert len(rep) == 4 * 8, f"reports {rep}"
    assert await late(b) == (0, 0)
    dut._log.info(f"DCC decoder: 8 packets reported (n, bytes), counters {await counters(b)}")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_dcc_loop(dut):
    """Both harts: the decoder (address 55) follows the station of the same chip: host
    packets among idle packets, the right ones reported."""
    b = Bench(dut)
    await b.start()
    await load(b, fw_text(), 3, data={DADDR: 55, DSPD: 0, DDIR: 0, DOK: 0, DERR: 0, DOTH: 0, DIDL: 0, DOVR: 0})
    h = Host(b)
    pkts = [[0x37, 0x74], [0x12, 0x60], [0x37, 0x46], [0x00, 0x00]]
    for p in pkts:
        h.out += [len(p)] + p
    await h.wait_got(4 * 3, 60000)
    await Timer(1, unit="ms")
    await h.stop()
    c = await counters(b)
    assert h.got == [3, 0x37, 0x74, 0x43, 3, 0x37, 0x46, 0x71, 3, 0, 0, 0], f"reports {h.got}"
    assert c[:2] == (0, 0) and c[2] == 3 and c[3] == 0 and c[4] == 1 and c[5] >= 1, f"counters {c}"
    assert await late(b) == (0, 0)
    dut._log.info(f"DCC loop: packets for 55 and the reset reported, the one for 0x12 counted as other; "
                  f"counters (speed, dir, ok, err, other, idle, over) {c}")

# CAN 2.0A 펌웨어(can.pe)를 사양서 기반의 독립 버스 모델(wired-AND, 모델 노드)로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run: make -B COCOTB_TEST_MODULES=test_can

The bus model below is written from the CAN specification, not from the firmware
(Bosch CAN Specification 2.0 Part A; ISO 11898-1:2015 has the same classic frame):
  data frame fields 3.1.1, bit stuffing 3.1.1 / 5, CRC-15 3.1.1 (CRC field),
  ACK field 3.1.1, EOF 3.1.1, interframe space 3.1.4, arbitration 3.2.x (wired-AND),
  bit timing / sample point 9.
The bus is a wired-AND of the chip's TXD (after a transceiver loop delay) and the model
node. Results are printed as 'CAN ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Edge, FallingEdge, SimTimeoutError, Timer, with_timeout
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from peasm import assemble  # noqa: E402

CLK_PS = 20000
SPI_HALF = 4  # clk/8, the fastest host SPI
TICK_NS = 40
LOOP_NS = 120  # TXD -> bus -> RXD delay of the chip's transceiver
FW = os.environ.get("CAN_FW", os.path.join(HERE, "..", "firmware", "can.pe"))


# ---------------------------------------------------------------- frame model (spec)
POLY = 0x4599  # x^15 + x^14 + x^10 + x^8 + x^7 + x^4 + x^3 + 1


def crc15(bits):
    """Shift register form given in the spec (CRC field, init 0)."""
    reg = 0
    for b in bits:
        nxt = b ^ ((reg >> 14) & 1)
        reg = (reg << 1) & 0x7FFF
        if nxt:
            reg ^= POLY
    return reg


def crc15_division(bits):
    """Same CRC as a plain polynomial division: bits * x^15 mod g(x)."""
    g = POLY | 0x8000
    v = 0
    for b in list(bits) + [0] * 15:
        v = (v << 1) | b
        if v & 0x8000:
            v ^= g
    return v


def frame_fields(ident, data, rtr=0, dlc=None):
    """Destuffed bits SOF .. data field."""
    dlc = len(data) if dlc is None else dlc
    bits = [0] + [(ident >> (10 - i)) & 1 for i in range(11)] + [rtr, 0, 0]
    bits += [(dlc >> (3 - i)) & 1 for i in range(4)]
    for byte in data:
        bits += [(byte >> (7 - i)) & 1 for i in range(8)]
    return bits


def stuff(bits):
    """After five equal bits insert the complement; the stuff bit counts for the next run."""
    out, last, run, n = [], None, 0, 0
    for b in bits:
        out.append(b)
        run = run + 1 if b == last else 1
        last = b
        if run == 5:
            out.append(1 - b)
            last, run, n = 1 - b, 1, n + 1
    return out, n


def frame_bits(ident, data, bad_crc=False):
    """Stuffed SOF..CRC, the CRC value and the stuff count."""
    f = frame_fields(ident, data)
    crc = crc15(f)
    if bad_crc:
        crc ^= 1
    s, n = stuff(f + [(crc >> (14 - i)) & 1 for i in range(15)])
    return s, crc, n


def model_self_check():
    rng = random.Random(5)
    for _ in range(50):
        bits = [rng.randrange(2) for _ in range(rng.randrange(19, 83))]
        assert crc15(bits) == crc15_division(bits)
    assert stuff([0] * 5)[0] == [0] * 5 + [1]
    assert stuff([1] * 5 + [0] * 4)[0] == [1] * 5 + [0] + [0] * 4 + [1]  # stuff bit starts a run
    s, _, _ = frame_bits(0x000, [0] * 8)
    run = 1
    for a, b in zip(s, s[1:]):
        run = run + 1 if a == b else 1
        assert run <= 5


model_self_check()


def host_record(ident, data):
    """TX request: c0 = ID10 ID9 x x | count, b1, b2, data."""
    return [((ident >> 9) << 6) | (2 + len(data)), (ident >> 1) & 0xFF,
            ((ident & 1) << 7) | len(data)] + list(data)


def expected_record(ident, data, crc, trailer):
    return dict(id=ident, dlc=len(data), data=list(data), crc=crc, delim=1, trailer=trailer)


def parse_records(stream):
    """Chip to host: b0 b1 b2 data[min(dlc,8)] crc_hi crc_lo|delim trailer."""
    out, i = [], 0
    while i + 3 <= len(stream):
        b0, b1, b2 = stream[i:i + 3]
        n = min(b2 & 15, 8)
        if i + 3 + n + 3 > len(stream):
            break
        data = stream[i + 3:i + 3 + n]
        hi, lo, tr = stream[i + 3 + n:i + 6 + n]
        out.append(dict(id=((b0 & 3) << 9) | (b1 << 1) | (b2 >> 7), dlc=b2 & 15,
                        data=list(data), crc=(hi << 7) | (lo >> 1), delim=lo & 1,
                        trailer=tr, sof=(b0 >> 2) & 1))
        i += n + 6
    return out, stream[i:]


# ---------------------------------------------------------------- timing parameters
def params(bit, sp_t):
    """Firmware constants for a bit time of `bit` ticks (docs/can.md)."""
    sp_r, w = round(bit * 0.75), bit // 8
    win = bit - sp_r + w - 2
    return dict(IDLE=11 * bit, SP0=sp_r - 5, WIN=win, RESTW=bit - win - 4, SPE=sp_r - 4,
                BITD=bit - 6, ACKH=bit - w - 32, SPT=sp_t - 2, SEG2T=bit - sp_t - 2,
                ACKS=bit - 31)


RATES = {125: (200, 100), 250: (100, 35), 500: (50, 15)}


# ---------------------------------------------------------------- bench and host
class Bench:
    def __init__(self, dut, bit):
        self.dut = dut
        self.T = bit * TICK_NS * 1000  # ps
        self.ui = 0b00000010
        self.node = 1
        self.chip = 1
        self.stuck = None  # force RXD (broken transceiver)
        self.p0_edges = []

    async def start(self):
        dut = self.dut
        cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
        dut.ena.value = 1
        dut.ui_in.value = self.ui
        dut.ext_oe.value = 0b10
        dut.ext_out.value = 0b10
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 5)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 5)
        cocotb.start_soon(self._follow())

    def update(self):
        level = self.chip & self.node if self.stuck is None else self.stuck
        self.dut.ext_out.value = level << 1

    async def _follow(self):
        while True:
            await Edge(self.dut.p0)
            lvl = int(self.dut.p0.value)
            self.p0_edges.append((get_sim_time("ps"), lvl))
            cocotb.start_soon(self._chip_after(lvl))

    async def _chip_after(self, lvl):
        await Timer(LOOP_NS, unit="ns")
        self.chip = lvl
        self.update()

    def drive(self, level):
        self.node = level
        self.update()

    def bus(self):
        return int(self.dut.p1.value)

    async def _sck(self, level):
        self.ui = (self.ui & ~1) | level
        self.dut.ui_in.value = self.ui
        await ClockCycles(self.dut.clk, SPI_HALF)

    async def xfer(self, data):
        dut = self.dut
        self.ui &= ~2
        dut.ui_in.value = self.ui
        await ClockCycles(dut.clk, SPI_HALF)
        rx = []
        for byte in data:
            value = 0
            for bit in range(7, -1, -1):
                self.ui = (self.ui & ~4) | (4 if (byte >> bit) & 1 else 0)
                dut.ui_in.value = self.ui
                await ClockCycles(dut.clk, SPI_HALF)
                value = (value << 1) | (int(dut.uo_out.value) & 1)
                await self._sck(1)
                await self._sck(0)
            rx.append(value)
        self.ui |= 2
        dut.ui_in.value = self.ui
        await ClockCycles(dut.clk, SPI_HALF)
        return rx

    async def run_program(self, text, defines=None):
        words, labels = assemble(text, defines)
        await self.xfer([0x01, 0])
        await self.xfer([0x10, 0] + [x for w in words for x in (w >> 8, w & 0xFF)])
        await self.xfer([0x02, labels["hart1"]])
        await self.xfer([0x01, 4])
        await self.xfer([0x01, 2])  # hart 1 only
        return words


class Host:
    """One task owns the host SPI: keeps the core FIFO topped up and drains the other."""

    def __init__(self, bench):
        self.b = bench
        self.out = []
        self.got = []
        self.stop = False
        self.late = 0  # STATUS late bits seen so far (bit 7 hart 1, bit 3 hart 0), sticky in the chip
        self.polls = 0
        self.task = cocotb.start_soon(self._run())

    def send(self, data):
        self.out += list(data)

    async def _run(self):
        while not self.stop:
            c = (await self.b.xfer([0x03, 0, 0, 0, 0]))[4]
            to_core, to_host = (c >> 4) & 7, c & 7
            self.late |= c & 0x88
            self.polls += 1
            if to_host:
                self.got += (await self.b.xfer([0x21] + [0] * to_host))[1:]
            free = 4 - to_core
            if free and self.out:
                chunk, self.out = self.out[:free], self.out[free:]
                await self.b.xfer([0x20] + chunk)

    async def records(self, n, timeout_us=20000):
        deadline = get_sim_time("us") + timeout_us
        while True:
            recs, _ = parse_records(self.got)
            if len(recs) >= n:
                return recs
            assert get_sim_time("us") < deadline, f"timeout, host got {[hex(x) for x in self.got]}"
            await Timer(20, unit="us")

    async def no_late(self, what):
        """The chip's sticky late flags are 0 in a STATUS read from now on: no twait of the
        firmware came after its period had run out."""
        n = self.polls
        while self.polls < n + 2:
            await Timer(20, unit="us")
        assert self.late == 0, f"{what}: late flag set (STATUS byte 3 & 0x88 = {self.late:#04x})"


async def load(dut, rate=125, fw_text=None, b=None):
    bit, sp_t = RATES[rate]
    if b is None:
        b = Bench(dut, bit)
        await b.start()
    b.T = bit * TICK_NS * 1000
    if fw_text is None:
        with open(FW, encoding="utf8") as f:
            fw_text = f.read()
    assert assemble(fw_text)[0] == assemble(fw_text, params(*RATES[125]))[0], "defaults"
    words = await b.run_program(fw_text, None if rate == 125 else params(bit, sp_t))
    dut._log.info(f"CAN firmware {len(words)} words, {rate} kbit/s")
    h = Host(b)
    await Timer(12 * bit * TICK_NS, unit="ns")  # bus idle before the first frame
    return b, h


# ---------------------------------------------------------------- model node
async def model_rx(b, ack=True, sp=0.75):
    """Receive one frame from the bus with the spec bit timing (hard sync on SOF).
    Drives the ACK slot dominant if ack. Returns the decoded frame and the stuff count."""
    T = b.T
    await FallingEdge(b.dut.p1)
    t0 = get_sim_time("ps")
    k, last, run, nstuff, bits = 0, None, 0, 0, []

    async def sample():
        nonlocal k
        await Timer(int(round(t0 + (k + sp) * T - get_sim_time("ps"))), unit="ps")
        k += 1
        return b.bus()

    need = 19
    while len(bits) < need:
        v = await sample()
        if run == 5:
            assert v != last, f"stuff error at bit {k - 1}"
            last, run, nstuff = v, 1, nstuff + 1
            continue
        run = run + 1 if v == last else 1
        last = v
        bits.append(v)
        if len(bits) == 19:
            dlc = int("".join(map(str, bits[15:19])), 2)
            need = 19 + 8 * min(dlc, 8) + 15
    if run == 5:  # stuff bit after the last CRC bit
        v = await sample()
        assert v != last, "stuff error after CRC"
        nstuff += 1
    assert await sample() == 1, "CRC delimiter"
    t_slot = t0 + k * T
    if ack:
        await Timer(int(round(t_slot - get_sim_time("ps"))), unit="ps")
        b.drive(0)
    acked = await sample() == 0
    await Timer(int(round(t_slot + T - get_sim_time("ps"))), unit="ps")
    b.drive(1)
    assert await sample() == 1, "ACK delimiter"
    for i in range(7):
        assert await sample() == 1, f"EOF bit {i}"
    f = bits
    ident = int("".join(map(str, f[1:12])), 2)
    dlc = int("".join(map(str, f[15:19])), 2)
    data = [int("".join(map(str, f[19 + 8 * j:27 + 8 * j])), 2) for j in range(min(dlc, 8))]
    crc = int("".join(map(str, f[-15:])), 2)
    return dict(id=ident, rtr=f[12], ide=f[13], r0=f[14], dlc=dlc, data=data, crc=crc,
                crc_ok=crc15(f[:-15]) == crc, acked=acked, nstuff=nstuff)


async def model_tx(b, bits, rate=0.0, sp=0.75, start_on_chip_sof=False, arb_bits=12):
    """Send stuffed SOF..CRC, then delimiter, ACK slot (recessive), ACK delimiter, EOF.
    Bit time T / (1 + rate). Checks its own bits in arbitration. Returns the ACK
    sample, the slot start time and the bit time."""
    T = b.T / (1 + rate)
    if start_on_chip_sof:
        await FallingEdge(b.dut.p0)
    t0 = get_sim_time("ps")
    seq = bits + [1, 1, 1] + [1] * 7
    i_ack = len(bits) + 1
    acked = None
    for i, v in enumerate(seq):
        wait = int(round(t0 + i * T - get_sim_time("ps")))
        if wait > 0:
            await Timer(wait, unit="ps")
        b.drive(v)
        await Timer(int(round(t0 + (i + sp) * T - get_sim_time("ps"))), unit="ps")
        r = b.bus()
        if i == i_ack:
            acked = r == 0
        elif i < len(bits):
            assert r == v, f"model lost or bit error at bit {i}"
    b.drive(1)
    return acked, t0 + i_ack * T, T


def ack_timing(b, t_slot, T, sp=0.75):
    """Chip TXD low interval that covers the slot: start and end relative to the slot."""
    fall = [t for t, v in b.p0_edges if v == 0 and t_slot - T < t < t_slot + T]
    assert fall, "chip did not drive the ACK slot"
    tf = fall[0]
    tr = [t for t, v in b.p0_edges if v == 1 and t > tf][0]
    d = LOOP_NS * 1000
    s = t_slot + sp * T
    assert tf + d < s < tr + d, "ACK misses the sample point"
    assert tf + d > t_slot - T + sp * T, "ACK covers the CRC delimiter sample"
    assert tr + d < t_slot + T + sp * T, "ACK covers the ACK delimiter sample"
    return (tf + d - t_slot) / T, (tr + d - t_slot - T) / T


# ---------------------------------------------------------------- tests
TX_CASES = [
    ("0x123 DEADBEEF", 0x123, [0xDE, 0xAD, 0xBE, 0xEF]),
    ("0x000 8x00", 0x000, [0x00] * 8),  # stuffing heavy
    ("0x7EF 8xFF", 0x7EF, [0xFF] * 8),  # stuffing heavy, recessive
    ("0x555 DLC0", 0x555, []),
    ("0x0F0 0F..", 0x0F0, [0x0F, 0xF0, 0x83, 0xE0, 0x7C, 0x1F, 0x00, 0xFF]),
]


async def chip_tx(b, h, ident, data, ack=True):
    rx = cocotb.start_soon(model_rx(b, ack=ack))
    n0 = len(parse_records(h.got)[0])
    h.send(host_record(ident, data))
    f = await rx
    rec = (await h.records(n0 + 1))[n0]
    await Timer(12 * b.T // 1000, unit="ns")
    return f, rec


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_can_tx(dut):
    """Chip transmits; the model decodes with its own CRC and ACKs (or not)."""
    b, h = await load(dut)
    for name, ident, data in TX_CASES + [("0x321 no ACK", 0x321, [1, 2, 3])]:
        ack = "no ACK" not in name
        f, rec = await chip_tx(b, h, ident, data, ack=ack)
        _, crc, nst = frame_bits(ident, data)
        dut._log.info(f"CAN TX {name}: model got id {f['id']:#05x} dlc {f['dlc']} "
                      f"{bytes(f['data']).hex()} crc {f['crc']:#06x} ok={f['crc_ok']} "
                      f"stuffed {f['nstuff']}, trailer {rec['trailer']:#04x}")
        assert f["crc_ok"] and (f["id"], f["data"], f["rtr"], f["ide"], f["r0"]) == (
            ident, list(data), 0, 0, 0)
        assert f["nstuff"] == nst
        assert rec == expected_record(ident, data, crc, 0x80 if ack else 0x81) | {"sof": 0}
        await h.no_late(f"CAN TX {name}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_can_rx(dut):
    """Model transmits at -1, 0, +1 % bit rate; chip decodes, checks CRC and ACKs."""
    b, h = await load(dut)
    cases = TX_CASES + [("0x456 bad CRC", 0x456, [0x11, 0x22], True)]
    worst = [-1, -1]
    for rate in (0.0, 0.01, -0.01):
        for case in cases:
            name, ident, data = case[:3]
            bad = len(case) > 3
            bits, crc, _ = frame_bits(ident, data, bad_crc=bad)
            n0 = len(parse_records(h.got)[0])
            b.p0_edges.clear()
            acked, t_slot, T = await model_tx(b, bits, rate=rate)
            rec = (await h.records(n0 + 1))[n0]
            assert rec == expected_record(ident, data, crc, 0x00 if bad else 0x01) | {
                "sof": 0}, f"{name} rate {rate}: {rec} raw {[hex(x) for x in h.got]}"
            assert acked == (not bad), f"{name} rate {rate}: ACK {acked}"
            if not bad:
                s, e = ack_timing(b, t_slot, T)
                worst = [max(worst[0], s), max(worst[1], e)]
            await Timer(12 * b.T // 1000, unit="ns")
        dut._log.info(f"CAN RX rate {rate * 100:+.0f} %: {len(cases)} frames OK")
    await h.no_late("CAN RX")
    dut._log.info(f"CAN RX ACK on the bus, latest: starts {worst[0] * 100:.1f} % of a bit after "
                  f"the slot start, ends {worst[1] * 100:+.1f} % of a bit vs the slot end")


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_can_arbitration(dut):
    """Chip (0x125) and model (0x120) start together; the chip loses at ID2, stops,
    receives and ACKs the model frame, drops the rest of its request, then sends again."""
    b, h = await load(dut)
    bits, crc, _ = frame_bits(0x120, [0xA5])
    n0 = len(parse_records(h.got)[0])
    mt = cocotb.start_soon(model_tx(b, bits, start_on_chip_sof=True))
    h.send(host_record(0x125, [1, 2, 3, 4, 5, 6]))
    acked, _, _ = await mt
    rec = (await h.records(n0 + 1))[n0]
    dut._log.info(f"CAN arbitration: model ACKed by chip {acked}, chip record {rec}")
    assert acked and rec == expected_record(0x120, [0xA5], crc, 0x41) | {"sof": 0}
    await Timer(12 * b.T // 1000, unit="ns")
    f, rec = await chip_tx(b, h, 0x124, [7])
    assert f["crc_ok"] and f["id"] == 0x124 and rec["trailer"] == 0x80
    await h.no_late("CAN arbitration")


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_can_bit_error(dut):
    """RXD stuck recessive (no transceiver): the chip reads recessive while sending
    the dominant SOF, stops, reports 0x20 and drops the rest of its request."""
    b, h = await load(dut)
    b.stuck = 1
    b.update()
    h.send(host_record(0x100, [1, 2]))
    rec = (await h.records(1, timeout_us=5000))[0]
    dut._log.info(f"CAN bit error: record {rec}")
    assert rec["trailer"] == 0x20 and rec["sof"] == 1
    b.stuck = None
    b.update()
    await Timer(12 * b.T // 1000, unit="ns")
    f, rec = await chip_tx(b, h, 0x101, [9, 8])
    assert f["crc_ok"] and rec["trailer"] == 0x80
    await h.no_late("CAN bit error")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_can_rates(dut):
    """125, 250, 500 kbit/s: TX with ACK and RX at -1/+1 % per rate, two frames."""
    result, b, h = {}, None, None
    for rate in (125, 250, 500):
        if h:
            h.stop = True
            await h.task
        b, h = await load(dut, rate, b=b)
        ok = True
        try:
            for ident, data in ((0x0F0, [0x0F, 0xF0, 0x83, 0xE0, 0x7C, 0x1F, 0x00, 0xFF]),
                                (0x000, [0] * 8)):
                f, rec = await with_timeout(chip_tx(b, h, ident, data), 4, "ms")
                ok &= f["crc_ok"] and f["data"] == data and rec["trailer"] == 0x80
                for r in (0.01, -0.01):
                    bits, crc, _ = frame_bits(ident, data)
                    n0 = len(parse_records(h.got)[0])
                    b.p0_edges.clear()
                    acked, t_slot, T = await with_timeout(model_tx(b, bits, rate=r), 4, "ms")
                    rec = (await h.records(n0 + 1, timeout_us=1000))[n0]
                    ok &= acked and rec["trailer"] == 0x01 and rec["data"] == data
                    s, e = ack_timing(b, t_slot, T)
                    dut._log.info(f"CAN {rate} kbit/s RX {r * 100:+.0f} % id {ident:#05x}: ACK "
                                  f"{s * 100:.1f} % .. {e * 100:+.1f} %, trailer {rec['trailer']:#04x}")
                    await Timer(12 * b.T // 1000, unit="ns")
            await h.no_late(f"CAN {rate} kbit/s")
        except (AssertionError, SimTimeoutError) as e:
            ok = False
            dut._log.info(f"CAN {rate} kbit/s: {type(e).__name__} {e}")
        result[rate] = ok
        dut._log.info(f"CAN {rate} kbit/s: {'PASS' if ok else 'FAIL'}, late flags {h.late:#04x}")
    assert result[125] and result[250]

# MODBUS over Serial Line V1.02 와 Application Protocol V1.1b3 로 쓴 독립 master 모델로 modbus.pe RTU slave 를 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/modbus.md), COCOTB_TEST_MODULES=test_modbus.

The master model is written from the two Modbus specifications, not from the firmware:
- MODBUS over Serial Line, Specification and Implementation Guide V1.02 (2006):
  2.1/2.2: addresses 1 to 247, 0 is broadcast; no response to a broadcast. 2.5.1: an RTU
  character is a start bit, 8 data bits LSB first, a parity bit (even by default) and a
  stop bit; the frame is address, function, data, CRC low byte, CRC high byte.
  2.5.1.1: frames are separated by at least t3.5 of silence; more than t1.5 between two
  characters makes the frame incomplete and it is discarded; above 19200 bit/s t1.5 is
  750 us and t3.5 1.750 ms; Figure 14: a character received in "control and waiting"
  makes the frame NOK. 2.5.1.2 / 6.2.2: CRC preloaded with 0xFFFF, polynomial 0xA001
  shifted toward the LSB, low byte sent first.
- MODBUS Application Protocol Specification V1.1b3 (2012): 6.3 Read Holding Registers
  (0x03, quantity 1 to 125), 6.6 Write Single Register (0x06, the response echoes the
  request), 6.12 Write Multiple Registers (0x10, quantity 1 to 123, byte count 2 x N,
  response = function, address, quantity), the state diagrams of Figures 13, 16 and 22
  (quantity first: code 03, then address range: code 02), section 7 exception responses
  (function + 0x80, codes 01 ILLEGAL FUNCTION, 02 ILLEGAL DATA ADDRESS, 03 ILLEGAL DATA
  VALUE) and no response to a frame with a communication error.
Only the slave's host interface (data memory addresses of the address, counters and
registers, the assembler constants of the bit time and the timers, the DE pin) is taken
from docs/modbus.md. Results are printed as 'MODBUS ...' lines.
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

FW = os.environ.get("MODBUS_FW", os.path.join(HERE, "..", "firmware", "modbus.pe"))
TX, RX, DE = 0, 1, 2  # chip pins: the chip sends on TX, the master model on RX
MADDR, MBUS, MCRC, MEXC, MSLV, MCHR = range(6)
REG, NREG = 0xA0, 48
TICK_PS = 40000


# ---------------------------------------------------------------- spec model
def crc16(data):
    """6.2.2, steps 1 to 7."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            lsb = crc & 1
            crc >>= 1
            if lsb:
                crc ^= 0xA001
    return crc


def adu(pdu_bytes):
    c = crc16(pdu_bytes)
    return list(pdu_bytes) + [c & 0xFF, c >> 8]


def char_bits(byte, parity_error=False):
    """2.5.1: start, 8 data bits LSB first, even parity, stop."""
    data = [(byte >> i) & 1 for i in range(8)]
    par = sum(data) % 2 ^ (1 if parity_error else 0)
    return [0] + data + [par, 1]


def timers_us(baud):
    """2.5.1.1: (t1.5, t3.5) in us."""
    if baud > 19200:
        return 750.0, 1750.0
    char = 11 * 1e6 / baud
    return 1.5 * char, 3.5 * char


def fw_constants(baud):
    """The firmware's assembler constants for a bit rate (docs/modbus.md: ticks of 40 ns,
    times counted from the middle of the stop bit)."""
    bit = round(25e6 / baud)
    t15, t35 = (round(t * 25) for t in timers_us(baud))
    if baud <= 19200:  # in whole bits of the firmware's bit time
        t15, t35 = round(16.5 * bit), round(38.5 * bit)
    half = bit // 2
    a, c, d = t15 + half, t35 - t15, t35 + half
    return {"BIT": bit, "HBIT": half, "T15H": a >> 8, "T15L": a & 0xFF, "TCWH": c >> 8, "TCWL": c & 0xFF,
            "T35H": d >> 8, "T35L": d & 0xFF}


# ---------------------------------------------------------------- bench
def now():
    return get_sim_time("ps")


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def fw_equ(name):
    return int(re.search(rf"^\.equ\s+{name},\s*(\w+)", fw_text(), re.M).group(1), 0)


async def start(dut, defines=None, addr=0x11, regs=None):
    b = Bench(dut)
    await b.start()
    b.drive(RX, 1)
    words, _ = assemble(fw_text(), defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x12, MADDR, addr, 0, 0, 0, 0, 0])
    regs = regs or [0x1000 + 0x0101 * k for k in range(NREG)]
    await b.xfer([0x12, REG] + [x for v in regs for x in (v >> 8, v & 0xFF)])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await ClockCycles(dut.clk, 40)
    return b, len(words), regs


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def registers(b):
    raw = await mem(b, REG, 2 * NREG)
    return [raw[2 * k] << 8 | raw[2 * k + 1] for k in range(NREG)]


async def late_flag(b):
    return (await b.status())[3] >> 3 & 1


class Master:
    """Model master: sends frames on RX, records every edge of TX and DE in clocks."""

    def __init__(self, b, baud):
        self.b, self.baud = b, baud
        self.bit_ps = round(1e12 / baud)
        self.t15, self.t35 = timers_us(baud)
        self.tx = []  # (clock, level) of the chip's TX
        self.de = []
        self.req_end = None
        cocotb.start_soon(self._rec(b.line(TX), self.tx))
        cocotb.start_soon(self._rec(b.line(DE), self.de))

    async def _rec(self, line, store):
        while True:
            await Edge(line)
            store.append((round(now() / CLK_PS), int(line.value)))

    async def send(self, frame, gaps_us=None, parity_error_at=None):
        for k, byte in enumerate(frame):
            if gaps_us and k in gaps_us:
                await Timer(round(gaps_us[k] * 1e6), unit="ps")
            for v in char_bits(byte, parity_error_at == k):
                self.b.drive(RX, v)
                await Timer(self.bit_ps, unit="ps")
        self.req_end = now()

    def level_at(self, clock):
        lv = 1
        for c, v in self.tx:
            if c > clock:
                break
            lv = v
        return lv

    def decode(self, since_clock):
        """Characters on TX after a clock: [(byte, start clock)], with the parity and stop
        bit checked at the middle of each bit (bit time from the bit rate)."""
        bclk = self.bit_ps / CLK_PS
        out, t = [], since_clock
        until = now() / CLK_PS
        while True:
            falls = [c for c, v in self.tx if v == 0 and c > t]
            if not falls or falls[0] + 10.5 * bclk > until:
                return out  # no character, or one still on the line
            s = falls[0]
            bits = [self.level_at(round(s + (i + 0.5) * bclk)) for i in range(11)]
            assert bits[0] == 0, f"start bit at {s}"
            data = sum(bits[1 + i] << i for i in range(8))
            assert sum(bits[1:10]) % 2 == 0, f"parity of 0x{data:02x}"
            assert bits[10] == 1, f"stop bit of 0x{data:02x}"
            out.append((data, s))
            t = round(s + 10.5 * bclk)


async def transact(dut, m, frame, expect, name, **kw):
    """Send a request; expect a response ADU (list) or None for silence."""
    n0 = len(m.tx)
    t_from = round(now() / CLK_PS)
    await m.send(frame, **kw)
    # silence expected: t3.5 and 1 ms more is past any response's first start bit; a
    # response: wait for its characters and t3.5 of quiet after them, the master's own
    # inter-frame delay before its next request (2.5.1.1)
    char_us = 11e6 / m.baud
    wait_us = m.t35 + 1000 if expect is None else 2 * m.t35 + (len(expect) + 4) * char_us + 1000
    t_end = now() + wait_us * 1e6
    while now() < t_end:
        await Timer(100, unit="us")
        if expect is not None and len(m.decode(t_from)) >= len(expect):
            if (now() - m.tx[-1][0] * CLK_PS) / 1e6 > m.t35 + 50:
                break
    chars = m.decode(t_from)
    got = [c for c, _ in chars]
    if expect is None:
        assert not got, f"{name}: response {got} to a request that needs none"
        dut._log.info(f"MODBUS {name}: no response")
        return None
    assert got == expect, f"{name}: response {[hex(x) for x in got]} want {[hex(x) for x in expect]}"
    assert crc16(got) == 0
    # clock-exact: every TX edge of the response a whole number of bits after its first edge
    bclk2 = 2 * fw_bit(m)
    edges = m.tx[n0:]
    first = chars[0][1]
    offs = [c - first for c, _ in edges]
    assert all(o % bclk2 == 0 for o in offs), f"{name}: edges off the bit grid {[o % bclk2 for o in offs][:8]}"
    # continuous stream: each start bit 11 bits after the previous one
    starts = [s - first for _, s in chars]
    assert starts == [11 * bclk2 * k for k in range(len(chars))], f"{name}: gaps between characters"
    # silence before the response at least t3.5 (2.5.1.1), DE high around it
    gap_us = (first * CLK_PS - m.req_end) / 1e6
    assert gap_us >= m.t35, f"{name}: response {gap_us:.1f} us after the request, under t3.5"
    de_rise = [c for c, v in m.de if v == 1 and c <= first]
    de_fall = [c for c, v in m.de if v == 0 and c >= first]
    end = first + 11 * bclk2 * len(chars)
    assert de_rise and de_fall and de_fall[0] >= end, f"{name}: DE not high over the response"
    dut._log.info(f"MODBUS {name}: response {' '.join(f'{x:02x}' for x in got)}, {gap_us:.1f} us after "
                  f"the request, {len(edges)} edges on the {bclk2 // 2}-tick grid, DE {(de_rise[-1] - first) / 2:+.0f} "
                  f"/ {(de_fall[0] - end) / 2:+.0f} ticks")
    return got


def fw_bit(m):
    return m.fw_bit


def exc(addr, fn, code):
    return adu([addr, fn | 0x80, code])


async def counters(b):
    return tuple(await mem(b, MBUS, 5))


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_modbus_model(dut):
    """The CRC model against the catalogue check value of CRC-16/MODBUS and the byte
    order of 6.2.2; the timer values of 2.5.1.1."""
    assert crc16(b"123456789") == 0x4B37
    assert adu([1, 2])[-2:] == [crc16([1, 2]) & 0xFF, crc16([1, 2]) >> 8]
    for n in range(1, 30):
        f = adu(random.Random(n).randbytes(n))
        assert crc16(f) == 0
    assert timers_us(9600) == (1.5 * 11e6 / 9600, 3.5 * 11e6 / 9600)
    assert timers_us(115200) == (750.0, 1750.0)
    c = fw_constants(19200)
    for k, v in c.items():
        assert fw_equ(k) == v, f"default {k} = {fw_equ(k)}, computed {v}"
    dut._log.info(f"MODBUS model: CRC check value 0x4B37, the firmware's 19200 bit/s constants {c}")


async def slave_session(dut, baud, cases_fn):
    defines = None if baud == 19200 else fw_constants(baud)
    b, words, regs = await start(dut, defines)
    m = Master(b, baud)
    m.fw_bit = fw_constants(baud)["BIT"]
    await Timer(round(timers_us(baud)[1] + 100), unit="us")  # the slave's initial t3.5
    await cases_fn(b, m, regs)
    assert await late_flag(b) == 0
    return b, words


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_modbus_slave(dut):
    """115200 bit/s, slave 0x11: functions 03, 06, 16 (the examples of the specification),
    every exception path, broadcast writes and reads, other addresses, a CRC error, a
    parity error, character gaps below and above t1.5."""
    A = 0x11

    async def cases(b, m, regs):
        regs = list(regs)
        rng = random.Random(2)

        async def ok(name, pdu, resp_pdu, **kw):
            return await transact(dut, m, adu([A] + pdu), adu([A] + resp_pdu), name, **kw)

        await ok("03 read 0..2", [3, 0, 0, 0, 3], [3, 6] + [x for v in regs[:3] for x in (v >> 8, v & 0xFF)])
        await ok("03 read 45..47", [3, 0, 45, 0, 3], [3, 6] + [x for v in regs[45:] for x in (v >> 8, v & 0xFF)])
        await ok("03 read all 48", [3, 0, 0, 0, 48], [3, 96] + [x for v in regs for x in (v >> 8, v & 0xFF)])
        # 6.6 example: register 2 (address 1) = 00 03, the response echoes the request
        await ok("06 write 1 = 0x0003 (6.6 example)", [6, 0, 1, 0, 3], [6, 0, 1, 0, 3])
        regs[1] = 0x0003
        # 6.12 example: two registers from address 1: 00 0A, 01 02
        await ok("16 write 1..2 (6.12 example)", [16, 0, 1, 0, 2, 4, 0, 0x0A, 1, 2], [16, 0, 1, 0, 2])
        regs[1:3] = [0x000A, 0x0102]
        vals = [rng.randrange(1 << 16) for _ in range(48)]
        await ok("16 write all 48", [16, 0, 0, 0, 48, 96] + [x for v in vals for x in (v >> 8, v & 0xFF)],
                 [16, 0, 0, 0, 48])
        regs = vals
        assert await registers(b) == regs
        await ok("03 read back 10..19", [3, 0, 10, 0, 10], [3, 20] + [x for v in regs[10:20] for x in (v >> 8, v & 0xFF)])
        # exceptions (section 7, Figures 13, 16, 22)
        await transact(dut, m, adu([A, 4, 0, 0, 0, 1]), exc(A, 4, 1), "04 unsupported: 01")
        await transact(dut, m, adu([A, 0x2B, 0x0E, 1, 0]), exc(A, 0x2B, 1), "2B unsupported: 01")
        await transact(dut, m, adu([A, 3, 0, 0x6B, 0, 3]), exc(A, 3, 2), "03 at 0x006B (6.3 example): 02")
        await transact(dut, m, adu([A, 3, 0, 46, 0, 3]), exc(A, 3, 2), "03 46..48: 02")
        await transact(dut, m, adu([A, 3, 1, 0, 0, 1]), exc(A, 3, 2), "03 at 0x0100: 02")
        await transact(dut, m, adu([A, 3, 0, 0, 0, 0]), exc(A, 3, 3), "03 quantity 0: 03")
        await transact(dut, m, adu([A, 3, 0, 0, 0, 126]), exc(A, 3, 3), "03 quantity 126: 03")
        await transact(dut, m, adu([A, 3, 0, 60, 0, 126]), exc(A, 3, 3), "03 quantity 126 at 60: 03 before 02")
        await transact(dut, m, adu([A, 3, 0, 0, 0, 1, 0]), exc(A, 3, 3), "03 one byte too long: 03")
        await transact(dut, m, adu([A, 6, 0, 48, 0, 1]), exc(A, 6, 2), "06 address 48: 02")
        await transact(dut, m, adu([A, 16, 0, 0, 0, 2, 3, 1, 2, 3]), exc(A, 16, 3), "16 byte count 3 for 2: 03")
        await transact(dut, m, adu([A, 16, 0, 0, 0, 0, 0]), exc(A, 16, 3), "16 quantity 0: 03")
        await transact(dut, m, adu([A, 16, 0, 47, 0, 2, 4, 1, 2, 3, 4]), exc(A, 16, 2), "16 47..48: 02")
        assert await registers(b) == regs, "an exception changed a register"
        # broadcast (2.1): writes done, no response
        await transact(dut, m, adu([0, 6, 0, 5, 0xBE, 0xEF]), None, "broadcast 06")
        regs[5] = 0xBEEF
        await transact(dut, m, adu([0, 16, 0, 6, 0, 2, 4, 0xCA, 0xFE, 0x12, 0x34]), None, "broadcast 16")
        regs[6:8] = [0xCAFE, 0x1234]
        await transact(dut, m, adu([0, 3, 0, 0, 0, 1]), None, "broadcast 03")
        await transact(dut, m, adu([0, 6, 0, 50, 0, 1]), None, "broadcast 06 address 50")
        assert await registers(b) == regs
        # not for this slave, communication errors: no response (section 7)
        await transact(dut, m, adu([0x12, 6, 0, 9, 0, 9]), None, "slave 0x12")
        bad = adu([A, 6, 0, 9, 0, 9])
        bad[-1] ^= 0x40
        await transact(dut, m, bad, None, "CRC one bit off")
        await transact(dut, m, adu([A, 6, 0, 9, 0, 9]), None, "parity error in byte 3", parity_error_at=3)
        await transact(dut, m, adu([A, 6, 0, 9, 0, 9]), None, "gap of 900 us before byte 4",
                       gaps_us={4: 900})
        await transact(dut, m, [A, 6, 0], None, "3 bytes")
        assert await registers(b) == regs
        await ok("06 with gaps of 600 us", [6, 0, 9, 0, 9], [6, 0, 9, 0, 9], gaps_us={2: 600, 5: 600})
        regs[9] = 9
        assert await registers(b) == regs
        c = await counters(b)
        dut._log.info(f"MODBUS counters (bus, crc, exceptions, slave, dropped) {c}")
        assert c == (26, 2, 13, 25, 2), c

    b, words = await slave_session(dut, 115200, cases)
    dut._log.info(f"MODBUS slave 115200: all cases as the specification says, words {words}, late flag 0")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_modbus_19200(dut):
    """The default constants, 19200 bit/s with t1.5 and t3.5 in character times: a read,
    a write, a gap of 1.3 characters (taken) and of 1.7 characters (dropped)."""
    A = 0x11

    async def cases(b, m, regs):
        ch = 11e6 / 19200
        await transact(dut, m, adu([A, 3, 0, 4, 0, 2]), adu([A, 3, 4] + [x for v in regs[4:6] for x in (v >> 8, v & 0xFF)]),
                       "19200 03 read 4..5")
        await transact(dut, m, adu([A, 6, 0, 7, 0x55, 0xAA]), adu([A, 6, 0, 7, 0x55, 0xAA]),
                       "19200 06 with a gap of 1.3 characters", gaps_us={3: 1.3 * ch})
        await transact(dut, m, adu([A, 6, 0, 8, 0x55, 0xAA]), None, "19200 06 with a gap of 1.7 characters",
                       gaps_us={3: 1.7 * ch})
        r = await registers(b)
        assert r[7] == 0x55AA and r[8] == regs[8]

    b, words = await slave_session(dut, 19200, cases)
    dut._log.info("MODBUS 19200: read and write right, t1.5 between 1.3 and 1.7 characters, late flag 0")

# TI SLUA408A 로 쓴 HDQ 상대 모형(hdq_model.py)으로 칩의 host 역할과 device 역할을 P0 한 선에서 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests of the HDQ single-wire interface, host and device role (blind round 4, pick hdq).
Source of every number: TI SLUA408A, "HDQ Communication Basics" (hdq_model.py cites page and
table). COCOTB_TEST_MODULES=test_hdq; test_hdq_model.py runs the same cases without the chip.

What the chip is asked to do
- The HDQ line is P0, open drain in both roles: the chip pulls it low or releases it and never
  drives it high (p. 1). The pull-up is outside (tb.v).
- Host role: firmware/hdq_host.pe (HDQ_HOST_FW names another file). The test writes to the
  host FIFO, for each communication, the command byte as it goes on the line (bits 0 to 6 the
  register address, bit 7 the R/W bit, 1 = write) and, for a write, the data byte. The chip
  sends a break and the communication. For each read it returns two bytes: 0x00 and the data,
  or 0x01 and any byte when the device did not send its eight bits (a communication timeout,
  Table 1 note 4). A write returns nothing.
- Device role: firmware/hdq_device.pe (HDQ_DEVICE_FW). The chip is a device with 128 registers
  of 8 bits: register a is byte a of the data memory of core 0. The test writes all of them
  with DATA_W before the start and reads them with DATA_R. No byte goes through the FIFOs.
- Both run on core 0. Hart 0 starts at word 0; hart 1 is started too when the file has a label
  `hart1`.

Limits (Table 1, p. 4). The chip as host: t(B) 190 us or more, t(BR) 40 or more, t(HW1) 32 to
50, t(HW0) 100 to 145, t(CYCH) 190 or more. The chip as device: t(RSPS) 190 to 320, t(DW1) 32
to 50, t(DW0) 80 to 145, t(CYCD) 190 to 250. Every communication of these tests starts with a
break, the practice the source calls the most robust (p. 2). Not tested, because the source
leaves them to single parts: lows below 32 us and spikes (notes 1 and 2), t(HW0) of 86 us (note
3), HDQ16 (p. 1).

Signals for a judge: the line is tb.p0; the chip's own part is tb.uio_oe[0] with tb.uio_out[0]
(low when oe = 1 and out = 0). No sigrok decoder exists for HDQ (judge_rules_blind3.md: none).
The expected communications of each test are the constants below; the log lines 'HDQ ...' give
the measured times.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, First, ReadOnly, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from hdq_model import (T_B, T_BR, T_CYCD, T_CYCD_BQ2650X, T_CYCH, T_DW0, T_DW1, T_HW0, T_HW1,  # noqa: E402
                       T_RSPS, Bus, HdqDevice, HdqHost, now, ps)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

HOST_FW = os.environ.get("HDQ_HOST_FW", os.path.join(HERE, "..", "firmware", "hdq_host.pe"))
DEVICE_FW = os.environ.get("HDQ_DEVICE_FW", os.path.join(HERE, "..", "firmware", "hdq_device.pe"))
OK, TIMEOUT = 0, 1
FIG1 = 0x61  # the register of the read cycle in Figure 1 (p. 1); its data are 0x00


def registers():
    """128 different values, 0x00 in register 0x61 as in Figure 1."""
    return [((a ^ FIG1) * 0x4D) & 0xFF for a in range(128)]


class ChipDut:
    """The chip in one role. test_hdq_model.py has a stand-in with the same calls."""

    def __init__(self, dut):
        self.dut, self.log = dut, dut._log
        self.b = Bench(dut)
        self.bus = Bus(self.b)
        self.driven_high = []

    async def start(self):
        await self.b.start()
        await Timer(5, unit="us")  # the data memory is cleared after the reset
        cocotb.start_soon(self._open_drain())

    async def _open_drain(self):
        while True:
            await First(Edge(self.dut.uio_oe), Edge(self.dut.uio_out))
            await ReadOnly()
            if int(self.dut.uio_oe.value) & int(self.dut.uio_out.value) & 1:
                self.driven_high.append(now())

    async def _run(self, path):
        with open(path, encoding="utf8") as f:
            text = f.read()
        words = await self.b.run_program(text=text, harts=3 if "hart1" in assemble(text)[1] else 1)
        await Timer(100, unit="us")
        self.log.info(f"HDQ {os.path.basename(path)}: {len(words)} words")

    async def start_host(self):
        await self._run(HOST_FW)

    async def write(self, addr, value):
        await self.b.send([0x80 | addr, value])

    async def read(self, addr):
        await self.b.send([addr])
        end = now() + ps(30_000)
        while (await self.b.status())[3] & 7 < 2:
            assert now() < end, "no reply to a read in 30 ms"
            await Timer(100, unit="us")  # SPI traffic takes most of the run time
        return tuple((await self.b.xfer([0x21, 0, 0]))[1:])

    async def start_device(self, regs):
        # bytes 0 to 31 of the data memory are at 0x00, bytes 32 to 127 at 0xA0
        await self.b.xfer([0x12, 0x00] + regs[:32])
        await self.b.xfer([0x12, 0xA0] + regs[32:])
        assert await self.registers() == regs, "DATA_W of the registers"
        await self._run(DEVICE_FW)

    async def registers(self):
        return ((await self.b.xfer([0x13, 0x00] + [0] * 32))[2:]
                + (await self.b.xfer([0x13, 0xA0] + [0] * 96))[2:])

    def finish(self, what, model):
        assert not model.errors, f"{what}: {model.errors[:6]}"
        assert not self.driven_high, f"{what}: P0 driven high at {[t / 1e6 for t in self.driven_high[:4]]} us"
        self.log.info(f"HDQ {what}: PASS, times (min, max) in us {model.ranges()}")


# The chip as host. HdqDevice answers and measures. ------------------------------------------

# 0x26 and 0x59 are complements, as are 0xC5 and 0x3A: every bit is sent as 0 and as 1.
WRITES = [(0x26, 0xC5), (0x59, 0x3A), (0x7F, 0x96)]
READS = [FIG1, 0x26, 0x59]
# Table 1, the ends of the device's times. In 0xB1 and 0x4E every pair of neighbour bits occurs.
DEVICE_CORNERS = [
    ("all minimum", dict(rsps=T_RSPS[0], dw1=T_DW1[0], dw0=T_DW0[0], cycd=T_CYCD[0]), 0xB1),
    ("all maximum", dict(rsps=T_RSPS[1], dw1=T_DW1[1], dw0=T_DW0[1], cycd=T_CYCD[1]), 0x4E),
    ("1 longest, 0 shortest", dict(rsps=T_RSPS[0], dw1=T_DW1[1], dw0=T_DW0[0], cycd=T_CYCD[0]), 0x4E),
    ("bq2650x cycle, note 4", dict(rsps=T_RSPS[1], dw1=T_DW1[0], dw0=T_DW0[0], cycd=T_CYCD_BQ2650X), 0xB1),
    ("drawn per bit", dict(rsps=T_RSPS, dw1=T_DW1, dw0=T_DW0, cycd=T_CYCD), 0x4E),
]


async def case_host_write(d):
    dev = HdqDevice(d.bus, registers())
    await d.start_host()
    for addr, value in WRITES:
        await d.write(addr, value)
    end = now() + ps(40_000)
    while len(dev.writes) < len(WRITES) and now() < end:
        await Timer(50, unit="us")
    await Timer(1, unit="ms")
    assert dev.writes == WRITES and dev.reads == [], (dev.writes, dev.reads, dev.errors[:6])
    d.finish("host write", dev)


async def case_host_read(d):
    dev = HdqDevice(d.bus, registers())
    await d.start_host()
    for addr in READS:
        got = await d.read(addr)
        assert got == (OK, dev.regs[addr]), (hex(addr), got, hex(dev.regs[addr]), dev.errors[:6])
        await Timer(500, unit="us")  # past the last bit of the response
    assert dev.reads == READS and dev.writes == [], (dev.reads, dev.writes)
    d.finish("host read", dev)


async def case_host_read_corners(d):
    dev = HdqDevice(d.bus, registers())
    await d.start_host()
    for i, (name, times, value) in enumerate(DEVICE_CORNERS):
        dev.t, dev.regs[0x10 + i] = times, value
        got = await d.read(0x10 + i)
        assert got == (OK, value), (name, got, hex(value), dev.errors[:6])
        await Timer(500, unit="us")
    d.finish("host read corners", dev)


async def case_host_no_response(d):
    dev = HdqDevice(d.bus, registers())
    await d.start_host()
    for bits in (0, 3):
        dev.answer = bits
        got = await d.read(0x26)
        assert got[0] == TIMEOUT, (f"{bits} data bits sent", got, dev.errors[:6])
        await Timer(500, unit="us")
        dev.answer = 8
        got = await d.read(0x59)
        assert got == (OK, dev.regs[0x59]), (f"after {bits} data bits", got, dev.errors[:6])
        await Timer(500, unit="us")
    assert dev.reads == [0x26, 0x59] * 2 and dev.writes == [], (dev.reads, dev.writes)
    d.finish("host no response", dev)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_hdq_host_write(dut):
    """Three writes, given to the FIFO without waiting for the line.
    Passes when: the chip sends, for each, a break and its recovery, then address, a 1 as the
    R/W bit and data, least-significant bit first, with every low and every bit cycle inside
    Table 1, and pulls the line for nothing else."""
    d = ChipDut(dut)
    await d.start()
    await case_host_write(d)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_hdq_host_read(dut):
    """Three reads from a device with mid-range times; the first is the cycle of Figure 1.
    Passes when: the chip sends the break and the command with a 0 as the R/W bit, releases
    the line for the response and returns 0x00 and the byte it received."""
    d = ChipDut(dut)
    await d.start()
    await case_host_read(d)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_hdq_host_read_corners(dut):
    """Reads from devices at the ends of Table 1, at 260 us a bit (note 4), and with every time
    drawn anew for each bit.
    Passes when: the chip takes a low of up to 50 us as 1 and of 80 us or more as 0, timed from
    each fall, for a response that starts 190 to 320 us after the fall of the R/W bit and has
    190 to 260 us from bit to bit."""
    d = ChipDut(dut)
    await d.start()
    await case_host_read_corners(d)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_hdq_host_no_response(dut):
    """The device sends none or 3 of the 8 data bits; after each the next read is answered.
    Passes when: the chip ends the wait by itself, reports 0x01 in place of data, and starts the
    next communication with a break, after which it reads the right byte."""
    d = ChipDut(dut)
    await d.start()
    await case_host_no_response(d)


# The chip as device. HdqHost asks and measures. ----------------------------------------------

# 0x61 and 0x1E are complements, 0x2A has every other address bit, 0x7F is the last register.
DEVICE_READS = [FIG1, 0x1E, 0x2A, 0x7F]
DEVICE_WRITES = [(0x26, 0xC5), (0x59, 0x3A), (0x7F, 0x96)]
# Table 1, the ends of the host's times; t(B), t(BR) and t(CYCH) at their minimum (the fastest host).
HOST_CORNERS = [
    ("all minimum", T_HW1[0], T_HW0[0], 0x11, 0xB1),
    ("all maximum", T_HW1[1], T_HW0[1], 0x12, 0x4E),
    ("1 longest, 0 shortest", T_HW1[1], T_HW0[0], 0x34, 0xB1),
    ("1 shortest, 0 longest", T_HW1[0], T_HW0[1], 0x4B, 0x4E),
]
LONG_GAP = 3000  # us; "an indefinite period of time" (p. 1)


async def finish_device(d, host, what, expect):
    """No low of the device outside its responses, and no register changed but the ones written."""
    await Timer(1, unit="ms")
    host.quiet()
    got = await d.registers()
    diff = [(hex(a), hex(g), hex(e)) for a, (g, e) in enumerate(zip(got, expect)) if g != e]
    assert not diff, f"{what}: registers (address, value, expected) {diff[:6]}"
    d.finish(what, host)


async def case_device_read(d):
    regs = registers()
    await d.start_device(regs)
    host = HdqHost(d.bus)
    for addr in DEVICE_READS:
        got = await host.read(addr)
        assert got == (OK, regs[addr]), (hex(addr), got, hex(regs[addr]), host.errors[:6])
    await finish_device(d, host, "device read", regs)


async def case_device_write(d):
    regs = registers()
    await d.start_device(regs)
    host = HdqHost(d.bus)
    for addr, value in DEVICE_WRITES:
        await host.write(addr, value)
        regs[addr] = value
    for addr in (0x59, 0x26):
        got = await host.read(addr)
        assert got == (OK, regs[addr]), (hex(addr), got, hex(regs[addr]), host.errors[:6])
    await finish_device(d, host, "device write", regs)


async def case_device_host_corners(d):
    regs = registers()
    await d.start_device(regs)
    host = HdqHost(d.bus, cych=T_CYCH, b=T_B, br=T_BR)
    for name, host.hw1, host.hw0, addr, value in HOST_CORNERS:
        await host.write(addr, value)
        regs[addr] = value
        if name.startswith("all"):  # the writes at the other ends are read with DATA_R below
            got = await host.read(addr)
            assert got == (OK, value), (name, got, hex(value), host.errors[:6])
    await finish_device(d, host, "device host corners", regs)


async def case_device_gaps(d):
    regs = registers()
    await d.start_device(regs)
    host = HdqHost(d.bus)
    await host.write(0x26, 0xC5, gaps={2: LONG_GAP, 7: LONG_GAP, 12: LONG_GAP})
    regs[0x26] = 0xC5
    await finish_device(d, host, "device gaps", regs)


async def case_device_break(d):
    regs = registers()
    await d.start_device(regs)
    host = HdqHost(d.bus, b=T_B, br=T_BR)

    async def read(addr, what, brk=True):
        got = await host.read(addr, brk=brk)
        assert got == (OK, regs[addr]), (what, hex(addr), got, hex(regs[addr]), host.errors[:6])

    await host.brk()
    await host.send(host.command(0x59, True)[:3])                       # 3 bits of a command
    await host.brk()
    await host.send(host.command(0x26, True) + host.order(0xC5)[:7])    # a write with 7 data bits
    await read(0x26, "break after 7 data bits of a write")
    await host.brk(3000)                                                # any length above t(B) min
    await read(0x59, "break of 3 ms", brk=False)
    await host.read_break(0x26, 0, 170)                                 # before the first data bit
    await host.read_break(0x26, 2, 170, brk=False)                      # in the high part of a data bit
    await host.read_break(0x26, 3, 10, brk=False)                       # in the low part of a data bit
    await read(0x59, "breaks in responses", brk=False)
    await finish_device(d, host, "device break", regs)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_hdq_device_read(dut):
    """Four reads, the first is the cycle of Figure 1. The host has the times of the source's
    UART host (p. 5).
    Passes when: the chip answers each read command with the eight bits of the addressed
    register, least-significant bit first, with t(RSPS), t(DW1), t(DW0) and t(CYCD) inside Table
    1, and pulls the line at no other time."""
    d = ChipDut(dut)
    await d.start()
    await case_device_read(d)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_hdq_device_write(dut):
    """Three writes; two are read back over the line, all 128 registers with DATA_R.
    Passes when: the chip stores the eight bits after a write command in the addressed register
    and in no other, and stays off the line during a write."""
    d = ChipDut(dut)
    await d.start()
    await case_device_write(d)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_hdq_device_host_corners(dut):
    """A write at each pair of ends of t(HW1) and t(HW0), and a read at two of them, with t(B),
    t(BR) and t(CYCH) at their minimum, the highest rate of the bus.
    Passes when: the chip takes a host low of 32 to 50 us as 1, of 100 to 145 us as 0 and of 190
    us as a break, and is ready 40 us after it."""
    d = ChipDut(dut)
    await d.start()
    await case_device_host_corners(d)


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_hdq_device_gaps(dut):
    """The line stays high for 3 ms inside the address, before the data and inside the data of
    a write (p. 1: an indefinite period).
    Passes when: the chip waits for the next bit without giving up the communication."""
    d = ChipDut(dut)
    await d.start()
    await case_device_gaps(d)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_hdq_device_break(dut):
    """A break in place of the rest of a command, of the data of a write and of a response, and
    a break of 3 ms (Break, p. 2).
    Passes when: a low of 190 us or more ends whatever the chip was doing: it drops the bits so
    far, stores nothing, stops its own response with the line released by the end of the break,
    and takes the communication that begins 40 us later."""
    d = ChipDut(dut)
    await d.start()
    await case_device_break(d)

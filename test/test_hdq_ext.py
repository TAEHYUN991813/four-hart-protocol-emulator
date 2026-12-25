# SLUA408A 가 허용하는 범위의 끝에서 hdq_host.pe 와 hdq_device.pe 를 돌리는 경계 시험(동결된 test_hdq.py 의 모형과 판정을 그대로 씀)
# SPDX-License-Identifier: Apache-2.0
"""Boundary tests of the HDQ firmware, beside the frozen test_hdq.py (blind round 4, pick hdq).

COCOTB_TEST_MODULES=test_hdq_ext. The two sides of the wire, the limits and the judge of every
low are those of hdq_model.py; this file only chooses other cases that TI SLUA408A allows:

- host: the ends of the four times of the device crossed; commands queued in the FIFO; a device
  that stops after each number of bits; a line held low ("Open HDQ Signal", p. 5: many devices
  pull an opened line low); a rise that comes a few microseconds late (p. 6).
- device: communications with no break between them (p. 2: the break before each is the most
  robust practice, not a condition); a break after each number of bits of a write; the start of
  a break swept over the bits of a response; a high time longer than the 16-bit timer; the late
  rise.
"""
import random

import cocotb
from cocotb.triggers import Edge, FallingEdge, RisingEdge, Timer
from late_check import no_late_at_end

import test_hdq as T
from hdq_model import (T_B, T_BR, T_CYCD, T_CYCD_BQ2650X, T_CYCH, T_DW0, T_DW1, T_RSPS, HdqDevice, HdqHost,
                       now, ps)

RISE = 4  # us, "a few microseconds" (p. 6)


async def reply(d, n):
    """n bytes of the output FIFO, polled every 100 us."""
    end = now() + ps(40_000)
    while (await d.b.status())[3] & 7 < n:
        assert now() < end, f"no {n} bytes in 40 ms"
        await Timer(100, unit="us")
    return (await d.b.xfer([0x21] + [0] * n))[1:]


async def lows(bus, out):
    """Every low of the line: (fall, rise, 'test' or 'chip' by who pulled it first)."""
    while True:
        await FallingEdge(bus.line)
        t, who = now(), "test" if bus.pullers else "chip"
        await RisingEdge(bus.line)
        out.append((t, now(), who))


async def late_rise(d):
    """The line stays low RISE us longer than the chip pulls it."""
    dut = d.dut
    while True:
        await Edge(dut.uio_oe)
        if int(dut.uio_oe.value) & 1:
            d.bus.pull("capacitance", True)
        else:
            await Timer(RISE, unit="us")
            d.bus.pull("capacitance", False)


# The chip as host. ----------------------------------------------------------------------------

@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_hdq_ext_host_cross(dut):
    """Eight reads, the half of the 16 combinations of the ends of t(RSPS), t(DW1), t(DW0) and
    t(CYCD) (190 and 260 us) in which any three times take all their eight combinations.
    Passes when: every byte is right."""
    d = T.ChipDut(dut)
    await d.start()
    dev = HdqDevice(d.bus, T.registers())
    await d.start_host()
    for i in range(8):
        a, b, c = i & 1, i >> 1 & 1, i >> 2
        dev.t = dict(rsps=T_RSPS[a], dw1=T_DW1[b], dw0=T_DW0[c], cycd=(T_CYCD[0], T_CYCD_BQ2650X)[a ^ b ^ c])
        dev.regs[0x40 + i] = value = 0xB1 if i & 1 else 0x4E
        got = await d.read(0x40 + i)
        assert got == (T.OK, value), (dev.t, got, hex(value), dev.errors[:6])
    d.finish("ext host cross", dev)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_hdq_ext_host_queue(dut):
    """A read, a write, a read and a write put into the FIFO without waiting, with the slowest
    device (320, 145 and 260 us).
    Passes when: the four come in order, both replies are right, and the break after a response
    starts 260 us or more after the fall of its last bit."""
    d = T.ChipDut(dut)
    await d.start()
    regs = T.registers()
    dev = HdqDevice(d.bus, regs, rsps=T_RSPS[1], dw1=T_DW1[1], dw0=T_DW0[1], cycd=T_CYCD_BQ2650X)
    seen = []
    cocotb.start_soon(lows(d.bus, seen))
    await d.start_host()
    await d.b.send([0x26, 0x80 | 0x59, 0x3A, 0x59])
    await Timer(4, unit="ms")
    await d.b.send([0x80 | 0x1E, 0xC5])
    got = await reply(d, 4)
    end = now() + ps(20_000)
    while len(dev.writes) < 2 and now() < end:
        await Timer(100, unit="us")
    assert got == [T.OK, regs[0x26], T.OK, 0x3A], (got, dev.errors[:6])
    assert dev.reads == [0x26, 0x59] and dev.writes == [(0x59, 0x3A), (0x1E, 0xC5)], (dev.reads, dev.writes)
    rests = [(b[0] - a[0]) / 1e6 for a, b in zip(seen, seen[1:]) if (a[2], b[2]) == ("test", "chip")]
    assert len(rests) == 2 and min(rests) >= T_CYCD_BQ2650X, rests
    dut._log.info(f"HDQ ext host queue: last data fall to break {[round(r, 1) for r in rests]} us")
    d.finish("ext host queue", dev)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_hdq_ext_host_stops(dut):
    """The device stops after 7, 1, 6, 2, 5 and 4 data bits (0 and 3 are in test_hdq.py).
    Passes when: each is reported as 0x01, the next command is right each time, and the read at
    the end is answered."""
    d = T.ChipDut(dut)
    await d.start()
    dev = HdqDevice(d.bus, T.registers())
    await d.start_host()
    for bits in (7, 1, 6, 2, 5, 4):
        dev.answer = bits
        got = await d.read(0x26)
        assert got[0] == T.TIMEOUT, (bits, got, dev.errors[:6])
    dev.answer = 8
    got = await d.read(0x59)
    assert got == (T.OK, dev.regs[0x59]), (got, dev.errors[:6])
    assert dev.reads == [0x26] * 6 + [0x59] and not dev.writes, (dev.reads, dev.writes)
    d.finish("ext host stops", dev)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_hdq_ext_host_line_low(dut):
    """The line is held low from outside before a read, then from 150 us after the third data
    bit of another; each time it is freed and a read follows.
    Passes when: both are reported as 0x01 (the chip does not hang) and both reads after them
    are right."""
    d = T.ChipDut(dut)
    await d.start()
    dev = HdqDevice(d.bus, T.registers())
    await d.start_host()

    async def free_and_read():
        d.bus.pull("open line", False)
        await Timer(300, unit="us")
        dev.answer = 8
        got = await d.read(0x59)
        assert got == (T.OK, dev.regs[0x59]), (got, dev.errors[:6])

    d.bus.pull("open line", True)
    got = await d.read(0x26)
    assert got[0] == T.TIMEOUT, ("held low before the read", got)
    await free_and_read()

    async def open_line():
        n = 0
        while n < 3:
            await FallingEdge(d.bus.line)
            n += bool(d.bus.pullers)
        await Timer(150, unit="us")
        d.bus.pull("open line", True)
    dev.answer = 3
    task = cocotb.start_soon(open_line())
    got = await d.read(0x26)
    assert task.done(), "the line was not held low"
    assert got[0] == T.TIMEOUT, ("held low in the response", got)
    await free_and_read()
    d.finish("ext host line low", dev)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_hdq_ext_host_late_rise(dut):
    """The line rises 4 us after its release: the chip's lows get 4 us longer on the line, the
    device's are 54 and 149 us at the most.
    Passes when: the chip's bits are still inside Table 1 and the byte read is right."""
    d = T.ChipDut(dut)
    await d.start()
    cocotb.start_soon(late_rise(d))
    dev = HdqDevice(d.bus, T.registers(), dw1=T_DW1[1] + RISE, dw0=T_DW0[1] + RISE)
    dev.regs[0x2A] = 0x4E
    await d.start_host()
    await d.write(0x55, 0xB1)
    got = await d.read(0x2A)
    assert got == (T.OK, 0x4E), (got, dev.errors[:6])
    assert dev.writes == [(0x55, 0xB1)], dev.writes
    d.finish("ext host late rise", dev)


# The chip as device. --------------------------------------------------------------------------

@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_hdq_ext_device_no_break(dut):
    """Write, read, write, read after one break at the start, at the fastest bit rate.
    Passes when: the device takes each as a new communication."""
    d = T.ChipDut(dut)
    await d.start()
    regs = T.registers()
    await d.start_device(regs)
    host = HdqHost(d.bus, cych=T_CYCH, b=T_B, br=T_BR)
    await host.brk()
    for addr, value in ((0x26, 0xC5), (0x59, 0x3A)):
        await host.send(host.command(addr, True) + host.order(value))
        regs[addr] = value
        got = await host.read(addr, brk=False)
        assert got == (T.OK, value), (hex(addr), got, host.errors[:6])
    await T.finish_device(d, host, "ext device no break", regs)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_hdq_ext_device_break_bits(dut):
    """A write cut by a break of 190 us after each of 1 to 15 bits. The break starts at a drawn
    time between the end of the low and the end of the last bit.
    Passes when: nothing is stored and nothing answered, and the write and the read after the
    last break work."""
    d = T.ChipDut(dut)
    await d.start()
    regs = T.registers()
    await d.start_device(regs)
    host = HdqHost(d.bus, cych=T_CYCH, b=T_B, br=T_BR)
    rng = random.Random(408)
    bits = host.command(0x26, True) + host.order(regs[0x26] ^ 0xFF)
    await host.brk()
    for n in range(1, 16):
        await host.send(bits[:n])
        host.t_next = host.t_fall + ps(rng.uniform((host.hw1 if bits[n - 1] else host.hw0) + 2, T_CYCH - 1))
        await host.brk()
    await host.send(host.command(0x59, True) + host.order(0x3A))
    regs[0x59] = 0x3A
    got = await host.read(0x26)
    assert got == (T.OK, regs[0x26]), (got, hex(regs[0x26]), host.errors[:6])
    await T.finish_device(d, host, "ext device break bits", regs)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_hdq_ext_device_break_sweep(dut):
    """Reads cut by a break of 190 us that starts 1 to 219 us after the fall of the R/W bit, of
    a 1, of a 0 and of the last bit; the next command follows 40 us after each.
    Passes when: each break ends the response, the line is free at its end, and every command
    after one is answered."""
    d = T.ChipDut(dut)
    await d.start()
    regs = T.registers()
    regs[0x40] = 0xB1  # on the line: 1 0 0 0 1 1 0 1
    await d.start_device(regs)
    host = HdqHost(d.bus, cych=T_CYCH, b=T_B, br=T_BR)
    first = True
    for bit, starts in ((0, (125, 166, 168, 219)), (1, (38, 43, 100, 166, 168, 219)),
                        (2, (1, 60, 110, 114, 140, 165, 169, 200, 219)), (8, (60, 200))):
        for t in starts:
            await host.read_break(0x40, bit, t, brk=first)
            first = False
            assert not host.errors, (f"break {t} us after the fall of bit {bit}", host.errors[:6])
    got = await host.read(0x59, brk=False)
    assert got == (T.OK, regs[0x59]), (got, host.errors[:6])
    await T.finish_device(d, host, "ext device break sweep", regs)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_hdq_ext_device_long_gap(dut):
    """The line stays high for 12 ms inside a command, longer than the 16-bit timer of the hart
    counts at the unit of the firmware (10.5 ms).
    Passes when: the write is stored."""
    d = T.ChipDut(dut)
    await d.start()
    regs = T.registers()
    await d.start_device(regs)
    host = HdqHost(d.bus)
    await host.write(0x26, 0xC5, gaps={4: 12_000})
    regs[0x26] = 0xC5
    await T.finish_device(d, host, "ext device long gap", regs)


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_hdq_ext_device_late_rise(dut):
    """The line rises 4 us after the chip's release.
    Passes when: the chip does not take its own late rise for a break: the response is whole and
    inside Table 1."""
    d = T.ChipDut(dut)
    await d.start()
    cocotb.start_soon(late_rise(d))
    regs = T.registers()
    regs[0x2A] = 0xB1
    await d.start_device(regs)
    host = HdqHost(d.bus)
    got = await host.read(0x2A)
    assert got == (T.OK, 0xB1), (got, host.errors[:6])
    await T.finish_device(d, host, "ext device late rise", regs)

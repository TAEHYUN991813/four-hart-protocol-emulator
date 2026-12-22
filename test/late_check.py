# 시험이 끝날 때 STATUS 의 late flag 를 읽어 tick 기한을 놓친 twait 가 없었는지 확인하는 장식자
# SPDX-License-Identifier: Apache-2.0
"""@no_late_at_end under @cocotb.test(): after the test body has passed, one more STATUS
read of each core (host commands 0x03 STATUS and 0x05 STATUS2) on the host SPI pins, and
the test fails if byte 3 of either has a late bit (STATUS 0x08 hart 0, 0x80 hart 1; STATUS2
the same bits for harts 2 and 3 of core 1: a twait that came after its period had ended,
src/pe_core.v SYS_TWAIT). The read is done here on ui_in / uo_out and not through a bench object,
because the modules have six bench classes of their own; it keeps the other ui_in bits.

The chip clears the flags at a soft reset, so the read at the end covers the firmware that
ran last. For the firmware before it, Bench.run_program of test.py reads STATUS before the
soft reset that starts the next program, and Bench.status() keeps the late bits of every
read in late_seen; the decorator adds late_seen of every test.py Bench the test made.

Two other decorators stand in its place where the flag is set by design, each with a
comment that says why (the list is in docs/verification.md):
  @late_only_by_wait   the firmware lets the period timer run on while it waits for the
                       host or the other device; the flag is not read
  @late_on_purpose     the test drives the firmware past its period on purpose (a sweep
                       down to the first late setting, a test of the flag itself), or the
                       firmware's page says the flag carries another meaning there; the
                       flag is not read at the end, the test reads it where it matters
A test that is late on purpose in one part only can instead set b.late_seen = 0 after
that part and soft reset, and keep @no_late_at_end."""
import functools

from cocotb.triggers import ClockCycles, First, RisingEdge, Timer

import late_trace

HALF = 5  # clocks per host SCK half period, as SPI_HALF of test.py

benches = []  # the test.py Bench objects of the running test
# Async callables a test registers when it keeps a task of its own on the host SPI (a FIFO
# poller): each returns once that traffic has stopped, by taking the bench lock for good, so
# that the read below does not share the pins with it.
hold_host = []


async def read_late(dut):
    """The late bits of the four harts, read with CS_N, SCK and MOSI of ui_in (bits 1, 0,
    2): STATUS byte 3 & 0x88 (0x08 hart 0, 0x80 hart 1), and STATUS2 byte 3 & 0x88 in bits
    15 to 8 (0x0800 hart 2, 0x8000 hart 3)."""
    return await _read_status3(dut, 0x03) | (await _read_status3(dut, 0x05) << 8)


async def _read_status3(dut, command):
    ui = (int(dut.ui_in.value) | 2) & ~1

    async def put(value):
        dut.ui_in.value = value
        await ClockCycles(dut.clk, HALF)

    await put(ui)
    ui &= ~2
    await put(ui)
    rx = []
    for byte in (command, 0, 0, 0, 0):
        value = 0
        for bit in range(7, -1, -1):
            ui = (ui & ~4) | (4 if (byte >> bit) & 1 else 0)
            await put(ui)
            value = (value << 1) | (int(dut.uo_out.value) & 1)
            await put(ui | 1)
            await put(ui)
        rx.append(value)
    await put(ui | 2)
    return rx[4] & 0x88


def _checked(fn, by_wait):
    @functools.wraps(fn)
    async def run(dut, *args, **kwargs):
        del benches[:]
        del hold_host[:]
        tracer = late_trace.start(dut, fn.__name__)  # LATE_TRACE=1: which twait was late and why
        await fn(dut, *args, **kwargs)
        if tracer is not None:
            computed = tracer.stop()
            assert computed == 0 or by_wait != "wait", (
                f"{fn.__name__}: {computed} late twait(s) that no wait explains (LATE_TRACE lines above)")
        if by_wait:
            return
        edge = RisingEdge(dut.clk)
        if await First(edge, Timer(1, unit="us")) is not edge:
            return  # no clock: a test of a model alone, no firmware ran
        for hold in hold_host:
            await hold()
        now = await read_late(dut)
        before = 0
        for b in benches:
            before |= b.late_seen
        assert now == 0 and before == 0, (
            f"{fn.__name__}: late flag {now:#06x} at the end of the test, {before:#06x} in the STATUS "
            f"reads before it (0x08 hart 0, 0x80 hart 1, 0x0800 hart 2, 0x8000 hart 3; in the reads "
            f"before, 0x88 is the core the bench runs and 0x8800 the other one)")
    return run


def no_late_at_end(fn):
    """The test fails if a late flag is set at its end or was seen in a STATUS read."""
    return _checked(fn, None)


def late_only_by_wait(fn):
    """For a test whose firmware lets the period timer run on while it waits for the host
    (rxb or txb with the FIFO empty or full) or for the other device (waitp): the first
    twait after such a wait is late by design, so the flag says nothing there and is not
    read. With LATE_TRACE=1 (RTL only, test/late_trace.py) the test fails if a twait was
    late although the instructions between it and the timer's start, the waits left out,
    took longer than the period."""
    return _checked(fn, "wait")


def late_on_purpose(fn):
    """For a test that makes the firmware miss its period on purpose, or whose firmware
    uses the flag for something its page describes: the flag is not read at the end."""
    return _checked(fn, "purpose")

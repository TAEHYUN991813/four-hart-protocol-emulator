# 설정을 모두 다른 값으로 써 둔 뒤 리셋 핀을 한 번 더 내렸을 때 설정이 처음 값으로 돌아오는지 확인하는 시험
# SPDX-License-Identifier: Apache-2.0
"""A second reset (rst_n) after every setting was written: the settings have their reset values again.

The tests after power-on see a register without a reset value only as an unknown value in simulation.
Here the register would keep the value written before, so a missing reset shows as a wrong known value.
Pins and host link only. Written for mutants of the fifth campaign (v4) that no test had caught when it stopped.
Sources: docs/pblock.md "Register map" (column Reset), docs/architecture.md "Host SPI" (CAP_CFG), docs/capture.md.
Run: make COCOTB_TEST_MODULES=test_open_second_reset"""
import cocotb
from cocotb.triggers import ClockCycles
from late_check import no_late_at_end

from test import Bench, assemble
from test_capture_deep import CAP_ARM, CAP_CFG, CAP_R, CAP_STOP, FALL, RISE, Pins, cfg, read_deep, status
from test_core1 import load0, load1
from test_open_poweron import FILL, check_reads, halted2, reads


async def reset_again(b):
    b.dut.rst_n.value = 0
    await ClockCycles(b.dut.clk, 5)
    b.dut.rst_n.value = 1
    await ClockCycles(b.dut.clk, 5)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_capture_settings_after_a_second_reset(dut):
    """CAP_CFG with every field set, rst_n, then CAP_ARM without CAP_CFG: default mode, every pin, one-clock
    units, no trigger condition."""
    b = Bench(dut)
    await b.start()
    pins = Pins(b, 0x00)
    await pins.hold(5)
    await cfg(b, 0x5A, prescale=5, deep=1, pre=3, trigger=(0xC3, 0x81, RISE | FALL | 7))
    await reset_again(b)
    await b.xfer([CAP_ARM])
    for k in range(8):
        pins.set(1 << k)
        await pins.hold(6)
    await b.xfer([CAP_STOP])
    st = await status(b)
    assert (st["state"], st["count"], st["trig"], st["deep"], st["tpos"]) == (0, 8, 1, 0, 0), st
    r = (await b.xfer([CAP_R, 0] + [0] * 16))[2:]
    assert r == [x for k in range(8) for x in (1 << k, 5 if k else 0)], r


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_trigger_value_after_a_second_reset(dut):
    """The trigger value is 1 for pin 3, then rst_n. A CAP_CFG that ends after the trigger mask (its last bytes
    are optional) leaves the value at 0: with pin 3 high the capture waits, the fall of pin 3 is the trigger."""
    b = Bench(dut)
    await b.start()
    pins = Pins(b, 0x08)
    await pins.hold(5)
    await cfg(b, 0xFF, trigger=(0x08, 0x08, 0))
    await reset_again(b)
    await b.xfer([CAP_CFG, 0xFF, 0x10, 0x08])          # all pins, deep mode, trigger mask
    await b.xfer([CAP_ARM])
    for v in (0x09, 0x48, 0x0A):
        pins.set(v)
        await pins.hold(6)
    assert (await status(b))["trig"] == 0
    for v in (0x02, 0x03):
        pins.set(v)
        await pins.hold(6)
    await b.xfer([CAP_STOP])
    st = await status(b)
    got = await read_deep(b, st["tpos"], 2)
    assert st["trig"] == 1 and got == [(0x02, 0), (0x03, 5)], (got, st)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_protocol_block_registers_after_a_second_reset(dut):
    """Settings of all four pages are written on both cores, then rst_n and no soft reset: both units read
    their reset values."""
    b = Bench(dut)
    await b.start()
    for text in (FILL, "start:\n" + reads() + "        halt\n"):
        w, _ = assemble(text)
        await b.xfer([0x01, 0])
        await load0(b, w)
        await load1(b, w)
        await b.xfer([0x01, 0x09])                     # run harts 0 and 2, no soft reset
        await halted2(b)
        if text is FILL:
            await reset_again(b)
    await check_reads(b)

# 호스트 링크로 보이는 값과 명령(STATUS 의 PC 비트, 디버그 레지스터, 캡처 설정, dummy 바이트)을 하나씩 확인하는 시험
# SPDX-License-Identifier: Apache-2.0
"""One documented behaviour of the host link per test, short, pins and host link only.

Written for mutants of the fifth campaign (v4) that no test had caught when it stopped.
Sources of the expected values: docs/architecture.md "Host SPI", docs/debug.md, docs/capture.md.
Run: make COCOTB_TEST_MODULES=test_open_host"""
import cocotb
from cocotb.triggers import ClockCycles
from late_check import no_late_at_end

from test import Bench, assemble
from test_capture_deep import CAP_ARM, CAP_CFG, CAP_R, CAP_STOP, Pins, cfg, read_deep, status
from test_dbg import R_FLAGS, R_HIT, R_INJ_HART, R_INJ_HI, R_INJ_LO, dbg_r, dbg_w, fifo, inject, load_stopped, set_bp, state, word

CTRL, START1, FRAME_W, DATA_W, DATA_RD, CAP_RD, MBIST, MBIST_R = 0x01, 0x02, 0x40, 0x12, 0x18, 0x36, 0x48, 0x49


async def ready(dut):
    b = Bench(dut)
    await b.start()
    return b


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_pc_bits_in_status(dut):
    """STATUS and STATUS2 show the ten bits of each PC. An injected ljmp moves the PC of its hart
    only; an injected word that is not jmp or ljmp leaves the PC (docs/debug.md)."""
    b = await ready(dut)
    await b.xfer([CTRL, 4])
    want = [0, 0, 0, 0]
    for h, pc in ((0, 0x080), (1, 0x100), (2, 0x280), (3, 0x340), (0, 0x100), (1, 0x080), (0, 0x27F)):
        await inject(b, h, 0xF800 | pc)
        want[h] = pc
        assert (await state(b))["pc"] == want, f"hart {h} ljmp {pc:#x}: {want}"
    await inject(b, 0, word("ldi r5, 1"))
    assert (await state(b))["pc"] == want, "ldi moved a PC"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_flags_of_each_hart(dut):
    """Debug register 13 is {z3, c3, z2, c2, z1, c1, z0, c0}: one hart at a time gets C = 1, Z = 0
    (cmpi 0, 1), then C = 0, Z = 1 (cmpi 0, 0)."""
    b = await ready(dut)
    await b.xfer([CTRL, 4])
    for h in range(4):
        await inject(b, h, word("ldi r0, 0"))
    for h in range(4):
        await inject(b, h, word("cmpi r0, 1"))
        assert (await dbg_r(b, R_FLAGS))[0] == 1 << 2 * h, f"hart {h}: C"
        await inject(b, h, word("cmpi r0, 0"))
        assert (await dbg_r(b, R_FLAGS))[0] == 2 << 2 * h, f"hart {h}: Z"
        await inject(b, h, word("cmpi r0, 1"))
        await inject(b, h, word("ldi r0, 5"))
        await inject(b, h, word("cmpi r0, 1"))
        assert (await dbg_r(b, R_FLAGS))[0] == 0, f"hart {h}: neither"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_injection_registers(dut):
    """Registers 9 and 10 read back what was written; writing them does not arm an injection."""
    b = await ready(dut)
    await b.xfer([CTRL, 4])
    for hart, hi in ((2, 0xA5), (1, 0x5A), (3, 0x80), (0, 0x7F)):
        await dbg_w(b, R_INJ_HART, hart, hi)
        assert await dbg_r(b, R_INJ_HART, 3) == [hart, hi, 0], (hart, hex(hi))


HELD = """
start:  ldi r1, 0x55
        txb r1
        halt
hart1:  ldi r1, 0x66
        txb r1
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_breakpoint_on_the_first_word(dut):
    """A breakpoint on a hart's first word holds it, also when one CTRL byte asks for the soft
    reset and the run (docs/debug.md): no instruction runs, the PCs stay, register 12 shows the
    four stops and register 13 the flags. With the breakpoints off the programs run."""
    b = await ready(dut)
    words, labels = assemble(HELD)
    h1 = labels["hart1"]
    for core in (0, 1):
        await load_stopped(b, words=words, core=core, start=h1)
    for hart, pc in enumerate((0, h1, 0, h1)):
        await set_bp(b, hart, pc)
    await b.xfer([CTRL, 0x1F])
    await ClockCycles(dut.clk, 50)
    s = await state(b)
    assert s["pc"] == [0, h1, 0, h1] and s["halted"] == [0] * 4, s
    assert await dbg_r(b, R_HIT, 2) == [0x0F, 0], "stop bits, flags"
    assert await fifo(b, 0) == [] and await fifo(b, 1) == []
    await dbg_w(b, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    await ClockCycles(dut.clk, 50)
    assert sorted(await fifo(b, 0)) == [0x55, 0x66] and sorted(await fifo(b, 1)) == [0x55, 0x66]
    await dbg_w(b, R_HIT, 0x05)
    assert await dbg_r(b, R_HIT) == [0x0A], "a 1 clears its stop bit only"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_waiting_injection_is_dropped(dut):
    """While an SRAM self test runs an injection waits. A write of register 9 or 10 drops it, and
    so does a soft reset (docs/debug.md). A taken injection does not come back after a soft reset."""
    b = await ready(dut)
    await b.xfer([CTRL, 4])
    await inject(b, 0, word("ldi r1, 0x77"))
    txb = word("txb r1")
    await inject(b, 0, txb)
    assert await fifo(b) == [0x77]
    await b.xfer([CTRL, 4])
    await ClockCycles(dut.clk, 20)
    assert await dbg_r(b, R_INJ_LO) == [0] and await fifo(b) == [], "a taken injection ran again"

    async def idle():
        while (await b.xfer([MBIST_R, 0]))[1] & 0x80:
            await ClockCycles(dut.clk, 200)

    for how in ("register 9", "register 10", "soft reset", "nothing"):
        await b.xfer([MBIST, 2])                       # March C- on the capture SRAM
        await dbg_w(b, R_INJ_HART, 0, txb >> 8, txb & 0xFF)
        assert await dbg_r(b, R_INJ_LO) == [1], f"{how}: the injection did not wait"
        if how == "register 9":
            await dbg_w(b, R_INJ_HART, 0)
        elif how == "register 10":
            await dbg_w(b, R_INJ_HI, txb >> 8)
        elif how == "soft reset":
            await b.xfer([CTRL, 4])
        busy = (await b.xfer([MBIST_R, 0]))[1] >> 7
        assert busy, f"{how}: the self test ended too early for this check"
        assert await dbg_r(b, R_INJ_LO) == [int(how == "nothing")], how
        await idle()
        await ClockCycles(dut.clk, 20)
        assert await fifo(b) == ([0x77] if how == "nothing" else []), how


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_deep_capture_count_and_address(dut):
    """456 changes in deep mode: the ten bits of the count in STATUS and any entry by its nine
    address bits (docs/capture.md)."""
    b = await ready(dut)
    pins = Pins(b, 0x00)
    await cfg(b, 0xFF)
    await b.xfer([CAP_ARM])
    for i in range(456):
        pins.set((i + 1) & 0xFF)
        await pins.hold(4)
    await b.xfer([CAP_STOP])                           # before a filler entry (256 clocks)
    st = await status(b)
    assert (st["count"], st["count6"], st["trig"], st["deep"]) == (456, 456 & 63, 1, 1), st
    for at in (0, 65, 130, 254, 300, 454):
        want = [((at + k + 1) & 0xFF, 3 if at + k else 0) for k in range(2)]
        assert await read_deep(b, at, 2) == want, at


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_capture_prescale_and_pretrigger(dut):
    """Prescale 9 counts units of 512 clocks; pre-trigger 4 keeps the last 256 entries before the
    trigger, so the trigger index is 256 (docs/capture.md)."""
    b = await ready(dut)
    pins = Pins(b, 0x00)
    await cfg(b, 0xFF, prescale=9, deep=0)
    await b.xfer([CAP_ARM])
    for v in (1, 2, 3):
        pins.set(v)
        await pins.hold(5 * 512)
    r = (await b.xfer([CAP_R, 0] + [0] * 6))[2:]
    assert (await status(b))["count"] == 3 and r[0::2] == [1, 2, 3], r
    assert r[3] in (4, 5) and r[5] in (4, 5), f"five units between the changes: {r}"
    await cfg(b, 0xFF, pre=4, trigger=(0xFF, 0xEE, 0))
    await b.xfer([CAP_ARM])
    for i in range(300):
        pins.set(0x10 + (i & 1))
        await pins.hold(4)
    pins.set(0xEE)
    await pins.hold(4)
    await b.xfer([CAP_STOP])
    st = await status(b)
    assert (st["trig"], st["tpos"], st["count"]) == (1, 256, 257), st
    assert (await read_deep(b, 255, 2)) == [(0x11, 3), (0xEE, 3)]
    # A soft reset clears the trigger flag, its index and the count, as at power-on.
    await b.xfer([CTRL, 4])
    st = await status(b)
    assert (st["trig"], st["tpos"], st["count"]) == (0, 0, 0), st


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_capture_as_reset_leaves_it(dut):
    """CAP_ARM with no CAP_CFG since power-on: default mode, every pin, one-clock units, no
    trigger condition (the reset values in src/pe_hostif.v)."""
    b = await ready(dut)
    pins = Pins(b, 0x00)
    await pins.hold(5)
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
async def test_trigger_value_as_reset_leaves_it(dut):
    """The first CAP_CFG since power-on ends after the trigger mask (its last bytes are optional,
    docs/architecture.md, Host SPI): the trigger value is still 0. With pin 3 in the mask and high the
    capture waits, whatever the other pins do; the fall of pin 3 is the trigger."""
    b = await ready(dut)
    pins = Pins(b, 0x08)
    await pins.hold(5)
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
async def test_default_capture_word_by_word(dut):
    """An entry is shown at word w while frame buffer word w has not been written after it: a
    FRAME_W of word 18 ends the view of word 18 only, one of word 34 or 48 of none."""
    b = await ready(dut)
    pins = Pins(b, 0x00)
    await cfg(b, 0xFF, deep=0)
    await b.xfer([CAP_ARM])
    for i in range(32):                                # the capture stops after 32 entries
        pins.set(0x40 + i)
        await pins.hold(4)
    assert (await status(b))["state"] == 0
    for w in (18, 34, 48):
        await b.xfer([FRAME_W, w, 0xC0 | w, 0x3C])
    for w in (2, 16, 17, 18, 19, 31, 34, 48):
        got = (await b.xfer([CAP_R, w, 0, 0]))[2:]
        want = [0xC0 | w, 0x3C] if w in (18, 34, 48) else [0x40 + w, 3]
        assert got == want, f"word {w}: {got}, not {want}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_dummy_bytes_and_start_address(dut):
    """DATA_RD and CAP_RD answer 0x00 to their dummy byte, then the data. A soft reset with no
    START1 or START3 since power-on starts every hart at 0."""
    b = await ready(dut)
    await b.xfer([CTRL, 4])
    assert (await state(b))["pc"] == [0, 0, 0, 0]
    await b.xfer([DATA_W, 0x10, 0xE1, 0xE2, 0xE3])
    await b.xfer([FRAME_W, 5, 0xD1, 0xD2, 0xD3, 0xD4])
    assert (await b.xfer([DATA_RD, 0x10, 0, 0, 0, 0]))[1:] == [0, 0, 0xE1, 0xE2, 0xE3]
    assert (await b.xfer([CAP_RD, 5, 0, 0, 0, 0, 0]))[1:] == [0, 0, 0xD1, 0xD2, 0xD3, 0xD4]

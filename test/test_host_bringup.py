# TT demo board 용 host 라이브러리의 bring-up 스크립트를 RTL 에 그대로 가해 통과하는지, 결함을 넣으면 해당 단계가 FAIL 하는지 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""The host library of host/pehost against the RTL.

The library's blocking code (Chip, Bringup) runs unchanged; its pin layer is
host_cocotb.CocotbPins, so the DUT gets the same pin sequence the demo board's RP2 would
produce, with the protocol lines pulled down as on that board. Nothing reads the RTL
hierarchy.

  test_bringup_all             every step of the first-day sequence passes
  test_trace_replay            a recorded pin sequence replays to the same reads on the
                               RTL and on the CPython model of pins_mock.py
  test_host_interface_notes    two properties of the host link that a host must know
  test_control_pin_faults      a stuck pin makes the step that owns the pin fail
  test_control_firmware_faults a wrong firmware word makes its self check fail
  test_control_no_pullups      without the pull-ups the I2C step fails
  test_two_cores_1024_words    the steps id, progmem (1024 words of both program SRAMs)
                               and core1 (an image above word 511 loaded on core 1 with
                               PROG_W1, START3 and run bits 3 and 4, read with FIFO_R1 and
                               STATUS2, then on core 0 with START1) pass on their own

HOST_TRACE=<file> writes the recorded pin sequence of test_trace_replay, one operation
per line (name, arguments, value read). BRINGUP_STEPS=id,progmem limits test_bringup_all to those steps (test/controls_host.sh
uses it to run one step against a weakened copy of the RTL).
"""
import os

import cocotb
from late_check import no_late_at_end

from host_cocotb import CocotbPins, in_thread
from pehost.bringup import FAIL, PASS, SKIP, STEPS, Bringup
from pehost.chip import Chip, patch_image
from pehost.images import IMAGES
from pehost.pins import FaultPins, TracePins, replay
from pehost.pins_mock import MockPins


def bringup(dut, pins, steps, images=None):
    lines = []

    def out(line):
        lines.append(line)
        dut._log.info("BRINGUP " + line)

    pins.clock(50_000_000)
    b = Bringup(Chip(pins), images=images, out=out)
    b.run(steps)
    return b


def statuses(b):
    return {name: status for name, status, _, _ in b.results}


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_bringup_all(dut):
    steps = tuple(s for s in os.environ.get("BRINGUP_STEPS", "").split(",") if s) or STEPS
    pins = CocotbPins(dut)
    b = await in_thread(bringup, dut, pins, steps)
    dut._log.info(f"BRINGUP pin operations: {pins.ops}")
    got = statuses(b)
    want = {s: (SKIP if s == "board" else PASS) for s in steps}
    assert got == want, {s: got[s] for s in got if got[s] != want[s]}


async def record(dut, rtl, steps):
    trace = TracePins(rtl)
    b = await in_thread(bringup, dut, trace, steps)
    assert all(s == PASS for s in statuses(b).values()), statuses(b)
    reads = sum(1 for name, _, _ in trace.log if name in ("uo", "uio"))
    dut._log.info(f"REPLAY recorded {len(trace.log)} operations, {reads} reads for {steps}")
    return trace.log, reads


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_trace_replay(dut):
    """Record the pin operations of some steps on the RTL, then apply the recorded
    sequence again to the RTL (it starts with the hard reset of step id) and to the
    CPython model: every uo and uio read must come out the same.

    The model does not keep the RTL's clock-exact phase between the host and the two
    harts. So the sequence replayed on it leaves out step ctrl, where both harts push a
    byte in adjacent clocks and their order depends on that phase, and a MISO sample is
    compared in bit 0 only (uo[1], data ready, may rise a few clocks apart)."""
    rtl = CocotbPins(dut)
    log, reads = await record(dut, rtl, ("id", "ctrl"))
    again = await in_thread(replay, log, rtl)
    assert again == [], f"RTL replay differs at operations {again[:10]}"

    log, reads = await record(dut, rtl, ("id", "fifo", "gpio", "uio_out", "uio_in"))
    assert reads > 2000
    if os.environ.get("HOST_TRACE"):
        with open(os.environ["HOST_TRACE"], "w", encoding="utf8") as f:
            for name, args, result in log:
                f.write("%s %s %s\n" % (name, " ".join(str(int(a)) for a in args),
                                        "" if result is None else int(result)))
    again = await in_thread(replay, log, rtl)
    assert again == [], f"RTL replay differs at operations {again[:10]}"
    mock = TracePins(MockPins())
    replay(log, mock)
    # A uo read just before an SCK rise is the MISO sample of Chip.xfer(): bit 0 is what
    # the library uses there. Any other uo read (data ready, gpo, idle level) and every
    # uio read is compared whole.
    model, edge = [], 0
    for i, (name, _, value) in enumerate(log):
        if name not in ("uo", "uio") or mock.log[i][2] == value:
            continue
        sample = name == "uo" and log[i + 1][0] == "ui" and log[i + 1][1][0] & 1
        if sample and not (mock.log[i][2] ^ value) & 1:
            edge += 1  # data ready or gpo changing between two MISO samples
        else:
            model.append(i)
    for i in model[:3]:
        dut._log.info(f"REPLAY model differs at operation {i}: RTL {log[i]}, model {mock.log[i]}")
    assert model == [], f"model differs from the RTL at {len(model)} operations, first {model[:10]}"
    dut._log.info(f"REPLAY RTL and model agree on {reads} reads; in {edge} MISO samples another uo bit "
                  f"(data ready, gpo) was at a different point of its edge")


class LateSampleChip(Chip):
    """A host that reads MISO after it has raised SCK and waited, instead of before."""

    def xfer(self, data):
        p = self.p
        ui = self._ui & 0xF8
        p.ui(ui)
        rx = []
        for byte in data:
            value = 0
            for bit in range(7, -1, -1):
                ui = (ui & ~4) | (4 if (byte >> bit) & 1 else 0)
                p.ui(ui)
                p.ui(ui | 1)
                p.wait(10)
                value = (value << 1) | (p.uo() & 1)
                p.ui(ui)
            rx.append(value)
        self._ui = (ui & ~4) | 2
        p.ui(self._ui)
        return rx


def interface_notes(dut, pins):
    """Behaviour of the host link that docs/bringup.md states and the other documents do
    not; returns what was seen."""
    pins.clock(50_000_000)
    c = Chip(pins)
    c.hard_reset()
    words = [0x0080, 0x0080, 0x0080, 0x0080]
    c.prog_write(words)
    early = c.prog_read(4)
    late = LateSampleChip(pins).prog_read(4)
    # a write and a read of the program memory while a hart runs
    echo = [0xB000, 0xB001, 0x5000]          # rxb r0; txb r0; jmp 0
    c.load(echo, harts=1)
    c.prog_write([0x1234, 0x5678, 0x9ABC])
    running = c.prog_read(3)
    c.stop()
    stopped = c.prog_read(3)
    c.soft_reset()
    return words, early, late, echo, running, stopped


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_host_interface_notes(dut):
    """1. MISO must be read before SCK rises: the chip loads the next byte into its shift
    register a few clocks after the 8th rise, so a host that reads after the rise gets the
    next byte's first bit in place of each byte's last bit.
    2. PROG_W while a hart runs is dropped without a sign, and PROG_R while a hart runs
    does not return the program."""
    words, early, late, echo, running, stopped = await in_thread(interface_notes, dut, CocotbPins(dut))
    dut._log.info(f"NOTES PROG_R sampled before the rise {[hex(w) for w in early]}, "
                  f"10 clocks after the rise {[hex(w) for w in late]}")
    assert early == words
    assert late[:3] == [0x0180] * 3, late   # 00 80 00 80: the last bit of 00 reads the 1 of 80
    dut._log.info(f"NOTES with hart 0 running: PROG_R gave {[hex(w) for w in running]}; "
                  f"after CTRL 0 the memory holds {[hex(w) for w in stopped]}")
    assert stopped == echo, "a PROG_W while a hart runs must not change the program"
    assert running != [0x1234, 0x5678, 0x9ABC]


PIN_FAULTS = (
    ("miso_stuck_low", dict(stuck_uo=(0x01, 0x00)), "id"),
    ("miso_stuck_high", dict(stuck_uo=(0x01, 0x01)), "id"),
    ("sck_stuck_low", dict(stuck_ui=(0x01, 0x00)), "id"),
    ("mosi_stuck_high", dict(stuck_ui=(0x04, 0x04)), "id"),
    ("ready_pin_stuck_low", dict(stuck_uo=(0x02, 0x00)), "fifo"),
    ("gpi2_stuck_high", dict(stuck_ui=(0x20, 0x20)), "gpio"),
    ("gpo5_stuck_low", dict(stuck_uo=(0x80, 0x00)), "gpio"),
    ("uio3_host_reads_low", dict(stuck_uio=(0x08, 0x00)), "uio_out"),
)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_control_pin_faults(dut):
    """Each stuck pin: the step that uses the pin fails, and a step before it that does
    not use the pin still passes."""
    for name, fault, step in PIN_FAULTS:
        steps = ("id",) if step == "id" else ("id", step)
        b = await in_thread(bringup, dut, FaultPins(CocotbPins(dut), **fault), steps)
        got = statuses(b)
        dut._log.info(f"CONTROL {name}: {got}")
        assert got[step] == FAIL, f"{name}: step {step} did not fail"
        assert step == "id" or got["id"] == PASS, f"{name}: step id failed too"


FW_FAULTS = (
    # uart.pe word 2 is `tset BIT` (50 ticks): 51 ticks per bit
    ("uart_bit_time_51", ("uart_loop", 2, 0x9033), "uart"),
    # uart.pe: the first `twait` of the bit loop (word 5) made a nop: the start bit is short
    ("uart_short_start_bit", ("uart_loop", 5, 0x0000), "uart"),
    # spi_master.pe word 8 is `tset HALF` (10 ticks): 11
    ("spi_half_11", ("spi_loop", 8, 0x900B), "spi"),
    # bu_count.pe word 5 is `addi r0, STEP`: step 2 instead of 1
    ("count_step_2", ("count_up", 5, 0x2002), "capture"),
    ("count_step_2_deep", ("count_up", 5, 0x2002), "capmem"),
)


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_control_firmware_faults(dut):
    for name, (image, word, value), step in FW_FAULTS:
        b = await in_thread(bringup, dut, CocotbPins(dut), ("id", step),
                            patch_image(IMAGES, image, word, value))
        got = statuses(b)
        dut._log.info(f"CONTROL {name}: {got}")
        assert got == {"id": PASS, step: FAIL}, f"{name}: {got}"


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_control_no_pullups(dut):
    """The demo board pulls the protocol lines down. With the pull-up request ignored the
    I2C step fails; the steps that drive push-pull do not need pull-ups and pass."""
    steps = ("id", "uart", "i2c")
    b = await in_thread(bringup, dut, CocotbPins(dut, pullups_work=False), steps)
    got = statuses(b)
    dut._log.info(f"CONTROL no_pullups: {got}")
    assert got == {"id": PASS, "uart": PASS, "i2c": FAIL}, got
    hint = [r[3] for r in b.results if r[0] == "i2c"][0]
    assert "pull-ups" in hint, hint


@cocotb.test(timeout_time=150, timeout_unit="ms")
@no_late_at_end
async def test_two_cores_1024_words(dut):
    """The library's two-core path on the RTL (also part of test_bringup_all): program
    memory of 1024 words on both cores, and core 1 loaded and run through its own commands."""
    pins = CocotbPins(dut)
    steps = ("id", "progmem", "core1")
    b = await in_thread(bringup, dut, pins, steps)
    got = statuses(b)
    assert got == {s: PASS for s in steps}, {s: got[s] for s in got if got[s] != PASS}

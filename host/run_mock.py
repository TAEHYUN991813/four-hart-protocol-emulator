#!/usr/bin/env python3
# PC 에서 모의 핀 계층으로 bring-up 전체와 결함 대조군을 돌려 보는 스크립트
# SPDX-License-Identifier: Apache-2.0
"""Usage: run_mock.py [--controls] [step ...]

Runs the bring-up sequence of pehost/bringup.py on the CPython model of the chip
(pehost/pins_mock.py). --controls then repeats it with one fault at a time and checks
that the step named for the fault fails. Exit status 0 when the clean run passes and
every control is caught.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pehost.bringup import Bringup, STEPS  # noqa: E402
from pehost.chip import Chip, patch_image  # noqa: E402
from pehost.images import IMAGES  # noqa: E402
from pehost.pins import FaultPins, TracePins  # noqa: E402
from pehost.pins_mock import ChipModel, MockPins  # noqa: E402


def broken_image(name, word, value):
    return patch_image(IMAGES, name, word, value)


def stuck_prog(and_mask, or_mask):
    chip = ChipModel()
    chip.prog_stuck = (and_mask, or_mask)
    return chip


# name, MockPins arguments, images, the steps that must fail (the first one listed is the
# earliest that sees the fault; "rest" = every later step is skipped or fails too)
CONTROLS = (
    ("miso_stuck_low", dict(stuck_uo=(0x01, 0x00)), None, ("id",)),
    ("miso_stuck_high", dict(stuck_uo=(0x01, 0x01)), None, ("id",)),
    ("sck_stuck_low", dict(stuck_ui=(0x01, 0x00)), None, ("id",)),
    ("ready_pin_stuck_low", dict(stuck_uo=(0x02, 0x00)), None, ("fifo",)),
    ("gpi2_stuck_high", dict(stuck_ui=(0x20, 0x20)), None, ("gpio",)),
    ("gpo5_stuck_low", dict(stuck_uo=(0x80, 0x00)), None, ("gpio",)),
    ("uio3_host_reads_low", dict(stuck_uio=(0x08, 0x00)), None, ("uio_out",)),
    ("prog_bit9_stuck_low", dict(chip=lambda: stuck_prog(0xFDFF, 0)), None, ("progmem",)),
    ("uart_bit_time_51", dict(), lambda: broken_image("uart_loop", 2, 0x9033), ("uart",)),
    ("spi_half_11", dict(), lambda: broken_image("spi_loop", 8, 0x900B), ("spi",)),
    ("count_step_2", dict(), lambda: broken_image("count_up", 5, 0x2002), ("capture", "capmem")),
    # word 682 of ctrl_far, ldi r0, 0xA5 of its second hart: a4 instead (hart 3 on core 1)
    ("core1_hart3_byte_a4", dict(), lambda: broken_image("ctrl_far", 682, 0x10A4), ("core1",)),
)


def run(steps, out=print, images=None, chip=None, **faults):
    mock = MockPins(chip() if chip else None)
    pins = TracePins(FaultPins(mock, **faults) if faults else mock, limit=1)
    pins.clock(50000000)
    b = Bringup(Chip(pins), images=images, out=out)
    ok = b.run(steps)
    return ok, b, mock, pins


def main():
    args = sys.argv[1:]
    controls = "--controls" in args
    steps = [a for a in args if not a.startswith("--")] or STEPS
    ok, b, mock, pins = run(steps)
    print("pin operations: %d, model clocks: %d" % (pins.count, mock.clocks))
    bad = 0 if ok else 1
    if controls:
        for name, pin_args, images, must_fail in CONTROLS:
            lines = []
            _, b, _, _ = run(STEPS, out=lines.append, images=images() if images else None, **pin_args)
            failed = b.failed()
            caught = all(s in failed for s in must_fail)
            print("CONTROL %-22s %s (FAIL in: %s)" % (name, "caught" if caught else "SURVIVED",
                                                    " ".join(failed) or "none"))
            for line in lines:
                if line.startswith("[FAIL]") and line.split()[1] in must_fail:
                    print("    " + line)
            bad += 0 if caught else 1
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()

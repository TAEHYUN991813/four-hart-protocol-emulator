# NUCLEO-G474RE 의 MicroPython 에서 FPGA(ZCU104 J55)에 올린 칩에 대해 첫날 bring-up 을 실행하는 스크립트
# SPDX-License-Identifier: Apache-2.0
"""On a NUCLEO-G474RE wired to the FPGA build (copy host/pehost and this file to the
board's file system; pins_ttboard.py and pins_mock.py are not needed there):

    >>> import main_stm32
    >>> main_stm32.run()               # the nine wires on J55
    >>> main_stm32.run(uio=True)       # with A0..A5, D11, D12 on J87 as well

Runs the sequence of pehost/bringup.py once; the project clock is the FPGA's 50 MHz. The
checks of lines that have no wire are reported as skipped. docs/bringup.md has the
wiring, the steps and what a FAIL means.

Not run on hardware: see docs/bringup.md.
"""
from pehost.bringup import Bringup
from pehost.chip import Chip
from pehost.pins_stm32 import FPGA_HZ, STM32Pins


def run(steps=None, uio=False, hz=FPGA_HZ, i2c_ticks=250):
    pins = STM32Pins(uio=uio, hz=hz)
    pins.clock(hz)
    ok = Bringup(Chip(pins), i2c_ticks=i2c_ticks).run(steps)
    print("bring-up %s" % ("PASS" if ok else "FAIL"))
    return ok


def chip(uio=False, hz=FPGA_HZ):
    """A Chip for the REPL: reset done."""
    pins = STM32Pins(uio=uio, hz=hz)
    pins.clock(hz)
    c = Chip(pins)
    c.hard_reset()
    return c

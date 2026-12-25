# TT demo board 의 MicroPython 에서 첫날 bring-up 을 낮은 clock 과 50 MHz 로 차례로 실행하는 스크립트
# SPDX-License-Identifier: Apache-2.0
"""On the demo board (copy host/pehost and this file to the board's file system):

    >>> import main_bringup
    >>> main_bringup.run()

Runs the sequence of pehost/bringup.py twice: at 10 MHz, where the board's wiring has the
most margin, then at the design's 50 MHz. Every check counts in project clocks, so the
same results are expected at both. docs/bringup.md has the steps and what a FAIL means.

Not run on hardware: see docs/bringup.md.
"""
from pehost.bringup import Bringup
from pehost.chip import Chip
from pehost.pins_ttboard import PROJECT, TTPins


def run(clocks=(10000000, 50000000), steps=None, project=PROJECT, i2c_ticks=250):
    pins = TTPins(project)
    ok = True
    for hz in clocks:
        print("== project clock %d Hz ==" % hz)
        pins.clock(hz)
        ok = Bringup(Chip(pins), i2c_ticks=i2c_ticks).run(steps) and ok
    print("bring-up %s" % ("PASS" if ok else "FAIL"))
    return ok


def chip(hz=50000000, project=PROJECT):
    """A Chip for the REPL: clock running, reset done."""
    pins = TTPins(project)
    pins.clock(hz)
    c = Chip(pins)
    c.hard_reset()
    return c

# Tiny Tapeout demo board(RP2040/RP2350, MicroPython, ttboard SDK) 위에서 칩 핀을 움직이는 핀 계층
# SPDX-License-Identifier: Apache-2.0
"""Pin layer for the Tiny Tapeout demo board, on the board's MicroPython with the Tiny
Tapeout SDK (the `ttboard` module, github.com/TinyTapeout/tt-micropython-firmware).

NOT RUN ON HARDWARE. No chip and no demo board were available when this was written.
Every SDK call below was checked against the SDK's README and source on GitHub (branch
main, read 2026-11-12); what that reading could and could not settle is listed in
docs/bringup.md. The calls used:

    DemoBoard.get()                          ttboard/demoboard.py
    tt.shuttle.<project>.enable()            README, ttboard/project_design.py
    tt.mode = RPMode.ASIC_RP_CONTROL         README, ttboard/mode.py
    tt.clock_project_PWM(hz)                 ttboard/demoboard.py
    tt.clock_project_stop()
    tt.reset_project(True / False)
    platform.write_ui_in_byte(v)             README "fast I/O", ttboard/util/platform/
    platform.read_ui_in_byte()
    platform.read_uo_out_byte()
    platform.read_uio_byte()
    platform.write_uio_byte(v)
    platform.write_uio_outputenable(mask)
    tt.pins.uioN.pull = Pins.PULL_UP         ttboard/pins/standard.py (StandardPin.pull)

The same class is exercised on a PC against a stand-in for these calls
(host/test_pehost.py), which checks this file's own logic, not the SDK.
"""
import time

import ttboard.util.platform as platform
from ttboard.demoboard import DemoBoard
from ttboard.mode import RPMode
from ttboard.pins.pins import Pins as BoardPins

from .pins import Pins

PROJECT = "tt_um_taehyun9999_protocol_emulator"


class TTPins(Pins):
    def __init__(self, project=PROJECT, tt=None, enable=True):
        """project: the attribute of tt.shuttle that selects this design (its top module
        name on the shuttle; an assumption until the shuttle's project list exists).
        enable=False leaves the mux as it is."""
        self.tt = tt or DemoBoard.get()
        if enable:
            getattr(self.tt.shuttle, project).enable()
        # ui_in become outputs of the RP2, uo_out and uio stay inputs. The SDK leaves a
        # ui pin as an input when it reads high at this moment (an input DIP switch that
        # is on); selfcheck() finds that.
        self.tt.mode = RPMode.ASIC_RP_CONTROL
        platform.write_uio_outputenable(0)
        platform.write_ui_in_byte(0x02)  # CS_N high before the first clock
        self.hz = 0
        self._gap_us = 0

    def selfcheck(self):
        """Drive patterns on ui[7:0] with CS_N high and read the pins back."""
        bad = 0
        for v in (0x02, 0xFE, 0xAA, 0x56, 0x02):
            platform.write_ui_in_byte(v)
            time.sleep_us(50)
            bad |= platform.read_ui_in_byte() ^ v
        if not bad:
            return []
        return ["ui pins that do not follow the RP2: %s"
                % ",".join("ui[%d]" % i for i in range(8) if (bad >> i) & 1)]

    def clock(self, hz):
        if hz:
            self.tt.clock_project_PWM(hz)
            # MIN_CLOCKS project clocks in microseconds; nothing to add above 5 MHz,
            # where one MicroPython call already takes longer.
            us = self.MIN_CLOCKS * 1000000 // int(hz)
            self._gap_us = us + 1 if us else 0
        else:
            self.tt.clock_project_stop()
        self.hz = hz

    def reset(self, active):
        self.tt.reset_project(bool(active))

    def ui(self, value):
        platform.write_ui_in_byte(value)
        if self._gap_us:
            time.sleep_us(self._gap_us)

    def uo(self):
        return platform.read_uo_out_byte()

    def uio(self):
        return platform.read_uio_byte()

    def uio_drive(self, oe, value):
        if oe:
            platform.write_uio_byte(value)
        platform.write_uio_outputenable(oe)

    def pullups(self, mask):
        """Internal pull-ups of the RP2 on the lines in mask, the SDK's default pull-down
        on the others. About 50 to 80 kOhm: enough for the slow I2C step, not for
        Fast-mode edges."""
        for i in range(8):
            pin = getattr(self.tt.pins, "uio%d" % i)
            pin.pull = BoardPins.PULL_UP if (mask >> i) & 1 else BoardPins.PULL_DOWN
        return True

    def wait(self, clocks):
        if self.hz:
            time.sleep_us(clocks * 1000000 // int(self.hz) + 1)

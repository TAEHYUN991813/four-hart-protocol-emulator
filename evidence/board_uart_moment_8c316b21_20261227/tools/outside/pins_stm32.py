# NUCLEO-G474RE(MicroPython stm32 포트)의 Arduino 헤더 핀으로 FPGA(ZCU104 J55, J87)에 올린 칩의 host 핀을 움직이는 핀 계층
# SPDX-License-Identifier: Apache-2.0
"""Pin layer for a NUCLEO-G474RE running MicroPython (stm32 port), wired to the FPGA build
of the chip (fpga/zcu104/zcu104_pe_ext_top.v).

NOT RUN ON HARDWARE. Written before the board was wired; checked on a PC against a
stand-in for the `machine` module (host/test_pehost.py), which checks this file's logic,
not MicroPython. The MicroPython calls used and where each was read are in
docs/bringup.md.

Wiring (Arduino header name = STM32 pin -> chip pin -> ZCU104):

    D2  PA10  out  SCK         ui[0]   J55-1
    D4  PB5   out  CS_N        ui[1]   J55-3
    D5  PB4   out  MOSI        ui[2]   J55-5
    D6  PB10  in   MISO        uo[0]   J55-7
    D7  PA8   out  RST_N               J55-2
    D8  PA9   in   data ready  uo[1]   J55-4
    D9  PC7   out  gpi0        ui[3]   J55-6
    D10 PB6   in   gpo0        uo[2]   J55-8
    GND                                J55-9

    optional, STM32Pins(uio=True):
    A0 A1 A2 A3 A4 A5 D11 D12 = PA0 PA1 PA4 PB0 PC1 PC0 PA7 PA6
                              = P0..P7 (uio[0..7]) = J87 pin 1 3 5 7 2 4 6 8

Lines without a wire:
  gpi1..4 (ui[7:4])   the FPGA ties them low; set_gpi() bits 1 to 4 go nowhere
  gpo1..5 (uo[7:3])   not readable; uo() returns 0 in those bits
  P0..P7 (uio)        unless uio=True: uio() returns 0, uio_drive() and pullups() do nothing
UI_MASK, UO_MASK and UIO_MASK tell bringup.py, which then reports the checks of those
lines as skipped instead of failed.

The project clock is the FPGA's 50 MHz. This board does not make it: clock() changes no
pin and returns False.
"""
import time

from machine import Pin

from .pins import Pins

# board pin names of ports/stm32/boards/NUCLEO_G474RE/pins.csv
SCK, CS_N, MOSI, GPI0 = "D2", "D4", "D5", "D9"
MISO, READY, GPO0 = "D6", "D8", "D10"
RST_N = "D7"
UIO = ("A0", "A1", "A2", "A3", "A4", "A5", "D11", "D12")

FPGA_HZ = 50000000


def _output(name, level):
    """A push-pull output that starts at `level`: the level is put in the output register
    while the pin is still an input, so the line does not see the other level first."""
    pin = Pin(name, Pin.IN)
    pin.value(level)
    pin.init(Pin.OUT)
    return pin


class STM32Pins(Pins):
    UI_MASK = 0x0F   # SCK, CS_N, MOSI, gpi0
    UO_MASK = 0x07   # MISO, data ready, gpo0
    UIO_MASK = 0x00  # 0xFF with uio=True

    SELFCHECK_PASS = "SCK, CS_N, MOSI, gpi0 and RST_N follow the Nucleo's outputs"
    SELFCHECK_HINT = ("a host output that does not reach its level: the wire is on an FPGA "
                      "output (J55-7, J55-4, J55-8) or shorted to a neighbour or to GND")

    def __init__(self, uio=False, hz=FPGA_HZ, out=print):
        """uio=True: the eight protocol lines are wired too (A0..A5, D11, D12 to J87).
        hz: the FPGA's project clock, for wait() and the spacing of ui() writes."""
        self.out = out
        self.hz = int(hz)
        self._gap_us = 0
        self._set_hz(self.hz)
        # CS_N and RST_N first, high: the link is idle and the chip out of reset before
        # SCK and MOSI become outputs.
        self._cs = _output(CS_N, 1).value
        self._rst = _output(RST_N, 1).value
        self._sck = _output(SCK, 0).value
        self._mosi = _output(MOSI, 0).value
        self._gpi0 = _output(GPI0, 0).value
        self._miso = Pin(MISO, Pin.IN).value
        self._ready = Pin(READY, Pin.IN).value
        self._gpo0 = Pin(GPO0, Pin.IN).value
        self._ui = 0x02
        self._uio = ()
        self._oe = self._pulled = 0
        if uio:
            self.UIO_MASK = 0xFF
            self._uio = tuple(Pin(name, Pin.IN) for name in UIO)
        self._clock_told = False
        out("STM32Pins: wired ui[3:0] (SCK, CS_N, MOSI, gpi0), uo[2:0] (MISO, data ready, gpo0), RST_N%s"
            % (", P0..P7" if uio else ""))
        out("STM32Pins: not wired ui[7:4] (gpi1..4), uo[7:3] (gpo1..5)%s"
            % ("" if uio else ", P0..P7 (STM32Pins(uio=True) when they are)"))

    def _set_hz(self, hz):
        # MIN_CLOCKS project clocks in microseconds; 0 at 50 MHz, where one MicroPython
        # call already takes longer than 100 ns.
        us = self.MIN_CLOCKS * 1000000 // hz
        self._gap_us = us + 1 if us else 0

    def selfcheck(self):
        """Drive MOSI and gpi0 both ways with CS_N high and SCK low and read every host
        output back at its own pin (the stm32 port reads the pin's input register)."""
        bad = []
        for v in (0x02, 0x0E, 0x0A, 0x06, 0x02):
            self.ui(v)
            time.sleep_us(50)
            got = ((1 if self._sck() else 0) | (2 if self._cs() else 0)
                   | (4 if self._mosi() else 0) | (8 if self._gpi0() else 0))
            for i in range(4):
                if (got ^ v) >> i & 1 and "ui[%d]" % i not in bad:
                    bad.append("ui[%d]" % i)
        if not self._rst():
            bad.append("RST_N")
        if not bad:
            return []
        return ["host outputs that do not read back the level driven: %s (ui[0] SCK D2, ui[1] CS_N D4, "
                "ui[2] MOSI D5, ui[3] gpi0 D9, RST_N D7)" % ",".join(bad)]

    def clock(self, hz):
        """Nothing to do: the FPGA makes the clock. Returns False (not made here); hz other
        than 0 is taken as the FPGA's clock frequency, for wait()."""
        if hz:
            self.hz = int(hz)
            self._set_hz(self.hz)
        if not self._clock_told:
            self._clock_told = True
            self.out("STM32Pins: clock() does nothing, the project clock comes from the FPGA "
                     "(taken as %d Hz for wait times)" % self.hz)
        return False

    def reset(self, active):
        self._rst(0 if active else 1)

    def ui(self, value):
        value &= self.UI_MASK
        diff = value ^ self._ui
        if diff:
            # SCK falls before, and rises after, any other line changes in the same call.
            if diff & 1 and not value & 1:
                self._sck(0)
            if diff & 4:
                self._mosi(value & 4)
            if diff & 8:
                self._gpi0(value & 8)
            if diff & 2:
                self._cs(value & 2)
            if diff & 1 and value & 1:
                self._sck(1)
            self._ui = value
        if self._gap_us:
            time.sleep_us(self._gap_us)

    def uo(self):
        return self._miso() | (self._ready() << 1) | (self._gpo0() << 2)

    def uio(self):
        v = 0
        i = 0
        for pin in self._uio:
            v |= pin.value() << i
            i += 1
        return v

    def _release(self, i):
        self._uio[i].init(Pin.IN, Pin.PULL_UP if (self._pulled >> i) & 1 else None)

    def uio_drive(self, oe, value):
        if not self._uio:
            return
        for i in range(8):
            bit = 1 << i
            if oe & bit:
                self._uio[i].value(1 if value & bit else 0)
                if not self._oe & bit:
                    self._uio[i].init(Pin.OUT)
            elif self._oe & bit:
                self._release(i)
        self._oe = oe & 0xFF

    def pullups(self, mask):
        """The STM32's internal pull-ups (about 40 kOhm) on the lines in mask, no pull on
        the others. False when the lines are not wired; the FPGA build has its own
        pull-ups on P0..P7 either way (zcu104_pe_ext.xdc)."""
        if not self._uio:
            return False
        self._pulled = mask & 0xFF
        for i in range(8):
            if not (self._oe >> i) & 1:
                self._release(i)
        return True

    def wait(self, clocks):
        time.sleep_us(clocks * 1000000 // self.hz + 1)

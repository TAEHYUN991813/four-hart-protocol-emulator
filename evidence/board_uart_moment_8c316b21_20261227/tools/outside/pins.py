# 호스트 라이브러리가 칩 핀에 닿는 유일한 통로인 핀 계층의 규약(기본 클래스)과 핀 조작 기록 계층
# SPDX-License-Identifier: Apache-2.0
"""Pin layer of the host library.

chip.py and bringup.py touch the chip only through the eight methods below, so the same
code runs on the Tiny Tapeout demo board (pins_ttboard.TTPins), on a NUCLEO-G474RE wired
to the FPGA build (pins_stm32.STM32Pins), on a CPython model of the chip
(pins_mock.MockPins) and in the cocotb RTL simulation (test/host_cocotb.CocotbPins).
Pin names are those of the chip: ui = inputs of the chip, uo = outputs of the chip, uio =
the protocol pins P0 to P7.

Written for MicroPython and CPython alike: no typing, no dataclasses, no third-party
imports.
"""

UI_SCK = 0x01
UI_CS_N = 0x02
UI_MOSI = 0x04
UO_MISO = 0x01
UO_READY = 0x02


class Pins:
    """What a backend provides.

    MIN_CLOCKS is the contract of ui(): the call returns only after that many project
    clocks have passed since the write, so two ui() writes are never closer than that.
    The chip's host SPI needs SCK at most clk/8, that is 4 clocks per half period.
    """

    MIN_CLOCKS = 5

    # The lines this backend is wired to. A backend that reaches only some of them (a
    # host board with fewer wires than the chip has pins) clears the other bits: a ui bit
    # outside UI_MASK is not driven, a uo or uio bit outside its mask reads 0. bringup.py
    # leaves out the checks of the lines that are not wired and reports them as skipped.
    UI_MASK = 0xFF
    UO_MASK = 0xFF
    UIO_MASK = 0xFF

    def clock(self, hz):
        """Start the project clock at hz, or stop it with 0."""
        raise NotImplementedError

    def reset(self, active):
        """Hold rst_n low (True) or release it (False)."""
        raise NotImplementedError

    def ui(self, value):
        """Drive ui_in[7:0]; returns after MIN_CLOCKS project clocks."""
        raise NotImplementedError

    def uo(self):
        """uo_out[7:0] as the host reads it now."""
        raise NotImplementedError

    def uio(self):
        """The levels of the eight protocol lines."""
        raise NotImplementedError

    def uio_drive(self, oe, value):
        """Host drive of the protocol lines: bit set in oe = driven to that bit of value.
        oe = 0 releases all of them."""
        raise NotImplementedError

    def pullups(self, mask):
        """Pull-ups on the protocol lines in mask (the rest as the board has them).
        Returns False when the backend cannot say they are on."""
        return False

    def wait(self, clocks):
        """Let at least `clocks` project clocks pass."""
        raise NotImplementedError


def _same_lines(outer, inner):
    outer.MIN_CLOCKS = inner.MIN_CLOCKS
    outer.UI_MASK, outer.UO_MASK, outer.UIO_MASK = inner.UI_MASK, inner.UO_MASK, inner.UIO_MASK


class TracePins(Pins):
    """Wraps a backend and records every pin operation as (name, args, result), so the
    exact sequence the library produced can be kept, printed or replayed."""

    def __init__(self, inner, limit=0):
        self.inner = inner
        _same_lines(self, inner)
        self.log = []
        self.count = 0
        self.limit = limit  # keep only the first `limit` records (0: all)

    def _rec(self, name, args, result):
        self.count += 1
        if not self.limit or len(self.log) < self.limit:
            self.log.append((name, args, result))
        return result

    def clock(self, hz):
        return self._rec("clock", (hz,), self.inner.clock(hz))

    def reset(self, active):
        return self._rec("reset", (active,), self.inner.reset(active))

    def ui(self, value):
        return self._rec("ui", (value,), self.inner.ui(value))

    def uo(self):
        return self._rec("uo", (), self.inner.uo())

    def uio(self):
        return self._rec("uio", (), self.inner.uio())

    def uio_drive(self, oe, value):
        return self._rec("uio_drive", (oe, value), self.inner.uio_drive(oe, value))

    def pullups(self, mask):
        return self._rec("pullups", (mask,), self.inner.pullups(mask))

    def wait(self, clocks):
        return self._rec("wait", (clocks,), self.inner.wait(clocks))


class FaultPins(Pins):
    """Wraps a backend and holds chosen pins at a level, as a broken wire would: each
    fault is (mask, value) for ui (what the chip receives), uo and uio (what the host
    reads). For the control runs that show the bring-up can fail."""

    def __init__(self, inner, stuck_ui=(0, 0), stuck_uo=(0, 0), stuck_uio=(0, 0)):
        self.inner = inner
        _same_lines(self, inner)
        self.stuck_ui, self.stuck_uo, self.stuck_uio = stuck_ui, stuck_uo, stuck_uio

    @staticmethod
    def _stuck(value, fault):
        return (value & ~fault[0]) | (fault[1] & fault[0])

    def clock(self, hz):
        return self.inner.clock(hz)

    def reset(self, active):
        return self.inner.reset(active)

    def ui(self, value):
        return self.inner.ui(self._stuck(value, self.stuck_ui))

    def uo(self):
        return self._stuck(self.inner.uo(), self.stuck_uo)

    def uio(self):
        return self._stuck(self.inner.uio(), self.stuck_uio)

    def uio_drive(self, oe, value):
        return self.inner.uio_drive(oe, value)

    def pullups(self, mask):
        return self.inner.pullups(mask)

    def wait(self, clocks):
        return self.inner.wait(clocks)


class PartialPins(Pins):
    """Wraps a backend and leaves only some lines connected, as a host board with fewer
    wires than the chip has pins: a ui bit outside `ui` reaches the chip as the bit of
    `ui_tied` (what the board ties the pin to), a uo or uio bit outside its mask reads 0,
    and the host cannot drive or pull up a protocol line outside `uio`.

    declare=True tells the library which lines are missing (UI_MASK, UO_MASK, UIO_MASK),
    as pins_stm32.STM32Pins does. declare=False is the control: the wires are missing and
    the library is not told."""

    def __init__(self, inner, ui=0xFF, uo=0xFF, uio=0xFF, ui_tied=0, declare=True):
        self.inner = inner
        self.MIN_CLOCKS = inner.MIN_CLOCKS
        self.ui_mask, self.uo_mask, self.uio_mask, self.ui_tied = ui, uo, uio, ui_tied
        if declare:
            self.UI_MASK, self.UO_MASK, self.UIO_MASK = ui, uo, uio

    def clock(self, hz):
        return self.inner.clock(hz)

    def reset(self, active):
        return self.inner.reset(active)

    def ui(self, value):
        return self.inner.ui((value & self.ui_mask) | (self.ui_tied & ~self.ui_mask & 0xFF))

    def uo(self):
        return self.inner.uo() & self.uo_mask

    def uio(self):
        return self.inner.uio() & self.uio_mask

    def uio_drive(self, oe, value):
        return self.inner.uio_drive(oe & self.uio_mask, value)

    def pullups(self, mask):
        if not self.uio_mask:
            return False
        return self.inner.pullups(mask & self.uio_mask)

    def wait(self, clocks):
        return self.inner.wait(clocks)


def replay(log, pins):
    """Apply a recorded sequence to another backend. Returns the indices of the records
    whose read value (uo, uio) differs from the recorded one."""
    diff = []
    for i, (name, args, result) in enumerate(log):
        got = getattr(pins, name)(*args)
        if name in ("uo", "uio") and got != result:
            diff.append(i)
    return diff

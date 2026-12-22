# host 라이브러리(host/pehost)의 핀 조작을 cocotb 시뮬레이션의 DUT 핀에 그대로 가하는 핀 계층
# SPDX-License-Identifier: Apache-2.0
"""Pin layer of host/pehost for the cocotb bench (tb.v).

The host library is plain blocking Python, as it has to be on MicroPython. Here it runs
in a thread started with cocotb's bridge(); each pin operation is a resume() call that
drives or reads the DUT pins and lets the simulation run for the clocks the operation
takes. So the DUT sees exactly the pin sequence the library produces, spaced MIN_CLOCKS
project clocks apart.

`pulldown` models the demo board: the RP2 pins have pull-downs by default
(ttboard gpio_map default_pull), so a protocol line that neither the chip nor the host
drives reads low unless pullups() was asked for it. tb.v alone would pull such a line
high. `pullups_work=False` is the control: the request is ignored.
"""
import os
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.task import bridge, resume
from cocotb.triggers import ClockCycles

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "host"))
from pehost.pins import Pins  # noqa: E402

CLK_PS = int(os.environ.get("CLK_PS", "20000"))


class CocotbPins(Pins):
    def __init__(self, dut, pulldown=0xFF, pullups_work=True):
        self.dut = dut
        self.pulldown = pulldown
        self.pullups_work = pullups_work
        self.pulled = 0
        self.host_oe = self.host_out = 0
        self.started = False
        self.ops = 0

    # coroutines: they run in the simulator's thread
    async def _clock(self, hz):
        if not self.started:
            dut = self.dut
            dut.ena.value = 1
            dut.ui_in.value = 0x02
            dut.rst_n.value = 1
            self._ext()
            cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
            self.started = True
            await ClockCycles(dut.clk, 2)

    async def _reset(self, active):
        self.dut.rst_n.value = 0 if active else 1
        await ClockCycles(self.dut.clk, 1)

    async def _ui(self, value):
        self.dut.ui_in.value = value
        await ClockCycles(self.dut.clk, self.MIN_CLOCKS)

    @staticmethod
    def _level(handle):
        """A pin value as the host would read it: an unknown bit (a read of a memory word
        nothing has written) reads as 0."""
        s = str(handle.value)
        return int("".join(c if c in "01" else "0" for c in s), 2)

    async def _uo(self):
        return self._level(self.dut.uo_out)

    async def _uio(self):
        return self._level(self.dut.uio_in)

    async def _drive(self):
        self._ext()
        await ClockCycles(self.dut.clk, 1)

    async def _wait(self, clocks):
        await ClockCycles(self.dut.clk, clocks)

    def _ext(self):
        low = self.pulldown & ~self.pulled & ~self.host_oe & 0xFF
        self.dut.ext_oe.value = self.host_oe | low
        self.dut.ext_out.value = self.host_out & self.host_oe

    # the pin layer: called from the library's thread
    def clock(self, hz):
        self.ops += 1
        resume(self._clock)(hz)

    def reset(self, active):
        self.ops += 1
        resume(self._reset)(active)

    def ui(self, value):
        self.ops += 1
        resume(self._ui)(value)

    def uo(self):
        self.ops += 1
        return resume(self._uo)()

    def uio(self):
        self.ops += 1
        return resume(self._uio)()

    def uio_drive(self, oe, value):
        self.ops += 1
        self.host_oe, self.host_out = oe & 0xFF, value & 0xFF
        resume(self._drive)()

    def pullups(self, mask):
        self.ops += 1
        if self.pullups_work:
            self.pulled = mask & 0xFF
            resume(self._drive)()
        return self.pullups_work

    def wait(self, clocks):
        self.ops += 1
        resume(self._wait)(clocks)


async def in_thread(func, *args):
    """Run blocking library code against the simulation."""
    return await bridge(func)(*args)

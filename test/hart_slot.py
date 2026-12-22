# RTL 내부 신호 없이 clk 와 soft reset 시각만으로 hart slot 에 맞추는 cocotb 보조 모듈(RTL, gate level 공용)
# SPDX-License-Identifier: Apache-2.0
"""Hart slot alignment from the clock alone, so the timing tests also run at gate level.

pe_core runs hart 0 and hart 1 on alternate clocks. Its `slot` flip-flop is cleared by the
chip reset and by a host CTRL byte with bit 2 (soft reset), and toggles on every other
rising edge (src/pe_core.v, the always block that clears `slot`). The benches call
note_xfer() at the end of every host transfer. The transfer that carries the soft reset is
clocked from the test clock and ends just after a rising edge, so the slot of every later
clock follows from the number of clocks since that moment.

With GATES=yes (the Makefile's gate-level switch; make passes it to the simulator's
environment) the netlist has no u_core, and the prediction is used alone. Otherwise every
falling edge that align() looks at also compares the prediction with u_core.slot, so an RTL
change that moves the soft reset or the slot fails there instead of silently moving the
stimulus. The netlist is proved sequentially equivalent to the RTL at the pins after reset
(formal/run_equiv_gl.sh), so the same host transfer resets the slot in the same clock.
"""
import os

from cocotb.triggers import FallingEdge
from cocotb.utils import get_sim_time

GL = os.environ.get("GATES") == "yes"

# u_core.slot in the low phase of the first clock after the soft reset transfer ends
# (measured on the RTL; every RTL run of align() checks it).
SLOT0 = 0


def note_xfer(bench, data):
    """Call when a host transfer ends: remembers when the last soft reset transfer ended."""
    if len(data) > 1 and data[0] == 0x01 and data[1] & 4:
        bench.soft_reset_ps = get_sim_time("ps")


async def align(bench, parity, clk_ps):
    """Return just after a falling clock edge whose next rising edge runs hart `parity`."""
    dut, ref = bench.dut, bench.soft_reset_ps
    assert ref is not None, "align() before any soft reset"
    while True:
        await FallingEdge(dut.clk)
        clocks = round((get_sim_time("ps") - ref) / clk_ps - 0.5)
        slot = (SLOT0 + clocks) & 1
        if not GL:
            rtl = int(dut.user_project.u_core.slot.value)
            assert rtl == slot, (f"predicted hart slot {slot}, u_core.slot {rtl}, "
                                 f"{clocks} clocks after the soft reset transfer")
        if slot == parity:
            return

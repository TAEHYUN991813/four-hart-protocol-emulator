# 칩 출력 핀(uo_out, uio_out, uio_oe)이 reset 동안과 해제 뒤에 X 나 Z 없이 정해진 값인지 4 값 모의로 판정하는 시험
"""Outputs known during and after reset (plan 28.14 (a), director decision 2026-11-26).

    make -B COCOTB_TEST_MODULES=test_reset_x

The simulator is 4-valued (iverilog): a flip-flop without a reset value holds X until it is
written. The test holds rst_n low from time 0, checks uo_out, uio_out and uio_oe at every
rising edge of 8 clocks of reset and of 600 clocks after the release (the bench leaves every uio
line undriven, so a released line floats high as on the board), and fails on any X or Z bit,
with the first such clock and value. It does not cover internal registers that do not reach a
pin in that time (test_reset_release counts every flip-flop) or X from an undriven input
(ui_in and the lines are driven or pulled here).
Control: reset_x_pad_out (controls.sh) removes the reset value of pe_pad's pin_out.
"""
import cocotb
from cocotb.triggers import ReadOnly, RisingEdge, Timer

from test import start_clock
from test_su_chip import GL


@cocotb.test(timeout_time=5, timeout_unit="ms", skip=GL)
async def test_outputs_known_through_reset(dut):
    dut.rst_n.value = 0
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.ext_oe.value = 0
    dut.ext_out.value = 0
    start_clock(dut)
    bad, n = [], 0
    for c in range(8 + 600):
        await RisingEdge(dut.clk)
        await ReadOnly()
        for name in ("uo_out", "uio_out", "uio_oe"):
            v = getattr(dut, name).value
            n += 1
            if not v.is_resolvable:
                bad.append((c, name, str(v)))
        await Timer(1, "ns")
        if c == 7:
            dut.rst_n.value = 1
    dut._log.info(f"RESET X: {n} output samples (8 clocks in reset, 600 after), unknown {len(bad)}"
                  + (f", first {bad[0]}" if bad else ""))
    assert not bad, bad[:4]

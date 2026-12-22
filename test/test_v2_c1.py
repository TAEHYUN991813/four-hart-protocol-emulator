# v2 C1(pelsel.oe): 예측 발사기가 출력 bit 대신 output enable bit 를 예측 edge + offset 에 바꾸는지와, 모드 0 이 v1 처럼 출력 bit 를 바꾸는지 재는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from this folder: make COCOTB_TEST_MODULES=test_v2_c1

The reference clock on P2 runs from Timer() with a half period of 853.333 ns (85.33 clocks
a period), so its rising edges drift through every clock phase. The firmware arms launches
on P4 at the next P2 rise + 10 clocks (value 1) and + 20 clocks (value 0). Every change of
the launched bit after lock must land within 1.5 clocks of some P2 rise + its offset.
"""
import os
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_pel import Bench, PinLog  # noqa: E402

CLK_PS = 20000
HALF_PS = 853333
REF, PIN = 2, 4
OFF = {1: 10, 0: 20}

PROG = """
        pelsel{oe} 2, 1         ; reference: P2 rising
        low 4                   ; output bit 0, driven{rel}
loop:   plaunch 4, 1, 10
        plaunch 4, 0, 20
        jmp loop
"""


async def ref_clock(b, edges, rises):
    from cocotb.utils import get_sim_time
    for _ in range(edges):
        b.drive(REF, 1)
        rises.append(get_sim_time("ps"))
        await Timer(HALF_PS, unit="ps")
        b.drive(REF, 0)
        await Timer(HALF_PS, unit="ps")


async def run(dut, oe_mode):
    b = Bench(dut)
    await b.start()
    b.drive(REF, 0)
    # enable mode starts released (open drain); mode 0 drives the pin, as a v1 plaunch user
    # does (a released pin does not show its output bit: pe_core want_out needs the enable)
    rel = "\n        rel 4                   ; released" if oe_mode else ""
    await b.run_text(PROG.format(oe=".oe" if oe_mode else "", rel=rel))
    oe_log = PinLog(dut.uio_oe)
    out_log = PinLog(dut.uio_out)
    rises = []
    await ref_clock(b, 120, rises)
    lock_t = rises[45]          # the launcher locks at the 32nd consistent edge
    def bit_changes(log):
        prev = (log.init >> PIN) & 1
        ch = []
        for t, v in log.events:
            nb = (v >> PIN) & 1
            if nb != prev:
                ch.append((t, nb))
            prev = nb
        return ch
    return bit_changes(oe_log), bit_changes(out_log), rises, lock_t


def check_on_grid(changes, rises, lock_t):
    late = [(t, v) for t, v in changes if t > lock_t]
    bad = []
    for t, v in late:
        err = min(abs(t - (r + OFF[v] * CLK_PS)) for r in rises)
        if err > 1.5 * CLK_PS:
            bad.append((t, v, err))
    return late, bad


@cocotb.test()
async def test_pelsel_oe_moves_enable(dut):
    oe_ch, out_ch, rises, lock_t = await run(dut, True)
    late, bad = check_on_grid(oe_ch, rises, lock_t)
    dut._log.info("oe changes after lock %d, off grid %d, out changes after lock %d",
                  len(late), len(bad), len([c for c in out_ch if c[0] > lock_t]))
    assert len(late) >= 60, f"too few enable launches: {len(late)}"
    assert not bad, f"enable launches off the predicted edge + offset: {bad[:3]}"
    assert not [c for c in out_ch if c[0] > lock_t], "the output bit moved in enable mode"


@cocotb.test()
async def test_pelsel_mode0_moves_output_as_v1(dut):
    oe_ch, out_ch, rises, lock_t = await run(dut, False)
    late, bad = check_on_grid(out_ch, rises, lock_t)
    dut._log.info("out changes after lock %d, off grid %d, oe changes after lock %d",
                  len(late), len(bad), len([c for c in oe_ch if c[0] > lock_t]))
    assert len(late) >= 60, f"too few output launches: {len(late)}"
    assert not bad, f"output launches off the predicted edge + offset: {bad[:3]}"
    assert not [c for c in oe_ch if c[0] > lock_t], "the enable bit moved in mode 0"

# 핀 접촉 플래그(CONT_R)가 접촉 없이도 서기 시작하는 지연선 탭 수를 재는 시험: 출력만, 입력만, 둘 다 켠 세 경우를 0 ~ 46 탭 모두 훑고 계산한 경계와 맞는지 본다
# SPDX-License-Identifier: Apache-2.0
"""docs/architecture.md, "Pin contention flags": "a drive change never sets a flag as long as the line
reaches the input within about one clock". The delay lines of P0 to P3 (docs/dly.md) are part of that
way. This is a measurement of the submitted circuit, it passes there: nobody but the chip is on P1, so
every flag is a false one.

The flag compares the synchronized level with the drive just before the same clock edge and the one
before it. So a rise on a rising clock edge has two clocks to come back, a rise on a falling clock
edge (half-clock units of a Protocol Block) one and a half. The way is the line of the bench
(WAND_DLY) plus 0.77 ns per tap (pe_dly.tap_ps of the RTL model; 0.54 to 1.19 ns by the liberty).

- test_limit_hart_pin: a hart toggles P1 with low and high.
- test_limit_half_clock: the Protocol Block of core 1 sends on P1 in units of 2.5 clocks.
Each sets the output line of P1, its input line, or both, to 0 to 46 taps and reads the flags after
the last change.
- test_shortest_pulse: no delay line is on. The Protocol Block of core 1 sends its clock on P1 with the
  shortest units that it has (1 and 1.5 clocks in turn, starting on both clock edges): no flag.
  Run this one with WAND_DLY=5 or 19. The line of tb.v is an inertial delay of the whole port: with
  more than 20 ns it swallows these pulses and holds back the other pins, and P4 gets a flag that
  is not the chip's. With a transport delay in its place there is none at 25 ns either.
Run: make WAND=1 WAND_DLY=25 COCOTB_TEST_MODULES=test_delay_flag_limit (or 5)"""
import os

import cocotb
from cocotb.triggers import ClockCycles, ValueChange
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from test import Bench, CLK_PS, assemble
from test_core1 import load0, load1, run

SU_OWN = 0x46
TAP, NT = 0.77, 46
LINE = float(os.environ.get("WAND_DLY") or 25)
MODES = {"output line only": (1, 0), "input line only": (0, 1), "both, n taps each": (1, 1)}

SET = """
next:   rxb r0                  ; the output line of P1
        rxb r1                  ; the input line of P1
        dlyw 1, r0              ; P1 is high and still
        dlyw 5, r1
        ldi r3, 20
wait:   djnz r3, wait
"""
HART = "        high 1\n" + SET + """
        ldi r3, 6
t:      low 1
        nop
        nop
        nop
        high 1
        nop
        nop
        nop
        nop
        djnz r3, t
        jmp next
other:  halt
"""
BLOCK = """
        ldi r0, 0x10
        pbwrite PINS, r0        ; one lane, on P1
        ldi r0, 5
        pbwrite DIVI, r0
        ldi r0, 1
        pbwrite W00, r0
        pbwrite W10, r0
        ldi r0, 0
        pbwrite W01, r0
        pbwrite W11, r0
        ldi r0, 0x10
        pbwrite LVL, r0         ; bit 0 low, bit 1 high
        ldi r0, 0x12
        pbwrite CLKC, r0        ; idle 1, half-clock units
        ldi r0, 0xA4
        pbwrite CTRL, r0        ; on, table mode, one lane, LSB first
""" + SET + """
        ldi r1, 0xA6            ; 0110 0101 on the line: rises at bits 1, 5 and 7
        pbwrite TXD, r1
        ldi r1, 0xD4            ; 0010 1011: rises at bits 2, 4 and 6
        pbwrite TXD, r1
        pbread r1, SYNC         ; waits until the unit is idle
        jmp next
other:  halt
"""

SHORT = """
        ldi r0, 0x40
        pbwrite PINS, r0        ; data on P4, clock on P1
        ldi r0, 0x09
        pbwrite PIN2, r0
        ldi r0, 2
        pbwrite DIVI, r0        ; units of 2 + 1/2 half clocks: 2 and 3 in turn
        pbwrite DIVM, r0
        ldi r0, 1
        pbwrite DIVK, r0
        rxb r0                  ; cpol and half-clock units
        pbwrite CLKC, r0
        ldi r0, 0x84
        pbwrite CTRL, r0        ; on, clocked mode, one lane
        ldi r2, 40
s:      mov r1, r2
        pbwrite TXD, r1
        pbread r1, RXD
        djnz r2, s
        pbread r1, SYNC
other:  halt
"""


async def sweep(b, fifo_w, clocks, limit_clocks):
    """All taps in the three modes. Returns the settings that do not fit the limit."""
    dut, wrong = b.dut, []
    await ClockCycles(dut.clk, 200)             # the delay lines have measured the clock
    for name, (o, i) in MODES.items():
        flagged, others = [], 0
        for n in range(NT + 1):
            await b.xfer([fifo_w, o and 0x80 | n, i and 0x80 | n])
            await ClockCycles(dut.clk, clocks)
            got = (await b.xfer([0x35, 0]))[1]
            others |= got & ~2
            if got & 2:
                flagged.append(n)
        want = [n for n in range(NT + 1) if LINE + (o + i) * n * TAP > limit_clocks * CLK_PS / 1000]
        dut._log.info(f"SV DLY FLAG: bench line {LINE:g} ns, {name}: false flags from "
                      f"{f'{flagged[0]} taps on ({LINE + (o + i) * flagged[0] * TAP:.1f} ns)' if flagged else 'no tap'}, "
                      f"flagged taps {flagged[0] if flagged else '-'}..{flagged[-1] if flagged else '-'} ({len(flagged)}), calculated from {want[0] if want else '-'}")
        if flagged != want or others:
            wrong.append((name, flagged, want, others))
    return wrong


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_limit_hart_pin(dut):
    b = Bench(dut)
    await b.start()
    w, lab = assemble(HART)
    await load0(b, w, lab["other"])
    await run(b, 3, 0)
    wrong = await sweep(b, 0x20, 260, 2)
    assert not wrong, f"the limit is not two clocks: {wrong}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_limit_half_clock(dut):
    b = Bench(dut)
    await b.start()
    w, lab = assemble(BLOCK)
    await load1(b, w, lab["other"])
    await b.xfer([SU_OWN, 0])
    await run(b, 0, 3)
    wrong = await sweep(b, 0x22, 160, 1.5)
    assert not wrong, f"the limit is not one and a half clocks: {wrong}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_shortest_pulse(dut):
    seen = set()
    for cpol in (0, 1):
        b = Bench(dut)
        await b.start()
        w, lab = assemble(SHORT)
        await load1(b, w, lab["other"])
        await b.xfer([SU_OWN, 0])
        await b.xfer([0x35, 0])
        ev = []

        async def watch():
            while True:
                await ValueChange(dut.uio_out)
                v = int(dut.uio_out.value) >> 1 & 1
                if not ev or ev[-1][1] != v:
                    ev.append((get_sim_time("ps"), v))

        await run(b, 0, 3)
        task = cocotb.start_soon(watch())
        await b.xfer([0x22, cpol << 7 | 2])
        await ClockCycles(dut.clk, 6000)
        task.cancel()
        low = [(t1 - t0, t0) for (t0, v0), (t1, _) in zip(ev, ev[1:]) if v0 == 0 and t1 - t0 < 3 * CLK_PS]
        high = [(t1 - t0, t0) for (t0, v0), (t1, _) in zip(ev, ev[1:]) if v0 == 1 and t1 - t0 < 3 * CLK_PS]
        t0 = ev[0][0]
        widths = {(n, d / CLK_PS, (t - t0) % CLK_PS / CLK_PS) for n, l in (("low", low), ("high", high)) for d, t in l}
        got = (await b.xfer([0x35, 0]))[1]
        dut._log.info(f"SV DLY FLAG: bench line {LINE:g} ns, shortest pulses, cpol {cpol}: {len(low)} low and {len(high)} high pulses, "
                      f"(level, clocks, phase of the start) {sorted(widths)}, flags {got:#04x}")
        assert got == 0, f"flags {got:#04x} without a conflict"
        seen |= widths
    want = {("low", w, ph) for w in (1.0, 1.5) for ph in (0.0, 0.5)}
    assert want <= seen, f"the pulses are not the shortest ones: {sorted(seen)}"

# P0~P3 delay line 의 레지스터, tap 에 따른 출력과 enable 과 입력의 지연, 보정값, 보정 실패와 reset 뒤 bypass, 코어 0 우선, skew 학습을 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Delay lines of P0 to P3 (branch int5 part D1, docs/dly.md).

What is expected comes from docs/dly.md and the liberty figures quoted there, not from the
RTL: a line set to tap k delays its signal by k taps (46 at most), a tap is two
sg13cmos5l_dlygate4sd3_1 (536 ps fast, 770 ps typical, 1188 ps slow), the output bit and
the enable of a pin share one tap, a register is {enable, 0, tap[5:0]}, the calibration
value is the number of taps an edge passes in one clock and must be 12 to 45 or a line is
bypassed (once its input has been still for three clocks), reset and soft reset bypass,
core 0 wins a write in the same clock.

The RTL simulation takes the delay of a tap from u_dly.tap_ps (770 after reset), which the
tests set to the corner they want. Every delay is measured at the pins, against a pin
without a line (P4, P5) that the same instruction changes at the same clock edge.

- test_dly_registers: reset value 0, write and read back all eight registers (bit 6 reads
  0), dlyr.cal, soft reset and chip reset clear them.
- test_dly_output_taps: every tap value 0 to 63 on every pin; the pin's rising and falling
  edge move by tap x 770 ps when the output bit changes and when the enable changes (same
  tap), 0 with the enable bit clear; the pad rule behind the lines.
- test_dly_input_taps: an edge on P0 to P3 is seen one clock later exactly when it arrives
  less than tap x 770 ps before the sampling edge.
- test_dly_calibration_corners: dlyr.cal at the three corners, and the lines delaying by
  the corner's tap.
- test_dly_calibration_out_of_range: a tap of 300 ps (too many taps in a clock) and of
  2.1 ns (too few): dlyr.cal says out of range and enabled lines are bypassed; back in range
  they delay again.
- test_dly_busy_line_keeps_tap (panel 2026-11-15, R2-2, V2-4): pins the present rule that a
  line follows the range only while its input is still: an input line whose pin changes every
  2 clocks keeps its tap out of range and is bypassed a few clocks after the pin stops; every
  3 clocks it is bypassed while the pin changes.
- test_dly_reset_bypass: enabled lines are bypassed by a soft reset and by rst_n.
- test_dly_cal_switch_no_runt (panel 2026-11-14, R-5): P0 toggles through its line while the
  calibration leaves the range and comes back six times; a line follows the range only when
  its input has been still for three clocks, so P0 shows no pulse shorter than 15 ns
  (before, four of six returns gave a 10.8 ns pulse at the switch).
- test_dly_core0_wins: cores 0 and 1 write one register in the same clock, and two
  different ones.
- test_dly_skew_training: the eye training routine of docs/dly.md against a device whose
  data is valid for 12 ns, placed 0.3 to 18.3 ns before the sampling edge.

Gate level with SDF only (test/run_sdf_gl.sh with a corner; the RTL tests above skip at gate
level, because their expectations are the model's tap_ps). Expected delays come from the
annotated SDF (test/dly_sdf.py), not from the RTL:
- test_dly_sdf_output_taps: dlyr.cal read eight times (in range, reported), then every tap 0
  to 46 on all four pins at once: the six edges of each pin against P4, for the bypass and
  every tap. Each edge must come later with every tap than with the one below (monotonic),
  and its shift from tap 0 must be the SDF path difference through the chain and the
  multiplexers, as the simulation rounds it (dly_sdf: cells of 1ns/10ps).
- test_dly_sdf_input_taps: the same for the input lines (registers 4 to 7), measured from
  the tb's edge on the pin to the output of the line's bypass multiplexer.
"""
import os

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from test import Bench, assemble, CLK_PS
from test_core1 import load0, load1, run

GL = os.environ.get("GATES") == "yes"   # the netlist has no u_dly.tap_ps; its delays are the SDF's
SDF = GL and os.environ.get("SDF_CORNER", "none") != "none"   # run_sdf_gl.sh with a corner
NT = 46                                 # taps per line (docs/dly.md)
TAP = {"fast": 536, "typ": 770, "slow": 1188}   # ps per tap, liberty (docs/dly.md)
CAL = {"fast": (36, 37), "typ": (25, 26), "slow": (15, 16, 17)}   # taps per clock (docs/dly.md)
CAL_MIN, CAL_MAX = 12, 45


def taps_of(reg):
    """Taps a register byte asks for: 0 while the enable bit is clear, 46 at most."""
    return min(reg & 0x3F, NT) if reg & 0x80 else 0


async def set_tap_ps(dut, ps):
    """Another corner for the simulation's tap delay; waits for two calibration rounds."""
    dut.user_project.u_dly.tap_ps.value = ps
    await ClockCycles(dut.clk, 200)


async def recorder(b, pin, store):
    line = b.line(pin)
    while True:
        await Edge(line)
        store.append((round(get_sim_time("ps")), b.level(pin)))


# Hart 0: four register bytes from the host for the outputs of P0 to P3, then P0 to P4
# change together six times: enabled low, driven high, driven low (the output bit), released,
# enabled low, released (the enable). Every edge of P0 to P3 is compared with that of P4.
OUT_PROG = """
loop:   rxb r0
        dlyw 0, r0
        rxb r0
        dlyw 1, r0
        rxb r0
        dlyw 2, r0
        rxb r0
        dlyw 3, r0
        ldi r1, 0x1F
        ldi r2, 0
        tset 6
        twait
        wrp r2
        woe r1
        twait
        wrp r1
        twait
        wrp r2
        twait
        woe r2
        twait
        woe r1
        twait
        woe r2
        twait
        txb r0
        jmp loop
"""
# Lines on at four different taps, then every pin goes release -> high -> release.
PAD_PROG = """
        ldi r0, 0x85
        dlyw 0, r0
        ldi r0, 0x99
        dlyw 1, r0
        ldi r0, 0xAC
        dlyw 2, r0
        ldi r0, 0x81
        dlyw 3, r0
        tset 8
lp:     twait
        high 0
        high 1
        high 2
        high 3
        twait
        rel 0
        rel 1
        rel 2
        rel 3
        jmp lp
"""
OUT_LEVELS = [0, 1, 0, 1, 0, 1]          # the six bus edges of one round
OUT_KIND = ["enable", "output", "output", "enable", "enable", "enable"]


class OutBench:
    """Runs OUT_PROG and returns, per round, the delay of every edge of P0 to P3 against P4."""

    def __init__(self, dut):
        self.dut = dut
        self.b = Bench(dut)
        self.ev = {p: [] for p in range(5)}

    async def start(self, reset=True):
        if reset:
            await self.b.start()
        for p in range(5):
            cocotb.start_soon(recorder(self.b, p, self.ev[p]))
        await self.b.run_program(text=OUT_PROG)

    async def round(self, regs):
        for p in range(5):
            self.ev[p].clear()
        await self.b.xfer([0x20] + list(regs))
        assert (await self.b.recv(1)) == [regs[3]]
        await ClockCycles(self.dut.clk, 4)
        ref = self.ev[4]
        assert [lv for _, lv in ref] == OUT_LEVELS, f"P4 edges {ref}"
        out = []
        for p in range(4):
            assert [lv for _, lv in self.ev[p]] == OUT_LEVELS, f"P{p} edges {self.ev[p]} for {regs}"
            out.append([t - r for (t, _), (r, _) in zip(self.ev[p], ref)])
        return out

    async def check(self, regs, tap_ps, what):
        got = await self.round(regs)
        for p in range(4):
            want = taps_of(regs[p]) * tap_ps
            for i, d in enumerate(got[p]):
                assert d == want, (f"{what}: P{p} register {regs[p]:#04x}, edge {i} ({OUT_KIND[i]} "
                                   f"to {OUT_LEVELS[i]}) is {d} ps after P4, expected {want}")


async def run_and_read(b, text, n, harts=1):
    await b.run_program(text=text, harts=harts)
    return await b.recv(n)


READ_ALL = "\n".join(f"dlyr r0, {k}\ntxb r0" for k in range(8)) + "\nhalt\n"


@cocotb.test(skip=GL, timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_dly_registers(dut):
    """Eight registers {enable, 0, tap[5:0]}: 0 after reset, each keeps its own byte, bit 6
    reads 0 except in register 0 (fine USB edges, part D2); dlyr.cal is {in range, 0, taps per clock}; soft reset and rst_n clear them."""
    b = Bench(dut)
    await b.start()
    assert await run_and_read(b, READ_ALL, 8) == [0] * 8, "registers after reset"
    vals = [0xFF, 0x81, 0x2A, 0x95, 0x40, 0xBF, 0x3F, 0x80]
    text = ""
    for k, v in enumerate(vals):
        text += f"ldi r1, {v}\ndlyw {k}, r1\n"
    # Read back in another order, then once more after every register was written again.
    text += "\n".join(f"dlyr r0, {k}\ntxb r0" for k in (7, 0, 3, 5, 1, 6, 2, 4))
    text += "\ndlyr.cal r0\ntxb r0\nhalt\n"
    got = await run_and_read(b, text, 9)
    want = [vals[k] & (0xFF if k == 0 else 0xBF) for k in (7, 0, 3, 5, 1, 6, 2, 4)]
    assert got[:8] == want, f"read back {[hex(x) for x in got[:8]]}, expected {[hex(x) for x in want]}"
    cal = got[8]
    assert cal & 0x80 and not cal & 0x40 and (cal & 0x3F) in CAL["typ"], f"dlyr.cal {cal:#04x}"
    # run_program starts with a soft reset: every register is 0 again.
    assert await run_and_read(b, READ_ALL, 8) == [0] * 8, "registers after a soft reset"
    text = "".join(f"ldi r1, {v}\ndlyw {k}, r1\n" for k, v in enumerate(vals)) + "halt\n"
    await b.run_program(text=text)
    await ClockCycles(dut.clk, 60)
    u = dut.user_project.u_dly
    assert int(u.en_q.value) == sum((v >> 7) << k for k, v in enumerate(vals))
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 3)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    assert int(u.en_q.value) == 0 and int(u.tap_q.value) == 0 and int(u.on_q.value) == 0
    assert await run_and_read(b, READ_ALL, 8) == [0] * 8, "registers after rst_n"


@cocotb.test(skip=GL, timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_dly_output_taps(dut):
    """Every register value's tap on every pin: the edges made by the output bit and those
    made by the enable come tap x 770 ps after the same edges of P4 (46 taps at most, 0 with
    the enable bit clear), each pin by its own register. Behind the lines no pad changes
    its output and its enable less than a clock apart."""
    ob = OutBench(dut)
    await ob.start()
    pad = {"out": [[] for _ in range(4)], "oe": [[] for _ in range(4)]}

    async def pads():
        po = pe = None
        while True:
            await First(Edge(dut.uio_out), Edge(dut.uio_oe))
            await ReadOnly()
            o, e, t = int(dut.uio_out.value), int(dut.uio_oe.value), round(get_sim_time("ps"))
            if po is not None:
                for p in range(4):
                    if (o ^ po) >> p & 1:
                        pad["out"][p].append(t)
                    if (e ^ pe) >> p & 1:
                        pad["oe"][p].append(t)
            po, pe = o, e

    cocotb.start_soon(pads())
    for n in range(64):
        # P0: tap n, P1: tap 63 - n, P2: another order of the taps, P3: n with the enable
        # bit clear in every other round.
        regs = [0x80 | n, 0x80 | (63 - n), 0x80 | (n * 37 % 64), (n & 0x3F) | (0x80 if n & 1 else 0)]
        await ob.check(regs, TAP["typ"], f"round {n}")
    # Pad rule behind the lines. release -> high and high -> release are the two moves in
    # which a pad changes its output and its enable at neighbouring clock edges (the output
    # first on the way up, the enable first on the way down, docs/dual_role.md). With the
    # same tap for both lines the two changes stay exactly one clock apart at the pad.
    for p in range(4):
        pad["out"][p].clear()
        pad["oe"][p].clear()
    await ob.b.run_program(text=PAD_PROG)
    await ClockCycles(dut.clk, 600)
    for p in range(4):
        pairs = [abs(a - c) for a in pad["out"][p] for c in pad["oe"][p] if abs(a - c) < 2 * CLK_PS]
        assert len(pairs) >= 20, f"P{p}: {len(pairs)} staged moves seen"
        assert set(pairs) == {CLK_PS}, f"P{p}: output and enable changes {sorted(set(pairs))} ps apart"


@cocotb.test(skip=GL, timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_dly_fine_bit_outside_usb(dut):
    """Bit 6 of register 0 (fine USB edges, part D2) changes nothing while USB is not
    selected: P0 and P1 still take the taps and the enable bits of their own registers."""
    ob = OutBench(dut)
    await ob.start()
    for regs in ([0xC5, 0x8A, 0x83, 0x49], [0xC0 | 30, 0x07, 0x8C, 0x80], [0x45, 0x8A, 0x83, 0x89],
                 [0x85, 0x8A, 0x83, 0x89]):
        await ob.check(regs, TAP["typ"], f"registers {[hex(r) for r in regs]}")


# Core 1's harts watch one input pin and answer on P4 (hart 2) and P5 (hart 3): the earlier
# of the two answers comes a fixed number of clocks after the edge at which the
# synchronizer took the pin, whichever hart owned that clock. Core 0 writes the registers.
IN_PROG = """
.equ IN, 0
        low 4
h2:     waitp IN, 1
        high 4
        waitp IN, 0
        low 4
        jmp h2
hart1:  low 5
h3:     waitp IN, 1
        high 5
        waitp IN, 0
        low 5
        jmp h3
"""
REG_PROG = """
loop:   rxb r0
        dlyw 4, r0
        rxb r0
        dlyw 5, r0
        rxb r0
        dlyw 6, r0
        rxb r0
        dlyw 7, r0
        txb r0
        jmp loop
"""


async def in_latency(b, pin, x_ps):
    """Raise the pin x ps before a clock edge; the clocks from that edge to the answer."""
    dut = b.dut
    await RisingEdge(dut.clk)
    e0 = round(get_sim_time("ps")) + 4 * CLK_PS
    await Timer(4 * CLK_PS - x_ps, unit="ps")
    b.drive(pin, 1)
    await First(RisingEdge(b.line(4)), RisingEdge(b.line(5)))
    t = round(get_sim_time("ps"))
    assert (t - e0) % CLK_PS == 0
    await ClockCycles(dut.clk, 8)
    b.drive(pin, 0)
    await ClockCycles(dut.clk, 12)
    return (t - e0) // CLK_PS


@cocotb.test(skip=GL, timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_dly_input_taps(dut):
    """Input lines (registers 4 to 7, in front of the synchronizers): with tap k an edge
    that arrives 100 ps more than k x 770 ps before a clock edge is taken at that edge, and
    one that arrives 100 ps less is taken a clock later; with the line off the limit is 0."""
    b = Bench(dut)
    await b.start()
    tap = TAP["typ"]
    for pin in range(4):
        await b.xfer([0x01, 0])
        w0, _ = assemble(REG_PROG)
        w1, l1 = assemble(IN_PROG, {"IN": pin})
        await load0(b, w0)
        await load1(b, w1, l1["hart1"])
        b.drive(pin, 0)
        await run(b, 1, 3)
        await ClockCycles(dut.clk, 20)

        async def regs(v):
            r = [0, 0, 0, 0]
            r[pin] = v
            await b.xfer([0x20] + r)
            assert await b.recv(1) == [r[3]]
            await ClockCycles(dut.clk, 8)

        await regs(0)
        k0 = await in_latency(b, pin, 100)
        assert await in_latency(b, pin, -100) == k0 + 1, "line off: an edge 100 ps after the clock edge"
        for v in (0x80, 0x81, 0x87, 0x99, 0x9A, 0xAC, 0xAE, 0xBF, 0x19, 0x8D):
            d = taps_of(v) * tap
            await regs(v)
            early = await in_latency(b, pin, d + 100)
            late = await in_latency(b, pin, d - 100)
            assert (early, late) == (k0, k0 + 1), (
                f"P{pin} register {v:#04x}: edge {d + 100} ps before the clock edge answered after "
                f"{early} clocks, {d - 100} ps before after {late}; expected {k0} and {k0 + 1}")
        # The other pins' lines are off: their limit stays 0 while this pin's line is on.
        other = (pin + 1) % 4
        w1, l1 = assemble(IN_PROG, {"IN": other})
        await b.xfer([0x01, 0])
        await load1(b, w1, l1["hart1"])
        b.drive(other, 0)
        await run(b, 1, 3)
        await ClockCycles(dut.clk, 20)
        await regs(0xAC)
        assert await in_latency(b, other, 100) == k0, f"P{other} while P{pin}'s line is on"
        b.drive(pin, None)
        b.drive(other, None)


CAL_PROG = "dlyr.cal r0\ntxb r0\nhalt\n"


@cocotb.test(skip=GL, timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_dly_calibration_corners(dut):
    """dlyr.cal with the tap delay of each corner: in range, 36 or 37 taps per clock fast,
    25 or 26 typical, 15 to 17 slow (20 ns over 536, 770 and 1188 ps, less the flip-flop's
    share). The lines delay by the corner's tap."""
    ob = OutBench(dut)
    await ob.b.start()
    for corner in ("fast", "typ", "slow"):
        await set_tap_ps(dut, TAP[corner])
        cal = (await run_and_read(ob.b, CAL_PROG, 1))[0]
        dut._log.info(f"DLY corner {corner}: tap {TAP[corner]} ps, dlyr.cal {cal:#04x} ({cal & 0x3F} taps)")
        assert cal & 0x80 and (cal & 0x3F) in CAL[corner], f"{corner}: dlyr.cal {cal:#04x}"
        assert abs((cal & 0x3F) - CLK_PS / TAP[corner]) < 1.5
    await ob.start(reset=False)
    for corner in ("slow", "fast", "typ"):
        await set_tap_ps(dut, TAP[corner])
        for regs in ([0x80, 0x81, 0x90, 0xAC], [0xA5, 0x13, 0x8A, 0x9F]):
            await ob.check(regs, TAP[corner], corner)


@cocotb.test(skip=GL, timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_dly_calibration_out_of_range(dut):
    """A calibration value outside 12 to 45 bypasses every line whose input is still (here
    all of them; test_dly_busy_line_keeps_tap has a busy one), whatever the registers
    hold: taps of 300 ps (more than 46 in a clock: the edge leaves the chain) and of 2.1 ns
    (9 in a clock). dlyr.cal then has bit 7 clear. Back at 770 ps the lines delay again."""
    ob = OutBench(dut)
    await ob.b.start()
    seen = {}
    for ps in (300, 2100, 770):
        await set_tap_ps(dut, ps)
        seen[ps] = (await run_and_read(ob.b, CAL_PROG, 1))[0]
    dut._log.info(f"DLY dlyr.cal at 300, 2100, 770 ps: {[hex(v) for v in seen.values()]}")
    assert not seen[300] & 0x80 and (seen[300] & 0x3F) > CAL_MAX, hex(seen[300])
    assert not seen[2100] & 0x80 and (seen[2100] & 0x3F) < CAL_MIN, hex(seen[2100])
    assert seen[770] & 0x80
    await ob.start(reset=False)
    regs = [0x85, 0x94, 0xAC, 0xBF]
    await ob.check(regs, TAP["typ"], "in range")
    for ps in (300, 2100):
        await set_tap_ps(dut, ps)
        await ob.check(regs, 0, f"tap {ps} ps, out of range: bypass")
        await ob.check([0x80, 0x81, 0x82, 0x83], 0, f"tap {ps} ps, out of range: bypass")
    await set_tap_ps(dut, TAP["typ"])
    await ob.check(regs, TAP["typ"], "in range again")
    # The input lines too: with a tap of 2.1 ns and the line on, an edge 100 ps before the
    # clock edge is taken at that edge, as with the line off.
    b = ob.b
    await b.xfer([0x01, 0])
    w0, _ = assemble(REG_PROG)
    w1, l1 = assemble(IN_PROG, {"IN": 2})
    await load0(b, w0)
    await load1(b, w1, l1["hart1"])
    b.drive(2, 0)
    await run(b, 1, 3)
    await ClockCycles(dut.clk, 20)
    await b.xfer([0x20, 0, 0, 0, 0])
    await b.recv(1)
    k0 = await in_latency(b, 2, 100)
    await b.xfer([0x20, 0, 0, 0x85, 0])
    await b.recv(1)
    await ClockCycles(dut.clk, 8)
    assert await in_latency(b, 2, 100) == k0 + 1, "in range, tap 5: 100 ps before the edge is too late"
    await set_tap_ps(dut, 2100)
    assert await in_latency(b, 2, 100) == k0, "out of range: the input line is bypassed"
    await set_tap_ps(dut, TAP["typ"])


TOGGLE_P0 = """
        ldi r0, 0xA8        ; register 0: enable, tap 40
        dlyw 0, r0
loop:   high 0
        low 0
        jmp loop
hart1:  halt
"""


@cocotb.test(skip=GL, timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_dly_cal_switch_no_runt(dut):
    """P0 toggles through its output line at tap 40 (high two clocks, low four). The
    simulation's tap delay goes to 300 ps (calibration out of range: the line is bypassed)
    and back to 770 ps (in range: it delays again), six times, with a different phase each
    time. No pulse on P0 is shorter than 15 ns, and the line did switch both ways. (The
    forced change of the tap delay itself shortens a pulse whose two edges pass the line at
    different tap delays: 40 ns - (30.8 - 12) ns = 21.2 ns at least.)"""
    b = Bench(dut)
    await b.start()
    await b.run_program(text=TOGGLE_P0)
    await ClockCycles(dut.clk, 300)
    u = dut.user_project.u_dly
    sig = dut.user_project.uio_out
    rec, on = [], {"v": True}

    async def watch():
        last = None
        while on["v"]:
            await Edge(sig)
            v = str(sig.value)[-1]
            if v != last:
                rec.append((get_sim_time("ps"), v))
                last = v
    w = cocotb.start_soon(watch())
    switches = []
    for k in range(6):
        u.tap_ps.value = 300
        for _ in range(400):
            await RisingEdge(dut.clk)
            await ReadOnly()
            if not int(u.on_q.value) & 1:
                break
        else:
            raise AssertionError("the line was not bypassed with the calibration out of range")
        await RisingEdge(dut.clk)
        u.tap_ps.value = 770
        for _ in range(400):
            await RisingEdge(dut.clk)
            await ReadOnly()
            if int(u.on_q.value) & 1:
                switches.append(get_sim_time("ps"))
                break
        else:
            raise AssertionError("the line did not delay again with the calibration in range")
        await ClockCycles(dut.clk, 37 + k)
    on["v"] = False
    await ClockCycles(dut.clk, 5)
    w.kill()
    widths = [t1 - t0 for (t0, _), (t1, _) in zip(rec, rec[1:])]
    short = [(t0, t1 - t0) for (t0, _), (t1, _) in zip(rec, rec[1:]) if t1 - t0 < 15000]
    assert len(switches) == 6 and len(rec) > 100, (switches, len(rec))
    assert not short, f"pulses on P0 shorter than 15 ns (start ps, width ps): {short[:8]}"
    dut._log.info(f"DLY six returns into range at {switches} ps; {len(rec)} edges on P0, "
                  f"shortest pulse {min(widths)} ps")


BUSY_IN_PROG = """
        ldi r0, 0x85        ; register 6: input line of P2, enable, tap 5
        dlyw 6, r0
        halt
hart1:  halt
"""


@cocotb.test(skip=GL, timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_dly_busy_line_keeps_tap(dut):
    """Pins the present rule (panel 2026-11-15, R2-2 and V2-4; input lines since the CDC fix of
    2026-11-26): a line follows the calibration only while its input is still: an input line
    for four clocks (the change is read from the second and third synchronizer stages, so it
    keeps one more clock of history), an output line for three. The input line of P2 is on
    (tap 5) and the test changes P2 every N clocks; the simulation's tap delay goes to 300 ps
    (calibration out of range). With N = 3 the line is never still, so it keeps its tap
    through 600 clocks out of range; once P2 stops, it is bypassed within a few clocks. With
    N = 4 it is bypassed while P2 still changes. Back at 770 ps it delays again. A forced
    bypass of a busy line (a change of the rule) has to change this test."""
    b = Bench(dut)
    await b.start()
    b.drive(2, 0)
    await b.run_program(text=BUSY_IN_PROG)
    await ClockCycles(dut.clk, 300)
    u = dut.user_project.u_dly

    def on6():
        return (int(u.on_q.value) >> 6) & 1

    assert on6() and int(u.cal_ok.value), "the input line of P2 did not turn on"
    run_t = {"on": True}

    async def toggle(n):
        v = 0
        while run_t["on"]:
            await ClockCycles(dut.clk, n)
            await FallingEdge(dut.clk)
            v ^= 1
            b.drive(2, v)

    res = {}
    for n in (3, 4):
        run_t["on"] = True
        t = cocotb.start_soon(toggle(n))
        await ClockCycles(dut.clk, 20)
        u.tap_ps.value = 300
        seen = []                                  # on_q[6] in the clocks with cal_ok clear
        for _ in range(600):
            await RisingEdge(dut.clk)
            await ReadOnly()
            if not int(u.cal_ok.value):
                seen.append(on6())
        await RisingEdge(dut.clk)
        run_t["on"] = False
        await t                                    # P2 is still from here on
        fall = None
        for k in range(1, 40):
            await RisingEdge(dut.clk)
            await ReadOnly()
            if not on6():
                fall = k
                break
        cal_after = int(u.cal_ok.value)
        await RisingEdge(dut.clk)
        u.tap_ps.value = 770
        await ClockCycles(dut.clk, 300)
        await ReadOnly()
        back = on6()
        await RisingEdge(dut.clk)
        res[n] = {"out_of_range": len(seen), "on": sum(seen), "last": seen[-1] if seen else None,
                  "off_after_still": fall, "cal_ok_then": cal_after, "on_again": back}
        assert len(seen) >= 500 and cal_after == 0, f"N={n}: calibration not out of range: {res[n]}"
        assert back == 1, f"N={n}: the line did not delay again in range: {res[n]}"
    dut._log.info(f"DLY input line 6 out of range, P2 changing every N clocks: {res}")
    assert res[3]["on"] == res[3]["out_of_range"], f"N=3: the busy line left its tap: {res[3]}"
    assert res[3]["off_after_still"] is not None and res[3]["off_after_still"] <= 7, \
        f"N=3: not bypassed within 7 clocks after P2 stopped: {res[3]}"
    assert res[4]["last"] == 0, f"N=4: the line was not bypassed while P2 changed every 4 clocks: {res[4]}"


@cocotb.test(skip=GL, timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_dly_reset_bypass(dut):
    """Lines that delay are bypassed after a soft reset and after rst_n: the registers are
    0 and the same edges come with no delay."""
    ob = OutBench(dut)
    await ob.start()
    regs = [0x8A, 0x99, 0xAC, 0x81]
    await ob.check(regs, TAP["typ"], "before the reset")
    u = dut.user_project.u_dly
    assert int(u.on_q.value) & 0x0F == 0x0F
    # Soft reset: run_program sends CTRL bit 2. The next round leaves the registers alone:
    # a program that only toggles the pins.
    toggle = OUT_PROG.replace("dlyw", "mov r3, r0 ; dlyw")
    assert toggle != OUT_PROG
    await ob.b.run_program(text=toggle)
    assert int(u.en_q.value) == 0 and int(u.on_q.value) == 0, "registers after the soft reset"
    got = await ob.round([0x8A, 0x99, 0xAC, 0x81])
    assert all(d == 0 for p in got for d in p), f"delays after a soft reset {got}"
    await ob.b.run_program(text=OUT_PROG)
    await ob.check(regs, TAP["typ"], "written again")
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 3)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    assert int(u.en_q.value) == 0 and int(u.on_q.value) == 0, "registers after rst_n"
    await ob.b.run_program(text=toggle)
    got = await ob.round([0x8A, 0x99, 0xAC, 0x81])
    assert all(d == 0 for p in got for d in p), f"delays after rst_n {got}"


@cocotb.test(skip=GL, timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_dly_core0_wins(dut):
    """Harts 0 and 2 write register 2 in the same clock: it holds core 0's byte. A tick
    later core 1 writes it alone: its byte stays. Registers 3 (core 0) and 5 (core 1)
    written in one clock both hold their bytes. Hart 1 reads them for the host."""
    b = Bench(dut)
    await b.start()
    await b.xfer([0x01, 0])
    w0, l0 = assemble("""
        ldi r0, 0x95
        dlyw 2, r0
        ldi r2, 0x07
        dlyw 3, r2
        tset 20
        twait
        ldi r0, 0x01
        dlyw 2, r0
        halt
hart1:  tset 10
        twait
        dlyr r1, 2
        txb r1
        dlyr r1, 3
        txb r1
        dlyr r1, 5
        txb r1
        tset 40
        twait
        dlyr r1, 2
        txb r1
        halt
""")
    w1, _ = assemble("""
        ldi r0, 0x2A
        dlyw 2, r0
        ldi r2, 0x89
        dlyw 5, r2
        tset 21
        twait
        ldi r0, 0x3E
        dlyw 2, r0
        halt
""")
    await load0(b, w0, l0["hart1"])
    await load1(b, w1)
    await run(b, 3, 1)
    got = await b.recv(4)
    assert got[0] == 0x95, f"same clock, same register: core 0 wins, read {got[0]:#04x}"
    assert got[1:3] == [0x07, 0x89], f"same clock, two registers: {[hex(v) for v in got[1:3]]}"
    assert got[3] == 0x3E, f"core 1 writes one tick after core 0: its byte stays, read {got[3]:#04x}"


# Eye training (docs/dly.md): SCK on P3, data in on P2 through its input line (register 6).
# For every tap 0 to cal, M samples; a sample is wrong when the pin is 0. The map of error
# counts goes to the data memory at 0xA0 + tap, then the middle of the longest run of taps
# without an error is written to the register (the line is left off if every tap had an
# error) and four bytes go to the host: the tap,
# the width of the run in taps, cal, and the errors of 32 reads with that tap.
# TRAIN = 0 leaves the line off and only does the 8 reads per host byte (the control).
SAMPLE = """
        high SCK
        nop
        shin r0, DIN
        low SCK
"""
TRAIN_PROG = """
.equ SCK, 3
.equ DIN, 2
.equ REG, 6
.equ M, 8
.equ MAP, 0xA0
        low SCK
        dlyr.cal r7
        ldi r0, 0x3F
        and r7, r0
        ldi r6, 0
sweep:  ldi r0, 0x80
        or r0, r6
        dlyw REG, r0
        ldi r5, 0
        ldi r4, M
        tset 4
        twait
samp:""" + SAMPLE + """
        jnz ok
        addi r5, 1
ok:     djnz r4, samp
        ldi r0, MAP
        add r0, r6
        st r5, [r0]
        cmp r6, r7
        jz scan0
        addi r6, 1
        jmp sweep
scan0:  ldi r6, 0
        ldi r1, 0
        ldi r2, 0
        ldi r3, 0
scan:   ldi r0, MAP
        add r0, r6
        ld r5, [r0]
        cmpi r5, 0
        jnz bad
        addi r1, 1
        cmp r2, r1
        jnc nxt
        mov r2, r1
        mov r3, r6
        jmp nxt
bad:    ldi r1, 0
nxt:    cmp r6, r7
        jz pick
        addi r6, 1
        jmp scan
pick:   ldi r0, 0
        cmpi r2, 0
        jz setr
        mov r0, r2
        addi r0, 0xFF
        shr r0
        sub r3, r0
        ldi r0, 0x80
        or r0, r3
setr:   dlyw REG, r0
        txb r3
        txb r2
        txb r7
        tset 4
        twait
        ldi r5, 0
        ldi r4, 32
rd:""" + SAMPLE + """
        jnz ok2
        addi r5, 1
ok2:    djnz r4, rd
        txb r5
        halt
"""
READ_PROG = """
.equ SCK, 3
.equ DIN, 2
        low SCK
loop:   rxb r1
        ldi r5, 0
        ldi r4, 8
rd:""" + SAMPLE + """
        jnz ok
        addi r5, 1
ok:     djnz r4, rd
        txb r5
        jmp loop
"""
W_PS = 12000   # the device's data is valid for 12 ns


class Device:
    """Drives DIN (P2) high from x ps after every rising edge of SCK (P3) for W_PS, else low."""

    def __init__(self, b):
        self.b, self.x = b, 0
        b.drive(2, 0)
        cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await RisingEdge(self.b.line(3))
            await Timer(self.x, unit="ps")
            self.b.drive(2, 1)
            await Timer(W_PS, unit="ps")
            self.b.drive(2, 0)


@cocotb.test(skip=GL, timeout_time=1500, timeout_unit="ms")
@no_late_at_end
async def test_dly_skew_training(dut):
    """The training routine against a device whose data is valid for 12 ns. First, with the
    line off, the valid window is moved in 1 ns steps until the reads are right: that
    places the chip's sampling instant S0 after the SCK edge. Then the window's middle is
    put d = 0.3 to 18.3 ns before S0. A tap k samples k x 770 ps earlier, so the taps
    without an error must be those with d - 6 ns < k x 770 ps <= d + 6 ns (of 0 to cal);
    the routine must report the longest such run, set the tap in its middle (within one
    tap of d where the whole eye is inside the range) and then read without an error. The
    control: with the line off the same reads are all wrong once d is 6 ns or more."""
    b = Bench(dut)
    await b.start()
    dev = Device(b)
    tap = TAP["typ"]

    async def reads():
        await b.xfer([0x20, 0])
        return (await b.recv(1))[0]

    # S0: the window start x (after the SCK edge) passes while x <= S0 < x + W.
    await b.run_program(text=READ_PROG)
    good = []
    for x in range(500, 140000, 4000):
        dev.x = x
        if await reads() == 0:
            good.append(x)
    assert good, "no window position reads right with the line off"
    last = max(good)
    for x in range(last + 1000, last + 5000, 1000):
        dev.x = x
        if await reads() == 0:
            last = x
    s0 = last + 500
    assert s0 % CLK_PS == 0, f"sampling instant {s0} ps after the SCK edge"
    dut._log.info(f"DLY sampling instant with the line off: {s0} ps after the SCK edge")

    rows = []
    for dn in range(19):
        d = dn * 1000 + 300
        dev.x = s0 - d - W_PS // 2
        # control: line off
        await b.run_program(text=READ_PROG)
        ctrl = await reads()
        assert (ctrl == 0) == (d < W_PS // 2) and ctrl in (0, 8), f"d {d} ps, line off: {ctrl} of 8 reads wrong"
        await b.run_program(text=TRAIN_PROG)
        chosen, width, cal, errs = await b.recv(4, timeout_ms=200)
        assert cal in CAL["typ"]
        emap = (await b.xfer([0x13, 0xA0] + [0] * (cal + 1)))[2:]
        want = [d - W_PS // 2 < k * tap <= d + W_PS // 2 for k in range(cal + 1)]
        # no tap samples at the very instant the device changes the pin
        assert all(k * tap != d + s * W_PS // 2 for k in range(cal + 1) for s in (-1, 1))
        assert [e == 0 for e in emap] == want and set(emap) <= {0, 8}, f"d {d} ps: error map {emap}"
        run_taps = [k for k in range(cal + 1) if want[k]]
        assert run_taps == list(range(run_taps[0], run_taps[-1] + 1))
        assert width == len(run_taps), f"d {d} ps: eye width {width} taps, expected {len(run_taps)}"
        assert chosen == run_taps[-1] - (len(run_taps) - 1) // 2, f"d {d} ps: tap {chosen} of {run_taps}"
        inside = d - W_PS // 2 > 0 and d + W_PS // 2 < cal * tap
        if inside:
            assert abs(chosen * tap - d) <= tap, f"d {d} ps: tap {chosen} = {chosen * tap} ps"
        assert errs == 0, f"d {d} ps: {errs} of 32 reads wrong with tap {chosen}"
        rows.append((d, ctrl, chosen, width, inside))
    assert sum(1 for r in rows if r[4]) >= 5 and sum(1 for r in rows if r[1]) >= 10
    dut._log.info("DLY training (d ps, wrong of 8 with the line off, tap, eye taps, eye inside): "
                  + " ".join(str(r) for r in rows))


# ---- gate level with SDF ----

CAL8 = """
        ldi r1, 8
again:  dlyr.cal r0
        txb r0
        ldi r7, 40          ; about 80 clocks: the next measurement (one in 64 clocks)
w:      djnz r7, w
        djnz r1, again
        halt
"""


def _cal_taps(cals, corner):
    """Log the dlyr.cal bytes and require them in range: the lines are bypassed otherwise."""
    taps = [c & 0x3F for c in cals]
    cocotb.log.info(f"DLY SDF corner {corner}: dlyr.cal {[hex(c) for c in cals]} ({taps} taps per clock)")
    assert all(c & 0x80 for c in cals) and all(CAL_MIN <= t <= CAL_MAX for t in taps), cals
    return taps


def _compare(what, got, want_sim, want_sdf):
    """got, want_sim, want_sdf: delays by tap 0..NT (ps). Monotonic, and got - got[0] equal
    to the rounded SDF path difference within 20 ps; returns the largest deviations."""
    steps = [b - a for a, b in zip(got, got[1:])]
    assert min(steps) > 0, f"{what}: not monotonic, steps {steps}"
    dev = [(g - got[0]) - (w - want_sim[0]) for g, w in zip(got, want_sim)]
    raw = [(g - got[0]) - (w - want_sdf[0]) for g, w in zip(got, want_sdf)]
    assert max(abs(d) for d in dev) <= 20, f"{what}: shift from tap 0 minus the SDF path difference {dev}"
    return min(steps), max(steps), max(dev, key=abs), max(raw, key=abs)


@cocotb.test(skip=not SDF, timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_dly_sdf_output_taps(dut):
    import dly_sdf
    corner = os.environ["SDF_CORNER"]
    sdf = dly_sdf.Sdf(os.environ["SDF_FILE"])
    ob = OutBench(dut)
    await ob.b.start()
    _cal_taps(await run_and_read(ob.b, CAL8, 8), corner)
    await ob.start(reset=False)
    byp = await ob.round([0, 0, 0, 0])
    meas = []
    for k in range(NT + 1):
        meas.append(await ob.round([0x80 | k] * 4))
    rows = []
    for p in range(4):
        for i, (kind, lvl) in enumerate(zip(OUT_KIND, OUT_LEVELS)):
            line = dly_sdf.Line(sdf, p, "out" if kind == "output" else "oe")
            e = "r" if (lvl == 1) == (kind == "output") else "f"
            got = [meas[k][p][i] for k in range(NT + 1)]
            lo, hi, dev, raw = _compare(f"P{p} edge {i} ({kind} to {lvl})", got,
                                        [line.path(k, e) for k in range(NT + 1)],
                                        [line.path(k, e, rounded=False) for k in range(NT + 1)])
            rows.append((p, i, kind, e, byp[p][i], got[0], got[NT], lo, hi, dev, raw))
    for p, i, kind, e, b0, g0, gnt, lo, hi, dev, raw in rows:
        cocotb.log.info(f"DLY SDF corner {corner}: P{p} edge {i} {kind} line {e}: vs P4 bypass {b0}, "
                        f"tap 0 {g0}, tap {NT} {gnt} ps; tap steps {lo} to {hi} ps; shift from tap 0 minus "
                        f"SDF path: rounded {dev}, unrounded {raw:.0f} ps")
    for kind in ("output", "enable"):
        for e in ("r", "f"):
            span = [gnt - g0 for _, _, k, ee, _, g0, gnt, *_ in rows if k == kind and ee == e]
            cocotb.log.info(f"DLY SDF corner {corner}: {kind} line {e}: tap {NT} minus tap 0 "
                            f"{min(span)} to {max(span)} ps, {min(span) / NT:.1f} to {max(span) / NT:.1f} ps per tap")


@cocotb.test(skip=not SDF, timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_dly_sdf_input_taps(dut):
    import dly_sdf
    corner = os.environ["SDF_CORNER"]
    sdf = dly_sdf.Sdf(os.environ["SDF_FILE"])
    up = dut.user_project
    xs = [up[f"u_dly__g_pin_{p}___u_in__u_byp__dlyb"]["X"] for p in range(4)]
    b = Bench(dut)
    await b.start()
    for p in range(4):
        b.drive(p, 0)    # the chip's enables of P0 to P3 are off after reset
    _cal_taps(await run_and_read(b, CAL8, 8), corner)
    await b.run_program(text=REG_PROG)
    settings = [0] + [0x80 | k for k in range(NT + 1)]
    meas = {}
    for v in settings:
        await b.xfer([0x20] + [v] * 4)
        assert await b.recv(1) == [v]
        await ClockCycles(dut.clk, 8)
        for p in range(4):
            for lvl in (1, 0):
                await RisingEdge(dut.clk)
                t0 = get_sim_time("ps")
                b.drive(p, lvl)
                edge = Edge(xs[p])
                assert await First(edge, Timer(100, unit="ns")) is edge, f"P{p} {v:#04x}: no edge"
                assert int(xs[p].value) == lvl
                meas[(v, p, lvl)] = round(get_sim_time("ps") - t0)
                await ClockCycles(dut.clk, 5)    # the chain is still again (54 ns at the slow corner)
    for p in range(4):
        line = dly_sdf.Line(sdf, p, "in")
        for lvl, e in ((1, "r"), (0, "f")):
            got = [meas[(0x80 | k, p, lvl)] for k in range(NT + 1)]
            lo, hi, dev, raw = _compare(f"P{p} input {e}", got,
                                        [line.path(k, e) for k in range(NT + 1)],
                                        [line.path(k, e, rounded=False) for k in range(NT + 1)])
            cocotb.log.info(f"DLY SDF corner {corner}: P{p} input line {e}: pin to bypass mux output: "
                            f"bypass {meas[(0, p, lvl)]}, tap 0 {got[0]}, tap {NT} {got[NT]} ps "
                            f"({(got[NT] - got[0]) / NT:.1f} ps per tap); tap steps {lo} to {hi} ps; shift from "
                            f"tap 0 minus SDF path: rounded {dev}, unrounded {raw:.0f} ps")
    for p in range(4):
        b.drive(p, None)

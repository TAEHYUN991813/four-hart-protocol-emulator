# rst_n 해제가 clock 과 비동기일 때(해제 시점 sweep, reset synchronizer 첫 단이 한 clock 늦게 풀림) 초기 상태가 일관되는지 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Reset release that is asynchronous to the clock (docs/reset_clock.md).

Since branch int5b src/project.v has a reset synchronizer: rst_n resets rst_m and rst_s
asynchronously, rst_m takes 1 at the first rising clock edge after the release and rst_s
at the second, and every other flip-flop is reset by rst_s. Of the release of rst_n only
rst_m can see a marginal edge (rst_s still has 0 at its input then), so on silicon the
worst a release close to a clock edge can do is to let rst_m rise one clock later. Up to
the RTL of mem512 every flip-flop took rst_n directly; this module was written for that
RTL (docs/reset_clock.md keeps its results) and its expected values are those of the
int5b RTL now. It checks:

1. The release time swept through the clock period in 0.5 ns steps (pins and host link
   only, so it also runs at gate level): the outputs stay 0, a program started without a
   soft reset reads the power-on state, and a pin program started the same way puts its
   edges at the same clocks counted from the first rising edge after the release.
2. RTL only, with the hierarchy read: the state after the release is the same for every
   release time, with no exception; at the first clock edge after the release only rst_m
   leaves its reset value and at the second only rst_s; which registers move at the
   first edges after rst_s (released together, by a signal of the clock); and the state
   when rst_m stays in reset for one more clock: the state of the reference one clock
   later, register for register, and what a soft reset leaves of that clock.

Controls inside the tests: a chip held in reset must fail the program check; the state
comparison must see one clock of difference; a register forced to stay in reset that is
not rst_m must change nothing, and rst_m held late must be seen.
"""
import itertools
import os
import re

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

from hart_slot import GL
from test import CLK_PS, Bench, assemble, start_clock
from test_reset_state import EXPECT, STATE_PROG

# Gate level with SDF delays (test/run_sdf_gl.sh sets SDF_CORNER): rst_n reaches the RESET_B
# pin of rst_m and the clock its CLK pin after different delays, so the release time that
# separates "taken at this rising edge" from "at the next" is no longer the edge of the tb
# clock. A release on the far side of it starts every register one clock earlier or later,
# all together (docs/reset_clock.md, branch int5b); the sweep then allows that one clock,
# for a run of release times at one end of the period, and reports them.
SDF = os.environ.get("SDF_CORNER", "none") != "none"
STEP_PS = 500
OFFSETS = list(range(0, CLK_PS, STEP_PS))

# Hart 0 toggles P0 every 10 ticks; no soft reset is sent before it runs.
PIN_PROG = """
        tset 10
loop:   high 0
        twait
        low 0
        twait
        jmp loop
"""


async def power(dut, offset_ps, release=True):
    """Reset, then release rst_n offset_ps after a rising clock edge. Returns the bench
    and the time of the first rising edge after the release."""
    b = Bench(dut)
    start_clock(dut)
    dut.ena.value = 1
    dut.ui_in.value = b.ui
    dut.ext_oe.value = 0
    dut.ext_out.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    if offset_ps:
        await Timer(offset_ps, unit="ps")
    if release:
        dut.rst_n.value = 1
    await RisingEdge(dut.clk)
    return b, get_sim_time("ps")


def outputs(dut):
    return int(dut.uo_out.value), int(dut.uio_out.value), int(dut.uio_oe.value)


async def state_program(b):
    words, _ = assemble(STATE_PROG)
    await b.load(words)
    await b.xfer([0x20, 0x3C])
    await b.xfer([0x01, 1])                # run hart 0, no soft reset
    return await b.recv(9, timeout_ms=3)


async def pin_edges(b, dut, t_first, n=8):
    """Clock numbers (from the first rising edge after the release) of P0's first n edges."""
    words, _ = assemble(PIN_PROG)
    await b.load(words)
    await b.xfer([0x01, 1])
    out = []
    line = b.line(0)
    last = int(line.value)
    for _ in range(4000):
        await FallingEdge(dut.clk)
        v = int(line.value)
        if v != last:
            out.append(int(get_sim_time("ps") - t_first) // CLK_PS)
            last = v
            if len(out) == n:
                return out
    raise AssertionError(f"P0 made only {len(out)} edges")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_release_time_sweep_pins(dut):
    """40 release times across one clock period: outputs 0 after the release, the
    power-on program without a soft reset, and the pin program's edge clocks."""
    ref_edges = None
    moved = []                               # SDF: (release offset, edges moved by this many clocks)
    for off in OFFSETS:
        b, t_first = await power(dut, off)
        for _ in range(6):
            assert outputs(dut) == (0, 0, 0), f"release at +{off} ps: outputs {outputs(dut)} after the release"
            await ClockCycles(dut.clk, 1)
        got = await state_program(b)
        assert got == EXPECT + [0x3C], f"release at +{off} ps: power-on program read {got}"
        b, t_first = await power(dut, off)
        edges = await pin_edges(b, dut, t_first)
        if ref_edges is None:
            ref_edges = edges
        if SDF and edges != ref_edges:
            d = edges[0] - ref_edges[0]
            assert abs(d) == 1 and edges == [e + d for e in ref_edges], \
                f"release at +{off} ps: P0 edges at clocks {edges}, at +0 ps {ref_edges}"
            moved.append((off, d))
            continue
        assert edges == ref_edges, f"release at +{off} ps: P0 edges at clocks {edges}, at +0 ps {ref_edges}"
    if moved:
        offs = [o for o, _ in moved]
        n = len(offs)
        assert len({d for _, d in moved}) == 1 and offs in (OFFSETS[:n], OFFSETS[-n:]), moved
        dut._log.info(f"RESET SWEEP with SDF: releases at +{offs[0]} to +{offs[-1]} ps put the P0 edges "
                      f"{moved[0][1]:+d} clock from those at +0 ps ({n} of {len(OFFSETS)} release times)")
    dut._log.info(f"RESET SWEEP {len(OFFSETS)} release times, step {STEP_PS} ps: outputs 0, power-on program "
                  f"{EXPECT + [0x3C]}, P0 edges at clocks {ref_edges} after the first rising edge, "
                  f"{'the same for all' if not moved else 'the others one clock apart, together'}")
    # control: a chip that stays in reset cannot run the program
    b, _ = await power(dut, 0, release=False)
    try:
        got = await state_program(b)
    except AssertionError:
        got = None
    assert got != EXPECT + [0x3C], "control: the program check passed with rst_n held low"
    dut._log.info(f"RESET SWEEP control: with rst_n held low the program check fails (read {got})")


# ---------------------------------------------------------------- RTL only: internal state
def walk(h, out, prefix=""):
    """Every value object under h: name -> handle."""
    for c in h:
        name = prefix + c._name
        if type(c).__name__ in ("HierarchyObject", "HierarchyArrayObject"):
            walk(c, out, name + ".")
        elif type(c).__name__ == "ArrayObject":
            for i, e in enumerate(c):
                out[f"{name}[{i}]"] = e
        else:
            out[name] = c


def handles(dut):
    out = {}
    walk(dut.user_project, out)
    return out


def snap(hs):
    return {k: str(h.value) for k, h in hs.items()}


def diff(a, b):
    return sorted(k for k in a if a[k] != b[k])


async def state_after(dut, off, clocks, late=(), hs=None):
    """State seen at rising edge number `clocks` + 1 after the release (the values the
    flip-flops took at edge `clocks` and at the falling edge after it). `late`: registers
    put back to their reset value after the first clock edge they see, as if their reset
    had been released one clock later."""
    b, _ = await power(dut, off)
    hs = hs or handles(dut)
    # power() returns at the first rising edge; the registers still show the reset values
    reset_vals = {k: hs[k].value for k in late}
    for k in late:
        hs[k].value = reset_vals[k]          # applied after this edge's updates
    for _ in range(clocks):
        await RisingEdge(dut.clk)
    return b, snap(hs), hs


EXPOSED = []         # registers that leave their reset value at the first clock edge after rst_n


def skip_gl(dut):
    if GL:
        dut._log.info("gate level: the hierarchy is not read, test skipped")
    return GL


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_release_time_sweep_state(dut):
    """The whole state four clocks after the release, for all 40 release times. It is the
    same for all of them: rst_s rises at a rising clock edge, so the falling edge always
    comes first for the blocks (ORDER_DEPENDENT is empty; without the synchronizer the
    USB bit phase depended on the order of the two edges). (Control: the state five
    clocks after the release differs, so the comparison sees a clock.)"""
    if skip_gl(dut):
        return
    _, ref, hs = await state_after(dut, 5000, 4)
    regs = registers(hs)
    ref = {k: ref[k] for k in regs}
    assert bits(regs) == FF_BITS, bits(regs)
    assert all(ref[k] == "0" for k in RESET0), {k: ref[k] for k in RESET0}
    seen = {}
    for off in OFFSETS:
        _, s, _ = await state_after(dut, off, 4, hs=hs)
        d = tuple(diff(ref, s))
        seen.setdefault(d, []).append(off)
    for d, offs in seen.items():
        dut._log.info(f"RESET STATE release at +{offs[0]}..+{offs[-1]} ps ({len(offs)} times): "
                      f"{'equal to the reference (+5000 ps)' if not d else 'differ: ' + str(list(d))}")
    union = sorted(set(k for d in seen for k in d))
    assert set(union) <= set(ORDER_DEPENDENT.split()), f"registers that depend on the release time: {union}"
    assert len(seen[()]) >= len(OFFSETS) // 2 - 1, seen
    # after a soft reset from the host the two groups are equal
    after = []
    for off in (5000, 15000):
        b, _, _ = await state_after(dut, off, 4, hs=hs)
        await b.xfer([0x01, 4])
        await ClockCycles(dut.clk, 4)
        after.append({k: v for k, v in snap(hs).items() if k in regs})
    d_soft = diff(after[0], after[1])
    _, s5, _ = await state_after(dut, 5000, 5, hs=hs)
    d = diff(ref, s5)
    assert d, "control: the state after five clocks equals the state after four"
    dut._log.info(f"RESET STATE {len(ref)} registers ({bits(regs)} bits), {len(OFFSETS)} release times: "
                  f"depend on the release time: {union}; after a soft reset {len(d_soft)} differ {d_soft}; "
                  f"control: one clock later {len(d)} differ ({d[:6]})")
    want = os.environ.get("RESET_ORDER_SOFT", DOC_ORDER_SOFT)
    assert str(d_soft) == want, f"after a soft reset {d_soft} differ, documented {want}"


ORDER_DEPENDENT = ""
DOC_ORDER_SOFT = "[]"


async def exposure(dut, ui, ext):
    """Registers whose value changes at each of the first six clock edges after the
    release (falling, rising, falling, rising, falling, rising; rst_n rises a quarter
    period after a rising edge), with the inputs held at ui / the protocol pins at ext
    (None: float)."""
    start_clock(dut)
    dut.ena.value = 1
    dut.ui_in.value = ui
    dut.ext_oe.value = 0 if ext is None else 0xFF
    dut.ext_out.value = 0 if ext is None else ext
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    await Timer(CLK_PS // 4, unit="ps")
    hs = handles(dut)
    regs = registers(hs)
    s0 = snap(regs)
    dut.rst_n.value = 1
    steps = []
    for edge in (FallingEdge, RisingEdge) * 3:
        await edge(dut.clk)
        await Timer(1, unit="ps")
        s = snap(regs)
        steps.append(diff(s0, s))
        s0 = s
    return steps, regs


SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
TOP = "tt_um_taehyun9999_protocol_emulator"


def sim_defines():
    """The macros the simulation was compiled with: -D options of COMPILE_ARGS (the
    Makefile exports it; a chip configuration such as -DLITE_NO_MBIST comes in there)."""
    return {m.group(1) for m in re.finditer(r"-D(\w+)", os.environ.get("COMPILE_ARGS", ""))}


def preprocess(text, defs):
    """Keep the lines of src the simulator compiled: `ifdef / `ifndef / `elsif / `else /
    `endif evaluated with defs (nested); the directive lines themselves are dropped."""
    out, stack = [], []          # stack entries: [this branch on, a branch taken, parent on]
    for line in text.split("\n"):
        m = re.match(r"\s*`(ifdef|ifndef|elsif|else|endif)\b\s*(\w*)", line)
        if not m:
            if all(e[0] for e in stack):
                out.append(line)
            continue
        kw, name = m.groups()
        if kw in ("ifdef", "ifndef"):
            on = (name in defs) == (kw == "ifdef")
            stack.append([on, on])
        elif kw == "elsif":
            on = not stack[-1][1] and name in defs
            stack[-1] = [on, stack[-1][1] or on]
        elif kw == "else":
            stack[-1] = [not stack[-1][1], True]
        else:
            stack.pop()
    assert not stack, "unbalanced `ifdef"
    return "\n".join(out)


def rtl_registers():
    """Hierarchical names (below the top module) of every reg of src/*.v that a clocked
    always block assigns with <=, found by reading the source: the simulator's handles do
    not tell a variable from a net."""
    mods = {}
    defs = sim_defines()
    for f in sorted(os.listdir(SRC)):
        if not f.endswith(".v"):
            continue
        text = re.sub(r"//.*", "", open(os.path.join(SRC, f), encoding="utf8").read())
        text = preprocess(text, defs)
        for m in re.finditer(r"\bmodule\s+(\w+)(.*?)\bendmodule", text, flags=re.S):
            body = m.group(2)
            declared = set(re.findall(r"\breg\b\s*(?:signed\s*)?(?:\[[^\]]*\]\s*)?(\w+)", body))
            for d in re.finditer(r"^\s*reg\b\s*(?:signed\s*)?(?:\[[^\]]*\]\s*)?([^;()]*);", body, flags=re.M):
                declared |= set(re.findall(r"(?:^|,)\s*(\w+)", d.group(1)))
            assigned = set(re.findall(r"(\w+)\s*(?:\[[^\]]*\]\s*)*<=", body))
            for c in re.finditer(r"\{([^{}]*)\}\s*<=", body):
                assigned |= set(re.findall(r"\w+", c.group(1)))
            # a reg declared in a named block is a flip-flop only if it is assigned with <=
            # (the block `fill` of pe_shm declares a variable of an always block)
            gen = set(x for x in re.findall(r"begin\s*:\s*(\w+)\s*reg\b[^;]*?(\w+)\s*;", body) if x[1] in assigned)
            # an instance in the first branch of a named generate if (g_tg of pe_core) sits one
            # scope lower in the simulation: <block>.<instance>
            scopes = []
            for g in re.finditer(r"\bgenerate\s+if\s*\([^)]*\)\s*begin\s*:\s*(\w+)", body):
                end = min(e for e in (body.find("end else begin", g.end()), body.find("end endgenerate", g.end()), len(body)) if e >= 0)
                scopes.append((g.end(), end, g.group(1) + "."))
            insts = []
            for i in re.finditer(r"^\s*(pe_\w+)\s*(?:#\([^;]*?\)\s*)?(u_\w+)\s*\(", body, flags=re.M):
                pre = "".join(p for a, b, p in scopes if a <= i.start() < b)
                insts.append((i.group(1), pre + i.group(2)))
            mods[m.group(1)] = (declared & assigned, insts, gen)
    out = set()

    def rec(mod, prefix):
        regs, insts, gen = mods[mod]
        genregs = {r for _, r in gen}
        out.update(prefix + r for r in regs - genregs)
        out.update((prefix + g, r) for g, r in gen)      # prefix + g + "[i]." + r
        for m, i in insts:
            rec(m, prefix + i + ".")
    rec(TOP, "")
    return out


def registers(hs):
    """name -> handle of the RTL's flip-flop registers among the handles."""
    names = rtl_registers()
    plain = {n for n in names if isinstance(n, str)}
    # pe_rf keeps its words in a generate loop (g_word[i].word), which the handle walk
    # does not enter; its wire `flat` is all the words side by side, so it is read instead
    flats = {n[0].rsplit(".", 1)[0] + ".flat" for n in names if not isinstance(n, str)}
    assert flats <= set(hs), sorted(flats - set(hs))
    regs = {}
    for k, h in hs.items():
        if k in plain or re.sub(r"\[\d+\]$", "", k) in plain or k in flats:
            regs[k] = h
    missing = sorted(plain - set(re.sub(r"\[\d+\]$", "", k) for k in regs))
    assert not missing, f"registers of the source not found in the simulation: {missing[:10]}"
    return regs


def bits(regs):
    return sum(len(h.value) if hasattr(h.value, "__len__") else 1 for h in regs.values())


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_first_clock_exposure(dut):
    """Which registers leave their reset value at the first clock edges after the release:
    rst_m alone at the first rising edge and rst_s alone at the second (nothing at a
    falling edge before that), so only rst_m can differ after a release close to an edge.
    Then the registers that move at the first falling and the first rising edge after
    rst_s; they are released together by a signal that changes at a clock edge."""
    if skip_gl(dut):
        return
    first, seen_f, seen_r, regs = await exposure_sets(dut)
    EXPOSED[:] = sorted(first)
    internal = sorted(seen_f | seen_r)
    assert bits(regs) == FF_BITS, f"{bits(regs)} register bits read, {FF_BITS} written here"
    dut._log.info(f"RESET EXPOSURE {len(regs)} registers ({bits(regs)} bits) read; at the first rising edge after rst_n: {EXPOSED}; "
                  f"after rst_s at a falling edge: {sorted(seen_f)}; at a rising edge: {sorted(seen_r)}")
    # the sets written in docs/reset_clock.md; a change of the RTL that adds a register to
    # either must be looked at
    want = set(os.environ.get("RESET_EXPOSED", DOC_EXPOSED).split())
    assert set(EXPOSED) == want, f"exposed set {sorted(EXPOSED)} is not the documented one {sorted(want)}"
    want = set(os.environ.get("RESET_INTERNAL", DOC_INTERNAL).split())
    assert set(internal) == want, f"registers moving first after rst_s {internal} are not the documented ones {sorted(want)}"


async def exposure_sets(dut):
    """The four release cases of test_first_clock_exposure: the registers that move at the
    first rising edge after rst_n, at the first falling and rising edge after rst_s, and the
    registers read."""
    seen_f, seen_r, first = set(), set(), set()
    cases = [("host idle, pins floating high", 0b00000010, None),
             ("all inputs low, pins held low", 0, 0x00),
             ("all inputs high, pins held high", 0xFF, 0xFF),
             ("CS_N low, SCK high, pins 0xA5", 0b10101001, 0xA5)]
    for name, ui, ext in cases:
        steps, regs = await exposure(dut, ui, ext)
        dut._log.info(f"RESET EXPOSURE {name}: after rst_n, falling {steps[0]}, rising {steps[1]}, falling {steps[2]}, "
                      f"rising {steps[3]}; after rst_s, first falling edge {steps[4]}; first rising edge {steps[5]}")
        assert steps[0] == [] and steps[2] == [], f"{name}: a register moved at a falling edge before rst_s: {steps[0]} {steps[2]}"
        assert steps[3] == ["rst_s"], f"{name}: second rising edge after rst_n moved {steps[3]}"
        first |= set(steps[1])
        seen_f |= set(steps[4])
        seen_r |= set(steps[5])
    return first, seen_f, seen_r, regs


# Register bits of this RTL as this module reads them: the 2,717 of branch int5b and the
# 166 of the delay lines (src/pe_dly.v, branch int5 part D1; its calibration counter and
# toggle flip-flop, u_dly.cal_cnt and u_dly.cal_src, run from reset like the other
# free-running counters and are in the lists below). No netlist of this RTL exists
# to compare with; Yosys 0.9 (read_verilog, proc, opt_clean, the hierarchy kept) counts
# the same number of flip-flop bits, all with an asynchronous reset (docs/reset_clock.md). The RTL of mem512 had 3,195, the count of
# sg13cmos5l_dfrbpq_1 cells in evidence/physical_422ec10/synthesis-stats.txt.
# Branch int6 (MBIST): 3,025 = 2,883 + the 11 of the fine USB edges of part D2 (u_dly.fine_q 1,
# u_dly.ftap_q 6, u_usb.tsel 2, u_usb.tsel_p 2; commit fd6911b left this number as it was,
# so this module read 2,894 and failed on 64af4d5) + the 130 of u_mbist + bit 5 of
# u_host.state. u_mbist is idle after reset: none of its registers is in the lists below.
# Merged branch int6: 3,471 = 3,025 + 446 of the delay lines at 46 taps (two more taps in
# the calibration samples), the debug unit (src/pe_dbg.v and one flag per core), the ISA
# additions (event flags and the waiting .h writes) and the four tick generators.
# Fixes of 2026-11-14 (test_int6_cross.py): 3,541 = 3,471 + 70: the CS_N filter of the host
# SPI (u_host.cs_hi, 2), the second clock of a debug step (u_dbg.step2, 4) and the masks of
# the waiting .h writes (hp*_mo, hp*_me in both cores, 64).
# Panel fixes of 2026-11-14 (branch int6_rtl2): 3,565 = 3,541 + 24 of the delay lines' still
# detection (u_dly.out_p 4, oe_p 4, in_m 4, in_s 4, chg1 8; a line follows the calibration
# range only while its input is still). u_dly.in_m takes the level of P0 to P3 like pins_m and
# moves at the first rising edge after rst_s (DOC_INTERNAL).
# Chip configuration of src/config.json (VERILOG_DEFINES LITE_NO_MBIST, the SRAM self test
# left out for area): 3,565 - the 130 of u_mbist = 3,435. The source is read with the
# simulation's defines (sim_defines), so the module checks the configuration it ran.
# Submitted RTL (834e279): 3,764 = 3,565 + the 200 of the five MBIST collars (u_mbc0 to u_mbc4,
# 40 each) - 1 of u_mbist (129); this module still said 3,565.
# Area reduction (1ea8457): 3,480 = 3,764 - 284: one staging set for the .h writes in each core
# (hp_v, hp_out, hp_oe, hp_mo, 25 bits instead of 66: -82), the write queue words and the read
# registers of pe_shm (-58), pe_rmii -36, pe_eth_rx -28, pe_usb_fs -20, pe_mbist -19 (the
# compare stage is derived from the sequencer), pe_spw -13, the six FIFOs' count (full_q,
# -12), pe_hostif -11 and the collars' c_x (-5). The hart registers keep their number in
# barrel order (u_core.u_hartA, u_hartB). Counted without a simulation by this module's
# rtl_registers() with the widths from Yosys 0.9 (it gives 3,565 and 3,435 on 5a6f2f9, as the
# simulation did). u_mbist has 110 bits now.
# int8_su (the shift unit of int7, merge 4e92792, on this RTL; RTL_REV 0x07): 3,843 = 3,480 +
# the 362 register bits of u_pblock + the owner bit u_host.su_owner, as on int7_su (3,834 = 3,471 +
# 363); read by this module's simulation on d88c29b (2026-11-19: "3843 register bits read").
# int9_line (absorption step 2, G4 and its follow-up): 4,197 = 3,843 + 354, read by this module's simulation on
# 2026-11-24 (sub2 measured 4,189 on d336e803, then G4 USB added 6 in u_pblock, the G4 follow-up 2). By instance:
# u_pblock +322 (line mode, immediate table, half-clock units, pin_x 8 + xpend 8, finit 12, fine
# taps, raw entries: pre 1, nb_kind 2, tap_frz 1; formal fixes: wcfg_q 1, one_seg 1; G4 follow-up: hm_f 1, mst_q 1), u_core.u_pad +32 and u_core1.u_pad +32 (the
# pad flip-flops moved there: pin_out 8, pin_oe 8, xpend 8, pin_x 8), u_core -16 and u_core1 -16
# (their pin_out and pin_oe left for u_pad). G5-a (2026-11-25): u_pblock +116 (page 1 settings 40, edge timing:
# elast 1, sum e_on/e_k/e_t/e_push/e_hi/e_word/e_hib 47, classify c_since/c_data/c_alt/c_last/c_sr/c_cnt 27, fend 1),
# the top +17 (pins_fm 8, pins_fs 8, su_owner_q 1). Shared sub-modules (2026-11-25): u_pblock +8 (XIDX), u_pulse 87,
# u_frule 236, u_sym 183. Frame-rule hookup: u_pblock +13 (fr_idx 11, c_data_q 1, flev 1).
# G12 hookup (2026-11-26): u_pblock +13 (SLNK 4, RX FIFO bits 9..8 rqh0/rqh1 4, rp_h 2, xr_q 1, sym_rx_q 1, sq 1).
# Frame-rule loop fix (2026-11-26): u_pblock +1 (fr_rq, the rearm one clock later).
# G5-b edge-resynchronized sampling (2026-11-26): u_pblock +21 (rx_h 9, rx_f 12).
# G6 start pattern and quiet watch (2026-11-26): u_pblock +63 (SPVL, SPVH, SPML, SPMH, QIET 40, sp_hist 12,
# sp_m 1, q_last 1, qflag 1, q_cnt 8).
# pe_dly still detector from resolved stages (2026-11-26, CDC fix): u_dly +8 (in_t 4, chg2 4).
# Line mode in the chip (2026-11-26, G1 to G3): u_host +13 (LINE_W: lw_we 1, lw_sel 4, lw_d 8), top +2
# (su_rxarm, su_rxdone).
# Receive store up to TXBASE and the odd last byte (2026-11-26, RX-STORE128, RX-FLUSH): u_pblock +1 (rfl).
# Quiet watch on a pair and from the first change (2026-11-26, QUIET-PAIR): u_pblock +1 (q_armd; SPMH bits 5..4 were already flip-flops).
# Line setting TAIL (2026-11-26, LM-TAIL): u_pblock +8 (tail; the feeder state 6 fits the 3-bit fst).
# RX FIFO repeat compression (2026-11-26, 31.6 option 3): u_pblock +8 (rr0, rr1).
# Pair double change flag (2026-11-26, SLNK bit 4 pdbl): u_pblock +2 (r0_q, pdbl).
# Protocol Block pin input retiming (2026-11-26): project.v su_pin_s, su_pin_m, su_pin_fs, +24.
# Symbol layer class units (2026-11-27, TXPRI v2): u_sym +59 (hu0, hu1 20, h_v, h_two, h_asm 3,
# mu 10, m_v 1, nx 10, nx_v, nx_fill 2, tul 8, cls 6; fph 1 removed).
# RX FIFO batch read (2026-11-27, RXN): u_pblock +11 (snap 10, snap_v 1).
# Second tail entry (2026-11-30, 4b R-C, TAIL2): u_pblock +8 (tail2; the feeder state 7 fits the 3-bit fst).
# Stuffing error drops the frame's CRC ok (2026-11-30, 4b row 16, SPVH bit 4 sbad): u_pblock +1 (f_serr;
# SPVH bit 4 was already a flip-flop).
# Line lanes, frame enable pin, two-unit edge bit, frame-valid lane (2026-11-30, 4d, page 2 sel 26
# LMOD): u_pblock +7 (lmod 4, rx_h one bit wider, v_prev, c_wait).
# EDGE time prescale (2026-11-30, 4d+ 1a, LMOD bits 2..0 k): u_pblock +10 (lmodl 3, c_ps 7).
# RX tail word (2026-11-30, 4d+ 2, LMOD bit 3 rtail): u_pblock +4 (lmodl bit 3, r_tln 3).
# Receive code violation flag (2026-11-30, 4d+ 4, SLNK bit 7 cviol): u_pblock +1.
# Direct shift (2026-11-30, 4f, SLNK bit 5 seg1): u_pblock +16 (seg1_r, dmis, dir_f, nb_pop, nbp_tsr 8, nbp_tleft 4).
# Rate change inside a seg1 frame (2026-11-30, 4f 31.5a): u_pblock +1 (sf).
# pair_tx levels taken from the pad: u_pblock -1 (no flip-flop of its own for lane txp + 1), +9 (oe_def 8,
# def_v: the enables a falling-edge boundary defers, read for the open-drain level).
# Transmit stuffing kept for a pair made inside a frame (2026-12-02, 4f scratch 7): u_pblock +1 (pst_f).
# Valid-low stop one clock later (2026-12-03, 4f vlo2): u_pblock +1 (v_lo2_q).
# Step 4, the USB full-speed line unit removed (2026-11-30): -113 = u_usb (pe_usb_fs) 108, the
# falling-edge synchronizer of P0 and P1 usbn_m, usbn_s 4, u_host.eth_usb 1; read by this module's
# simulation on the commit's tree.
# Step 4, the 10BASE-T transmitter and receiver removed (2026-11-30): -148 = u_eth (pe_eth_tx) and u_erx
# (pe_eth_rx) 144, the falling-edge synchronizer of ui_in[7] rxn_m, rxn_s 2, u_host.eth_en and
# u_host.eth_link 2; read by this module's simulation on the commit's tree.
# RX FIFO depth (B6, 2026-11-30: `define PE_SU_RXD of src/pe_pblock.v; two entries before): each entry
# beyond two is 14 flip-flops (rqv 8, rqhv 2, rrv 4), the pointers rwp, rrp and the count rqc
# grow with log2 of the depth. 4,732 is the count with two entries (4,528 after step 4 removed
# the SpaceWire unit).
_RXD = int(re.search(r"`define PE_SU_RXD (\d+)", open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "pe_pblock.v"), encoding="utf8").read()).group(1))
# Step 4, the RMII line unit removed (2026-12-04): -157 = u_rmii (pe_rmii) 105 and u_host.eth_fcs,
# eth_filter, line_rmii, line_fast 4 and eth_mac 48; read by this module's simulation on the commit's
# tree (4937), u_rmii counted by Yosys proc on src/pe_rmii.v of ce33c402.
# Step 4, the SpaceWire line unit removed (2026-12-05): -204 = u_spw (pe_spw) 202 and
# u_host.line_any, line_spw 2 (LINE_CFG selects no unit any more); u_spw counted by Yosys proc
# on src/pe_spw.v of 58bdec62.
# Second Protocol Block in core 1 (4a2, 2026-12-01; moved after the unit removals 2026-12-06): u_pblock1
# (pe_pblock ADV 0, one source with u_pblock; synthesis keeps only the flip-flops it writes) and u_host
# su_owner bit 1; read by this module's simulation on the commit's tree (5947 register bits read).
# u_pblock1 has the flip-flops of u_pblock less those ADV 0 does not write: 1008 with two RX FIFO entries
# (4a2 counted 1006 before pst_f and v_lo2_q), and its RX FIFO grows with the depth like u_pblock's.
# v2 C1/C2 (branch v2, 2026-12-20): +35 = hi_d1, hi_d2, hi_d3 and cont_r of project.v 32 (pin
# contention flags), pel_ref_oe of u_core and u_core1 2 and u_pel.fire_oe 1 (pelsel.oe); read by this
# module's simulation on the commit's tree (5982 register bits read).
FF_BITS = 5982
# the same from the depth (kept a literal above for the ledger, docs/ledger.yaml flip_flops_tree)
_FIFO = 14 * (_RXD - 2) + 2 * ((_RXD - 1).bit_length() - 1) + ((_RXD).bit_length() - 2)
assert FF_BITS == 4528 + _FIFO + 1008 + _FIFO + 1 + 35, (FF_BITS, _RXD)
RESET0 = ("u_pblock.pst_f", "u_pblock.v_lo2_q", "u_pblock1.pst_f", "u_pblock1.v_lo2_q")   # added with reset value 0; checked after every release
if "LITE_NO_MBIST" in sim_defines():
    FF_BITS -= 110
DOC_EXPOSED = "rst_m"
DOC_INTERNAL = ("gpi_m pins_m pins_fm u_pulse.cnt u_host.cs_s u_host.mosi_s u_host.sck_s "
                "u_core.slot u_core.ins u_core1.slot u_core1.ins u_capture.div u_pel.rem u_pel.tsl "
                "u_shm.ic u_shm1.ic u_dly.cal_cnt u_dly.cal_src u_dly.in_m "
                # MBIST collar v2: the write flag of the falling-edge pin stage takes 1 at the
                # first falling edge after rst_s (element 0 is a write); the BIST pins stay 0
                # because they are gated by o_act, which stays 0 until a run
                "u_mbc0.o_w u_mbc1.o_w u_mbc2.o_w u_mbc3.o_w u_mbc4.o_w "
                "u_pblock.nb_drv u_pblock.rx_idle_q u_pblock.sel_r u_pblock1.nb_drv u_pblock1.rx_idle_q u_pblock1.sel_r")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_staggered_release(dut):
    """The exposed register (rst_m) held in reset for one more clock: the state is the
    reference's one clock later, register for register; how it differs from the reference
    at the same clock, and what a soft reset removes of that."""
    if skip_gl(dut):
        return
    if not EXPOSED:
        # run alone: the same release cases as test_first_clock_exposure (no dependence on
        # the order of the tests)
        EXPOSED[:] = sorted((await exposure_sets(dut))[0])
    off = 15000
    horizon = 12
    _, ref, hs = await state_after(dut, off, horizon)
    regs = list(registers(hs))
    # control: a register outside the exposed set, held one clock late, changes nothing
    # (u_core.u_hart0 is a view of the barrel-order registers since 1ea8457, not a register)
    other = "u_core.u_hartA.pc"
    assert other in regs and other not in EXPOSED
    _, s, _ = await state_after(dut, off, horizon, late=[other], hs=hs)
    # (registers only: the SRAM models keep their words through rst_n, so the zero fill of
    # an earlier run of this test shows in the memory arrays of a later one)
    d_other = [k for k in diff(ref, s) if k in regs]
    assert not d_other, f"control: {other} held late changed {d_other[:5]}"
    groups = [EXPOSED[i:i + 1] for i in range(len(EXPOSED))]
    if len(EXPOSED) <= 8:
        subsets = [list(c) for n in range(1, len(EXPOSED) + 1) for c in itertools.combinations(EXPOSED, n)]
    else:
        subsets = groups + [list(c) for c in itertools.combinations(EXPOSED, 2)] + [EXPOSED]
    persistent = {}
    seen_any = False
    for sub in subsets:
        _, s, _ = await state_after(dut, off, horizon, late=sub, hs=hs)
        d = [k for k in diff(ref, s) if k in regs]
        if d:
            persistent[tuple(sub)] = d
        _, s1, _ = await state_after(dut, off, 1, late=sub, hs=hs)
        _, r1, _ = await state_after(dut, off, 1, hs=hs)
        seen_any |= bool(diff(r1, s1))
    assert seen_any, "control: holding an exposed register late was not visible one clock later"
    # a late rst_m is a release one clock later for every register at once: no register is
    # left a clock apart from the others
    _, s_shift, _ = await state_after(dut, off, horizon + 1, late=EXPOSED, hs=hs)
    d_shift = [k for k in diff(ref, s_shift) if k in regs]
    assert not d_shift, f"{EXPOSED} late: one clock later the state is not the reference's: {d_shift[:8]}"
    dut._log.info(f"RESET STAGGER late {EXPOSED}: the state {horizon + 1} clocks after the release equals the reference's "
                  f"after {horizon} clocks in all {len(regs)} registers")
    for sub, d in sorted(persistent.items(), key=lambda x: (len(x[0]), x[0]))[:40]:
        dut._log.info(f"RESET STAGGER late {list(sub)}: after {horizon} clocks still differ: {d}")
    singles = sorted(k for sub in persistent if len(sub) == 1 for k in sub)
    dut._log.info(f"RESET STAGGER {len(subsets)} subsets of {len(EXPOSED)} exposed registers, each one clock late: "
                  f"{len(subsets) - len(persistent)} equal to the reference after {horizon} clocks, "
                  f"{len(persistent)} still differ; single registers that leave a lasting difference: {singles}")
    # what a lasting difference means for the host: the worst subset (all late), then the
    # power-on program without a soft reset, and the pin program's edge clocks
    b, _, _ = await state_after(dut, off, horizon, late=EXPOSED, hs=hs)
    got = await state_program(b)
    assert got == EXPECT + [0x3C], f"all exposed registers late: power-on program read {got}"
    b, t_first = await power(dut, off)
    ref_edges = await pin_edges(b, dut, t_first)
    b, _, _ = await state_after(dut, off, 1, late=EXPOSED, hs=hs)
    t_first = get_sim_time("ps") - CLK_PS
    edges = await pin_edges(b, dut, t_first)
    shift = sorted(set(a - r for a, r in zip(edges, ref_edges)))
    dut._log.info(f"RESET STAGGER all exposed late: power-on program {got}; P0 edges {edges} against {ref_edges}, shift {shift} clocks")
    # after a soft reset from the host the state is the reference's again
    b, _, _ = await state_after(dut, off, horizon, late=EXPOSED, hs=hs)
    await b.xfer([0x01, 4])
    await ClockCycles(dut.clk, 4)
    s_soft = snap(hs)
    b, _, _ = await state_after(dut, off, horizon, hs=hs)
    await b.xfer([0x01, 4])
    await ClockCycles(dut.clk, 4)
    r_soft = snap(hs)
    d = [k for k in diff(r_soft, s_soft) if k in regs]
    dut._log.info(f"RESET STAGGER after a soft reset: {len(d)} registers differ from the reference {d[:8]}")
    # and the pin program started the documented way, with a soft reset first
    soft_edges = []
    for late in ((), EXPOSED):
        b, _, _ = await state_after(dut, off, 1, late=late, hs=hs)
        t_first = get_sim_time("ps") - CLK_PS
        await b.xfer([0x01, 4])
        soft_edges.append(await pin_edges(b, dut, t_first))
    soft_shift = sorted(set(a - r for a, r in zip(soft_edges[1], soft_edges[0])))
    dut._log.info(f"RESET STAGGER pin program after a soft reset: P0 edges {soft_edges[1]} against {soft_edges[0]}, shift {soft_shift} clocks")
    want = os.environ.get("RESET_STAGGER_EXPECT", DOC_STAGGER)
    have = f"lasting={','.join(singles) or 'none'} shift={shift} soft={','.join(d) or 'none'} softshift={soft_shift}"
    assert have == want, f"result '{have}' is not the documented one '{want}'"


# The result this RTL gives, explained in docs/reset_clock.md: with rst_m one clock late
# the whole chip starts one clock later, so a pin program started without a soft reset
# has its edges one clock later; a soft reset puts the hart slots back, and the registers
# listed after `soft=` stay one count behind.
DOC_STAGGER = "lasting=rst_m shift=[1] soft=u_capture.div,u_dly.cal_cnt,u_pel.rem,u_pel.tsl softshift=[0]"

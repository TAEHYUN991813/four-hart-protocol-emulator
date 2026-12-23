# SDF 주석이 실제로 넷리스트에 걸렸는지 클록에서 핀까지, SRAM 클록에서 출력까지의 지연을 재어 SDF 값과 맞춰 보는 gate-level 시험
# SPDX-License-Identifier: Apache-2.0
"""Gate level only. Run through test/run_sdf_gl.sh, which sets SDF_CORNER (slow, typ,
fast or none) and SDF_FILE (the annotated file, empty for none).

test_sdf_sram_clock_to_output: the A_CLK to A_DOUT delay of every output bit of each of the
five SRAM macros that changes while both cores fetch, store and load (program memories
u_prog and u_prog1, shared SRAMs u_shm and u_shm1) and while a deep capture is recorded
and read back (capture SRAM u_capmem), compared with that instance's IOPATH entry in the
converted SDF (rise and fall). Every macro must toggle. Icarus uses the delay of bit 0's
edge for all 16 bits of the path, so bit 0 must match its own edge and every other bit
either value. Without SDF (and on the RTL) the functional model has no delay: 0 ns.

test_sdf_clock_to_pin: the delay from the tb clock to protocol pin P0, which the firmware
drives high and low on alternate ticks. Without SDF it is 0 ns; with SDF it is positive
and is reported for each corner (slow > typ > fast).

test_sdf_overclock_sweep: the overclock control. The program is loaded and the result read
at 20 ns; only the run in between uses a shorter clock period, stepped down in one
simulation (one annotation). The program stores 224 bytes made by ALU operations into
the data memory and the frame buffer (the slow corner's worst register-to-register path
ends in the frame buffer) and sends a checksum of them. Without SDF every period passes;
with SDF, 20 ns must pass and some shorter period must fail, and the first failing period
is reported per corner.

test_sdf_reset_release_arrival (SDF corners only): when rst_s goes high, the time at which
RESET_B rises at the pins of the flip-flops whose recovery or removal check STA reports as
the tightest (the nine falling-edge flip-flops among them), against the edges at their
own CLK pins: both margins must be positive and are reported.

test_sdf_hold_margin (SDF corners only): while all four harts run a loop with pin enable
writes, CRC steps and stores and the host reads the data memory, every change at the D pin of
the flip-flops with the smallest hold slack in the fast corner is placed between the edges at
their CLK pin; the times after the last edge and before the next must be positive and are
reported, with the number of D changes (a flip-flop whose D never changed was not exercised).

test_sdf_tight_hold (SDF corners only): the same measurement on the same flip-flops with a run
that also moves those that test_sdf_hold_margin leaves still (the first six of 2ad37f2: hart
state registers, the P5 synchronizer, an MBIST collar's background bit; see HOLDTIGHT): pin P5
toggles from the test side, an MBIST run with five backgrounds tests u_prog1 first, and then
the two harts of each core run HOLDLOOP with different periods and return addresses. Then
(_tight_more) it moves the first six of d5e01a4c: an MBIST run of u_prog1 with a stuck bit
column in the macro model (at least 4,096 failing reads), core 0's Protocol Block sending
symbols through the lane pair looped back by the bench, both receive lanes changed in one
clock, core 1's hart 2 writing SMP, and two RMII frames received while hart 1 loads a frame
buffer word. Every flip-flop of the table must see its D change, with both times positive.

The instance names of the flip-flops of the last two tests are in test/nl_names.py, one
table per netlist, picked from that netlist's STA reports. run_sdf_gl.sh passes the flow's
netlist in NETLIST; the tests take the table of its MD5 and check each name against the
netlist (a flip-flop cell whose Q drives the net of the RTL name in the table). A netlist
without a table, or a name that does not match, fails both tests.
"""
import os
import re

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Edge, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end
from nl_names import table as nl_table

from test import CLK_PS, Bench, assemble

CORNER = os.environ.get("SDF_CORNER", "none")
SDF_FILE = os.environ.get("SDF_FILE", "")


def _sdf_iopath(path, inst):
    """IOPATH A_CLK A_DOUT (rise triple) (fall triple) of one macro instance in the
    converted SDF (sdf_for_icarus.py): (rise, fall) typical values in ns, the ones Icarus
    annotates."""
    text = open(path).read()
    i = text.index(f"(INSTANCE {inst})")
    t = r"\(([-\d.]+):([-\d.]+):([-\d.]+)\)"
    m = re.search(r"\(IOPATH A_CLK A_DOUT " + t + " " + t + r"\)", text[i:i + 2000])
    return float(m.group(2)), float(m.group(5))


# The five SRAM macros: SDF instance name (after the rename of run_sdf_gl.sh) and the RTL path.
MACROS = [("u_prog__u_sram", "u_prog.u_sram"), ("u_prog1__u_sram", "u_prog1.u_sram"),
          ("u_shm__u_sram__u_sram", "u_shm.u_sram.u_sram"),
          ("u_shm1__u_sram__u_sram", "u_shm1.u_sram.u_sram"), ("u_capmem__u_sram", "u_capmem.u_sram")]


def _handle(dut, name):
    h = dut.user_project
    try:
        for part in name.split("."):
            h = getattr(h, part)
        return h
    except AttributeError:
        return None


def _srams(dut):
    """{SDF instance name: handle}, from the renamed netlist or else the RTL hierarchy."""
    out = {}
    for gl, rtl in MACROS:
        h = _handle(dut, gl)
        if h is None:
            h = _handle(dut, rtl)
        if h is not None:
            out[gl] = h
    return out


TOGGLE = """
loop:   high 0
        low 0
        jmp loop
"""

# Both cores run it: every fetch, store and load changes the word its SRAMs read, and core
# 0 toggles P0 for the capture.
MEMLOOP = """
        ldi r1, 0
        ldi r2, 0x35
loop:   high 0
        addi r2, 0x4B
        st r2, [r1]
        ld r3, [r1]
        low 0
        add r3, r1
        addi r1, 7
        jmp loop
"""


async def _watch_macro(clk, dout, seen, stop):
    """Delay of every resolvable A_DOUT bit change from the last rising A_CLK, into seen."""
    last_rise = [None]

    async def watch_clk():
        while True:
            await RisingEdge(clk)
            last_rise[0] = get_sim_time("ps")

    cocotb.start_soon(watch_clk())
    old = dout.value
    while not stop[0]:
        await Edge(dout)
        now = get_sim_time("ps")
        new = dout.value
        if last_rise[0] is not None and old.is_resolvable and new.is_resolvable:
            o, n = int(old), int(new)
            for k in range(16):
                if (o ^ n) >> k & 1:
                    seen.setdefault((k, "r" if n >> k & 1 else "f"), set()).add(now - last_rise[0])
        old = new


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sdf_sram_clock_to_output(dut):
    srams = _srams(dut)
    assert len(srams) == len(MACROS), f"macros found: {sorted(srams)}"
    b = Bench(dut)
    await b.start()
    words, _ = assemble(MEMLOOP)
    await b.load(words)                       # core 0, PROG_W
    await b.xfer([0x02, 0])                   # START1 0
    data = [0x14, 0]                          # core 1, PROG_W1
    for w in words:
        data += [w >> 8, w & 0xFF]
    await b.xfer(data)
    await b.xfer([0x04, 0])                   # START3 0
    seen = {name: {} for name in srams}
    stop = [False]
    for name, h in srams.items():
        cocotb.start_soon(_watch_macro(h.A_CLK, h.A_DOUT, seen[name], stop))
    await b.xfer([0x01, 4])                   # soft reset
    await b.xfer([0x01, 1 | (1 << 3)])        # hart 0 of core 0 and hart 2 of core 1
    # deep capture of P0 (CAP_CFG mask 0x01, deep), arm, stop, read 64 entries
    await b.xfer([0x30, 0x01, 1 << 4])
    await b.xfer([0x31])
    await ClockCycles(dut.clk, 600)
    await b.xfer([0x33])
    entries = (await b.xfer([0x32, 0x80, 0] + [0] * 128))[3:]
    await ClockCycles(dut.clk, 10)
    stop[0] = True
    report = {name: {key: sorted(v) for key, v in sorted(d.items())} for name, d in seen.items()}
    for name, d in report.items():
        cocotb.log.info(f"corner {CORNER}: {name} A_CLK to A_DOUT delays (ps) {d}")
    cocotb.log.info(f"capture entries read: {entries[:16]} ...")
    quiet = [name for name, d in seen.items() if not d]
    assert not quiet, f"A_DOUT never changed: {quiet}"
    if CORNER == "none":
        assert all(dl == {0} for d in seen.values() for dl in d.values()), report
        return
    for name, d in seen.items():
        rise, fall = _sdf_iopath(SDF_FILE, name)
        R, F = rise * 1000, fall * 1000
        # The macro model's timescale is 1ns/10ps, so SDF values are rounded to 10 ps.
        # Icarus applies one delay to the whole 16 bit A_DOUT path ("multi-bit module path
        # delays are currently not fully supported: using the LSB delay for all bits"), so
        # bit 0 follows its own edge and the other bits take whichever value bit 0 used.
        for (k, edge), delays in d.items():
            if k == 0:
                want = R if edge == "r" else F
                assert all(abs(dl - want) <= 10 for dl in delays), (name, k, edge, delays, want)
            else:
                assert all(min(abs(dl - R), abs(dl - F)) <= 10 for dl in delays), \
                    (name, k, edge, delays, R, F)
        got = {dl for v in d.values() for dl in v}
        assert any(abs(dl - R) <= 10 for dl in got) and any(abs(dl - F) <= 10 for dl in got), \
            (name, sorted(got), R, F)
        cocotb.log.info(f"corner {CORNER}: {name}: {len(d)} bit/edge cases match the SDF IOPATH "
                        f"(rise {rise:.3f}, fall {fall:.3f} ns) within 10 ps")


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_sdf_clock_to_pin(dut):
    b = Bench(dut)
    t0 = get_sim_time("ps")  # Bench.start starts the clock now, high first
    await b.start()
    await b.run_program(text=TOGGLE, harts=1)
    await ClockCycles(dut.clk, 4)
    rise, fall = set(), set()
    for _ in range(40):
        await Edge(dut.p0)
        # the clock's rising edges fall on t0 + k * CLK_PS (a test after the first one
        # starts later than time 0); the delays here are far below one period
        d = (get_sim_time("ps") - t0) % CLK_PS
        (rise if dut.p0.value == 1 else fall).add(d)
    await Timer(1, unit="ns")
    cocotb.log.info(f"corner {CORNER}: clk to P0 delay (ps) rise {sorted(rise)} fall {sorted(fall)}")
    if CORNER == "none":
        assert rise == {0} and fall == {0}, (rise, fall)
    else:
        assert min(rise | fall) > 0, (rise, fall)


SWEEP = """
        ldi r7, 120         ; idle while the test switches the clock
idle:   djnz r7, idle
        ldi r0, 0x5A
        ldi r1, 0x20        ; frame buffer 0x20..0x9F, then data memory 0xA0..0xFF
        ldi r2, 224
fill:   mov r4, r0
        shl r4
        xor r4, r0
        add r4, r1          ; plus the address: 163 different bytes, every bit toggles
        addi r4, 0x3B
        mov r0, r4
        st r0, [r1]
        addi r1, 1
        djnz r2, fill
        ldi r1, 0x20
        ldi r2, 224
        ldi r3, 0
sum:    ld r5, [r1]
        shl r3
        add r3, r5
        xor r3, r1
        addi r1, 1
        djnz r2, sum
        txb r3
        txb r0
        halt
"""


def _sweep_expected():
    """The program's two output bytes, computed from the instruction definitions."""
    r0, mem = 0x5A, {}
    for a in range(0x20, 0x100):
        r4 = (((r0 << 1) & 0xFF) ^ r0) + a
        r0 = (r4 + 0x3B) & 0xFF
        mem[a] = r0
    r3 = 0
    for a in range(0x20, 0x100):
        r3 = ((((r3 << 1) & 0xFF) + mem[a]) & 0xFF) ^ a
    return [r3, r0]


class _SweepBench(Bench):
    """Bench.start with a handle on the clock, so the test can change its period."""

    async def start(self):
        dut = self.dut
        self.clock = Clock(dut.clk, CLK_PS, unit="ps")
        self.clock.start()
        dut.ena.value = 1
        dut.ui_in.value = self.ui
        dut.ext_oe.value = 0
        dut.ext_out.value = 0
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 5)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 5)

    async def period(self, ps):
        """Switch the clock period at a falling edge; the new clock starts low, so no
        phase is shorter than half the new period."""
        await FallingEdge(self.dut.clk)
        self.clock.stop()
        self.clock = Clock(self.dut.clk, ps, unit="ps")
        self.clock.start(start_high=False)


PERIODS_PS = [20000, 16000, 14000, 12000, 11000, 10000, 9000, 8000, 7000, 6000, 5000, 4500, 4000,
              3500, 3000, 2500, 2000]


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_sdf_overclock_sweep(dut):
    want = _sweep_expected()
    b = _SweepBench(dut)
    await b.start()
    results = []
    for ps in PERIODS_PS:
        dut.rst_n.value = 0  # full reset at 20 ns before every period
        await ClockCycles(dut.clk, 5)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 5)
        await b.run_program(text=SWEEP, harts=1)
        await b.period(ps)
        await ClockCycles(dut.clk, 12000)  # the run takes about 6,600 clocks
        await b.period(CLK_PS)
        await ClockCycles(dut.clk, 10)
        try:
            st = await b.status()
            count = st[3] & 7
            got = (await b.xfer([0x21] + [0] * count))[1:] if count else []
            halted = bool(st[0] & 0x40)
        except ValueError:
            # An unresolved bit (X) on the pins during the reply also fails the period. The
            # macro outputs are logged with it: the SRAM model's words start as X until written.
            xs = [n for n, h in _srams(dut).items() if not h.A_DOUT.value.is_resolvable]
            got, halted = f"X on the pins (uo_out {dut.uo_out.value}; macro A_DOUT with X: {xs})", None
        ok = got == want and bool(halted)
        results.append((ps, ok, got))
        cocotb.log.info(f"corner {CORNER}: clock {ps / 1000:g} ns {'pass' if ok else 'FAIL'} "
                        f"(got {got}, want {want}, halted {halted})")
        if not ok and CORNER != "none":
            break
    first_fail = next((ps for ps, ok, _ in results if not ok), None)
    if first_fail is not None:
        # The failing period can leave X in the chip (on the 2ad37f2 netlist the reply had X
        # on the pins in all three corners), and @no_late_at_end reads STATUS once more after
        # this body. A full reset at 20 ns first: the late flags of a failed overclock run
        # say nothing, and every period before it started from its own reset anyway.
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 5)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 5)
    cocotb.log.info(f"corner {CORNER}: first failing clock period "
                    f"{'none down to %g ns' % (PERIODS_PS[-1] / 1000) if first_fail is None else '%g ns' % (first_fail / 1000)}")
    assert results[0][1], f"the 20 ns run must pass: {results[0]}"
    if CORNER == "none":
        assert first_fail is None, results
    else:
        assert first_fail is not None, "with SDF some shorter period must fail"


async def _rises(sig, out):
    while True:
        await RisingEdge(sig)
        out.append(get_sim_time("ps"))


@cocotb.test(skip=CORNER == "none")
@no_late_at_end
async def test_sdf_reset_release_arrival(dut):
    """The release of rst_s at the pins of the flip-flops it resets, with SDF delays: for
    each flip-flop of reset_ffs in the netlist's table (test/nl_names.py), RESET_B must rise
    after the clock edge at its CLK pin that released rst_s has arrived (removal) and before
    the next edge at that pin (recovery); both margins are reported. Icarus does not
    evaluate the cells' $recrem checks, so the margins are measured here instead. Also
    reported: when rst_n, released at a tb clock edge, reaches RESET_B of rst_m, when that
    edge reaches its CLK pin, and when rst_m rises; this decides at which edge the chip
    leaves reset (test_reset_release, SDF)."""
    up = dut.user_project
    md5, nl = nl_table(os.environ.get("NETLIST", ""))
    cocotb.log.info(f"corner {CORNER}: netlist MD5 {md5}, names of {nl['run']} (test/nl_names.py)")
    ffs = [(name, label, edge, up[name]) for name, label, edge in nl["reset_ffs"]]
    rst_s = up[nl["rst_s"][0]]
    rst_m = up[nl["rst_m"][0]]
    rec = {"rst_s": [], "clk": [], "rst_n": [], "rst_m": ([], [], [])}
    tasks = [cocotb.start_soon(_rises(rst_s["Q"], rec["rst_s"])),
             cocotb.start_soon(_rises(dut.clk, rec["clk"])),
             cocotb.start_soon(_rises(dut.rst_n, rec["rst_n"]))]
    for pin, out in zip(("RESET_B", "CLK", "Q"), rec["rst_m"]):
        tasks.append(cocotb.start_soon(_rises(rst_m[pin], out)))
    for name, _, _, h in ffs:
        rec[name] = ([], [])
        tasks.append(cocotb.start_soon(_rises(h["RESET_B"], rec[name][0])))
        tasks.append(cocotb.start_soon(_rises(h["CLK"], rec[name][1])))
    # The nets that drive RESET_B of two of them, to see the wire delay to the pin.
    nets = {}
    for name, net in nl["reset_nets"]:
        try:
            nets[name] = []
            tasks.append(cocotb.start_soon(_rises(up[net], nets[name])))
        except KeyError:
            del nets[name]
    b = _SweepBench(dut)
    await b.start()                      # rst_n low for 5 clocks, then 5 clocks running
    await ClockCycles(dut.clk, 5)
    for t in tasks:
        t.cancel()
    assert len(rec["rst_s"]) == 1, f"rst_s rose {len(rec['rst_s'])} times"
    t_s = rec["rst_s"][0]
    t_clk = max(t for t in rec["clk"] if t < t_s)
    cocotb.log.info(f"corner {CORNER}: rst_s Q rises {t_s - t_clk:.0f} ps after the tb clock edge")
    t_n = rec["rst_n"][0]
    t_e = max(t for t in rec["clk"] if t <= t_n)
    rb, ck, q = rec["rst_m"]
    t_ck = min(t for t in ck if t >= t_e)
    cocotb.log.info(f"corner {CORNER}: rst_n released {t_n - t_e:.0f} ps after a tb clock edge reaches "
                    f"RESET_B of rst_m {rb[0] - t_n:.0f} ps later; that edge reaches its CLK pin "
                    f"{t_ck - t_e:.0f} ps after the tb edge; rst_m Q rises {q[0] - t_e:.0f} ps after the tb edge")
    for name, t_net in nets.items():
        if t_net and rec.get(name) and rec[name][0]:
            cocotb.log.info(f"corner {CORNER}: {name} RESET_B pin rises {rec[name][0][0] - t_net[0]:.0f} ps "
                            f"after the net that drives it")
    worst = {}
    for name, label, edge, _ in ffs:
        rel, clk = rec[name]
        assert len(rel) == 1, f"{name} ({label}): RESET_B rose {len(rel)} times"
        t_rel = rel[0]
        before = [t for t in clk if t <= t_rel]
        after = [t for t in clk if t > t_rel]
        removal = t_rel - before[-1]
        recovery = after[0] - t_rel
        cocotb.log.info(f"corner {CORNER}: {name} {label} ({edge} clk): RESET_B rises "
                        f"{t_rel - t_clk:.0f} ps after the tb clock edge; removal margin "
                        f"{removal:.0f} ps, recovery margin {recovery:.0f} ps")
        assert removal > 0 and recovery > 0, (name, label, removal, recovery)
        for k, v in (("removal", removal), ("recovery", recovery)):
            if k not in worst or v < worst[k][0]:
                worst[k] = (v, name, label)
    for k, (v, name, label) in worst.items():
        cocotb.log.info(f"corner {CORNER}: smallest {k} margin {v:.0f} ps at {name} {label}")


# All four harts run it: the enables of P1 and P3 on and off in every pass (the pin
# registers of both harts of a core, oe0_q and oe1_q), a CRC-16 step over a byte that changes
# in every pass (all 16 bits of the CRC register move) and a store of that byte into the data
# memory, which the host reads meanwhile (the read path of u_shm, xq: the bytes of the 32
# addresses read differ from each other). The byte and the address both repeat after 256
# passes, so the memory holds the same values at each read.
HOLDLOOP = """
        ldi r1, 0x10
        ldi r2, 0x21
        crcpoly r1, r2
        ldi r3, 0xFF
        crcset r3, r3
        ldi r5, 0x0A
        ldi r6, 0
        ldi r4, 0xA0
loop:   woe r5
        addi r3, 0x35
        crc r3, 8
        st r3, [r4]
        woe r6
        addi r4, 1
        jmp loop
"""


async def _changes(sig, out):
    while True:
        await Edge(sig)
        out.append(get_sim_time("ps"))


async def _changes01(sig, out):
    """Times at which sig goes between 0 and 1 (a change from or to X or Z is not counted:
    the first value after reset is not a toggle)."""
    last = str(sig.value)
    while True:
        await Edge(sig)
        v = str(sig.value)
        if last in ("0", "1") and v in ("0", "1") and v != last:
            out.append(get_sim_time("ps"))
        last = v


@cocotb.test(skip=CORNER == "none")
@no_late_at_end
async def test_sdf_hold_margin(dut):
    """The hold side at the pins, with SDF delays: for each capturing flip-flop of hold_ffs in
    the netlist's table (test/nl_names.py), every change of its D pin is placed between the
    rising edges at its CLK pin. The time from the last edge (hold side) and to the next edge (setup side) must both be positive;
    the smallest of each is reported with the number of D changes. Icarus does not evaluate
    the cells' $setuphold checks, so the distances are measured here instead."""
    from bisect import bisect_right
    up = dut.user_project
    md5, nl = nl_table(os.environ.get("NETLIST", ""))
    cocotb.log.info(f"corner {CORNER}: netlist MD5 {md5}, names of {nl['run']} (test/nl_names.py)")
    ffs = [(name, q, src, sta, up[name]) for name, q, src, sta in nl["hold_ffs"]]
    b = Bench(dut)
    await b.start()
    words, _ = assemble(HOLDLOOP)
    await b.load(words)                       # core 0, PROG_W
    await b.xfer([0x02, 0])                   # START1 0
    data = [0x14, 0]                          # core 1, PROG_W1
    for w in words:
        data += [w >> 8, w & 0xFF]
    await b.xfer(data)
    await b.xfer([0x04, 0])                   # START3 0
    rec, tasks = {}, []
    for name, _, _, _, h in ffs:
        rec[name] = ([], [])
        tasks.append(cocotb.start_soon(_rises(h["CLK"], rec[name][0])))
        tasks.append(cocotb.start_soon(_changes(h["D"], rec[name][1])))
    await b.xfer([0x01, 4])                   # soft reset
    await b.xfer([0x01, 0x1B])                # harts 0 and 1 of core 0, 2 and 3 of core 1
    reads = []
    for _ in range(3):                        # DATA_R of core 0 while the harts store
        await ClockCycles(dut.clk, 500)
        reads.append((await b.xfer([0x13, 0xA0] + [0] * 32))[2:])
    st = await b.status()
    for t in tasks:
        t.cancel()
    cocotb.log.info(f"corner {CORNER}: STATUS after the run {st}; DATA_R from 0xA0: {reads}")
    for name, q, src, sta, _ in ffs:
        clk, dch = rec[name]
        hold = setup = None
        for t in dch:
            i = bisect_right(clk, t)
            if i > 0:
                hold = t - clk[i - 1] if hold is None else min(hold, t - clk[i - 1])
            if i < len(clk):
                setup = clk[i] - t if setup is None else min(setup, clk[i] - t)
        cocotb.log.info(f"corner {CORNER}: {name} D of {q} (from {src}, STA hold slack {sta:g} ps): "
                        f"{len(dch)} D changes, smallest time after a CLK edge {hold} ps, "
                        f"smallest time before the next {setup} ps")
        assert hold is None or hold > 0, (name, q, hold)
        assert setup is None or setup > 0, (name, q, setup)


# What moves the D pins of the six flip-flops with the smallest fast-corner hold slack of
# 2ad37f2 (the first six hold_ffs of its table), none of which HOLDLOOP moves:
#   - u_core.perA[5], u_core1.perA[1], u_core1.perA[6] and u_core1.lrB[3]: the two register
#     sets of a core's hart state trade places every clock (src/pe_core.v, u_hartA and
#     u_hartB: perA takes perB; lrB takes lrA, or lr_d when the hart executes), so these D
#     pins change in every clock in which the two harts of the core hold different values.
#     The period (per) is set only by tset and tsetr, the return address (lr) only by call
#     and lcall. In HOLDLOOP both harts of a core run the same words from word 0 and do
#     neither, so per and lr stay 0 in both.
#   - capmem_wdata[13]: the second flip-flop of the synchronizer of P5 (pins_s[5] of
#     src/project.v, which the capture stores as bit 13 of an entry, {pins, dt}; synthesis
#     names the cell after that net). Its D is the first flip-flop, pins_m[5], so it moves
#     when P5 changes. In HOLDLOOP P5 floats high.
#   - u_mbc3.c_bg[2]: the background of the read compared in the MBIST collar of u_prog1
#     (src/pe_mbist_col.v, c_bg <= bg). Its D is bit 2 of the collar's background, which is 1
#     only for background 4 (0x00FF): it moves when an MBIST run on macro 3 with five
#     backgrounds reaches background 4 and when the run ends (bg cleared with bist_en 0). It
#     does not move in functional operation, and MBIST does not start while a hart runs.
# HOLDTIGHT is HOLDLOOP after an entry that gives the two harts of each core a different
# period (0 and 0x062: bits 1, 5 and 6 differ) and a different return address (2 and 9: bit 3
# differs). Harts 1 and 3 start at hart1.
HOLDTIGHT = """
        tset 0
        call sub
        jmp main
sub:    ret
hart1:  tset 0x062
        nop
        nop
        nop
        call sub
main:
""" + HOLDLOOP
MBIST_U_PROG1 = 0x0B                      # MBIST cfg: March C-, five backgrounds, macro 3
MBIST_CLOCKS = 4 + 10 * 1024 * 5          # of that run (docs/mbist.md)


async def _toggle(b, pin, clocks):
    """Drive pin from the test side, inverted every clocks clocks at the falling edge."""
    level = 0
    while True:
        await ClockCycles(b.dut.clk, clocks)
        await FallingEdge(b.dut.clk)
        level ^= 1
        b.drive(pin, level)


async def _tight_run(b, program):
    """The sequence of test_sdf_tight_hold after b.start(): P5 toggles all along; an MBIST run
    of u_prog1 with five backgrounds (before the harts start, which it requires; it destroys
    u_prog1, so the programs are loaded after it); then program on all four harts, harts 1 and
    3 from its label hart1 (0 if none), while the host reads core 0's data memory as in
    test_sdf_hold_margin. Returns (MBIST result bytes, STATUS, DATA_R reads)."""
    dut = b.dut
    p5 = cocotb.start_soon(_toggle(b, 5, 7))
    await ClockCycles(dut.clk, 140)          # zero fill of the shared SRAMs after reset
    rx = await b.xfer([0x48, MBIST_U_PROG1, 0])
    assert rx[2] == 0x80 | MBIST_U_PROG1, f"MBIST not started: first result byte {rx[2]:#04x}"
    await ClockCycles(dut.clk, MBIST_CLOCKS)
    for _ in range(10):
        mb = (await b.xfer([0x49] + [0] * 12))[1:]
        if not mb[0] & 0x80:
            break
    words, labels = assemble(program)
    h1 = labels.get("hart1", 0)
    await b.load(words)                       # core 0, PROG_W
    await b.xfer([0x02, h1])                  # START1
    data = [0x14, 0]                          # core 1, PROG_W1
    for w in words:
        data += [w >> 8, w & 0xFF]
    await b.xfer(data)
    await b.xfer([0x04, h1])                  # START3
    await b.xfer([0x01, 4])                   # soft reset
    await b.xfer([0x01, 0x1B])                # harts 0 and 1 of core 0, 2 and 3 of core 1
    reads = []
    for _ in range(3):                        # DATA_R of core 0 while the harts store
        await ClockCycles(dut.clk, 500)
        reads.append((await b.xfer([0x13, 0xA0] + [0] * 32))[2:])
    st = await b.status()
    p5.cancel()
    b.drive(5, None)
    return mb, st, reads


# What moves the D pins of the six flip-flops with the smallest fast-corner hold slack of
# d5e01a4c (rc1 plan A, the first six hold_ffs of its table), none of which _tight_run moves:
#   - u_mbist.fcnt[12]: the count of failing reads of an MBIST run (src/pe_mbist.v, +1 per
#     read with a nonzero syndrome, cleared at start), so bit 12 needs 4,096 failing reads.
#     _stuck_column makes one bit of u_prog1's macro model read 0 at every address (as
#     test_mbist_chip's stuck_at_0 does for one cell): March C- with five backgrounds then fails
#     14,336 reads.
#   - u_pblock/pdbl: set when both lanes of the pair receiver change in one clock (p_dbl of
#     src/pe_pblock.v), cleared by a SLNK write with bit 4: the bench changes P6 and P7
#     together three times, the firmware then writes SLNK with bit 4.
#   - u_sym.tsr[5]: the symbol layer's transmit shift register (src/pe_sym.v), which moves when
#     the layer sends: core 0's firmware queues eight symbols (pair_tx, sym_tx; the settings
#     and the code of test_su_sym_tx).
#   - su_frd[6]: the word the Protocol Block's receiver hands to the frame rules (rp_d of
#     pe_pblock, fr_d), which takes each received word: the bench loops P4/P5 back to P6/P7
#     (pair_rx, test_su_sym_pair_bytes), and the RMII frames below are received words too.
#   - u_pblock1.smpr[2]: SMP of core 1's Protocol Block, written by hart 2 with 4 and 0.
#   - u_shm.hf_d[10]: the queued word forwarded to a hart's load (pe_shm.v, h_fwd), which is
#     nonzero only while the hart's address is a frame buffer word in the line units' write
#     queue: hart 1 loads byte 0x40 of the frame buffer (ldx page 2) in every tick while hart 0
#     loads and stores (the setup of test_shm_rmii100_stress), so the port has no free edge
#     and a received word waits in the queue; two RMII frames at 100 Mbit/s with 0xFF payload
#     are received (P5 does not toggle here: it is an RMII pin).
async def _stuck_column(up, bit):
    """u_prog1's macro model reads 0 in bit at every address: at each falling clock edge the
    bit of the word at A_BIST_ADDR is cleared, before the rising edge that reads it."""
    try:
        m = up["u_prog1__u_sram"]                 # gate level (netlist instance name)
    except (AttributeError, KeyError):
        m = up.u_prog1.u_sram                     # RTL
    mem = m.i_SRAM_1P_behavioral_bm_bist.memory
    while True:
        await FallingEdge(m.A_CLK)
        a = m.A_BIST_ADDR.value
        if not a.is_resolvable:
            continue
        cell = mem[int(a)]
        v = cell.value
        if v.is_resolvable and (int(v) >> bit) & 1:
            cell.value = int(v) & ~(1 << bit)


async def _tight_more(b):
    """After _tight_run: the harts stop; an MBIST run of u_prog1 with a stuck column; core 0's
    Protocol Block sends symbols through the lane pair while the bench loops them back, then
    the bench changes both receive lanes together and core 1's hart 2 writes SMP; then two RMII
    frames are received while hart 1 loads a frame buffer word. Returns (MBIST result bytes,
    the two receive statuses)."""
    import random
    import test_pe_sym as ps
    import test_shm as tsh
    from test_su_sym import PINS, RXP, TABLE, loopback, sym_setup, xw
    dut, up = b.dut, b.dut.user_project
    await b.xfer([0x01, 0])                   # stop the harts (MBIST does not start while one runs)
    fault = cocotb.start_soon(_stuck_column(up, 0))
    rx = await b.xfer([0x48, MBIST_U_PROG1, 0])
    assert rx[2] == 0x80 | MBIST_U_PROG1, f"MBIST not started: first result byte {rx[2]:#04x}"
    await ClockCycles(dut.clk, MBIST_CLOCKS)
    for _ in range(10):
        mb = (await b.xfer([0x49] + [0] * 12))[1:]
        if not mb[0] & 0x80:
            break
    fault.cancel()
    # Protocol Blocks: core 0 sends symbols (pair_tx, sym_tx) and receives the pair (pair_rx).
    c = ps.GEN["g1"]
    vals = ps.rand_values(random.Random(1209), 8)
    fw0 = (f"        ldi r0, {PINS}\n        pbwrite PINS, r0\n" + TABLE
           + "        ldi r0, 0x08\n        pbwrite LEN, r0\n" + sym_setup(c)
           + "        ldi r0, 0x0D\n        pbwrite 27, r0          ; SLNK pair_rx, pair_tx, sym_tx\n"
           + "        ldi r0, 0xA4\n        pbwrite CTRL, r0\n" + xw(ps.A_CTRL, c.ctrl))
    for n, v in enumerate(vals):
        fw0 += (f"w{n}:     ldi r0, {0x80 | ps.A_STAT}\n        pbwrite 24, r0\n        pbread r1, 25\n"
                f"        ldi r6, 2\n        and r1, r6\n        jnz w{n}\n"
                + f"        ldi r0, {0x80 | ps.A_TQL}\n        pbwrite 24, r0\n        ldi r0, {v & 0xFF}\n        pbwrite 25, r0\n"
                + f"        ldi r0, {v >> 8}\n        pbwrite 25, r0\n")
    fw0 += ("        ldi r3, 200\nsp:     djnz r3, sp\n"
            "        ldi r0, 0x1F\n        pbwrite 27, r0          ; SLNK bit 4: clear pdbl\n        halt\n")
    fw1 = "".join(f"        ldi r0, {v}\n        pbwrite SMP, r0\n" for v in (4, 0, 4, 0, 4, 0)) + "        halt\n"
    w0, _ = assemble(fw0)
    w1, _ = assemble(fw1)
    b.drive(RXP, 0)
    b.drive(RXP + 1, 0)
    await b.load(w0)                          # core 0, PROG_W
    await b.xfer([0x02, 0])                   # START1
    data = [0x14, 0]                          # core 1, PROG_W1
    for w in w1:
        data += [w >> 8, w & 0xFF]
    await b.xfer(data)
    await b.xfer([0x04, 0])                   # START3
    await b.xfer([0x01, 4])                   # soft reset
    await b.xfer([0x01, 0x09])                # hart 0 of core 0, hart 2 of core 1
    lb = cocotb.start_soon(loopback(b))
    await ClockCycles(dut.clk, 2500)
    lb.cancel()
    s = (0, 0)
    b.drive(RXP, 0)
    b.drive(RXP + 1, 0)
    for _ in range(3):                        # both lanes in one clock: p_dbl
        await Timer(200, "ns")
        s = (s[0] ^ 1, s[1] ^ 1)
        b.drive(RXP, s[0])
        b.drive(RXP + 1, s[1])
    await ClockCycles(dut.clk, 3000)
    b.drive(RXP, None)
    b.drive(RXP + 1, None)
    # RMII: test_shm_rmii100_stress's setup; hart 1 then loads byte 0x40 of the frame buffer.
    await b.xfer([0x01, 0])
    phy = tsh.PhyPB(b, fast=True)
    fw = tsh.pb_fw().split("\n")
    h0 = [i for i, ln in enumerate(fw) if ln.strip().startswith("halt") and "hart 0" in ln]
    last = max(i for i, ln in enumerate(fw) if ln.strip().startswith("halt"))
    assert len(h0) == 1 and last > h0[0], "rmii_pb.pe layout"
    fw[last] = "\n".join(["        ldi r0, 0xA5", "        st r0, 0x0F", "        ldi r2, 0x40", "h1loop:",
                          "        ldx r1, 2:[r2]", "        ldx r3, 2:[r2]", "        ldx r4, 2:[r2]",
                          "        jmp h1loop"])
    fw[h0[0]] = "\n".join(["loop0:"] + ["        " + x for x in tsh.hammer(0x10)] + ["        jmp loop0"])
    await b.xfer([0x12, 0x18, 0x04] + [0] * 6)  # rmii_pb.pe CFG: bit 2 100 Mbit/s, no filter
    await b.xfer([0x12, 0x0F, 0])
    await b.xfer([0x46, 1])                   # SU_OWN: hart 1 sets the unit up
    await b.run_program(text="\n".join(fw) + "\n", harts=2)
    for _ in range(100):
        if (await b.xfer([0x13, 0x0F, 0]))[2] == 0xA5:
            break
        await ClockCycles(dut.clk, 200)
    else:
        raise AssertionError("hart 1 did not finish rmii_pb.pe")
    for t in tsh.line_settings(True):
        await b.xfer(t)
    await b.xfer([0x01, 3])                   # hart 0 too, no soft reset
    rng = random.Random(5)
    rxs = []
    for _ in range(2):
        frame = tsh.build_frame(tsh.MAC, tsh.PEER, 0x88B5, bytes([0xFF] * 112))
        frame = frame + tsh.fcs(frame)
        await b.xfer([tsh.RX_ARM, 1])
        await phy.send(frame, rng=rng)
        await ClockCycles(dut.clk, 40)
        rxs.append(await tsh.rx_status(b))
    await b.xfer([0x01, 0])
    return mb, rxs


@cocotb.test(skip=CORNER == "none")
@no_late_at_end
async def test_sdf_tight_hold(dut):
    """test_sdf_hold_margin on the flip-flops of hold_ffs with a run that moves the D pins of
    the first six of 2ad37f2 as well (see HOLDTIGHT and _tight_run): every flip-flop of the
    table must see its D pin change, and every change must come after the last rising edge at
    its CLK pin and before the next (both times positive, the smallest reported). The MBIST
    run must pass with the clock count of its formula. _tight_more then moves the first six of
    d5e01a4c as well: its MBIST run with a stuck column must fail with at least 4,096 failing
    reads, and both RMII frames must be received with a good FCS. _tight_extra (test/tight_extra.py)
    then moves the hold_ffs of a00336ae that the two runs leave still (the FIFO entry, the symbol
    layer, the frame buffer write queue, core 0's CRC polynomial): its symbol firmware must end
    with its marker and its RMII frames must be received with a good FCS. A D change is counted
    only between 0 and 1 (_changes01), so the first value after reset does not count."""
    from bisect import bisect_right
    from tight_extra import _tight_extra
    up = dut.user_project
    md5, nl = nl_table(os.environ.get("NETLIST", ""))
    cocotb.log.info(f"corner {CORNER}: netlist MD5 {md5}, names of {nl['run']} (test/nl_names.py)")
    ffs = [(name, q, src, sta, up[name]) for name, q, src, sta in nl["hold_ffs"]]
    b = Bench(dut)
    await b.start()
    rec, tasks = {}, []
    for name, _, _, _, h in ffs:
        rec[name] = ([], [])
        tasks.append(cocotb.start_soon(_rises(h["CLK"], rec[name][0])))
        tasks.append(cocotb.start_soon(_changes01(h["D"], rec[name][1])))
    mb, st, reads = await _tight_run(b, HOLDTIGHT)
    mbf, rxs = await _tight_more(b)
    mark, rxe = await _tight_extra(b)
    for t in tasks:
        t.cancel()
    cycles = ((mb[8] & 3) << 16) | (mb[9] << 8) | mb[10]
    cocotb.log.info(f"corner {CORNER}: MBIST of u_prog1 {mb}, {cycles} clocks; STATUS after the run {st}; "
                    f"DATA_R from 0xA0: {reads}")
    fails = (mbf[1] << 8) | mbf[2]
    cocotb.log.info(f"corner {CORNER}: MBIST of u_prog1 with a stuck column {mbf}, {fails} failing reads; "
                    f"RMII receive statuses {rxs}")
    assert mb[:8] == [0x40 | MBIST_U_PROG1] + [0] * 7 and cycles == MBIST_CLOCKS, f"MBIST {mb}"
    assert mbf[0] == 0x60 | MBIST_U_PROG1 and fails >= 4096, f"MBIST with a stuck column {mbf}"
    assert all(r["done"] == 1 and r["fcs_ok"] == 1 for r in rxs), f"RMII receive {rxs}"
    cocotb.log.info(f"corner {CORNER}: _tight_extra symbol marker {mark:#04x}; RMII (rbw) receive statuses {rxe}")
    assert mark == 0x5A, f"_tight_extra symbol firmware did not end: marker {mark:#04x}"
    assert all(r["done"] == 1 and r["fcs_ok"] == 1 for r in rxe), f"_tight_extra RMII receive {rxe}"
    bad = []
    for name, q, src, sta, _ in ffs:
        clk, dch = rec[name]
        hold = setup = None
        for t in dch:
            i = bisect_right(clk, t)
            if i > 0:
                hold = t - clk[i - 1] if hold is None else min(hold, t - clk[i - 1])
            if i < len(clk):
                setup = clk[i] - t if setup is None else min(setup, clk[i] - t)
        cocotb.log.info(f"corner {CORNER}: {name} D of {q} (from {src}, STA hold slack {sta:g} ps): "
                        f"{len(dch)} D changes, smallest time after a CLK edge {hold} ps, "
                        f"smallest time before the next {setup} ps")
        if not dch:
            bad.append(f"{q}: no D change")
        elif hold is None or hold <= 0 or setup is None or setup <= 0:
            bad.append(f"{q}: hold {hold} ps, setup {setup} ps")
    assert not bad, "; ".join(bad)

# int6 의 ISA 추가(.h 반 tick 핀 쓰기, twait.t, waitm, waite 와 사건 flag)를 핀 시각과 참조 모델 lockstep 으로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""ISA additions of branch int6 (src/pe_core.v, docs/isa3.md).

- test_isa3_half_tick: a pin write with .h lands one clock after the same write without
  it, for low/high, shout, wrp and woe: a hart places edges on every clock of the 20 ns
  grid, not only on its own ticks.
- test_isa3_twait_t: twait.t toggles the pin in the tick the period ends, so a square wave
  takes two instructions a half period (twait.t, jmp) and its edges are exactly a period
  apart, down to a period of two ticks.
- test_isa3_waitm: waitm wakes only on the whole pattern of the masked pins, waitm.ne on
  any change of them, and .to gives up with Z = 1.
- test_isa3_waite: waite wakes on an event flag set by the other hart, on a byte from the
  host, on room in the output FIFO and on the end of the timer period; evc clears a flag.
- test_isa3_lockstep: random programs with these instructions, RTL against tools/peiss at
  every clock (the harness of test_iss_diff.py).
- test_isa3_model_h_masks: the reference model's .h landing rule with a launch-like write of
  the hart's output bit in the clock between (one-pin forms land their pin, wrp.h and woe.h
  the bits they change); the lockstep cannot show it, as the model has no launcher.
- test_isa3_tick_lockstep: the same with the tick generator instructions mixed in (gen.py
  isa3=True and tick=True in one program), so .h, waite and twait.t meet tset, tfn and twait.f.

Times are counted in clocks at the pins (the line as the bus shows it).
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles
from late_check import late_on_purpose, no_late_at_end

from test import Bench, assemble, record_edges
from test_iss_diff import DiffBench, _seeds

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from peiss.cov import Coverage  # noqa: E402

GL = os.environ.get("GATES") == "yes"


async def edges_of(b, pins):
    store = {p: [] for p in pins}
    for p in pins:
        cocotb.start_soon(record_edges(b.line(p), store[p]))
    return store


HALF = """
        low 0
        low 1
        ldi r3, 0xFF
        woe r3
        tset 10
lp:     twait
        high 0              ; tick k
        {w1} 1              ; tick k + 1 (+ one clock with .h)
        twait
        low 0
        {w0} 1
        twait
        ldi r1, 0x80
        ldi r2, 0x80
        shout r1, 2         ; P2 high at tick j
        {sh} r2, 3          ; P3 high at tick j + 1 (+ one clock)
        twait
        ldi r1, 0
        ldi r2, 0
        shout r1, 2
        {sh} r2, 3
        twait
        ldi r4, 0x10
        ldi r5, 0x20
        ldi r6, 0
        wrp r4              ; P4 high, the others low
        {wrp} r5            ; then P5 high alone
        twait
        wrp r6
        jmp lp
"""


async def _half_run(dut, b, h):
    text = HALF.format(w1="high.h" if h else "high", w0="low.h" if h else "low",
                       sh="shout.h" if h else "shout", wrp="wrp.h" if h else "wrp")
    await b.run_program(text=text)
    ev = await edges_of(b, range(6))
    await ClockCycles(dut.clk, 900)
    out = {}
    # P1 after P0, P3 after P2, both directions; P5 rising after P4 rising.
    for a, c in ((0, 1), (2, 3)):
        d = [t1 - t0 for (t0, l0), (t1, l1) in zip(ev[a], ev[c]) if l0 == l1]
        assert len(d) >= 8, (a, c, ev[a], ev[c])
        out[(a, c)] = set(d)
    up4 = [t for t, l in ev[4] if l == 1]
    up5 = [t for t, l in ev[5] if l == 1]
    assert len(up4) >= 4 and len(up5) >= 4, (ev[4], ev[5])
    out[(4, 5)] = {t5 - t4 for t4, t5 in zip(up4, up5)}
    return out


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_isa3_half_tick(dut):
    b = Bench(dut)
    await b.start()
    plain = await _half_run(dut, b, False)
    half = await _half_run(dut, b, True)
    cocotb.log.info(f"ISA3 HALF without .h {plain}, with .h {half} (clocks)")
    # A hart's tick is two clocks: the next instruction's write is two clocks later, three
    # with .h. shout has one more instruction in between (ldi is before both).
    assert plain == {(0, 1): {2}, (2, 3): {2}, (4, 5): {2}}, plain
    assert half == {(0, 1): {3}, (2, 3): {3}, (4, 5): {3}}, half


TOGGLE = """
        low 2
        tset {n}
lp:     twait.t 2
        jmp lp
"""


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_isa3_twait_t(dut):
    b = Bench(dut)
    await b.start()
    for n in (2, 3, 7, 25):
        await b.run_program(text=TOGGLE.format(n=n))
        ev = await edges_of(b, (2,))
        await ClockCycles(dut.clk, 2 * n * 30 + 40)
        t2 = [t for t, _ in ev[2]]
        d2 = {c - a for a, c in zip(t2, t2[1:])}
        assert len(t2) >= 20 and d2 == {2 * n}, f"period {n}: P2 edges {sorted(d2)} clocks apart"
        cocotb.log.info(f"ISA3 TWAIT.T period {n} ticks: {len(t2)} edges of P2, all {2 * n} clocks apart")
        await b.xfer([0x01, 0])


WAITM = """
        low 4
        ldi r1, 0x0C        ; pins 2 and 3
        ldi r2, 0x08        ; P3 = 1, P2 = 0
        waitm r1, r2
        high 4
        waitm.ne r1, r2     ; any change of the two
        low 4
        tset 20
        ldi r2, 0x04        ; P3 = 0, P2 = 1: never, the test holds P3 high
        waitm.to r1, r2
        jz gave_up
        halt
gave_up: ldi r0, 0x5A
        txb r0
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_isa3_waitm(dut):
    b = Bench(dut)
    await b.start()
    b.drive(2, 1)
    b.drive(3, 1)
    b.drive(0, 0)
    await b.run_program(text=WAITM)
    for p2, p3 in ((1, 1), (0, 0), (1, 0), (1, 1)):
        b.drive(2, p2)
        b.drive(3, p3)
        await ClockCycles(dut.clk, 40)
        assert b.level(4) == 0, f"woke with P2 = {p2}, P3 = {p3}"
    # Pins outside the mask do not matter.
    b.drive(0, 1)
    await ClockCycles(dut.clk, 40)
    assert b.level(4) == 0
    b.drive(2, 0)
    await ClockCycles(dut.clk, 12)
    assert b.level(4) == 1, "P2 = 0, P3 = 1 did not wake the hart"
    b.drive(0, 0)
    await ClockCycles(dut.clk, 40)
    assert b.level(4) == 1, "a pin outside the mask ended waitm.ne"
    b.drive(3, 1)
    b.drive(2, 1)
    await ClockCycles(dut.clk, 12)
    assert b.level(4) == 0, "a change of P2 did not end waitm.ne"
    assert await b.recv(1) == [0x5A], "waitm.to did not give up with Z = 1"


WAITE = """
        low 4
        low 5
        ldi r1, 0x20        ; event 5
        waite r1
        high 4
        evc 5
        ldi r1, 0x02        ; a byte from the host
        waite r1
        rxb r0
        txb r0
        ldi r1, 0x20
        tset 30
        waite.to r1         ; event 5 was cleared: the period ends first
        jnz bad
        ldi r1, 0x08        ; the end of the period
        tset 25
        waite r1
        high 5
        ldi r1, 0x04        ; room in the output FIFO
        waite r1
        ldi r0, 0xE7
        txb r0
        halt
bad:    ldi r0, 0xBD
        txb r0
        halt
hart1:  ldi r2, 0x40        ; event 6: never set
        tset 15
        waite.to r2
        jnz bad1
        waitp 6, 0
        evs 5
        halt
bad1:   ldi r0, 0xB1
        txb r0
        halt
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_isa3_waite(dut):
    b = Bench(dut)
    await b.start()
    b.drive(6, 1)
    await b.run_program(text=WAITE, harts=3)
    await ClockCycles(dut.clk, 200)
    assert b.level(4) == 0, "hart 0 did not wait for event 5"
    b.drive(6, 0)                      # hart 1 goes on to evs 5
    await ClockCycles(dut.clk, 20)
    assert b.level(4) == 1, "evs 5 of hart 1 did not wake hart 0"
    await ClockCycles(dut.clk, 200)
    assert b.level(5) == 0, "hart 0 did not wait for the host's byte"
    t0 = cocotb.utils.get_sim_time("ns")
    await b.send([0x3C])
    # The echo, then waite.to on the cleared flag (30 ticks), the period of 25 ticks with
    # P5 at its end, and the byte after room in the FIFO.
    assert await b.recv(2) == [0x3C, 0xE7]
    assert b.level(5) == 1, "the end of the period did not wake the hart"
    st = await b.status()
    assert st[0] >> 6 == 3, f"both harts halted: {st[0]:#x}"
    cocotb.log.info(f"ISA3 WAITE flag, host byte, timeout, period end and FIFO room, "
                    f"{cocotb.utils.get_sim_time('ns') - t0:.0f} ns after the host byte")


@cocotb.test(skip=GL, timeout_time=4000, timeout_unit="ms")
@late_on_purpose
async def test_isa3_lockstep(dut):
    """Random programs with the int6 instructions, RTL and model in lockstep at every clock."""
    b = DiffBench(dut)
    await b.start()
    rng = random.Random(3)
    await b.xfer([0x12, 0x00] + [rng.randrange(256) for _ in range(32)])
    await b.xfer([0x12, 0xA0] + [rng.randrange(256) for _ in range(96)])
    await b.xfer([0x40, 0] + [rng.randrange(256) for _ in range(128)])
    shm = b.probe.shm
    for k in list(range(64, 256)) + list(range(320, 512)):
        shm[k].value = rng.randrange(65536)
    await ClockCycles(dut.clk, 1)
    cov = Coverage()
    seeds = _seeds() if os.environ.get("ISS_SEEDS") else list(range(60))
    clocks = 0
    names = {}
    for seed in seeds:
        prog, n = await b.one_seed(seed, cov, isa3=True)
        clocks += n
        for line in prog.text.split("\n"):
            t = line.strip().split(" ")[0]
            for key in ("waitm", "waite", "evs", "evc", "twait.t"):
                if t.startswith(key):
                    names[key] = names.get(key, 0) + 1
            if t.endswith(".h"):
                names[".h"] = names.get(".h", 0) + 1
    if len(seeds) >= 40:
        assert all(names.get(k, 0) >= 5 for k in ("waitm", "waite", "evs", "evc", "twait.t", ".h")), names
    cocotb.log.info(f"ISA3 LOCKSTEP {len(seeds)} seeds, {clocks} clocks, instructions in the programs {names}")


@cocotb.test()
async def test_isa3_model_h_masks(dut):
    """The reference model's .h landing rule (tools/peiss, no simulation): a launch writes the
    hart's output bit in the clock between the .h write and its landing (the model has no
    launcher, so the test writes the bit). A one-pin form lands its pin, so it wins on that
    pin; a port form lands only the bits it changes; a bit the .h write does not land keeps
    the launch's value."""
    from peiss import Machine

    def run(text, pel):
        words, labels = assemble(text)
        m = Machine(words, start1=labels.get("hart1", 0))
        h = m.harts[0]
        for _ in range(40):
            m.step(run=1)
            if h.hp is not None:
                break
        else:
            raise AssertionError(f"no .h write in {text!r}")
        for pin, val in pel:
            h.out = (h.out & ~(1 << pin)) | (val << pin)
        m.step(run=1)
        return h.out

    cases = [
        ("high.h, launch of pin 3 to 0 (pin already high)", "high 3\nhigh.h 3\nhalt\nhart1: halt\n", [(3, 0)], 0x08),
        ("high.h, launch of pin 3 to 0 (pin low)", "low 3\nhigh.h 3\nhalt\nhart1: halt\n", [(3, 0)], 0x08),
        ("high.h, launch of pin 2 to 1", "low 2\nhigh.h 3\nhalt\nhart1: halt\n", [(2, 1)], 0x0C),
        ("wrp.h changes bit 3, launch of pin 3 to 0", "ldi r1, 0x08\nwrp.h r1\nhalt\nhart1: halt\n", [(3, 0)], 0x08),
        ("wrp.h leaves bit 3, launch of pin 3 to 0", "high 3\nldi r1, 0x08\nwrp.h r1\nhalt\nhart1: halt\n", [(3, 0)], 0x00),
        ("wrp.h changes bit 3, launch of pin 2 to 1", "ldi r1, 0x08\nwrp.h r1\nhalt\nhart1: halt\n", [(2, 1)], 0x0C),
    ]
    for name, text, pel, want in cases:
        got = run(text, pel)
        assert got == want, f"{name}: out {got:#04x}, want {want:#04x}"
    cocotb.log.info(f"model .h landing rule: {len(cases)} cases as docs/isa3.md")


@cocotb.test(skip=GL, timeout_time=4000, timeout_unit="ms")
@late_on_purpose
async def test_isa3_tick_lockstep(dut):
    """Random programs that mix the int6 instructions with the tick generator instructions,
    RTL and model in lockstep at every clock (one core)."""
    b = DiffBench(dut)
    await b.start()
    rng = random.Random(3)
    await b.xfer([0x12, 0x00] + [rng.randrange(256) for _ in range(32)])
    await b.xfer([0x12, 0xA0] + [rng.randrange(256) for _ in range(96)])
    await b.xfer([0x40, 0] + [rng.randrange(256) for _ in range(128)])
    shm = b.probe.shm
    for k in list(range(64, 256)) + list(range(320, 512)):
        shm[k].value = rng.randrange(65536)
    await ClockCycles(dut.clk, 1)
    cov = Coverage()
    seeds = _seeds("ISA3_TICK_SEEDS", "0-39")
    clocks = 0
    names = {}
    for seed in seeds:
        prog, n = await b.one_seed(seed, cov, isa3=True, tick=True)
        clocks += n
        for line in prog.text.split("\n"):
            words = line.split(";")[0].split(":")[-1].split()
            t = words[0] if words else ""
            for key in ("waite", "twait.t", "twait.f", "tset", "tfn"):
                if t == key or t.startswith(key + "."):
                    names[key] = names.get(key, 0) + 1
            if t.endswith(".h"):
                names[".h"] = names.get(".h", 0) + 1
    if len(seeds) >= 40:
        assert all(names.get(k, 0) >= 5 for k in ("waite", ".h", "twait.f", "tfn")), names
    cocotb.log.info(f"ISA3 TICK LOCKSTEP {len(seeds)} seeds, {clocks} clocks, instructions in the programs {names}")

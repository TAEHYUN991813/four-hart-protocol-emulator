# 분수 tick 생성기(pe_tickgen)의 주기를 목표 주파수마다 clock 단위로 재고 파이썬 모델과 clock 마다 비교하는 cocotb 시험
# Run with test/Makefile.tickgen.
import os
import random
import sys
from fractions import Fraction

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import tickgen_model as tm  # noqa: E402

TARGETS = [
    ("UART 115200 bit/s", 115200),
    ("UART 921600 bit/s", 921600),
    ("I2S 48 kHz frame", 48000),
    ("I2S 44.1 kHz frame", 44100),
    ("DMX512 250 kbit/s", 250000),
    ("I2S 48 kHz x 64 BCLK half", 2 * 64 * 48000),
    ("I2S 44.1 kHz x 64 BCLK half", 2 * 64 * 44100),
    ("USB low speed 1.5 Mbit/s", 1500000),
]


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 3)
    dut.rst_n.value = 1
    await FallingEdge(dut.clk)


async def write(dut, sel, value, hart=True):
    """One write (tfn/tfk/tfm) at the hart's next edge (or the next edge); returns its edge."""
    await FallingEdge(dut.clk)
    if hart and (int(dut.cyc.value) & 1) != int(dut.hpar.value):
        await FallingEdge(dut.clk)
    e = int(dut.cyc.value)
    dut.wr.value = 1
    dut.wsel.value = sel
    dut.wdata.value = value
    await FallingEdge(dut.clk)
    dut.wr.value = 0
    return e


async def configure(dut, n, k, m, hart=True):
    await write(dut, 1, k, hart)
    await write(dut, 2, m, hart)
    return await write(dut, 0, n, hart)


def log(dut, name, count):
    arr = getattr(dut, name)
    return [int(arr[i].value) for i in range(count)]


def stats(rel, p):
    """Periods, deviation range from the ideal line i p, mean of the first and second
    windows of M periods are computed by the caller; here: periods and deviation."""
    per = [b - a for a, b in zip([0] + rel[:-1], rel)]
    dev = [Fraction(t) - (i + 1) * p for i, t in enumerate(rel)]
    return per, min(dev), max(dev)


@cocotb.test()
async def test_rates(dut):
    """For each target: N, k, M from tools/tickgen_model.best_nkm; the tick edges equal the
    closed form i N + floor(i k / M); every period is N or N + 1; M periods take exactly
    M N + k clocks (twice); every tick is within (-1, 0] clocks of the ideal line; a hart
    waiting in twait.f ends it 1 or 2 clocks after each tick (its own edge after the
    registered flag), so its edges are within 2 clocks peak to peak (+-1 around the
    centre) and late stays 0."""
    await setup(dut)
    rows = []
    for name, f in TARGETS:
        n, k, m, p = tm.best_nkm(f)
        count = min(4096, max(2 * m, 200))
        dut.hpar.value = 1
        dut.hart_on.value = 1
        e0 = await configure(dut, n, k, m)
        exp = tm.tick_edges(n, k, m, count)
        await ClockCycles(dut.clk, exp[-1] + 8)
        tn, hn = int(dut.tn.value), int(dut.hn.value)
        assert tn >= count and hn >= count, f"{name}: {tn} ticks, {hn} takes"
        t = [x - e0 for x in log(dut, "tlog", count)]
        h = log(dut, "hlog", count)
        assert int(dut.wlog.value) == e0
        assert t == exp, f"{name}: tick edges differ from the closed form at {next(i for i in range(count) if t[i] != exp[i])}"
        pnkm = Fraction(n) + (Fraction(k, m) if 0 < k < m else 0)
        per, dmin, dmax = stats(t, pnkm)
        assert set(per) <= {n, n + 1}, f"{name}: periods {sorted(set(per))}"
        if m > 1:
            assert Fraction(t[m - 1], m) == pnkm and Fraction(t[2 * m - 1] - t[m - 1], m) == pnkm, name
        assert -1 < dmin and dmax <= 0, f"{name}: deviation {dmin} .. {dmax}"
        exp_h = tm.hart_takes(exp, e0, 1)
        assert h == exp_h, f"{name}: hart edges differ from the model"
        _, hmin, hmax = stats([x - e0 for x in h], pnkm)
        hper = [b - a for a, b in zip(h[:-1], h[1:])]
        assert 0 < hmin and hmax <= 2 and hmax - hmin < 2, f"{name}: hart deviation {hmin} .. {hmax}"
        assert int(dut.late.value) == 0
        dut.hart_on.value = 0
        await write(dut, 0, 0)  # stop
        ppm = float((pnkm - p) / p * 1_000_000)
        rows.append(f"ROW {name} | {float(p):.6f} | {n} + {k}/{m} | {count} ticks | "
                    f"mean of {(count // m) * m} periods {float(Fraction(t[(count // m) * m - 1], (count // m) * m)):.6f} "
                    f"(M periods = {t[m - 1] if m > 1 else n} clocks) | "
                    f"periods {sorted(set(per))} | tick dev {float(dmin):+.3f} .. {float(dmax):+.3f} | "
                    f"hart periods {sorted(set(hper))} | hart dev {float(hmin):+.3f} .. {float(hmax):+.3f} | "
                    f"{ppm:.3g} ppm")
    for r in rows:
        dut._log.info(r)


@cocotb.test()
async def test_control_integer_divider(dut):
    """Controls: the same RTL with the fraction off. N = round(P) in clocks, and N = 2 round(P / 2)
    (whole 40 ns ticks, what tset/twait can do). The measured mean then differs from the target
    by the printed ppm and the drift grows with the number of periods, while the fraction
    holds it at 0."""
    await setup(dut)
    for name, f in TARGETS:
        _, _, _, p = tm.best_nkm(f)
        if p.denominator == 1:
            continue
        for label, n in (("clock", round(p)), ("tick", 2 * round(p / 2))):
            e0 = await configure(dut, n, 0, 1)
            count = 200
            await ClockCycles(dut.clk, n * count + 8)
            t = [x - e0 for x in log(dut, "tlog", count)]
            assert t == [i * n for i in range(1, count + 1)]
            mean = Fraction(t[-1], count)
            ppm = float((mean - p) / p * 1_000_000)
            drift = float(t[-1] - count * p)
            dut._log.info(f"ROW control {label} {name} | N = {n} | mean {float(mean):.6f} vs {float(p):.6f} | "
                          f"{ppm:+.1f} ppm | drift after {count} periods {drift:+.2f} clocks")
            assert mean != p
            await write(dut, 0, 0)


@cocotb.test()
async def test_exhaustive_small(dut):
    """Every N in 1, 2, 3, 7, every M from 1 to 12 and every k from 0 to M + 1 (k = 0 and
    k >= M: fraction off): the tick edges of 3 M + 3 periods equal the closed form."""
    await setup(dut)
    n_cfg = 0
    for n in (1, 2, 3, 7):
        for m in range(1, 13):
            for k in range(0, m + 2):
                e0 = await configure(dut, n, k, m, hart=False)
                count = 3 * m + 3
                exp = tm.tick_edges(n, k, m, count)
                await ClockCycles(dut.clk, exp[-1] + 3)
                t = [x - e0 for x in log(dut, "tlog", count)]
                assert t == exp, f"N={n} k={k} M={m}: {t[:8]} vs {exp[:8]}"
                n_cfg += 1
    dut._log.info(f"ROW exhaustive: {n_cfg} configurations equal the closed form")


@cocotb.test()
async def test_lockstep_model(dut):
    """30,000 clocks of random writes (N 0 to 20, k and M 0 to 15), takes, run and clear:
    tick, ready and late equal tools/tickgen_model.TickGen in every clock."""
    await setup(dut)
    rng = random.Random(7)
    g = tm.TickGen()
    for c in range(30000):
        await FallingEdge(dut.clk)
        r = rng.random()
        wr = r < 0.03
        wsel = rng.choice((0, 1, 2, 2, 1)) if wr else 0
        wdata = rng.randrange(0, 21) if wsel == 0 else rng.randrange(0, 16)
        run = rng.random() > 0.05
        clear = rng.random() < 0.001
        take = rng.random() < 0.4
        dut.wr.value = int(wr)
        dut.wsel.value = wsel
        dut.wdata.value = wdata
        dut.run.value = int(run)
        dut.clear.value = int(clear)
        dut.take_ext.value = int(take)
        await Timer(1, unit="ns")
        got = (int(dut.tick.value), int(dut.ready.value), int(dut.late.value))
        want = (int(g.tick(run)), int(g.ready()), int(g.late))
        assert got == want, f"clock {c}: RTL (tick, ready, late) {got}, model {want}"
        g.step(run=run, wr=wr, wsel=wsel, wdata=wdata, take=take, clear=clear)
    dut.take_ext.value = 0
    dut.wr.value = 0
    dut.clear.value = 0
    dut.run.value = 1
    dut._log.info("ROW lockstep: 30000 clocks, RTL = model")


@cocotb.test()
async def test_run_restart_stop(dut):
    """run = 0 freezes the period (the ticks after it move by exactly the frozen clocks); a
    write of N restarts the phase; N = 0 stops: no tick and ready = 1, so twait.f does not
    hang; clear stops and clears late."""
    await setup(dut)
    n, k, m = 54, 73, 288
    e0 = await configure(dut, n, k, m, hart=False)
    exp = tm.tick_edges(n, k, m, 40)
    await ClockCycles(dut.clk, exp[9] + 2 - (int(dut.cyc.value) - e0))
    await FallingEdge(dut.clk)
    dut.run.value = 0
    await ClockCycles(dut.clk, 37)
    await FallingEdge(dut.clk)
    dut.run.value = 1
    await ClockCycles(dut.clk, exp[-1] + 50)
    t = [x - e0 for x in log(dut, "tlog", 40)]
    assert t[:10] == exp[:10] and t[10:] == [x + 37 for x in exp[10:]], (t[8:14], exp[8:14])
    e1 = await write(dut, 0, 100, hart=False)
    await ClockCycles(dut.clk, 350)
    t = [x - e1 for x in log(dut, "tlog", 3)]
    assert t == tm.tick_edges(100, k, m, 3), t
    await write(dut, 0, 0, hart=False)
    await ClockCycles(dut.clk, 300)
    assert int(dut.tn.value) == 0 and int(dut.ready.value) == 1 and int(dut.tick.value) == 0
    dut._log.info("ROW run/restart/stop as specified")


@cocotb.test()
async def test_late_keeps_grid(dut):
    """A hart that misses ticks (it is away for 23 clocks): late is set, one tick stays pending
    and twait.f ends at once, and the ticks stay on the grid, so the takes after it are on
    the grid again. With N = 1 a hart (every second clock) cannot keep up: late."""
    await setup(dut)
    dut.hpar.value = 0
    dut.hart_on.value = 1
    n, k, m = 8, 53, 384
    e0 = await configure(dut, n, k, m)
    exp = tm.tick_edges(n, k, m, 60)
    await ClockCycles(dut.clk, exp[19] - (int(dut.cyc.value) - e0))
    await FallingEdge(dut.clk)
    dut.hart_on.value = 0
    await ClockCycles(dut.clk, 23)
    await FallingEdge(dut.clk)
    dut.hart_on.value = 1
    await ClockCycles(dut.clk, exp[-1] + 10)
    t = [x - e0 for x in log(dut, "tlog", 60)]
    assert t == exp, "the grid moved"
    assert int(dut.late.value) == 1
    hn = int(dut.hn.value)
    h = [x - e0 for x in log(dut, "hlog", hn)]
    tail = [x for x in h if x > exp[40]]
    want = [x - e0 for x in tm.hart_takes([e for e in exp if e > exp[40] - 1], e0, 0)]
    assert tail[:len(want) - 1] == want[:len(want) - 1], (tail[:5], want[:5])
    await FallingEdge(dut.clk)
    dut.clear.value = 1
    await FallingEdge(dut.clk)
    dut.clear.value = 0
    assert int(dut.late.value) == 0
    await configure(dut, 1, 0, 1)
    await ClockCycles(dut.clk, 20)
    assert int(dut.late.value) == 1, "N = 1 with a hart: late expected"
    dut.hart_on.value = 0
    dut._log.info(f"ROW late: grid kept, {hn} takes, late set")


@cocotb.test()
async def test_alloc_0xf(dut):
    """The opcode 0xF allocation of docs/tickgen.md: no word claimed twice; the int5 decoder
    (f5f5660) took the R7 words for delay line operations (tfn, tfk dlyr; tfm, twait.f and the
    reserved words dlyw), which is why int6 narrows the dlyr/dlyw decode; encode/decode/execute
    agree."""
    claims, free, double = tm.check_alloc()
    assert not double, double[:4]
    int5 = {"tfn ra,rb": "dlyr", "tfk ra,rb": "dlyr", "tfm ra,rb": "dlyw", "twait.f": "dlyw",
            "twait.f.nb": "dlyw", "reserved (R7 group)": "dlyw"}
    for name, op in int5.items():
        assert {tm.int5_decode(w) for w in claims[name]} == {op}, name
    # the free words 1111 0xxx 1100 1xxx were dlyw too
    assert {tm.int5_decode(w) for w in free if w & 0x8F8 == 0x0C8} == {"dlyw"}
    assert all(tm.int6_expect(w) == "nop" for w in free)
    regs = [0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x77, 0x88]
    for mn, sel in (("tfn", 0), ("tfk", 1), ("tfm", 2)):
        for ra in range(8):
            for rb in range(8):
                w = tm.encode(mn, ra, rb)
                assert tm.decode(w) == (mn, ra, rb)
                e = tm.execute(w, regs, False)(False)
                assert e["wr"] and e["wsel"] == sel and e["wdata"] == (regs[ra] << 8) | regs[rb]
    tw = tm.execute(tm.encode("twait.f"), regs, True)
    assert tw(False)["stall"] and not tw(True)["stall"] and tw(True)["take"] and tw(True)["z"]
    nb = tm.execute(tm.encode("twait.f.nb"), regs, False)
    assert not nb(False)["stall"] and nb(False)["z"] and not nb(True)["z"] and nb(True)["take"]
    dut._log.info(f"ROW 0xF: {sum(len(v) for v in claims.values()) - 2} words claimed, {len(free)} free, no overlap")
    await Timer(1, unit="ns")

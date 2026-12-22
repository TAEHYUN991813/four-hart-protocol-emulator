# Protocol Block(pe_pblock)의 pad 파형(값, enable)만 보고 규격 식으로 비트 경계를 따로 계산해 비트 길이, stuffing run, destuff 데이터를 판정하는 핀 수준 독립 검사기 시험
"""Pin-level independent checker (PE_SU_ABSORB_PLAN 19.10, Hermes cross review 11-24).

The checker reads only the settings it wrote and the pad of the data lane (the value
pin_out = rising part ^ falling part, and pin_oe), sampled at every clock edge. It uses no
signal inside pe_pblock. Bit boundaries come from the register description (docs/pblock.md), not
from the RTL:
- unit u of a frame (u = 1 at the first bit) lasts N + floor((f + u k)/M) - floor((f + (u-1) k)/M)
  clocks, or half clocks with CLKC bit 1; N = DIVI, 0 = 256 (half-clock units: 1 counts as 2);
  the fraction only when 0 < k < M; f = FINIT.
- table mode: bit b lasts W[b][0] + W[b][1] units, W = 0 means 256, except that W[b][1] = 0
  makes the bit one segment long when a unit is at least two clocks (DIVI 0 or at least 2;
  half-clock units DIVI 0 or at least 4). The choice is made when the bit starts.
- a setting written at a clock edge applies to the units that start at least one clock later;
  in clocks: a write registered at rising edge t applies to the units starting at t + 1 clock
  or later (docs/pblock.md, Settings during a frame).
The line code is NRZI (a 0 toggles at the start of the bit, a 1 keeps the level) on one
lane, idle level 1, stuffing 'a 0 after n ones'. For each frame the checker requires:
  (i)   every bit lasts its computed length: the pad changes only at computed boundaries
        and the enable stays on; after the end of the last bit (one half clock later for a
        boundary on a falling edge) the lane stays enabled at the idle level (PINS bit 7 off);
  (ii)  after NRZI decoding no run of more than n ones;
  (iii) the destuffed bits equal the pushed bytes (each in the bit order of its push).
Scope (Hermes G4 review R3): this checker sees the pe_pblock ports on tb_su (pin_out = rising part ^
falling part, pin_oe), not the chip's final pads after pe_pad, and only table mode on one lane
with NRZI codes and stuffing rule 1 ('a 0 after n ones'). The chip pads are checked by
test_su_chip (half-clock pads, residue across a soft reset) and run_formal_pad.sh; differential
lanes and the other stuffing rules by test_su_usb_ref and test_su (CAN, USB NRZI).
Run: make -f Makefile.su -B COCOTB_TEST_MODULES=test_su_pinchk"""
import os
import random

import cocotb
from cocotb.triggers import Edge, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time

from test_su import (CK, CLK_NS, CLKC, CT, CTRL, DIVH, DIVI, DIVK, DIVM, L1, LEN, LVL, M_TBL, PINS,
                     SMP, STUF, TXO, W00, W01, W10, W11, Su, clkc, ctrl, lens, pins, stuf)

FINIT = 29
HALF_NS = CLK_NS // 2
LANE = 0
DIDLE = 1
LAG = 2   # half clocks from the write edge to the first unit with the new divisor (one clock)


def long_unit(hm, n):
    return n == 0 or (n >= 4 if hm else n >= 2)


def unit_len(c, n, u):
    """Half clocks of unit u (1 = first unit of the frame) with divisor n."""
    base = 256 if n == 0 else (2 if c["hm"] and n == 1 else n)
    k, m, f = c["k"], c["m"], c["f"]
    if 0 < k < m:
        base += (f + u * k) // m - (f + (u - 1) * k) // m
    return base if c["hm"] else 2 * base


def bit_units(c, n, b):
    w0, w1 = c["w"][b]
    w0 = w0 or 256
    if w1 == 0:
        w1 = 0 if long_unit(c["hm"], n) else 256
    return w0 + w1


def n_at(c, h):
    """Divisor of a unit starting at half clock h: a DIVI write registered at the rising edge
    hw applies to the units that start at hw + LAG or later (one rule, docs/pblock.md 'Settings
    during a frame'; a list is returned so the decoder keeps one code path)."""
    n = c["n"]
    for hw, nv in c["dchg"]:
        if h >= hw + c["lag"]:
            n = nv
    return [n]


def decode(tr, c, a, nwant):
    """Decode the frame whose first bit starts at half clock a, up to nwant destuffed bits
    (and a stuff bit right after them, if the line shows one). Returns (line bits, None) or
    (None, why). Between frames the lane is driven at the idle level (PINS bit 7 off)."""
    best = [a, "no hypothesis"]
    hmax = max(tr)

    def pad(h):
        return tr.get(h, (None, None))

    def bit_end(t, u, n_first, b):
        """(end, next unit) of the bit, one per divisor hypothesis of its units."""
        ends = [(t, u)]
        for _ in range(bit_units(c, n_first, b)):
            nxt = []
            for tt, uu in ends:
                for n in n_at(c, tt):
                    nxt.append((tt + unit_len(c, n, uu), uu + 1))
            ends = sorted(set(nxt))[:8]
        return ends

    def tail_ok(t):
        """After the last bit (ends at t; at t + 1 for a boundary on a falling edge) the lane
        stays enabled at the idle level."""
        bad = next((h for h in range(t + 2, hmax + 1) if pad(h) != (DIDLE, 1)), None)
        if bad is not None and bad > best[0]:
            best[:] = [bad, f"after the last bit (end {t}) pad/enable {pad(bad)} at {bad}"]
        return bad is None

    st = c["st"]
    # state: (bit start, unit index, level before the bit, line bits, data bits, ones run)
    stack = [(a, 1, DIDLE, [], 0, 0)]
    while stack:
        t, u, prev, bits, nd, ones = stack.pop()
        v, oe = pad(t)
        if v is None or oe != 1:
            continue
        if nd == nwant:
            if tail_ok(t):
                return bits, None
            if ones != st:
                continue
        elif t > hmax - 4:
            continue
        b = 0 if v != prev else 1
        stuffed = ones == st
        nd2 = nd if stuffed else nd + 1
        ones2 = 0 if stuffed else (ones + 1 if b else 0)
        for n_first in n_at(c, t):
            for e, ue in bit_end(t, u, n_first, b):
                bad = next((h for h in range(t + 1, e) if pad(h) != (v, 1)), None)
                if bad is None:
                    stack.append((e, ue, v, bits + [b], nd2, ones2))
                elif bad > best[0]:
                    best[:] = [bad, f"bit {len(bits)} ({b}) from {t} to {e} (divisor {n_first}): "
                                    f"pad/enable {pad(bad)} at {bad}"]
    return None, f"no consistent bit sequence; furthest at half clock {best[0]}: {best[1]}"


def destuff(bits, n):
    out, ones, i = [], 0, 0
    while i < len(bits):
        b = bits[i]
        out.append(b)
        ones = ones + 1 if b else 0
        i += 1
        if ones == n:
            if i < len(bits) and bits[i] != 0:
                return None, f"bit {i} after {n} ones is not a stuffed 0"
            i += 1
            ones = 0
    return out, None


def expect(data, lsbs):
    out = []
    for byte, l in zip(data, lsbs):
        out += [(byte >> i) & 1 for i in (range(8) if l else range(7, -1, -1))]
    return out


async def run_case(dut, su, name, c, data, mid=None):
    """Send data with settings c; mid = (index, [(reg, value), ...]) written before that byte.
    Returns a list of failure strings (empty when the frame passes (i), (ii) and (iii))."""
    lsb = c["lsb"]
    hmb = 0x02 if c["hm"] else 0x00
    await su.cfg([(CTRL, 0), (PINS, pins(LANE, 1)), (CLKC, clkc(didle=DIDLE) | hmb), (DIVI, c["n"]),
                  (DIVK, c["k"]), (DIVM, c["m"]), (DIVH, 0), (FINIT, c["f"]),
                  (W00, c["w"][0][0]), (W01, c["w"][0][1]), (W10, c["w"][1][0]), (W11, c["w"][1][1]),
                  (LVL, (CK << 6) | (CK << 4) | (CK << 2) | CT), (STUF, stuf(1, 0, 1, c["st"])),
                  (SMP, 0x00), (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL, lanes=L1, lsb=lsb))])
    await su.wait_clocks(10)
    tr, run = {}, [True]

    async def sample():
        while run[0]:
            await Edge(dut.clk)
            await ReadOnly()
            h = round(get_sim_time("ns") / HALF_NS)
            tr[h] = ((int(dut.pin_out.value) >> LANE) & 1, (int(dut.pin_oe.value) >> LANE) & 1)
    task = cocotb.start_soon(sample())
    c = dict(c, dchg=[])
    lsbs = []
    for i, byte in enumerate(data):
        if mid and mid[0] == i:
            await su.wait_clocks(mid[2] if len(mid) > 2 else 0)
            for reg, val in mid[1]:
                await su.w(reg, val)
                hw = round(get_sim_time("ns") / HALF_NS)
                if reg == DIVI:
                    c["dchg"].append((hw, val))
                if reg == CTRL:
                    lsb = (val >> 2) & 1
        await su.w(TXO, byte)
        lsbs.append(lsb)
    await su.idle()
    await su.wait_clocks(40)
    run[0] = False
    await Timer(1, unit="ns")
    task.kill()
    await su.w(CTRL, 0)

    fails = []
    want = expect(data, lsbs)
    hs = sorted(tr)
    a = next((h for h in hs if tr[h] != (DIDLE, 1)), None)
    if a is None or tr[a][1] != 1 or a == hs[0]:
        return [f"{name}: no frame start from the idle level (first change {a}, {tr.get(a)})"]
    for lag in [int(x) for x in os.environ.get("PINCHK_LAGS", "").split(",") if x]:
        ok = decode(tr, dict(c, lag=lag), a, len(want))[0] is not None
        dut._log.info(f"SU PINCHK LAG {name}: lag {lag} {'fits' if ok else 'no'}")
    c["lag"] = LAG
    bits, why = decode(tr, c, a, len(want))
    if bits is None:
        hs = sorted(tr)
        chg = [(h, tr[h]) for p, h in zip(hs, hs[1:]) if tr[h] != tr[p] and h >= a - 4][:10]
        return [f"{name}: (i) {why}; first changes (half clock, (pad, enable)) {chg}"]
    run1 = mx = 0
    for b in bits:
        run1 = run1 + 1 if b else 0
        mx = max(mx, run1)
    if mx > c["st"]:
        fails.append(f"{name}: (ii) a run of {mx} ones, n = {c['st']}")
    got, why = destuff(bits, c["st"])
    if got is None:
        fails.append(f"{name}: (iii) {why}")
    elif got != want:
        k = next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))
        fails.append(f"{name}: (iii) destuffed {len(got)} bits, want {len(want)}, first difference at bit {k}")
    dut._log.info(f"SU PINCHK {name}: {len(bits)} bits on the line, {len(bits) - len(want)} stuffed, "
                  f"longest run of ones {mx} (n {c['st']}), first bit at half clock {a}, "
                  f"divisor changes {c['dchg']}, {'PASS' if not fails else 'FAIL'}")
    return fails


def cfg(n, hm=0, k=0, m=0, f=0, w=((1, 0), (1, 0)), st=6, lsb=1):
    return {"n": n, "hm": hm, "k": k, "m": m, "f": f, "w": w, "st": st, "lsb": lsb}


def frame_data(rng, nbytes, lsb):
    """Random bytes whose first sent bit is 0 (the frame starts with a transition)."""
    d = [rng.randrange(256) for _ in range(nbytes)]
    d[0] &= 0xFE if lsb else 0x7F
    return d


async def start(dut):
    su = Su(dut)
    await su.start()
    return su


async def check_all(dut, su, cases):
    fails = []
    for name, c, data, mid in cases:
        fails += await run_case(dut, su, name, c, data, mid)
    for f in fails:
        dut._log.error(f"SU PINCHK {f}")
    assert not fails, f"{len(fails)} of {len(cases)} frames fail: {fails[:3]}"


@cocotb.test()
async def test_pinchk_edges(dut):
    """Boundary cases of the W = 0 rule and of the divisor."""
    su = await start(dut)
    one = ((1, 0), (1, 0))
    d = [0x2A, 0xFF, 0x81]
    cases = [
        ("full DIVI 1 (short unit, W=0 is 256)", cfg(1, w=one), d[:2], None),
        ("full DIVI 2 (one segment)", cfg(2, w=one), d, None),
        ("half DIVI 3 (short unit, W=0 is 256)", cfg(3, hm=1, w=one), d[:2], None),
        ("half DIVI 4 (one segment)", cfg(4, hm=1, w=one), d, None),
        ("full DIVI 0 = 256 (one segment)", cfg(0, w=one), d[:2], None),
        ("half DIVI 0 = 256 (one segment)", cfg(0, hm=1, w=one), d[:2], None),
        ("mixed W01=0 W11=2, full DIVI 3", cfg(3, w=((1, 0), (2, 2))), d, None),
        ("mixed W01=3 W11=0, half DIVI 5", cfg(5, hm=1, w=((1, 3), (2, 0))), d, None),
        ("USB fraction 8+1/3 half, finit 2", cfg(8, hm=1, k=1, m=3, f=2, w=one), d, None),
        ("two segments 2+3 units, full DIVI 2 k 2 M 5", cfg(2, k=2, m=5, f=1, w=((2, 3), (1, 1))), d, None),
    ]
    await check_all(dut, su, cases)


@cocotb.test()
async def test_pinchk_midchange(dut):
    """A divisor or CTRL write inside a frame: the bit in progress keeps its length and its
    segment count; later units take the new divisor; entries keep the bit order of their push."""
    su = await start(dut)
    one = ((1, 0), (1, 0))
    d = [0x2A, 0xC3, 0x5A, 0x0F, 0x96, 0x3C, 0xE7]
    lsb0 = ctrl(mode=M_TBL, lanes=L1, lsb=0)
    # bytes 0 to 3 are taken at once (loaded word, two FIFO entries, next bit); the push of byte
    # 4 waits for space, so the write before byte 5 lands inside the frame
    cases = [
        ("DIVI 2 to 3 (one segment both)", cfg(2, w=one), d, (5, [(DIVI, 3)])),
        ("DIVI 3 to 2 (one segment both)", cfg(3, w=one), d, (5, [(DIVI, 2)])),
        ("DIVI 2 to 1 (one segment to 256)", cfg(2, w=one), d, (5, [(DIVI, 1)])),
        ("DIVI 1 to 2 (256 to one segment)", cfg(1, w=one), d[:6], (5, [(DIVI, 2)])),
        ("half DIVI 4 to 3 (one segment to 256)", cfg(4, hm=1, w=one), d, (5, [(DIVI, 3)])),
        ("half DIVI 3 to 4 (256 to one segment)", cfg(3, hm=1, w=one), d[:6], (5, [(DIVI, 4)])),
        ("mixed W, DIVI 3 to 1", cfg(3, w=((1, 0), (2, 1))), d, (5, [(DIVI, 1)])),
        ("mixed W, DIVI 1 to 3", cfg(1, w=((2, 1), (1, 0))), d[:6], (5, [(DIVI, 3)])),
        ("CTRL lsb 1 to 0 and DIVI 2 to 5", cfg(2, w=one), d, (5, [(CTRL, lsb0), (DIVI, 5)])),
    ]
    # the write moved over every phase of the unit grid (the hart writes on even clocks): full
    # units of 3 clocks and half-clock units of 5 half clocks, so a unit starts one clock after,
    # half a clock after and at the write edge in some of the frames
    cases += [(f"phase sweep full DIVI 3 to 4, delay {k}", cfg(3, w=one), d, (5, [(DIVI, 4)], k))
              for k in range(6)]
    cases += [(f"phase sweep half DIVI 5 to 6, delay {k}", cfg(5, hm=1, w=one), d, (5, [(DIVI, 6)], k))
              for k in range(10)]
    await check_all(dut, su, cases)


@cocotb.test()
async def test_pinchk_random(dut):
    """Random settings (seeded): divisor, half-clock units, fraction, segment lengths with
    W = 0, stuffing n, bit order, data."""
    su = await start(dut)
    rng = random.Random(20261124)
    cases = []
    for i in range(24):
        hm = rng.randrange(2)
        n = rng.choice([0, 1, 2, 3, 4, 5, 6, 9]) if rng.random() < 0.9 else rng.randrange(1, 40)
        k = m = f = 0
        if rng.random() < 0.5:
            m = rng.randrange(2, 12)
            k = rng.randrange(1, m)
            f = rng.randrange(m)
        w = tuple((rng.randrange(1, 4), rng.choice([0, 0, 1, 2])) for _ in range(2))
        lsb = rng.randrange(2)
        slow = (n in (0,) or any(x[1] == 0 for x in w) and not long_unit(hm, n))
        data = frame_data(rng, 2 if slow else 7, lsb)
        mid = None
        if not slow and rng.random() < 0.4:
            mid = (5, [(DIVI, rng.choice([1, 2, 3, 4, 5, 6]))])
        name = f"random {i}: n {n} hm {hm} k/M {k}/{m} f {f} W {w} lsb {lsb}"
        c = cfg(n, hm=hm, k=k, m=m, f=f, w=w, st=rng.randrange(2, 8), lsb=lsb)
        cases.append((name + f" stuff n {c['st']}" + (f" mid {mid}" if mid else ""), c, data, mid))
    await check_all(dut, su, cases)

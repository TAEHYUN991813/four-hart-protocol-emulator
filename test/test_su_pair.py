# pe_pblock 단독으로 두 lane 수신(pair_rx)의 비트 간격, lane 사이 skew, 위상, lane 교환, 이중 전이를 훑어 누락과 중복 경계를 재는 시험
"""SLNK pair_rx (G12) on pe_pblock alone (tb_su.v, Makefile.su), asked by the review of 5cf765ee
(Hermes msg_dd8e8763164c (2)).

    make -f Makefile.su -B COCOTB_TEST_MODULES=test_su_pair

The bench drives lane 0 (P0, the bit lane) and lane 1 (P1) with the pair code: at each bit,
lane 0 takes the bit and lane 1 changes when lane 0 does not, so exactly one lane changes per bit.
Lane 1's edges are moved by a skew against lane 0's. The unit samples both lanes once a clock
(20 ns) after two synchronizer flip-flops and takes a bit when their XOR has changed since the
last clock, so two changes in one clock cancel. Expected: no bit is lost or doubled when the
time between two consecutive changes, bit period minus |skew|, is more than one clock.

- test_su_pair_spacing: 64 random bits (8 words) per run, period 18 to 40 ns, skew -8, 0, +8 ns,
  start phase 0 to 19 ns in 4 ns steps. Every run with period - |skew| > 20 ns must give the
  words exactly; the table of the shortest spacing that passed every phase and the first
  failing one is printed (the documented number), and a spacing well below one clock must fail
  somewhere (the sweep reaches the limit).
- test_su_pair_swap: the same stream with the lanes swapped (lane 0 changes when the bit repeats):
  the unit reads lane 0's level, so the words are the stream's levels on lane 1's role, which
  the bench computes; the bits are neither lost nor doubled.
- test_su_pair_double: a change of both lanes in one clock between two bytes (not a code word)
  gives no bit: no bit is inserted or lost; after it both lanes go on from inverted levels, so
  the bit lane reads the later bytes inverted (the receiver reads levels, as specified).
"""
import random

import cocotb
from cocotb.triggers import Timer

from test_su import CTRL, LEN, PINS, RXD, STAT, Su, ctrl

CLK_NS = 20


async def setup(su):
    await su.w(PINS, 0xC0)             # rxp 0, TX on P4, lanes released
    await su.w(LEN, 0x08)              # page 2, 8-bit words
    await su.w(27, 0x08)               # SLNK pair_rx
    await su.w(CTRL, ctrl(lsb=1))


def pair_edges(bits, period_ps, skew_ps, swap=False):
    """(time, lane, level) changes for the bits; lane 0 carries the bit unless swap."""
    d = s = 0
    out = []
    for i, b in enumerate(bits):
        t = i * period_ps
        if b != d:
            d = b
            out.append((t, 1 if swap else 0, d))
        else:
            s ^= 1
            out.append((t + skew_ps, 0 if swap else 1, s))
    return sorted(out)


async def play(su, edges, t0_ps):
    t = 0
    for at, lane, lv in edges:
        at += t0_ps
        if at > t:
            await Timer(at - t, "ps")
            t = at
        su.drive(lane, lv)


async def run(su, bits, period_ps, skew_ps, phase_ps, swap=False, extra=None):
    await su.clear()
    su.drive(0, 0)
    su.drive(1, 0)
    await setup(su)
    await su.wait_clocks(4)
    edges = pair_edges(bits, period_ps, skew_ps, swap)
    if extra:
        edges = sorted(edges + extra)
    words = []

    async def reader():
        while True:
            if not (await su.r(STAT)) & 0x04:
                words.append(await su.r(RXD))

    rt = cocotb.start_soon(reader())
    await play(su, edges, 1000 + phase_ps)
    await Timer(2, "us")
    rt.cancel()
    return words


def to_words(bits):
    return [sum(b << i for i, b in enumerate(bits[k:k + 8])) for k in range(0, len(bits) - 7, 8)]


@cocotb.test(timeout_time=900, timeout_unit="ms")
async def test_su_pair_spacing(dut):
    su = Su(dut)
    await su.start()
    rnd = random.Random(1226)
    bits = [rnd.randrange(2) for _ in range(64)]
    want = to_words(bits)
    rows, bad_above, fail_below = [], [], 0
    for skew in (-8, 0, 8):
        first_fail, last_ok = None, None
        for period in range(40, 17, -2):
            ok_all = True
            for phase in range(0, 20, 4):
                got = await run(su, bits, period * 1000, skew * 1000, phase * 1000)
                ok = got == want
                ok_all &= ok
                spacing = period - abs(skew)
                if not ok and spacing > CLK_NS:
                    bad_above.append((period, skew, phase, [hex(w) for w in got]))
                if not ok and spacing < CLK_NS:
                    fail_below += 1
            if ok_all:
                last_ok = period
            elif first_fail is None:
                first_fail = period
        rows.append(f"skew {skew:+d} ns: every phase exact down to period {last_ok} ns "
                    f"(spacing {last_ok - abs(skew)} ns); first failing period {first_fail} ns")
    for r in rows:
        dut._log.info("SU PAIR " + r)
    dut._log.info(f"SU PAIR runs failing with spacing > 20 ns: {len(bad_above)}; failing below one clock: {fail_below}")
    assert not bad_above, bad_above[:3]
    assert fail_below > 0, "no run below one clock failed: the sweep did not reach the limit"


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_su_pair_swap(dut):
    su = Su(dut)
    await su.start()
    rnd = random.Random(7)
    bits = [rnd.randrange(2) for _ in range(64)]
    got = await run(su, bits, 50_000, 0, 7_000, swap=True)
    s, lv = 0, []
    d = 0
    for b in bits:                     # lane 0 now carries the "other" lane: its level per bit
        if b != d:
            d = b
        else:
            s ^= 1
        lv.append(s)
    want = to_words(lv)
    dut._log.info(f"SU PAIR swap: {len(got)} words, equal to lane 0's levels {got == want}")
    assert got == want, ([hex(x) for x in got], [hex(x) for x in want])


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_su_pair_double(dut):
    su = Su(dut)
    await su.start()
    data = [0x3C, 0xA5, 0x0F, 0x81]
    bits = [x >> i & 1 for x in data for i in range(8)]
    period = 60_000
    edges = pair_edges(bits, period, 0)
    # after byte 1 (bit 16), insert a pause of two periods with both lanes changing at once
    t_ins = 16 * period
    shifted = [(t + (2 * period if t >= t_ins else 0), ln, lv) for t, ln, lv in edges]
    d_lv = bits[15]
    s_lv = sum(1 for i, b in enumerate(bits[:16]) if b == (bits[i - 1] if i else 0)) & 1
    both = [(t_ins + period // 2, 0, 1 - d_lv), (t_ins + period // 2 + 2000, 1, 1 - s_lv)]
    # the levels after the double change are both inverted: the stream after it continues from them
    after = []
    for t, ln, lv in shifted:
        after.append((t, ln, (1 - lv) if t > t_ins else lv))
    got = await run(su, [], period, 0, 3_000, extra=sorted([e for e in after] + both))
    want = data[:2] + [x ^ 0xFF for x in data[2:]]
    dut._log.info(f"SU PAIR double change: words {[hex(x) for x in got]} (sent {[hex(x) for x in data]}, "
                  f"the two after the double change inverted)")
    assert got == want, [hex(x) for x in got]


@cocotb.test()
async def test_su_pair_double_flag(dut):
    """SLNK bit 4 (pdbl, 11-26): both lanes changing between two samples (one clock) sets the
    sticky flag; a write of 1 to bit 4 and a soft reset clear it; one lane after the other, 1 or
    2 clocks apart, leaves it 0 (each change is a bit). The receive itself is unchanged."""
    su = Su(dut)
    await su.start()
    res = {}

    async def case(name, gap_ns):
        await su.clear()
        su.drive(0, 0)
        su.drive(1, 0)
        await setup(su)
        await su.wait_clocks(6)
        su.drive(0, 1)
        if gap_ns:
            await Timer(gap_ns, "ns")
        su.drive(1, 1)
        await su.wait_clocks(8)
        res[name] = await su.r(27) >> 4 & 1

    await case("both lanes in one clock", 0)
    await su.w(27, 0x18)                       # pair_rx kept, bit 4 written 1: clear
    res["after w1c"] = await su.r(27) >> 4 & 1
    await case("both lanes again", 0)
    await su.clear()
    await su.w(LEN, 0x08)
    res["after soft reset"] = await su.r(27) >> 4 & 1
    await case("one lane, then the other 1 clock later", CLK_NS)
    await case("one lane, then the other 2 clocks later", 2 * CLK_NS)
    dut._log.info(f"SU PAIR double flag: {res}")
    assert res == {"both lanes in one clock": 1, "after w1c": 0, "both lanes again": 1, "after soft reset": 0,
                   "one lane, then the other 1 clock later": 0, "one lane, then the other 2 clocks later": 0}, res

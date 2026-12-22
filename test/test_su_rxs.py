# pe_pblock 단독으로 edge 재동기 표본(emode 3)의 표본 시각을 문서 규칙 모델과 비교하고 연속 프레임 경계를 판정하는 시험
"""EDGE emode 3 (G5-b) on pe_pblock alone (tb_su.v, Makefile.su), boundary cases asked by the review
of 5cf765ee (Hermes msg_dd8e8763164c).

    make -f Makefile.su -B COCOTB_TEST_MODULES=test_su_rxs

Reference (written from docs/pblock.md, "Edge-resynchronized sampling", not from the RTL): the unit
sees the watched lane twice a clock (sample a at the rising edge, b half a clock later); a bit
is N = DIVI half clocks (0 = 256, 1 = 2) plus one when the fraction carries (k, M from DIVK,
DIVM; carry when 0 < k < M and f >= M - k; then f -= M - k, else f += k); every edge restarts
the bit at the sample that sees it with f = finit; the sample N // 2 half clocks into a bit
gives the bit.

- test_su_rxs_cadence: one edge, then a quiet line; the sample times (in half clocks from the
  sample that saw the edge, read from the unit's sample strobe) must be the model's, for DIVI 0,
  1, 2, 3 and 10 without a fraction, 8 + 1/3 with finit 0 and 2, 5 + 2/7 with finit 6, and with
  the edge seen first by an a sample and by a b sample.
- test_su_rxs_frames: frames back to back (sync 1010101 1, then bytes, then a quiet line), with
  ENDGAP swept so that the frame end falls in every phase of the bit, also in the clock of a
  sample: every frame gives exactly its bytes (the last one neither lost nor carried into the
  next frame, the bits after it dropped).
"""
import cocotb
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge, Timer

from test_su import CTRL, DIVI, DIVK, DIVM, DIVH, LEN, PINS, RXD, STAT, Su, ctrl

LANE = 0


def model(n_divi, k, m, finit, count):
    n = 256 if n_divi == 0 else 2 if n_divi == 1 else n_divi
    fon = 0 < k < m
    out, t, h, f = [], 0, 0, finit
    while len(out) < count:
        t += 1
        h += 1
        cy = fon and f >= m - k
        if h >= n + cy:
            h = 0
            f = f - (m - k) if cy else (f + k if fon else f)
        elif h == n // 2:
            out.append(t)
    return out


async def setup(su, divi, k, m, finit, endgap=255, ecnt=4):
    await su.w(PINS, 0xC0 | LANE)   # lanes released (rel_idle), TX on P4: the bench owns P0
    await su.w(DIVI, divi)
    await su.w(DIVK, k & 0xFF)
    await su.w(DIVM, m & 0xFF)
    await su.w(DIVH, (m >> 8) << 4 | (k >> 8))
    await su.w(29, finit & 0xFF)
    await su.w(30, finit >> 8)
    await su.w(LEN, 0x80)          # page 1, 8-bit words
    await su.w(25, ecnt)
    await su.w(28, endgap)
    await su.w(24, 0xC0)           # EDGE emode 3
    await su.w(CTRL, ctrl(lsb=1))


async def watch(dut, out, n_clocks):
    """Half-clock index of each sample strobe, and of the samples that saw an edge, read in the
    second half of each clock (the falling-edge synchronizer has then taken its value), so they
    are what the flip-flops take at the next rising edge."""
    u = dut.dut
    for c in range(n_clocks):
        await FallingEdge(dut.clk)
        await ReadOnly()
        if int(u.e3.value):
            top = len(u.rx_a.value) - 1      # the sample flag is the top bit of rx_step's result
            a, b = int(u.rx_a.value) >> top & 1, int(u.rx_b.value) >> top & 1
            if int(u.e0.value):
                out.append(("edge", 2 * c))
            if a:
                out.append(("smp", 2 * c))
            if int(u.e1.value):
                out.append(("edge", 2 * c + 1))
            if b:
                out.append(("smp", 2 * c + 1))


CASES = [(0, 0, 0, 0), (1, 0, 0, 0), (2, 0, 0, 0), (3, 0, 0, 0), (10, 0, 0, 0),
         (8, 1, 3, 0), (8, 1, 3, 2), (5, 2, 7, 6)]


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_su_rxs_cadence(dut):
    su = Su(dut)
    await su.start()
    report = []
    for divi, k, m, finit in CASES:
        for offset_ns in (3, 13):              # the edge before the next a sample, or the next b
            await su.clear()
            su.drive(LANE, 1)
            await setup(su, divi, k, m, finit)
            n = 256 if divi == 0 else 2 if divi == 1 else divi
            nbits = 4 if divi == 0 else 9
            clocks = (n * (nbits + 1)) // 2 + 20
            ev = []
            await RisingEdge(dut.clk)
            await Timer(offset_ns, "ns")
            su.drive(LANE, 0)
            await watch(dut, ev, clocks)
            await Timer(1, "ns")               # out of the read-only phase before driving
            edges = [t for kind, t in ev if kind == "edge"]
            assert len(edges) == 1, (divi, k, m, finit, offset_ns, ev[:6])
            got = [t - edges[0] for kind, t in ev if kind == "smp" and t > edges[0]][:nbits]
            want = model(divi, k, m, finit, nbits)
            report.append(f"DIVI {divi} k/M {k}/{m} finit {finit} edge {'a' if offset_ns == 13 else 'b'}: {got[:4]}")
            assert got == want, (divi, k, m, finit, offset_ns, got, want)
            su.drive(LANE, 1)
            await su.wait_clocks(n + 10)
    for line in report:
        dut._log.info("SU RXS cadence " + line)


def frame_bits(data):
    return [1, 0, 1, 0, 1, 0, 1, 1] + [x >> i & 1 for x in data for i in range(8)]


FRAMES = [[0x5A, 0xA5], [0x96, 0x69, 0x55]]   # longest edge-free run 2 bits; last bit after an edge


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_su_rxs_frames(dut):
    """DIVI 10 (one bit = 10 half clocks = 5 clocks), ENDGAP 26 to 70: 2.6 to 7 bit times of
    quiet end a frame, so 2 to 6 bits after the last byte are taken and must be dropped."""
    su = Su(dut)
    await su.start()
    bad, hits = [], 0
    for endgap in range(26, 71):
        await su.clear()
        su.drive(LANE, 1)
        await setup(su, 10, 0, 0, 0, endgap=endgap)
        words, coinc = [], 0
        u = dut.dut

        async def reader():
            while True:
                st = await su.r(STAT)
                if not st & 0x04:
                    words.append(await su.r(RXD))

        async def coincide():
            nonlocal coinc
            while True:
                await FallingEdge(dut.clk)
                await ReadOnly()
                if int(u.c_end.value) and (int(u.rx_a.value) >> (len(u.rx_a.value) - 1) & 1 or int(u.rx_b.value) >> (len(u.rx_b.value) - 1) & 1):
                    coinc += 1

        rt = cocotb.start_soon(reader())
        ct = cocotb.start_soon(coincide())
        level = 1
        for data in FRAMES:
            for bit in frame_bits(data):
                if bit != level:
                    su.drive(LANE, bit)
                    level = bit
                await Timer(100, "ns")
            await Timer(100 * 12, "ns")          # quiet: the frame ends
            su.drive(LANE, 1)
            level = 1
            await Timer(100 * 4, "ns")
        await Timer(2, "us")
        rt.cancel()
        ct.cancel()
        want = [x for f in FRAMES for x in f]
        hits += coinc
        if words != want:
            bad.append((endgap, [hex(w) for w in words]))
    dut._log.info(f"SU RXS frames: ENDGAP 26..70, frames per run {len(FRAMES)}, runs with a wrong "
                  f"word list {len(bad)}, frame ends in the clock of a sample {hits}")
    assert not bad, bad[:4]
    assert hits > 0, "no frame end fell in the clock of a sample: the sweep missed the case"


# LMOD k (page 2 sel 26 write bits 2..0, 4d+): the EDGE times count units of 2^k half clocks; the
# unit restarts with the bit at the sample that sees an edge, so every sample time of the model
# above becomes 2^k times as long, from the same sample.
PRESCALE = [(10, 0, 0, 0, 1), (10, 0, 0, 0, 3), (3, 0, 0, 0, 2), (8, 1, 3, 2, 2), (4, 0, 0, 0, 7),
            (2, 0, 0, 0, 5)]


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_su_rxs_prescale(dut):
    """One edge, then a quiet line, with k 1 to 7: the sample times (half clocks from the sample
    that saw the edge) are 2^k times the model's, with the edge seen by an a and by a b sample."""
    su = Su(dut)
    await su.start()
    report = []
    for divi, k, m, finit, pk in PRESCALE:
        for offset_ns in (3, 13):
            await su.clear()
            su.drive(LANE, 1)
            await su.w(LEN, 0x08)          # page 2: LMOD k
            await su.w(26, pk)
            await setup(su, divi, k, m, finit)
            n = 256 if divi == 0 else 2 if divi == 1 else divi
            nbits = 5
            clocks = ((n << pk) * (nbits + 1)) // 2 + 20
            ev = []
            await RisingEdge(dut.clk)
            await Timer(offset_ns, "ns")
            su.drive(LANE, 0)
            await watch(dut, ev, clocks)
            await Timer(1, "ns")
            edges = [t for kind, t in ev if kind == "edge"]
            assert len(edges) == 1, (divi, pk, offset_ns, ev[:6])
            got = [t - edges[0] for kind, t in ev if kind == "smp" and t > edges[0]][:nbits]
            want = [t << pk for t in model(divi, k, m, finit, nbits)]
            report.append(f"DIVI {divi} k/M {k}/{m} prescale 2^{pk} edge {'a' if offset_ns == 13 else 'b'}: {got[:3]}")
            assert got == want, (divi, k, m, finit, pk, offset_ns, got, want)
            su.drive(LANE, 1)
            await su.wait_clocks((n << pk) + 10)
    for line in report:
        dut._log.info("SU RXS prescale " + line)

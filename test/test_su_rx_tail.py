# pe_pblock 단독으로 EDGE emode 3 frame 끝의 미완성 RX word 를 bit 수와 함께 받는지(LMOD rtail)와 끄면 버리는지를 판정하는 시험
"""LMOD bit 3 (rtail, page 2 sel 26 write, 4d+) on pe_pblock alone (tb_su.v, Makefile.su):

    make -f Makefile.su -B COCOTB_TEST_MODULES=test_su_rx_tail

EDGE emode 3, DIVI 10 (a bit = 10 half clocks), ECNT 4, ENDGAP 46, 8-bit words. A frame is the
sync 1 0 1 0 1 0 1 1, then N data bits (N = 8 to 15, runs of at most four bits, the last one 0), then the quiet level 1.
The unit takes the bits sampled until ENDGAP half clocks after the last edge, so x idle bits
(the level 1) follow the data (docs/pblock.md: about ENDGAP / bit - 0.5 of them).

- test_su_rx_tail_on: rtail 1. The words are the full bytes of the data and idle bits, then
  (when (N + x) mod 8 != 0) one tail entry: SNH bit 0 = 1, RXN bits 6..4 = (N + x) mod 8, its
  value the remaining bits (LSB first and MSB first, right aligned). 4 <= x <= 5.
- test_su_rx_tail_off: rtail 0. Only the full bytes, no tail entry (the behaviour before)."""
import cocotb
from cocotb.handle import Force, Release
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge, Timer

from test_su import CTRL, LEN, Su, ctrl
from test_su_rxs import LANE, setup

SYNC = [1, 0, 1, 0, 1, 0, 1, 1]


def data_bits(n, seed):
    """n bits, no run longer than four bits (ENDGAP 46 ends a frame after 4.6 bits without an
    edge), the last one 0 so the quiet level 1 makes the last edge."""
    pat = [0, 1, 1, 0, 1, 0, 0, 1, 0, 1, 1, 0, 0, 1, 0, 1]
    bits = [pat[(i + seed) % len(pat)] for i in range(n)]
    if bits[-1] == 1:
        bits[-1] = 0
        if n >= 3 and bits[-2] == 0 and bits[-3] == 0:
            bits[-2] = 1
    return bits


async def run_frame(su, bits, lsb, rtail):
    await su.clear()
    su.drive(LANE, 1)
    await su.w(LEN, 0x08)                  # page 2: LMOD rtail
    await su.w(26, 0x08 if rtail else 0)
    await setup(su, 10, 0, 0, 0, endgap=46)
    await su.w(CTRL, ctrl(lsb=lsb))
    await su.w(LEN, 0x08)                  # page 2 (8-bit words): RXN, SNL, SNH
    out = []

    async def reader():                    # the RX FIFO has two entries: read while it fills
        while True:
            n = await su.r(29)
            if not n & 0x80:
                out.append((await su.r(30), await su.r(31) & 3, n >> 4 & 7))
    rt = cocotb.start_soon(reader())
    level = 1
    for b in SYNC + bits:
        if b != level:
            su.drive(LANE, b)
            level = b
        await Timer(100, "ns")
    su.drive(LANE, 1)
    await Timer(1500, "ns")                # quiet: the frame ends
    rt.cancel()
    await su.wait_clocks(4)
    return out


def word(bits, lsb):
    v = 0
    for i, b in enumerate(bits):
        v |= b << i if lsb else b << (len(bits) - 1 - i)
    return v


async def sweep(dut, rtail):
    su = Su(dut)
    await su.start()
    report = []
    for lsb in (1, 0):
        for n in range(8, 16):
            bits = data_bits(n, n)
            got = await run_frame(su, bits, lsb, rtail)
            full = [g for g in got if not g[1] & 1]
            tails = [g for g in got if g[1] & 1]
            nfull = len(full)
            want_full = [word((bits + [1] * 8)[8 * i:8 * i + 8], lsb) for i in range(nfull)]
            assert [g[0] for g in full] == want_full, (lsb, n, got)
            assert all(g[2] == 0 for g in full), (lsb, n, got)
            if not rtail:
                assert not tails, (lsb, n, got)
                report.append(f"lsb {lsb} N {n}: {nfull} bytes, no tail")
                continue
            assert len(tails) <= 1 and (not tails or got[-1] == tails[0]), (lsb, n, got)
            tl = tails[0][2] if tails else 0
            x = 8 * nfull + tl - n
            assert 4 <= x <= 5, (lsb, n, x, got)
            if tails:
                rest = (bits + [1] * 8)[8 * nfull:8 * nfull + tl]
                assert tails[0][0] == word(rest, lsb), (lsb, n, got, rest)
            report.append(f"lsb {lsb} N {n}: {nfull} bytes, tail {tl} bits {tails[0][0] if tails else '-'}, idle bits {x}")
    for line in report:
        dut._log.info("SU RX TAIL " + line)


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_su_rx_tail_on(dut):
    await sweep(dut, True)


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_su_rx_tail_off(dut):
    await sweep(dut, False)


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_su_rx_viol(dut):
    """SLNK bit 7 (cviol, 4d+ 4) in emode 3: with glitch 3 (EDGE bits 3..0, half clocks at k 0)
    a 20 ns pulse inside a data bit (an edge 2 half clocks after the one before) sets it; the
    same frame without the pulse (every run at least one bit, 10 half clocks) does not."""
    su = Su(dut)
    await su.start()
    got = {}
    for pulse in (False, True):
        await su.clear()
        su.drive(LANE, 1)
        await setup(su, 10, 0, 0, 0, endgap=46)
        await su.w(LEN, 0x80)                  # page 1: EDGE emode 3, glitch 3
        await su.w(24, 0xC3)
        await su.w(LEN, 0x08)                  # page 2: SLNK
        level = 1
        for i, b in enumerate(SYNC + data_bits(12, 3)):
            if b != level:
                su.drive(LANE, b)
                level = b
            if pulse and i == len(SYNC) + 4:
                await Timer(30, "ns")
                su.drive(LANE, level ^ 1)
                await Timer(20, "ns")
                su.drive(LANE, level)
                await Timer(50, "ns")
            else:
                await Timer(100, "ns")
        su.drive(LANE, 1)
        await Timer(1500, "ns")
        got[pulse] = await su.r(27) >> 7
    dut._log.info(f"SU RX VIOL emode 3 cviol: clean {got[False]}, with a 20 ns pulse {got[True]}")
    assert got == {False: 0, True: 1}, got


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_su_rx_ecnt0(dut):
    """emode 3 with ECNT n = 0 and neither se_on nor vln (docs/pblock.md, Edge-resynchronized
    sampling): the behaviour is fixed here, not judged good.
    (1) A quiet line (level 1) for 2000 clocks, DIVI 10: every bit starts and ends an empty frame
    (fr_start 400 times); no word, no tail word (rtail 1), no cviol.
    (2) A frame ended by a frame rule's rearm (fr_rearm forced for one clock right after the last
    data bit), then the quiet line: c_since is below ENDGAP, so the next empty frame takes quiet
    bits until ENDGAP and rtail pushes them as a tail word (all 1, 1 to 5 bits)."""
    su = Su(dut)
    await su.start()
    u = dut.dut

    async def cfg():
        await su.clear()
        su.drive(LANE, 1)
        await su.w(LEN, 0x08)
        await su.w(26, 0x08)                   # rtail
        await setup(su, 10, 0, 0, 0, endgap=46, ecnt=0)
        await su.w(LEN, 0x80)
        await su.w(24, 0xC3)                   # emode 3, glitch 3
        await su.w(LEN, 0x08)

    async def drain():
        out = []
        while True:
            n = await su.r(29)
            if n & 0x80:
                return out
            out.append((await su.r(30), await su.r(31) & 1, n >> 4 & 7))

    await cfg()
    starts = 0
    for _ in range(2000):
        await FallingEdge(dut.clk)
        await ReadOnly()
        starts += int(u.fr_start.value)
    await Timer(1, "ns")
    words, viol = await drain(), await su.r(27) >> 7
    dut._log.info(f"SU RX ECNT0 quiet 2000 clocks: fr_start {starts}, words {words}, cviol {viol}")
    assert starts == 400 and words == [] and viol == 0, (starts, words, viol)

    await cfg()
    out = []

    async def reader():
        while True:
            n = await su.r(29)
            if not n & 0x80:
                out.append((await su.r(30), await su.r(31) & 1, n >> 4 & 7))
    rt = cocotb.start_soon(reader())
    level = 1
    for b in SYNC + [0, 1, 1, 0, 1, 0, 0, 1, 0, 1]:
        if b != level:
            su.drive(LANE, b)
            level = b
        await Timer(100, "ns")
    su.drive(LANE, 1)
    await RisingEdge(dut.clk)
    u.fr_rearm.value = Force(1)
    await RisingEdge(dut.clk)
    u.fr_rearm.value = Release()
    await Timer(3000, "ns")
    rt.cancel()
    await su.wait_clocks(4)
    dut._log.info(f"SU RX ECNT0 after a rearm: entries (value, tail, bits) {out}")
    tails = [o for o in out if o[1]]
    assert len(tails) >= 2, out
    last = tails[-1]
    assert 1 <= last[2] <= 5 and last[0] == (1 << last[2]) - 1, out


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_su_rx_vln_end_viol(dut):
    """LMOD vln, emode 3, glitch 3 (DIVI 10, a bit 100 ns): a frame of SYNC and 12 data bits with
    the valid lane (rxp + 2) at 1, then the valid lane at 0 (two bits at 0 end the frame) and a 20
    ns pulse on the data lane placed at offsets from the valid lane's fall. A pulse before the
    second 0 bit's sample is inside the frame (cviol 1); a pulse after it is past the frame's end
    and sets no cviol (SLNK bit 7), also in the clock between that sample (v_lo2) and the frame
    end (fr_end), which comes one clock after it. Measured: inside up to offset 150 ns, past the
    end from 160 ns."""
    su = Su(dut)
    await su.start()
    u = dut.dut
    VAL = LANE + 2
    prof, ends = {}, {}
    for off in range(100, 270, 10):
        await su.clear()
        su.drive(LANE, 1)
        su.drive(VAL, 0)
        await su.w(LEN, 0x08)
        await su.w(26, 0x10)                   # page 2: LMOD vln
        await setup(su, 10, 0, 0, 0, endgap=46)
        await su.w(LEN, 0x80)                  # page 1: EDGE emode 3, glitch 3
        await su.w(24, 0xC3)
        await su.w(LEN, 0x08)
        await su.w(27, 0x80)                   # cviol cleared
        su.drive(VAL, 1)
        level = 1
        for b in SYNC + data_bits(12, 5):
            if b != level:
                su.drive(LANE, b)
                level = b
            await Timer(100, "ns")
        su.drive(VAL, 0)
        if level != 1:
            su.drive(LANE, 1)
        seen = []

        async def mon():
            c = 0
            while True:
                await FallingEdge(dut.clk)
                await ReadOnly()
                if int(u.v_lo2.value):
                    seen.append(("v_lo2", c))
                if int(u.fr_end.value):
                    seen.append(("fr_end", c))
                c += 1
        mt = cocotb.start_soon(mon())
        await Timer(off, "ns")
        su.drive(LANE, 0)
        await Timer(20, "ns")
        su.drive(LANE, 1)
        await Timer(600 - off, "ns")
        mt.cancel()
        prof[off] = await su.r(27) >> 7
        ends[off] = seen[:4]
    dut._log.info(f"SU RX VLN end viol (offset ns from the valid fall -> cviol): {prof}; v_lo2/fr_end clocks "
                  f"(from the fall) at offset 100: {ends[100]}")
    late = [o for o, v in prof.items() if o >= 160 and v]
    early = [o for o, v in prof.items() if o < 160 and not v]
    gap = [(e[0][1], e[1][1]) for e in ends.values() if len(e) < 2 or e[0][0] != "v_lo2" or e[1] != ("fr_end", e[0][1] + 1)]
    assert not late and not early and not gap, (late, early, gap, prof)

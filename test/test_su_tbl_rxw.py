# pe_pblock 단독으로 table mode 의 RXW bit 가 모두 1 의 조각 길이(W10, W11)를 쓰는지, count 값의 bit 를 따르지 않는지 손 계산으로 판정하는 시험
"""Table mode receive-only words (RXW) on pe_pblock alone (tb_su.v, Makefile.su):

    make -f Makefile.su -B COCOTB_TEST_MODULES=test_su_tbl_rxw

An RXW entry releases the lanes and clocks wlen bits x (wdata + 1) words; in table mode each bit
has the segments of a bit 1 (W10, W11), whatever the count value wdata (docs/pblock.md, register
map RXW). The test reads the sample strobe (smp_e) of each bit and compares the distances
between samples, in clocks, with the hand count: a bit of W10 + W11 units, a unit DIVI clocks.

- test_su_tbl_rxw: DIVI 2, W00 = W01 = 2, W10 = W11 = 5, wlen 5, RXW 0 (one word) and RXW 5
  (six words): every distance is (5 + 5) x 2 = 20 clocks. With the timing of the count's bits
  (the behaviour before 4d+) the bits after the first of RXW 0 are 4 units (8 clocks)."""
import cocotb
from cocotb.triggers import FallingEdge, ReadOnly, Timer

from test_su import CTRL, DIVI, LEN, LVL, PINS, RXW, W00, W01, W10, W11, Su, ctrl, lens, M_TBL

LANE = 0


async def samples(su, count, n_clocks):
    u = su.dut.dut
    await su.clear()
    su.drive(LANE, 1)
    for reg, val in ((PINS, 0xC0 | LANE), (DIVI, 2), (W00, 2), (W01, 2), (W10, 5), (W11, 5),
                     (LVL, 0x10), (LEN, lens(5, 5)), (CTRL, ctrl(mode=M_TBL))):
        await su.w(reg, val)
    await su.w(RXW, count)
    out = []
    for c in range(n_clocks):
        await FallingEdge(su.dut.clk)
        await ReadOnly()
        if int(u.smp_e.value):
            out.append(c)
    await Timer(1, "ns")
    return out


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_su_tbl_rxw(dut):
    su = Su(dut)
    await su.start()
    for count in (0, 5):
        t = await samples(su, count, 20 * 5 * (count + 1) + 60)
        d = [b - a for a, b in zip(t, t[1:])]
        dut._log.info(f"SU TBL RXW count {count}: {len(t)} samples, distances {d}")
        assert len(t) == 5 * (count + 1), (count, t)
        assert all(x == 20 for x in d), (count, d)

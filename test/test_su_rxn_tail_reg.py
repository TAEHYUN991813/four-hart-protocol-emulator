# RX FIFO 에 tail word 가 둘 쌓이면 앞 칸의 RXN tail 수가 뒤 tail 의 값으로 읽히는 한계(레지스터 하나 r_tln)를 고정하는 시험
"""Protocol Block RX, emode 2 with LMOD rtail: the tail bit count in RXN (bits 6..4) is one register.

RTL (src/pe_pblock.v, v4 8c316b21): a tail word is marked in the FIFO entry (bit 8, RXH/SNH bit 0)
but its bit count is kept only in the register r_tln (973-976), written at every tail push
(1688: if (r_tl) r_tln <= r_tlc[2:0]); RXN shows r_tln for any tail word at the FIFO head (1728).
So with two tail words in the FIFO, the first one reads the count of the second. docs/pblock.md:105
("with a tail word at the head, its bit count") reads as a count per entry; the v4 decision is to
keep the RTL and write this as a limit in the docs. This test pins the RTL behaviour.

Line and settings as test_su_rxs_end_e2 (Harvard bi-phase, bit 40 clocks, MIDMIN 60 / MIDWIN 100 /
ENDGAP 200 half clocks, ECNT 4, rxlen 8, rtail 1, no start pattern). Frame A: 0x96 and three more
data bits 1,0,1, ended by a late middle edge (Delta 160): a 3-bit tail word 5. Frame B (after a
quiet line): 0xA5 and five more data bits 1,1,0,0,1, ended by ENDGAP: a 5-bit tail word 19.
  test_su_rxn_tail_two: A and B both in the FIFO, then read: (0x96,0,0) (5,tail,5) (0xA5,0,0)
    (19,tail,5): the first tail word reads 5, the count of B's tail (a per-entry count would be 3).
  test_su_rxn_tail_one_each (control): read A's entries before B is sent, then B's: A's tail reads
    3 and B's 5, so the counts themselves are right and only the sharing differs.
Expected lists come from the docs model docs_receive (per-entry counts, checked first) and the
register rule reg_tail of test_su_rxs_end_e2."""
import cocotb
from cocotb.triggers import Timer

from test_su import Su
from test_su_rxs_end_e2 import (BIT, ENDGAP, HC_NS, IDLE, LAST_A, LEAD, DATA_A, configure,
                                docs_receive, drain, frame_edges, lsb_bits, play, reg_tail)

DELTA = 160
TAIL_B = [1, 1, 0, 0, 1]
DATA_B5 = lsb_bits(0xA5) + TAIL_B


def frames():
    ev_a, _, lvl = frame_edges(LEAD + DATA_A + [LAST_A, 0], 0, 0, late=DELTA)
    ev_b, _, _ = frame_edges(LEAD + DATA_B5 + [0], ev_a[-1][0] + IDLE, lvl)
    return ev_a, ev_b


PER_A = [(0x96, 0, 0), (0b101, 1, 3)]
PER_B = [(0xA5, 0, 0), (0b10011, 1, 5)]
WANT_TWO = [(0x96, 0, 0), (0b101, 1, 5), (0xA5, 0, 0), (0b10011, 1, 5)]


def check_model():
    ev_a, ev_b = frames()
    assert docs_receive(ev_a, 8, 1) == PER_A
    assert docs_receive([(t - ev_b[0][0], l) for t, l in ev_b], 8, 1) == PER_B
    assert docs_receive(ev_a + ev_b, 8, 1) == PER_A + PER_B
    assert reg_tail(PER_A + PER_B) == WANT_TWO


async def settle(su):
    await Timer((ENDGAP + 2 * BIT) * HC_NS, "ns")
    await su.wait_clocks(4)


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_su_rxn_tail_two(dut):
    check_model()
    su = Su(dut)
    await su.start()
    su.drive(0, 0)
    await su.wait_clocks(4)
    await configure(su, 8, 1)
    ev_a, ev_b = frames()
    await play(su, ev_a + ev_b)
    await settle(su)
    got = await drain(su)
    dut._log.info(f"SU RXN TAIL two in the FIFO: {[(hex(v), t, c) for v, t, c in got]} (want {WANT_TWO})")
    assert got == WANT_TWO, (got, WANT_TWO)


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_su_rxn_tail_one_each(dut):
    check_model()
    su = Su(dut)
    await su.start()
    su.drive(0, 0)
    await su.wait_clocks(4)
    await configure(su, 8, 1)
    ev_a, ev_b = frames()
    await play(su, ev_a)
    await settle(su)
    got_a = await drain(su)
    t0 = ev_b[0][0]
    await play(su, [(t - t0 + IDLE, l) for t, l in ev_b])
    await settle(su)
    got_b = await drain(su)
    dut._log.info(f"SU RXN TAIL one each: A {got_a} B {got_b} (want {PER_A} {PER_B})")
    assert (got_a, got_b) == (PER_A, PER_B), (got_a, got_b)

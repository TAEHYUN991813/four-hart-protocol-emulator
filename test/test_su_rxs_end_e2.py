# pe_pblock 단독으로 EDGE emode 2 + NRZI RX 경로에서 늦은 middle edge 로 끝난 frame 의 끝 표본 bit 를 data 로 받지 않는지(대조군 rxs_end_sample_data) 판정하는 시험
"""EDGE emode 2 with SMP rnrzi (4d+ 3): the bit of a late middle edge is not data, on pe_pblock
alone (tb_su.v, Makefile.su):

    make -f Makefile.su -B COCOTB_TEST_MODULES=test_su_rxs_end_e2

Reference (docs/pblock.md, written from the text, not from the RTL):
- "emode 2 through the RX bit path": hunting is on the levels (ECNT n alternating levels and a
  repeated one end the sync; the sync bits advance the NRZI reference but are not data); the
  data bits go through NRZI (no change = 1) and words of rxlen bits in the CTRL bit order; "the
  frame end (a late middle edge, ENDGAP, a rule's rearm) drops the unfinished word, or pushes it
  as a tail word with LMOD rtail". The bit-start edges of a Harvard bi-phase line are the middle
  edges, so NRZI gives the bits one bit late.
- Register table, MIDWIN: "the most half clocks from one middle edge to the next; a later edge
  ends the frame".
- "Edge-resynchronized sampling" (the RX path the emode 2 bits go through "as the emode 3 bits
  do"): "a bit sampled in the clock of the frame end is not data (it neither completes the last
  word nor starts the next frame's first one)"; rtail: the unfinished word is pushed right
  aligned, RXH/SNH bit 0 = 1, its bit count in RXN bits 6..4.

A late middle edge is the frame end and a middle-edge sample in the same clock (c_late is
c_mid && gap > MIDWIN, src/pe_pblock.v c_stop / c_end and the e2r sample of RX stage 1), so the
case needs no clock alignment: any middle edge more than MIDWIN and less than ENDGAP half clocks
after the one before, inside data, is one.

Line: Harvard bi-phase (a transition at every bit start, a second one in the middle of a 1),
a bit = 80 half clocks (40 clocks), k 0, MIDMIN 60, MIDWIN 100, ENDGAP 200, ECNT 4, no start
pattern, no stuffing, LSB first. A frame is 10 zeros and a 1 (the levels alternate ten times,
then repeat: the sync ends at the level after the 1), the data bits, a 1, and a last bit 0 whose
bit-start edge comes Delta half clocks after the start of the 1 instead of 80 (its level, NRZI
against the level after the 1's start edge, would be that 1). All edges are 3 ns (or, for an odd
Delta, 13 ns) after a rising clock edge, so a gap is an exact number of half clocks.

- test_su_rxs_end_e2: Delta 104, 121, 160, 191 (100 < Delta < 200: a late middle edge).
  (1) rxlen 1, rtail 0, one frame of 9 data bits: exactly 9 one-bit words (the late bit is not a
  tenth). (2) rxlen 8, rtail 1, frame A (8 + 3 data bits, late end) and, after a quiet line,
  frame B (16 data bits, ENDGAP end): A gives 0x96 and a 3-bit tail word 5, B gives exactly
  0xA5 0x3C with no tail (the late bit of A does not start B's first word).
  Setting control in the same test: Delta 208 (> ENDGAP) in (1): ENDGAP ends the frame before
  the edge, no frame end falls in the clock of a sample, the same 9 words.
  A monitor counts the clocks where c_end, e2r and the emode 2 sample are 1 together: 1 per
  late-ended frame, 0 for the control, so the case is shown to be hit.

Control rxs_end_sample_data (test/controls_su.sh; `s_r <= c_data && !c_end;` -> `s_r <= c_data;`
in the e2r branch) predicted, at every Delta of the sweep: (1) a tenth word, 1 (the NRZI value of
the late bit: the last bit is a 1); (2) A's words unchanged, B = 0x4B 0x79 and a 1-bit tail word 0 (the
late 1 carried into B's first word, B's last bit left over); A's tail word then reads a count of 1,
not 3, since RXN shows the one register r_tln, which B's tail overwrote (reg_tail). Delta 208: the same as the original.
With SU_PREDICT=rxs_end_sample_data the test asserts that prediction instead (run it on the
control's RTL with SU_SRC)."""
import os

import cocotb
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge, Timer

from test_su import CTRL, LEN, PINS, SMP, Su, ctrl

LANE = 0
HC_NS = 10                 # a half clock (CLK_NS 20)
BIT = 80                   # half clocks a bit
MIDMIN, MIDWIN, ENDGAP, ECNT = 60, 100, 200, 4
LEAD = [0] * 10 + [1]
DELTAS = [104, 121, 160, 191]
DELTA_CTRL = 208
IDLE = 6 * BIT             # between frames A and B (c_since saturates, ENDGAP passes)


def lsb_bits(byte):
    return [byte >> i & 1 for i in range(8)]


DATA1 = [1, 0, 1, 1, 0, 0, 1, 0, 1]
DATA_A = lsb_bits(0x96) + [1, 0, 1]
DATA_B = lsb_bits(0xA5) + lsb_bits(0x3C)
LAST_A = 1                 # the bit before the late edge: the NRZI value of the late sample

# expected entries (value, SNH bit 0, RXN tail count), from the docs as above
WANT1 = [(b, 0, 0) for b in DATA1]
WANT2 = [(0x96, 0, 0), (0b101, 1, 3), (0xA5, 0, 0), (0x3C, 0, 0)]   # one tail word: the register rule changes nothing
# predicted for the control rxs_end_sample_data (from the RTL reading in the report, not the docs)
MUT1 = WANT1 + [(LAST_A, 0, 0)]


def reg_tail(entries):
    """RXN tail count as the RTL reads it: one register r_tln holds the count of the last tail
    word pushed (src/pe_pblock.v 973-976, 1688), and RXN shows it for any tail word at the head
    (1728). drain() reads after every frame, so every tail entry reads the last tail's count."""
    last = [c for _, t, c in entries if t]
    return [(v, t, last[-1] if t else c) for v, t, c in entries]


# per-entry counts first, then the register rule (ADD2: the first model kept a count per entry)
MUT2 = reg_tail([(0x96, 0, 0), (0b101, 1, 3), (0x4B, 0, 0), (0x79, 0, 0), (0, 1, 1)])


def frame_edges(bits, t0, level, late=None):
    """Edges (half clock, level after) of a Harvard bi-phase frame from t0: a toggle at every
    bit start, and in the middle of a 1. late: the start edge of the last bit comes late half
    clocks after the start of the bit before (instead of BIT). Returns (edges, end time, level)."""
    ev, t = [], t0
    for i, b in enumerate(bits):
        if late is not None and i == len(bits) - 1:
            t += late - BIT
        level ^= 1
        ev.append((t, level))
        if b:
            level ^= 1
            ev.append((t + BIT // 2, level))
        t += BIT
    return ev, t, level


def docs_receive(edges, rxlen, rtail, n=ECNT):
    """The docs model of the receive (see the module doc): entries (value, tail, count)."""
    out, last_mid, data, last_lvl, c_alt, c_last, word = [], None, False, None, 0, None, []

    def push_bits():
        nonlocal word
        while len(word) >= rxlen:
            out.append((sum(b << j for j, b in enumerate(word[:rxlen])), 0, 0))
            word = word[rxlen:]

    def end():
        nonlocal data, word
        if word and rtail:
            out.append((sum(b << j for j, b in enumerate(word)), 1, len(word)))
        word, data = [], False

    for t, lvl in edges:
        gap = None if last_mid is None else t - last_mid
        if data and gap is not None and gap >= ENDGAP:
            end()                                    # ENDGAP without an edge: the end came first
        if gap is not None and gap < MIDMIN:
            continue                                 # a cell boundary
        late = gap is None or gap > MIDWIN
        if data:
            if late:
                end()                                # a late middle edge: the end, not data
            else:
                word.append(1 if lvl == last_lvl else 0)
                push_bits()
        else:
            if late:
                c_alt = 1
            elif lvl != c_last:
                c_alt += 1
            elif c_alt >= n:
                data, word = True, []                # the repeated level ends the sync
            else:
                c_alt = 0
            c_last = lvl
        last_lvl, last_mid = lvl, t
    if data:
        end()                                        # the line stays quiet: ENDGAP
    return out


def line1(delta):
    ev, _, _ = frame_edges(LEAD + DATA1 + [LAST_A, 0], 0, 0, late=delta)
    return ev


def line2(delta):
    ev_a, t, lvl = frame_edges(LEAD + DATA_A + [LAST_A, 0], 0, 0, late=delta)
    ev_b, _, _ = frame_edges(LEAD + DATA_B + [0], ev_a[-1][0] + IDLE, lvl)
    return ev_a + ev_b


def check_model():
    """The docs model against the hand-written lists (pure Python, before any clock)."""
    for d in DELTAS:
        assert docs_receive(line1(d), 1, 0) == WANT1, d
        assert docs_receive(line2(d), 8, 1) == WANT2, d
    assert docs_receive(line1(DELTA_CTRL), 1, 0) == WANT1


async def configure(su, rxlen, rtail):
    rx = 0 if rxlen == 8 else rxlen
    await su.clear()
    await su.w(LEN, 0x08)                    # page 2: LMOD rtail, k 0
    await su.w(26, 0x08 if rtail else 0x00)
    await su.w(PINS, 0xC0 | LANE)            # lanes released (rel_idle), RX on P0
    await su.w(SMP, 0x80)                    # rnrzi: emode 2 bits through the RX bit path
    await su.w(LEN, 0x80 | rx << 4)          # page 1
    await su.w(25, ECNT)
    await su.w(26, MIDMIN)
    await su.w(27, MIDWIN)
    await su.w(28, ENDGAP)
    await su.w(24, 0x80)                     # EDGE emode 2, glitch 0, eend 0
    await su.w(LEN, 0x08 | rx << 4)          # page 2 (RXN, SNL, SNH)
    await su.w(CTRL, ctrl(lsb=1))


async def play(su, edges, phase_ns=3):
    await RisingEdge(su.dut.clk)
    await Timer(phase_ns, "ns")
    t = 0
    for te, lvl in edges:
        if te > t:
            await Timer((te - t) * HC_NS, "ns")
            t = te
        su.drive(LANE, lvl)


async def drain(su):
    out = []
    while True:
        n = await su.r(29)                   # RXN: takes the head entry into SNAP
        if n & 0x80:
            return out
        out.append((await su.r(30), await su.r(31) & 1, n >> 4 & 7))


async def run(su, edges, rxlen, rtail):
    su.drive(LANE, 0)
    await su.wait_clocks(4)
    await configure(su, rxlen, rtail)
    u, hits = su.dut.dut, [0]

    async def coincide():
        while True:
            await FallingEdge(su.dut.clk)
            await ReadOnly()
            if int(u.c_end.value) and int(u.e2r.value) and int(u.e2_mid.value):
                hits[0] += 1

    ct = cocotb.start_soon(coincide())
    await play(su, edges)
    await Timer((ENDGAP + 2 * BIT) * HC_NS, "ns")
    ct.cancel()
    await su.wait_clocks(4)
    return await drain(su), hits[0]


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_su_rxs_end_e2(dut):
    check_model()
    mutant = os.environ.get("SU_PREDICT", "") == "rxs_end_sample_data"
    want1, want2 = (MUT1, MUT2) if mutant else (WANT1, WANT2)
    su = Su(dut)
    await su.start()
    bad = []
    for d in DELTAS:
        got, hits = await run(su, line1(d), 1, 0)
        dut._log.info(f"SU RXS END E2 (1) Delta {d}: {got} coincide {hits}")
        if got != want1 or hits != 1:
            bad.append(("(1)", d, got, hits, "= control prediction" if got == MUT1 else ""))
        got, hits = await run(su, line2(d), 8, 1)
        dut._log.info(f"SU RXS END E2 (2) Delta {d}: {[(hex(v), t, c) for v, t, c in got]} coincide {hits}")
        if got != want2 or hits != 1:
            bad.append(("(2)", d, got, hits, "= control prediction" if got == MUT2 else ""))
    got, hits = await run(su, line1(DELTA_CTRL), 1, 0)
    dut._log.info(f"SU RXS END E2 control Delta {DELTA_CTRL}: {got} coincide {hits}")
    if got != WANT1 or hits != 0:
        bad.append(("control", DELTA_CTRL, got, hits, ""))
    assert not bad, bad

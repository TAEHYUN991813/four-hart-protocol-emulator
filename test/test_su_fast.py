# pe_pblock 단독으로 직결 시프트 모드(SLNK bit 5 seg1, 4f)에서 핀이 매 clock 비트를 빈틈없이 내는지 보는 시험
"""Direct shift mode (SLNK bit 5 seg1, PE_SU_ABSORB_PLAN 31.5 and 31.5a) on pe_pblock alone (tb_su.v):

    make -f Makefile.su -B COCOTB_TEST_MODULES=test_su_fast

With DIVI 1 (unit of one clock), no half-clock units, no fraction, no stuffing and seg1, a bit
lasts one clock: while the TX FIFO has entries the pins show the next bit at every clock, with no
idle clock between entries (back-to-back).

- test_su_fast_tx2: clocked mode, two lanes (P0, P1), LSB first: 24 random bytes pushed by the
  hart. Expected: the per-clock lane pair sequence of the bytes (bits 2k on P0, 2k + 1 on P1)
  appears in the pin trace as one unbroken run of 4 x 24 clocks.
- test_su_fast_sym1: clocked mode, one lane, the bits come from the symbol-layer stand-in
  (SLNK sym_tx, one-bit entries): 400 bits leave P0 one a clock, in order, unbroken.
- test_su_fast_seg1_off: the same bytes with seg1 0 (DIVI 1): bits last two clocks, as before 4f.
- test_su_fast_kind_miss: an RXW entry after the bytes ends the direct frame before it and sets
  SLNK bit 6 (dmis); a write 1 clears it.
- test_su_fast_tail: a line-mode frame with TAIL and TAIL2 in direct mode: no dmis, no idle
  clock before the tail, each tail unit two clocks (sub3 11-30 judgement; failed before the fix).
- test_su_fast_seg1_off_in_frame: seg1 cleared inside a frame: the rest at two clocks a bit (A3;
  bound to the 4d+ gate run).
- test_su_fast_raw_mid, test_su_fast_raw_first: a raw entry inside or at the start of a direct
  frame: no idle clock around it, 2 clocks a unit, the bytes after it one clock a bit again.
- test_su_fast_stuf_in_frame: a STUF write inside a direct frame: no stuff bit in it.
- test_su_fast_clk_raw: clocked mode, seg1 0 and 1, lanes 1 and 2, raw entries of 1 and 3 units
  between two bytes: the line is the model of the definition clock for clock (bit = 2 units, raw
  unit = 1 unit, 2 clocks at DIVI 1, lanes as pushed).
- test_su_fast_raw_unit_meas: clocked mode, seg1 0, DIVI 1: a single raw entry and consecutive raw
  entries are 2 clocks a unit (first delay and steady interval measured with t_bit and the pin);
  control: the data bits of a seg1 direct frame, 1 clock each.
- test_su_fast_stuf_pair_refuse, test_su_fast_slnk_cex_replay: inside a frame a SLNK or CTRL write that
  turns pair_tx on while transmit stuffing is active is refused; the F5 trace of that path replayed.
- test_su_fast_pst_latch, test_su_fast_stuf_pair_suppress: pst_f set again at each frame's first bit from
  the settings before a write there; a pair_tx + stuffing pair made inside a frame (refusal forced
  off) sends no stuff bit, keeps the data and the FIFO pops, and sets FLAG.late from st_sup on.
- test_su_fast_stuf_self_retrigger: STUF rule 0 with n 1 (the stuff bit meets the condition again):
  only stuff bits go out; a clear ends it and the next frame is the byte unstuffed.
- test_su_fast_seg1_off_with_stuf: STUF on, then seg1 cleared, inside one frame (8 switch times):
  the line is the hand model stuffed_after (no stuff before the switch, the old rule after it).
- test_su_fast_pair_raw_exit, test_su_fast_pair_enable, test_su_fast_pair_replay: with pair_tx
  every normal bit start changes exactly one of D and S of the pins and
  the bits come in order: after raw entries (4 lane values x next bit, two in a row), where pair_tx
  is turned on (SLNK, SLNK after a differential line, CTRL mode entry; between frames and inside a
  frame at three write phases, where the CTRL mode entry is refused), on the direct and the general
  path; and a BMC trace with a raw entry on the pair replayed clock for clock.
- test_su_fast_ctrl_mode_refuse, test_su_fast_ctrl_mode_boundary, test_su_fast_ctrl_mode_same_clock:
  a CTRL mode switch while a word is loaded or a bit starts is refused (CTRL unchanged, FLAG.late,
  the run equal to a control run), taken in the clock the frame ends, and with a soft reset or a
  host line setting write in the same clock.
- test_su_tbl_divi_sweep: the settings of spw_pb.pe with seg1 0 at every DIVI from 2 to 255 (every RUNL
  but 0 and 1): each edge of the pair n clocks after the one before, one lane an edge, bits in order.
Controls (test/controls_su.sh, 4f): one shadow stage only (the precompute's peek, as before 4f), seg1
ignored (two clocks a bit), lanes 0 and 1 swapped in the direct stage: each must FAIL
test_su_fast_tx2; the tail taken as a raw entry again must FAIL test_su_fast_tail.
"""
import random

import cocotb
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge

from test_su import pin2, CTRL, DIVI, FLAG, LEN, LVL, PIN2, PINS, CLKC, RXW, STUF, TXD, W00, W01, W10, W11, Su, clkc, ctrl, stuf, L1, L2, M_CLK, M_TBL, M_EXT

SLNK = 27
R_RAW = 31


async def setup(su, seg1=1, lanes=L2, sym=0, en=1):
    await su.clear()
    await su.w(PINS, 0x00)             # TX lanes from P0, rxp 0
    await su.w(PIN2, 0x00)             # no clock pin
    await su.w(CLKC, clkc(didle=0))
    await su.w(DIVI, 1)
    await su.w(LEN, 0x08)              # page 2, 8-bit entries
    await su.w(SLNK, (seg1 << 5) | sym)
    await su.w(LEN, 0x00)
    await su.w(CTRL, ctrl(en=en, mode=M_CLK, lanes=lanes, lsb=1))


def symbols(data, lanes):
    """Per-clock lane values of the bytes (LSB first): lanes = 1 or 2 bits a clock."""
    out = []
    for b in data:
        for k in range(0, 8, lanes):
            out.append((b >> k) & ((1 << lanes) - 1))
    return out


def find_run(seq, want):
    """Index where want appears unbroken in seq, else None; also the longest prefix matched
    from any start (how far an unbroken run got)."""
    n, best = len(want), 0
    for i in range(len(seq) - n + 1):
        k = 0
        while k < n and seq[i + k] == want[k]:
            k += 1
        best = max(best, k)
        if k == n:
            return i, best
    return None, best


async def push_bytes(su, data):
    for b in data:
        await su.w(TXD, b)


@cocotb.test()
async def test_su_fast_tx2(dut):
    su = Su(dut)
    await su.start()
    rnd = random.Random(1130)
    data = [0xD7] + [rnd.randrange(256) for _ in range(23)]   # first lane pair not the idle 0
    await setup(su, en=0)
    await push_bytes(su, data[:2])     # two entries waiting before the unit is enabled
    su.record(True)
    await su.w(CTRL, ctrl(en=1, mode=M_CLK, lanes=L2, lsb=1))
    await push_bytes(su, data[2:])
    await su.wait_clocks(40)
    su.record(False)
    seq = [bus & 3 for _, bus, _, _ in su.trace]
    want = symbols(data, 2)
    at, best = find_run(seq, want)
    dut._log.info(f"SU fast tx2: {len(want)} clocks expected unbroken, longest unbroken match {best}, "
                  f"start index {at}")
    assert su.pad_ok()
    assert at is not None, f"no unbroken run of {len(want)} one-clock bit pairs (longest {best})"
    # the frame is exactly the run: idle (0, DIDLE 0) in the clock before and the clock after, so a
    # first bit shown twice or a bit after the end is not hidden by the search.
    # post-hoc (2026-11-30 09:18, after the first run): added after control fast_one_stage
    # survived; the search alone matched from the second copy of the first bit
    edges = (seq[at - 1], seq[at + len(want)])
    dut._log.info(f"SU fast tx2: lanes before / after the run {edges}")
    assert edges == (0, 0), f"the frame is longer than its bits: lanes before / after {edges}"


@cocotb.test()
async def test_su_fast_sym1(dut):
    su = Su(dut)
    await su.start()
    rnd = random.Random(3011)
    src = [rnd.randrange(2) for _ in range(420)]
    await setup(su, lanes=L1, sym=1)
    su.record(True)
    pos = 0
    dut.sl_v.value = 1
    dut.sl_b.value = src[0]
    for _ in range(600):
        await ReadOnly()
        took = int(dut.st_req.value)
        await RisingEdge(dut.clk)
        if took:
            pos += 1
            if pos >= len(src):
                dut.sl_v.value = 0
            else:
                dut.sl_b.value = src[pos]
    su.record(False)
    seq = [bus & 1 for _, bus, _, _ in su.trace]
    want = src[2:402]                  # 400 bits from the middle of the stream
    at, best = find_run(seq, want)
    dut._log.info(f"SU fast sym1: bits taken {pos}, 400 expected unbroken, longest {best}, start {at}")
    assert su.pad_ok()
    assert at is not None, f"one-bit entries not one a clock (longest unbroken {best})"


@cocotb.test()
async def test_su_fast_seg1_off(dut):
    su = Su(dut)
    await su.start()
    data = [0x1B, 0xE4, 0x5A, 0xC3]
    await setup(su, seg1=0, en=0)
    await push_bytes(su, data[:2])
    su.record(True)
    await su.w(CTRL, ctrl(en=1, mode=M_CLK, lanes=L2, lsb=1))
    await push_bytes(su, data[2:])
    await su.wait_clocks(40)
    su.record(False)
    seq = [bus & 3 for _, bus, _, _ in su.trace]
    want1 = symbols(data, 2)
    want2 = [s for s in want1 for _ in range(2)]
    at1, _ = find_run(seq, want1)
    at2, best2 = find_run(seq, want2)
    dut._log.info(f"SU fast seg1 off: one-clock run {at1}, two-clock run {at2} (longest {best2})")
    assert at1 is None and at2 is not None, "seg1 0 must keep two clocks a bit at DIVI 1"


@cocotb.test()
async def test_su_fast_kind_miss(dut):
    """An RXW entry after the bytes ends the direct frame before it and sets SLNK bit 6 (dmis); a
    write 1 clears it. (Before 11-30 10:5x this checked a raw entry; a raw entry now stays in the
    frame, test_su_fast_tail.)"""
    su = Su(dut)
    await su.start()
    data = [0x96, 0x69]
    await setup(su, en=0)
    await push_bytes(su, data)
    su.record(True)
    await su.w(CTRL, ctrl(en=1, mode=M_CLK, lanes=L2, lsb=1))
    await su.w(RXW, 0)                 # receive one word: not shifted directly
    await su.wait_clocks(60)
    su.record(False)
    await su.w(LEN, 0x08)
    v = await su.r(SLNK)
    await su.w(SLNK, 0x60)             # seg1 kept, dmis written 1: clear
    v2 = await su.r(SLNK)
    seq = [bus & 3 for _, bus, _, _ in su.trace]
    at, _ = find_run(seq, symbols(data, 2))
    dut._log.info(f"SU fast kind miss: bytes unbroken at {at}, SLNK {v:#04x} then {v2:#04x}")
    assert at is not None
    # (5) the frame is cut before the RXW entry: an idle clock (lanes driven at 0) after the bytes
    assert seq[at + 8] == 0, f"no cut before the RXW entry (lanes {seq[at + 8]})"
    assert v & 0x60 == 0x60, f"dmis not set ({v:#04x})"
    assert v2 & 0x60 == 0x20, f"dmis not cleared ({v2:#04x})"

async def line_tail_frame(su, data, tail, tail2, seg1=1):
    """A line-mode frame of the buffer bytes data (1 lane, LSB first) with TAIL (line setting 14)
    and TAIL2 (page 2 sel 28) in direct shift mode; returns the P0 trace and SLNK."""
    from test_su_line import cfg_w, mem_fill
    dut = su.dut
    await setup(su, seg1=seg1, lanes=L1)
    await su.w(LEN, 0x08)
    await su.w(28, tail2)              # TAIL2 (write only)
    await su.w(LEN, 0x00)
    await mem_fill(dut, 8, data)
    await cfg_w(dut, 10, 8)            # TXBASE: word 8
    await cfg_w(dut, 14, tail)         # TAIL
    await cfg_w(dut, 0, 0x80)          # LCFG: fb_tx only
    su.record(True)
    await su.wait_clocks(4)
    dut.fb_len.value = len(data)
    dut.fb_go.value = 1
    await RisingEdge(dut.clk)
    dut.fb_go.value = 0
    await su.wait_clocks(30 + 8 * len(data) + 2 * 64)
    su.record(False)
    await su.w(LEN, 0x08)
    v = await su.r(SLNK)
    await su.w(LEN, 0x00)
    return [bus & 1 for _, bus, _, _ in su.trace], v


@cocotb.test()
async def test_su_fast_tail(dut):
    """TAIL and TAIL2 in direct shift mode (4f, sub3 11-30): a line-mode frame of three bytes,
    then TAIL (lane 0 at 0 for 3 units) and TAIL2 (lane 0 at 1 for 2 units). The tail entries
    stay in the frame: (a) no dmis, (b) no idle clock between the last data bit and the first
    tail clock, (c) each tail lasts its units x 2 clocks (a raw unit at DIVI 1 is two clocks,
    as before 4f; director 11-30). Failed (a), (b), (c) on cee9aa37."""
    su = Su(dut)
    await su.start()
    data = [0xA5, 0x3C, 0x81]
    bits = [(b >> k) & 1 for b in data for k in range(8)]
    tail, tail2 = 0x80 | (2 << 2) | 0, 0x80 | (1 << 2) | 1   # 3 units at 0, 2 units at 1
    seq, slnk = await line_tail_frame(su, data, tail, tail2)
    want = bits + [0] * 6 + [1] * 4
    at, best = find_run(seq, want)
    first = None
    for i in range(len(seq) - len(bits) + 1):
        if seq[i:i + len(bits)] == bits and (i == 0 or seq[i - 1] == 0):
            first = i
            break
    tail_part = seq[first + len(bits):first + len(bits) + 24] if first is not None else []
    dut._log.info(f"SU fast tail: SLNK {slnk:#04x}, data bits at {first}, the 24 clocks after them "
                  f"{''.join(map(str, tail_part))}, whole frame unbroken at {at} (longest {best})")
    ok_a = not (slnk & 0x40)
    ok_b = bool(tail_part) and tail_part[:6] == [0] * 6 and tail_part[6] == 1
    ok_c = at is not None and seq[at + len(want)] == 0
    dut._log.info(f"SU fast tail verdict: (a) no dmis {ok_a}, (b) no gap {ok_b}, (c) tail lengths {ok_c}")
    assert ok_a and ok_b and ok_c, f"tail in direct mode: (a) {ok_a} (b) {ok_b} (c) {ok_c}"


@cocotb.test()
async def test_su_fast_seg1_off_in_frame(dut):
    """SLNK bit 5 cleared inside a direct frame (A3, 4f; sub2 rev_off_mid): direct shifting ends
    at once and the rest of the frame goes on at two clocks a bit, with no bit lost, doubled or
    delayed by an idle clock. The line then carries a frame whose rate changes, with no flag.
    Bound to the 4d+ gate run."""
    su = Su(dut)
    await su.start()
    # sub2 rev_off_mid (REVIEW_4f_db7a34dc_20261130/test_rev4f.py): its bytes and switch point
    data = [0xD7, 0x1B, 0xE4, 0x5A, 0xC3, 0x3C, 0x81, 0x7E, 0x24, 0xDB, 0x66, 0x99, 0x0F, 0xF0, 0x55, 0xAA]
    await setup(su, en=0)
    await push_bytes(su, data[:2])
    su.record(True)
    await su.w(CTRL, ctrl(en=1, mode=M_CLK, lanes=L2, lsb=1))
    await push_bytes(su, data[2:6])
    await su.w(LEN, 0x08)
    await su.w(SLNK, 0x00)             # seg1 off inside the frame
    await su.w(LEN, 0x00)
    await push_bytes(su, data[6:])
    await su.wait_clocks(200)
    su.record(False)
    seq = [bus & 3 for _, bus, _, _ in su.trace]
    want = symbols(data, 2)
    hit = None
    for k in range(1, len(want)):
        w = want[:k] + [s for s in want[k:] for _ in range(2)]
        at, _ = find_run(seq, w)
        if at is not None and seq[at - 1] == 0 and seq[at + len(w)] == 0:
            hit = (k, at)
            break
    dut._log.info(f"SU fast seg1 off in frame: one-clock pairs before the switch, start: {hit}")
    assert hit is not None, "the frame does not go on at two clocks a bit after seg1 is cleared"
    assert 4 <= hit[0] < len(want) - 4, f"the switch point {hit[0]} is not inside the frame"


async def raw_frame(su, before, raw, after):
    """Bytes, one raw entry, bytes, pushed into one direct frame (two lanes): the P0/P1 trace."""
    await setup(su, en=0)
    await push_bytes(su, before[:2] if before else [])
    if not before:
        await su.w(R_RAW, raw)
    su.record(True)
    await su.w(CTRL, ctrl(en=1, mode=M_CLK, lanes=L2, lsb=1))
    if before:
        await push_bytes(su, before[2:])
        await su.w(R_RAW, raw)
    await push_bytes(su, after)
    await su.wait_clocks(60)
    su.record(False)
    await su.w(LEN, 0x08)
    v = await su.r(SLNK)
    await su.w(LEN, 0x00)
    return [bus & 3 for _, bus, _, _ in su.trace], v


def raw_judge(seq, before, units, after):
    """(1) bits after the raw entry one clock, (2) no idle clock before or after it, (3) the raw
    entry units x 2 clocks (both lanes 1), framed by idle (0) clocks."""
    want = symbols(before, 2) + [3] * (2 * units) + symbols(after, 2)
    at, best = find_run(seq, want)
    ok = at is not None and (at == 0 or seq[at - 1] == 0) and seq[at + len(want)] == 0
    return ok, at, best


@cocotb.test()
async def test_su_fast_raw_mid(dut):
    """A raw entry inside a direct frame (director 11-30, generality): 2 bytes, a raw entry of 2
    units (lanes 1, 1), 2 bytes. (1) the bytes after it are one clock a bit again, (2) no idle
    clock before or after it, (3) it lasts 2 units x 2 clocks; SLNK bit 6 stays 0."""
    su = Su(dut)
    await su.start()
    before, after = [0xD7, 0x1B], [0xE4, 0x5A]
    seq, v = await raw_frame(su, before, 0x07, after)
    ok, at, best = raw_judge(seq, before, 2, after)
    dut._log.info(f"SU fast raw mid: one-clock run around the raw entry at {at} (longest {best}), SLNK {v:#04x}")
    assert ok, "bytes after a raw entry inside the frame are not one clock a bit (or a gap)"
    assert not v & 0x40, f"dmis set ({v:#04x})"


@cocotb.test()
async def test_su_fast_raw_first(dut):
    """(4) A direct frame whose first entry is a raw entry: the bytes after it are one clock a bit."""
    su = Su(dut)
    await su.start()
    after = [0xE4, 0x5A, 0xC3]
    seq, v = await raw_frame(su, [], 0x07, after)
    ok, at, best = raw_judge(seq, [], 2, after)
    dut._log.info(f"SU fast raw first: one-clock run after the raw entry at {at} (longest {best}), SLNK {v:#04x}")
    assert ok, "bytes after a first raw entry are not one clock a bit (or a gap)"


@cocotb.test()
async def test_su_fast_stuf_in_frame(dut):
    """A STUF write inside a direct frame (director 11-30, sub2 third review (b)): one lane,
    3 bytes, STUF set to 'a 0 after each 1' while the frame runs, a raw entry of 1 unit, 2 bytes.
    No stuff bit enters the direct frame: the line is exactly the bytes, the raw entry (2 clocks
    at 1) and the bytes, one clock a bit, framed by idle 0."""
    su = Su(dut)
    await su.start()
    before, after = [0x55, 0x2A, 0x81], [0xC3, 0x5A]   # the bit before the raw entry is 1
    await setup(su, en=0, lanes=L1)
    await push_bytes(su, before[:2])
    su.record(True)
    await su.w(CTRL, ctrl(en=1, mode=M_CLK, lanes=L1, lsb=1))
    await push_bytes(su, before[2:])
    await su.w(STUF, stuf(tx=1, rule=1, n=1))   # stuffing on inside the frame
    await su.w(R_RAW, 0x03)                       # 1 unit, lane 0 at 1
    await push_bytes(su, after)
    await su.wait_clocks(80)
    su.record(False)
    await su.w(STUF, 0)
    seq = [bus & 1 for _, bus, _, _ in su.trace]
    bits = lambda bs: [(b >> k) & 1 for b in bs for k in range(8)]
    want = bits(before) + [1, 1] + bits(after)
    at, best = find_run(seq, want)
    ok = at is not None and seq[at - 1] == 0 and seq[at + len(want)] == 0
    dut._log.info(f"SU fast stuf in frame: exact run at {at} (longest {best}), "
                  f"line after the first bytes {''.join(map(str, seq[at + 24:at + 44] if at else seq[:80]))}")
    assert ok, f"a stuff bit (or a gap) entered the direct frame (longest exact run {best} of {len(want)})"


@cocotb.test()
async def test_su_fast_stuf_self_retrigger(dut):
    """A stuffing setting whose stuff bit meets the stuff condition again (rule 0, equal bits,
    n 1: the complement starts a new run of one) is not supported (docs/pblock.md, Stuffing, NRZI,
    read-back): the transmitter then sends only stuff bits. One lane, seg1 0, STUF 0x81 written
    between frames, one byte pushed: over 600 clocks at most the frame's first bit is a data bit,
    every other bit start is a stuff bit. A clear ends it (STUF reads 0 after it) and the same byte
    then goes out as its 8 bits with no stuff bit."""
    su = Su(dut)
    await su.start()
    pr = PairProbe(dut)
    byte = 0xA5

    async def frame(stv, clocks):
        await setup(su, seg1=0, en=0, lanes=L1)          # setup starts with a clear
        rb = await su.r(STUF)
        if stv:
            await su.w(STUF, stv)
        await su.w(CTRL, ctrl(en=1, mode=M_CLK, lanes=L1, lsb=1))
        pr.start()
        await push_bytes(su, [byte])
        await su.wait_clocks(clocks)
        pr.stop()
        st = [pr.s[i] for i in range(1, len(pr.s)) if pr.s[i - 1]["tb"] and pr.s[i]["kind"] != 3]
        return rb, [b["d"] for b in st if not b["cst"]], sum(b["cst"] for b in st)

    _, dv1, ns1 = await frame(stuf(tx=1, rule=0, n=1), 600)
    rb2, dv2, ns2 = await frame(0, 100)
    want = [byte >> k & 1 for k in range(8)]
    dut._log.info(f"SU stuf self retrigger: STUF 0x81: data bits {dv1}, stuff bits {ns1}; "
                  f"after clear: STUF read {rb2:#04x}, data bits {dv2}, stuff bits {ns2}")
    assert len(dv1) <= 1 and ns1 >= 100, f"STUF 0x81: data bits {dv1}, stuff bits {ns1}"
    assert rb2 == 0 and dv2 == want and ns2 == 0, f"after clear: STUF {rb2:#04x}, {dv2} != {want}, stuff {ns2}"


def stuffed_after(bits, k, n):
    """Hand model of the line when seg1 is cleared after bit k - 1 with STUF 'a 0 after n ones'
    (S_ONES) on: bits 0..k-1 one clock each and no stuff bit; from bit k on the old path, two
    clocks a bit, with the old rule: the run of ones counts from bit k - 1 (the bit on the line
    when the old path takes over; it was 0 during the direct part), and a 0 follows each n-th 1."""
    line = [b for b in bits[:k]]
    run = 1 if (k > 0 and bits[k - 1]) else 0
    out = []
    if run == n:
        out.append(0)
        run = 0
    for b in bits[k:]:
        out.append(b)
        run = run + 1 if b else 0
        if run == n:
            out.append(0)
            run = 0
    return line + [b for b in out for _ in range(2)]


@cocotb.test()
async def test_su_fast_seg1_off_with_stuf(dut):
    """STUF on inside a direct frame, then seg1 cleared inside the same frame (director 11-30):
    before the clock seg1 is cleared no stuff bit, after it the old path stuffs by its rule (a 0
    after each 1, n = 1), no bit lost or doubled. Expected line: stuffed_after (hand model) at the
    switch bit k computed from the clock the seg1 write is taken (not searched). The clear is
    delayed by 0 to 7 clocks over 8 runs, so the switch falls both after a 0 and after a 1 (a stuff
    decision in the switch clock itself). k grows by 2 every 2 delays (15, 17, 17, 19, ...) because
    the bench's hart writes go out only in even clocks (Su.tick), so the write edge moves in steps of
    2 clocks, and the frame is one clock a bit until then.
    Before 5ce6ae47 (d558790c: the no-stuffing term not tied to seg1) the runs with bit k - 1 = 1
    fail: the stuff decision of the switch clock is blocked.
    Limits (sub2 review 11-30): S is taken as the first 0 -> 1 on the line, so the test relies on the
    frame's first bit being 1 (0x55); a switch right after a 1 is seen at one point only (k 17)."""
    su = Su(dut)
    await su.start()
    data = [0x55, 0x2A, 0x81, 0xC3, 0x5A, 0x3C, 0x96, 0x69]
    bits = [(b >> k) & 1 for b in data for k in range(8)]
    hits = []
    for delay in range(8):
        await setup(su, en=0, lanes=L1)
        await su.w(STUF, 0)
        await push_bytes(su, data[:2])
        su.record(True)
        await su.w(CTRL, ctrl(en=1, mode=M_CLK, lanes=L1, lsb=1))
        await push_bytes(su, data[2:3])
        await su.w(STUF, stuf(tx=1, rule=1, n=1))   # stuffing on: no effect while the frame is direct
        await push_bytes(su, data[3:4])
        await su.w(LEN, 0x08)
        await su.wait_clocks(delay)
        await su.w(SLNK, 0x00)                      # seg1 off: the old path, with stuffing, from here
        e_clk = su.clock_now()                      # the rising edge that took the write: seg1 0 after it
        await su.w(LEN, 0x00)
        await push_bytes(su, data[4:])
        await su.wait_clocks(200)
        su.record(False)
        seq = [bus & 1 for _, bus, _, _ in su.trace]
        clk = [c for c, _, _, _ in su.trace]
        # k from the write time: the pins after rising edge S show bit 0 (the first 1 after idle 0:
        # 0x55 starts with 1), and after edge S + j bit j while the frame is direct. The write is
        # taken at edge e_clk, so the bit loaded in the clock after it (shown from e_clk + 1) is the
        # first one of the old path: k = e_clk - S + 1. The hand model then places a stuff bit
        # before bit k when bit k - 1 is 1 (a stuff decision in the switch clock).
        i0 = next(i for i in range(1, len(seq)) if seq[i] == 1 and seq[i - 1] == 0)
        k = e_clk - clk[i0] + 1
        want = stuffed_after(bits, k, 1)
        ok = seq[i0 - 1] == 0 and seq[i0:i0 + len(want)] == want and seq[i0 + len(want)] == 0
        dut._log.info(f"SU fast seg1 off with stuf: delay {delay}, write edge {e_clk}, first bit edge "
                      f"{clk[i0]}, k {k}, bit k-1 {bits[k - 1]}, exact {ok}; line {''.join(map(str, seq[i0 - 1:i0 + 150]))}; "
                      f"want {''.join(map(str, want))}")
        hits.append((k, ok))
    # post-hoc (2026-11-30 12:16, after the first run): the bound was 16 <= k (a guess); the first
    # run switched at k = 15 after a 0, so the runs now sweep the clear and must cover both cases
    # post-hoc (2026-11-30 12:32): the judgement now requires the exact k from the write time, not
    # any k in a range (the director: a wrong behaviour could match another k)
    bad = [(d, k) for d, (k, ok) in enumerate(hits) if not ok]
    assert not bad, f"(delay, k) not the hand model at the k of the write time: {bad}"
    ks = [k for k, _ in hits]
    assert all(8 <= k < len(bits) - 8 for k in ks), f"switch points {ks} outside the frame"
    assert any(bits[k - 1] for k in ks) and any(not bits[k - 1] for k in ks), \
        f"switch points {ks} do not cover a switch after a 1 and after a 0"


@cocotb.test()
async def test_su_fast_seg1_on_in_frame(dut):
    """SLNK bit 5 set inside a frame that started without it (4f A3, director 11-30): the frame
    goes on at two clocks a bit to its end, and the next frame is one clock a bit. Expected: the
    first frame's bytes, each lane pair two clocks, as one run; then, after idle, the second
    frame's bytes one clock each."""
    su = Su(dut)
    await su.start()
    first, second = [0xD7, 0x1B, 0xE4, 0x5A, 0xC3, 0x3C], [0x96, 0x69, 0xA5]
    await setup(su, seg1=0, en=0)
    await push_bytes(su, first[:2])
    su.record(True)
    await su.w(CTRL, ctrl(en=1, mode=M_CLK, lanes=L2, lsb=1))
    await push_bytes(su, first[2:3])
    await su.w(LEN, 0x08)
    await su.w(SLNK, 0x20)             # seg1 on inside the frame: acts at the next frame
    await su.w(LEN, 0x00)
    await push_bytes(su, first[3:])
    await su.wait_clocks(60)           # the first frame ends (FIFO empty)
    await push_bytes(su, second)
    await su.wait_clocks(40)
    su.record(False)
    seq = [bus & 3 for _, bus, _, _ in su.trace]
    w1 = [s for s in symbols(first, 2) for _ in range(2)]
    w2 = symbols(second, 2)
    a1, b1 = find_run(seq, w1)
    a2, b2 = find_run(seq[(a1 or 0) + len(w1):], w2)
    dut._log.info(f"SU fast seg1 on in frame: first frame (two clocks a pair) at {a1} (longest {b1}), "
                  f"second frame (one clock) at {a2} after it (longest {b2})")
    assert a1 is not None and seq[a1 - 1] == 0 and seq[a1 + len(w1)] == 0, \
        "the frame running when seg1 was set did not stay at two clocks a bit"
    assert a2 is not None, "the next frame is not one clock a bit"
    i2 = a1 + len(w1) + a2
    assert seq[i2 - 1] == 0 and seq[i2 + len(w2)] == 0, "the second frame is not framed by idle"


async def setup_tbl(su, seg1=1, sym=1):
    """Table mode, one segment a bit (W00 = W10 = 1, W01 = W11 = 0), LVL 0xDC (bit 0 low, bit 1
    high), lane pair on transmit (SLNK pair_tx, D on P0, S on P1), DIVI 1, LSB first: the
    settings of firmware/spw_pb.pe with seg1 (31.5a)."""
    await su.clear()
    await su.w(PINS, 0x00)
    await su.w(PIN2, 0x00)
    await su.w(CLKC, clkc(didle=0))
    await su.w(DIVI, 1)
    for r, v in ((W00, 1), (W10, 1), (W01, 0), (W11, 0), (LVL, 0xDC)):
        await su.w(r, v)
    await su.w(LEN, 0x08)
    await su.w(SLNK, (seg1 << 5) | 0x04 | sym)
    await su.w(LEN, 0x00)
    await su.w(CTRL, ctrl(en=1, mode=M_TBL, lsb=1))


def ds_check(trace, nbits):
    """D on P0, S on P1: the longest stretch where exactly one of the two lanes changes at every
    clock (one bit a clock, no idle clock, never both at one edge) and the D values in it; clocks
    in which a lane is not driven (enable 0: the bus pull-up) are not compared."""
    ds = [(bus & 1, bus >> 1 & 1) for _, bus, _, _ in trace]
    en = [oe & 3 == 3 for _, _, oe, _ in trace]   # a lane not driven reads the bus pull-up
    best, cur, both = [], [], []
    for i, (a, b) in enumerate(zip(ds, ds[1:])):
        if not (en[i] and en[i + 1]):
            continue
        ch = (a[0] != b[0]) + (a[1] != b[1])
        if ch == 2:
            both.append((i, a, b, len(cur)))
        if ch == 1:
            cur.append(b[0])
        else:
            if len(cur) > len(best):
                best = cur
            cur = []
    if len(cur) > len(best):
        best = cur
    return best, both


@cocotb.test()
async def test_su_fast_tbl(dut):
    """31.5a: table mode with the lane pair at one clock a bit. One-bit entries from the symbol
    layer stand-in (sym_tx) and, after them, 8-bit entries of the hart: in the stretch where the
    pair changes one lane at every clock, D carries the bits in order (400 one-bit entries, then
    the bytes LSB first); both lanes never change at one edge."""
    su = Su(dut)
    await su.start()
    rnd = random.Random(3105)
    src = [rnd.randrange(2) for _ in range(420)]
    await setup_tbl(su)
    su.record(True)
    pos = 0
    dut.sl_v.value = 1
    dut.sl_b.value = src[0]
    for _ in range(600):
        await ReadOnly()
        took = int(dut.st_req.value)
        await RisingEdge(dut.clk)
        if took:
            pos += 1
            if pos >= len(src):
                dut.sl_v.value = 0
            else:
                dut.sl_b.value = src[pos]
    su.record(False)
    run1, both1 = ds_check(su.trace, len(src))
    at1, best1 = find_run(run1, src[2:402])
    # hart bytes: sym_tx off, 8-bit entries
    data = [rnd.randrange(256) for _ in range(24)]
    await setup_tbl(su, sym=0)
    await su.w(CTRL, ctrl(en=0, mode=M_TBL, lsb=1))
    await push_bytes(su, data[:2])
    su.record(True)
    await su.w(CTRL, ctrl(en=1, mode=M_TBL, lsb=1))
    await push_bytes(su, data[2:])
    await su.wait_clocks(60)
    su.record(False)
    run2, both2 = ds_check(su.trace, 8 * len(data))
    bits = [b >> k & 1 for b in data for k in range(8)]
    at2, best2 = find_run(run2, bits[1:])
    dut._log.info(f"SU fast tbl: one-bit entries taken {pos}, one-lane-a-clock stretch {len(run1)} (400 bits "
                  f"in it at {at1}, longest {best1}), both lanes at one edge {both1}; bytes: stretch {len(run2)} "
                  f"(bits at {at2}, longest {best2}), both {both2}")
    assert su.pad_ok()
    assert not both1 and not both2, "both lanes of the pair changed at one edge"
    assert at1 is not None, f"one-bit entries not one a clock on the pair (longest {best1})"
    assert at2 is not None, f"8-bit entries not one bit a clock on the pair (longest {best2})"


def first_diff(a, b):
    """Index of the first difference of a and b over their common length (None: a prefix)."""
    return next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)


def in_order(bits, src, skip=4):
    """The decoded bits after the first skip (the frame start: the symbol stand-in shows its first
    bit twice there, also with no rate change, test_dbg run of 11-30) must be one unbroken piece of
    the source, starting within the first skip + 2 source bits: no bit lost or doubled after that.
    Returns the source offset or None."""
    rest = bits[skip:]
    for o in range(0, skip + 3):
        if rest and src[o:o + len(rest)] == rest:
            return o
    return None


def ds_decode(trace):
    """Independent DS decoder (31.5a, Hermes msg_1f7df192f30c): from the pin trace only (D on P0,
    S on P1, driven clocks only), every edge of either line is one bit, its value the D level after
    the edge. Returns (bits, widths): widths[i] = clocks from edge i to edge i + 1."""
    ds = [((bus & 1, bus >> 1 & 1), oe & 3 == 3) for _, bus, oe, _ in trace]
    edges, bits = [], []
    for i in range(1, len(ds)):
        (a, ea), (b, eb) = ds[i - 1], ds[i]
        if ea and eb and a != b:
            edges.append(i)
            bits.append(b[0])
    return bits, [v - u for u, v in zip(edges, edges[1:])]


async def raw_write(dut, reg, val):
    """One owner write in exactly the coming clock (no tick wait): drive, one edge, release."""
    dut.wr.value = 1
    dut.rd.value = 0
    dut.sel.value = reg
    dut.wdata.value = val
    await RisingEdge(dut.clk)
    dut.wr.value = 0


async def rate_run(dut, su, src, plan, gaps=()):
    """Table mode + pair, sym_tx one-bit entries from src, seg1, the frame starting at DIVI 5.
    plan: list of (bits shown before the write, clocks after that bit's start, DIVI value). The
    symbol stand-in always has a bit ready, so the frame never ends. Returns the trace."""
    await setup_tbl(su)
    await su.w(DIVI, 5)
    su.record(True)
    dut.sl_v.value = 1
    dut.sl_b.value = src[0]
    pos, shown, pending, wait = 0, 0, list(plan), None
    took = tb = dtv = 0
    su.paths = []            # per bit start: (bit index, taken by the direct stage)
    for clk_i in range(1200):
        await RisingEdge(dut.clk)
        # supply gaps: (first clock, clocks) with no symbol offered (sl_v 0): the TX FIFO runs empty
        dut.sl_v.value = 0 if any(g0 <= clk_i < g0 + gn for g0, gn in gaps) else 1
        # the values sampled before this edge: a bit taken, a bit started
        if took:
            pos += 1
            dut.sl_b.value = src[pos] if pos < len(src) else 0
        if tb:
            su.paths.append((shown, dtv))
            shown += 1
            if pending and wait is None and shown == pending[0][0]:
                wait = pending[0][1]
        # drive the write for the coming edge (wait 0: the clock of this bit start + ph)
        dut.wr.value = 0
        if wait is not None:
            if wait == 0:
                dut.rd.value, dut.sel.value, dut.wdata.value = 0, DIVI, pending[0][2]
                dut.wr.value = 1
                pending.pop(0)
                wait = None
            else:
                wait -= 1
        await ReadOnly()
        took = int(dut.st_req.value)
        tb = int(dut.dut.t_bit.value)
        dtv = int(dut.dut.dt.value)
    await RisingEdge(dut.clk)
    dut.wr.value = 0
    dut.sl_v.value = 0
    su.record(False)
    return su.trace


@cocotb.test()
async def test_su_fast_rate_up(dut):
    """31.5a (A): a frame that started with seg1 at DIVI 5; DIVI 1 written inside it at clock 0 to
    5 of a bit (5 is the clock of the next bit start). The independent DS decoder must give the
    source bits in order with no bit lost or doubled, the widths 5 before the switch and 1 after
    (the bit in progress keeps its 5 clocks)."""
    su = Su(dut)
    await su.start()
    rnd = random.Random(31501)
    res = []
    for ph in range(6):
        src = [rnd.randrange(2) for _ in range(1600)]
        tr = await rate_run(dut, su, src, [(20, ph, 1)])
        bits, widths = ds_decode(tr)
        at, best = find_run(bits, src[:len(bits)])
        n5 = next((i for i, w in enumerate(widths) if w != 5), len(widths))
        tail = widths[n5:]
        fd = in_order(bits, src)
        # the path that took each bit (Hermes msg_c33a32e35045 2): the old path (dt 0) up to the
        # switch, the direct stage (dt 1) from it on, one change only
        dts = [d for _, d in su.paths]
        sw = dts.index(1) if 1 in dts else None
        path_ok = sw is not None and not any(dts[sw:]) is False and all(dts[sw:]) and not any(dts[:sw])
        ok = fd is not None and len(bits) > 300 and set(widths[:n5]) <= {5} and set(tail[:-1]) <= {1} and path_ok
        res.append((ph, len(bits), n5, sorted(set(widths)), fd, sw, path_ok, ok))
    dut._log.info(f"SU fast rate up (phase, bits decoded, 5-clock bits, widths, source offset of the decoded bits after the start, first bit taken by the direct stage, path ok, ok): {res}")
    assert all(r[-1] for r in res), res


@cocotb.test()
async def test_su_fast_rate_down_up(dut):
    """31.5a (A), back and forth in one frame: DIVI 1 (direct), then DIVI 5 (slow again), then
    DIVI 1 again, the writes at different clocks of a bit. The DS decoder must give the source bits
    in order; the widths must be 5, then 1, then 5, then 1 (each change at a bit start)."""
    su = Su(dut)
    await su.start()
    rnd = random.Random(31502)
    res = []
    for ph in (0, 2, 4):
        src = [rnd.randrange(2) for _ in range(1600)]
        tr = await rate_run(dut, su, src, [(10, ph, 1), (200, 0, 5), (230, (ph + 1) % 5, 1)])
        bits, widths = ds_decode(tr)
        runs = []
        for w in widths[:-1]:
            if runs and runs[-1][0] == w:
                runs[-1][1] += 1
            else:
                runs.append([w, 1])
        pattern = [w for w, _ in runs]
        fd = in_order(bits, src)
        # back to 5 clocks the bits stay on the direct stage (one segment a bit at the new length):
        # one change of path only, old to direct, at the first switch (Hermes msg_c33a32e35045 2;
        # judged on the line widths and on the path, not on dir_f)
        dts = [d for _, d in su.paths]
        sw = dts.index(1) if 1 in dts else None
        path_ok = sw is not None and all(dts[sw:]) and not any(dts[:sw])
        ok = fd is not None and pattern == [5, 1, 5, 1] and path_ok
        res.append((ph, len(bits), runs, fd, sw, path_ok, ok))
    dut._log.info(f"SU fast rate down up (phase, bits, width runs, source offset, first direct bit, path ok, ok): {res}")
    assert all(r[-1] for r in res), res


@cocotb.test()
async def test_su_fast_rate_stuf_blocks(dut):
    """31.5a (A): with transmit stuffing set (STUF), d_cfg stays false, so a DIVI 1 write inside a
    seg1 frame does not switch to direct shifting (dir_f stays 0, the frame stays on the old path);
    the limit is documented (docs/pblock.md, Direct shift)."""
    su = Su(dut)
    await su.start()
    await setup_tbl(su)
    await su.w(DIVI, 5)
    await su.w(STUF, stuf(1, 1, 1, 5))
    dut.sl_v.value = 1
    dut.sl_b.value = 1
    seen_act, n_dt, tbits = 0, 0, 0
    su.record(True)
    for i in range(900):        # after the write a bit of the old path at DIVI 1 lasts 257 clocks
        await RisingEdge(dut.clk)
        if i == 60:
            dut.wr.value, dut.rd.value, dut.sel.value, dut.wdata.value = 1, 0, DIVI, 1
        elif i == 61:
            dut.wr.value = 0
        await ReadOnly()
        seen_act |= int(dut.dut.act.value)
        if i > 61:
            n_dt += int(dut.dut.dt.value)
            tbits += int(dut.dut.t_bit.value)
    await RisingEdge(dut.clk)
    dut.sl_v.value = 0
    su.record(False)
    _, widths = ds_decode(su.trace)
    # post-hoc (Hermes msg_c33a32e35045 2): judged by the path that takes the bits (no bit by the
    # direct stage after the write) and by the line (no one-clock bit), not by dir_f
    dut._log.info(f"SU fast rate stuf blocks: frame active {seen_act}, bits started after the write {tbits}, "
                  f"taken by the direct stage {n_dt}, line widths {sorted(set(widths))}")
    assert seen_act and tbits and n_dt == 0 and 1 not in widths, (tbits, n_dt, sorted(set(widths)))


@cocotb.test()
async def test_su_fast_rate_raw(dut):
    """31.5a (A) with a raw entry (as TAIL): clocked mode, two lanes, the frame starting at DIVI 5
    with seg1: 2 bytes, a raw entry of 2 units (both lanes 1), 2 bytes. DIVI 1 is written while
    the bytes before the raw entry go out (case 'before') or after all pushes (case 'late'). The
    first byte's lane pairs last 5 clocks each, the raw entry stays (2 units), the bytes after it
    are one clock a lane pair, unbroken, and SLNK bit 6 (dmis) stays 0. (Clocked mode: a bit is two
    units, so 10 clocks at DIVI 5; a bit or raw unit in progress at the write keeps its start.)
    The order: the lane pairs of the whole frame, with equal neighbours merged, are those of the
    bytes, the raw entry and the bytes (no pair lost or added)."""
    su = Su(dut)
    await su.start()
    before, after = [0xD7, 0x1B], [0xE4, 0x5A]
    res = []
    for case in ("before", "late"):
        await setup(su, en=0)
        await su.w(DIVI, 5)
        await push_bytes(su, before)
        su.record(True)
        await su.w(CTRL, ctrl(en=1, mode=M_CLK, lanes=L2, lsb=1))
        if case == "before":
            await su.wait_clocks(12)
            await su.w(DIVI, 1)
        await su.w(R_RAW, 0x07)
        await push_bytes(su, after)
        if case == "late":
            await su.w(DIVI, 1)
        await su.wait_clocks(120)
        su.record(False)
        await su.w(LEN, 0x08)
        v = await su.r(SLNK)
        await su.w(LEN, 0x00)
        await su.w(DIVI, 1)
        seq = [bus & 3 for _, bus, _, _ in su.trace]
        slow0 = [symbols(before[:1], 2)[0]] * 10
        a0, _ = find_run(seq, slow0)
        fast = [3, 3] + symbols(after, 2)
        a1, b1 = find_run(seq, fast)
        rl = []
        for x in seq:
            if rl and rl[-1][0] == x:
                rl[-1][1] += 1
            else:
                rl.append([x, 1])
        merged = lambda xs: [x for i, x in enumerate(xs) if i == 0 or xs[i - 1] != x]
        body = [x for x, _ in rl]
        while body and body[-1] == 0:
            body.pop()
        start = next((i for i, (x, n) in enumerate(rl) if x == 0 and n == 1), None)   # the idle clock before the frame
        order_ok = start is not None and merged(body[start + 1:]) == merged(symbols(before, 2) + [3] + symbols(after, 2))
        dut._log.info(f"SU fast rate raw {case}: runs {rl[:24]}")
        res.append((case, a0, a1, b1, v, order_ok))
    dut._log.info(f"SU fast rate raw (case, first lane pair 10 clocks at, raw + bytes after one clock at, longest, SLNK, order): {res}")
    assert all(a0 is not None and a1 is not None and not v & 0x40 and o for _, a0, a1, _, v, o in res), res



@cocotb.test()
async def test_su_fast_clk_raw(dut):
    """Clocked-mode raw entry contract (user decision 2026-12-01: raw entries in clocked mode are
    in the specification). A byte, a raw entry (u units, lane 0 = wdata[0], lane 1 = wdata[1]) and
    a byte, clocked mode, LSB first, for seg1 0 and 1, lanes 1 and 2, u 1 and 3. The expected line
    is built from the definition, not from the RTL: a data bit is two units (docs/pblock.md Clocked
    mode), so 2 N clocks at DIVI N, one clock in a direct frame (seg1 1, DIVI 1); a raw unit is one
    unit with the lanes as pushed (register map sel 31), N clocks, and at DIVI 1 two segments, two
    clocks, with or without seg1 (RAW row definition); the entries follow one another without an
    idle clock. Before the frame every lane in use is released (oe 0) or 0 in every recorded clock;
    then the trace equals that sequence clock for clock, then idle, on the lanes in use (lane 1
    only with two lanes)."""
    su = Su(dut)
    await su.start()
    a_b, b_b = 0xA5, 0x3C                 # first bit 1 on lane 0: the frame start is not idle
    res = []
    for seg1, divi in ((1, 1), (0, 1), (0, 3)):
        for lanes, lc in ((L1, 1), (L2, 2)):
            for u, v in ((1, 2), (3, 1)):
                await setup(su, seg1=seg1, lanes=lanes, en=0)
                await su.w(DIVI, divi)
                await su.w(TXD, a_b)
                await su.w(R_RAW, ((u - 1) << 2) | v)
                su.record(True)
                await su.w(CTRL, ctrl(en=1, mode=M_CLK, lanes=lanes, lsb=1))
                await su.w(TXD, b_b)
                await su.wait_clocks(8 * 2 * divi * 2 + 2 * u * max(divi, 2) + 40)
                su.record(False)
                mask = (1 << lc) - 1
                bit_ck = 1 if seg1 else 2 * divi
                raw_ck = max(divi, 2)              # RAW row definition: at DIVI 1 a raw unit is two segments, 2 clocks
                want = []
                for x in symbols([a_b], lc):
                    want += [x] * bit_ck
                want += [v & mask] * (u * raw_ck)
                for x in symbols([b_b], lc):
                    want += [x] * bit_ck
                seq = [bus & mask for _, bus, _, _ in su.trace]
                at, best = find_run(seq, want)
                pre_ok = at is not None and all(((oe >> j) & 1) == 0 or ((bus >> j) & 1) == 0
                                                for _, bus, oe, _ in su.trace[:at] for j in range(lc))
                ok = at is not None and pre_ok and all(x == 0 for x in seq[at + len(want):])
                dut._log.info(f"SU clk raw seg1 {seg1} DIVI {divi} lanes {lc} u {u}: at {at}, best {best} of {len(want)}, "
                              f"seq {seq[:at + len(want) + 4] if at is not None else seq[:len(want) + 30]}")
                res.append((seg1, divi, lc, u, at, best, len(want), ok))
    await setup(su, seg1=0, lanes=L2)
    dut._log.info(f"SU clk raw (seg1, DIVI, lanes, units, at, matched, want, ok): {res}")
    assert len(res) == 12 and all(r[-1] for r in res), res


@cocotb.test()
async def test_su_fast_raw_unit_meas(dut):
    """Raw unit length at DIVI 1 (RAW row definition: with a unit shorter than two clocks a raw unit
    is two segments, 2 clocks; a one-clock bit is only a data bit of a seg1 direct frame). Same
    netlist, no fraction, no stuffing, clocked mode, one lane, LSB first. Per clock the internal
    t_bit (pe_pblock.v t_bit, a bit starts) and lane 0 as driven (oe and out) are recorded.
    (i) single raw entry, lane 0 = 1, 1 unit and 4 units, pushed before the enable;
    (ii) consecutive raw entries 1, 0, 1, 0 of 1 unit (two pushed before the enable, two after);
    (iii) half-clock units (CLKC bit 1), DIVI 2 (a unit of 2 half clocks, 1 clock): a single raw
    entry of 1 unit, lane 0 = 1; by the RAW row definition two segments of one unit, 2 clocks;
    control: seg1 1, the byte 0x55 (bits 1, 0, 1, ...), one clock a bit.
    Logged per case: first delay (clock of the CTRL enable write to the first clock lane 0 is driven
    1), the t_bit clocks after that write, the lane 0 runs, the steady intervals between t_bit
    pulses inside the entries. Judged: (i) lane 0 high for 2 u clocks, and with 4 units t_bit every
    2 clocks; (ii) runs of 2 clocks, t_bit every 2 clocks; (iii) lane 0 high for 2 clocks; control:
    runs of 1 clock, t_bit every clock. The first delay is measured and logged only, not judged.
    Measured (linux-mini 12-02, log line 'SU raw unit meas'): first delay 2 clocks in every case
    (t_bit 1 clock after the enable write, lane 0 driven 1 clock after t_bit); single raw 1 unit:
    high 2 clocks; single raw 4 units: high 8 clocks, t_bit at 1, 3, 5, 7 (interval 2); raw 1, 0,
    1, 0: runs 2, 2, 2, t_bit interval 2; control: runs 1, t_bit interval 1; (iii) in the log."""
    su = Su(dut)
    await su.start()
    rows = []
    rec = {"on": False}

    async def sample():
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            if rec["on"]:
                oe, out = int(dut.pin_oe.value), int(dut.pin_out.value)
                rows.append((su.clock_now(), int(dut.dut.t_bit.value), (oe & out) & 1))

    cocotb.start_soon(sample())

    def runs(xs):
        rl = []
        for x in xs:
            if rl and rl[-1][0] == x:
                rl[-1][1] += 1
            else:
                rl.append([x, 1])
        return rl

    async def case(name, seg1, pre, post):
        await setup(su, seg1=seg1, lanes=L1, en=0)
        for reg, v in pre:
            await su.w(reg, v)
        rows.clear()
        rec["on"] = True
        await su.w(CTRL, ctrl(en=1, mode=M_CLK, lanes=L1, lsb=1))
        t0 = su.clock_now()
        for reg, v in post:
            await su.w(reg, v)
        await su.wait_clocks(40)
        rec["on"] = False
        lane = [(c, x) for c, _, x in rows if c >= t0]
        first = next((c for c, x in lane if x == 1), None)
        tb = [c - t0 for c, t, _ in rows if t and c >= t0]
        last = max((c for c, x in lane if x == 1), default=None)
        body = [x for c, x in lane if first is not None and first <= c <= last]
        rl = runs(body)
        gaps = [b - a for a, b in zip(tb, tb[1:])]
        r = {"case": name, "first_delay": None if first is None else first - t0, "t_bit": tb,
             "t_bit_gaps": gaps, "runs": rl}
        dut._log.info(f"SU raw unit meas {name}: {r}")
        return r

    raw = lambda u, v: (R_RAW, ((u - 1) << 2) | v)
    r1 = await case("single raw 1 unit", 0, [(DIVI, 1), raw(1, 1)], [])
    r4 = await case("single raw 4 units", 0, [(DIVI, 1), raw(4, 1)], [])
    rc = await case("raw 1,0,1,0 x 1 unit", 0, [(DIVI, 1), raw(1, 1), raw(1, 0)], [raw(1, 1), raw(1, 0)])
    rh = await case("hm DIVI 2 single raw 1 unit", 0, [(CLKC, clkc(didle=0) | 0x02), (DIVI, 2), raw(1, 1)], [])
    rd = await case("control seg1 data 0x55", 1, [(DIVI, 1), (TXD, 0x55)], [])
    await setup(su, seg1=0, lanes=L2)
    ok1 = r1["runs"] == [[1, 2]]
    ok4 = r4["runs"] == [[1, 8]] and r4["t_bit_gaps"][:3] == [2, 2, 2]
    okh = rh["runs"] == [[1, 2]]
    okc = rc["runs"] == [[1, 2], [0, 2], [1, 2]] and len(rc["t_bit"]) >= 4 and \
        rc["t_bit_gaps"][:3] == [2, 2, 2]
    okd = rd["runs"] == [[1, 1], [0, 1]] * 3 + [[1, 1]] and rd["t_bit_gaps"][:7] == [1] * 7
    dut._log.info(f"SU raw unit meas verdict (single 1, single 4, consecutive, hm DIVI 2, control): {ok1, ok4, okc, okh, okd}")
    assert ok1 and ok4 and okc and okh and okd, (r1, r4, rc, rh, rd)


@cocotb.test()
async def test_su_fast_rate_gaps(dut):
    """31.5a (A) with the TX FIFO running empty around the switch (Hermes msg_c33a32e35045 5): the
    symbol supply stops for a few clocks before, at or after the DIVI 1 write (the frame may end
    and a new one start). The DS decoder's bits are the source in order (no bit lost or doubled),
    and the last bits are one clock each."""
    su = Su(dut)
    await su.start()
    rnd = random.Random(31503)
    res = []
    for gap in ((95, 12), (104, 6), (110, 3), (118, 8)):
        src = [rnd.randrange(2) for _ in range(1600)]
        tr = await rate_run(dut, su, src, [(20, 2, 1)], gaps=(gap,))
        bits, widths = ds_decode(tr)
        fd = in_order(bits, src)
        ok = fd is not None and len(bits) > 300 and set(widths[-50:-1]) == {1}
        res.append((gap, len(bits), fd, sorted(set(widths))[:6], ok))
    dut._log.info(f"SU fast rate gaps (supply gap, bits, source offset, widths, ok): {res}")
    assert all(r[-1] for r in res), res


def stuffed_then_direct(bits, k, n, stuff_last):
    """Line model for STUF 'a 0 after n ones' cleared inside a seg1 frame (31.5a, F2 case): bits
    0..k-1 on the old path, two clocks a bit with the stuff bits of the rule; if stuff_last, the
    stuff bit after bit k-1 is still shown (two clocks) before the switch; from bit k on the direct
    stage, one clock a bit, no stuff bit."""
    out, run = [], 0
    for i, b in enumerate(bits[:k]):
        out += [b, b]
        run = run + 1 if b else 0
        if run == n and (i < k - 1 or stuff_last):
            out += [0, 0]
            run = 0
    return out + list(bits[k:])


@cocotb.test()
async def test_su_fast_rate_stuf_off(dut):
    """31.5a: the case found by the su_fast BMC of 8245ef1d (F2 (b), dir_f set with a stuff bit on the line): clocked mode, one
    lane, DIVI 1, seg1, STUF 'a 0 after each 1' on at the frame start (so the frame starts on the
    old path, two clocks a bit, stuffed); STUF 0 is written inside the frame at 8 delays, so the
    direct condition becomes true, also while a stuff bit is on the line. Expected (hand model
    stuffed_then_direct, the switch bit searched): the bits before the switch two clocks with
    their stuff bits, a stuff bit on the line at the switch ends at its two clocks, then every bit
    one clock with no stuff bit; no bit lost or doubled. The runs where dir_f rose with a stuff bit
    on the line (cst 1) are counted: at least one must occur."""
    su = Su(dut)
    await su.start()
    data = [0x55, 0x2A, 0x81, 0xC3, 0x5A, 0x3C, 0x96, 0x69]
    bits = [(b >> k) & 1 for b in data for k in range(8)]
    res, with_stuff = [], 0
    for delay in range(8):
        await setup(su, en=0, lanes=L1)
        await su.w(STUF, stuf(tx=1, rule=1, n=1))
        await push_bytes(su, data[:2])
        su.record(True)
        await su.w(CTRL, ctrl(en=1, mode=M_CLK, lanes=L1, lsb=1))
        await push_bytes(su, data[2:4])
        await su.wait_clocks(delay)
        await su.w(STUF, 0)
        cst_at_rise = None
        for _ in range(4):
            await ReadOnly()
            if cst_at_rise is None and int(dut.dut.dir_f.value) == 0 and int(dut.dut.dir.value) and int(dut.dut.t_bit.value):
                cst_at_rise = int(dut.dut.cst.value)
            await RisingEdge(dut.clk)
        await push_bytes(su, data[4:])
        await su.wait_clocks(60)
        su.record(False)
        await su.w(STUF, 0)
        seq = [bus & 1 for _, bus, _, _ in su.trace]
        found = []
        for k in range(1, len(bits)):
            for sl in (False, True):
                want = stuffed_then_direct(bits, k, 1, sl)
                at, _ = find_run(seq, want)
                if at is not None and (at == 0 or seq[at - 1] == 0) and seq[at + len(want)] == 0:
                    found.append((k, sl))
        with_stuff += bool(found) and any(sl for _, sl in found)
        res.append((delay, found[:3], cst_at_rise))
    dut._log.info(f"SU fast rate stuf off (delay, (switch bit, stuff bit shown at the switch) matching the line, cst at the switch): {res}")
    assert all(f for _, f, _ in res), res
    assert with_stuff >= 1, f"no run switched with a stuff bit on the line: {res}"


# ---------------------------------------------------------------- pair_tx line rule
# Judgement: at every start of a normal (not raw) bit shown on the pair,
# exactly one of the actual pin levels D (P0) and S (P1) changes, and the D values of those bits are
# the source bits in order, none lost or doubled. A raw entry's own start edge is the user's line
# state and is not judged; its lane values must be the raw value. Edges are judged only where both
# lanes are driven before and after.

PATHS = (("direct", 1, 1), ("general", 3, 0))     # (name, DIVI, seg1)


class PairProbe:
    """Per clock, after the edge: pins (D, S, both driven), and from the unit: t_bit (a bit starts
    at the next edge), the kind of the word shown, act, pair_tx. A bit start is the sample after one
    with t_bit 1; its kind and pins are those of the new bit."""

    def __init__(self, dut):
        self.dut, self.on, self.s = dut, False, []
        cocotb.start_soon(self._run())

    async def _run(self):
        d = self.dut
        while True:
            await RisingEdge(d.clk)
            await ReadOnly()
            if self.on:
                out, oe = int(d.pin_out.value), int(d.pin_oe.value)
                u = d.dut
                # ld, ls: the line levels (a lane not driven reads the bus pull-up, 1; with od the
                # unit drives only 0)
                self.s.append(dict(d=out & 1, s=out >> 1 & 1, en=(oe & 3) == 3, tb=int(u.t_bit.value),
                                   ld=(out & 1) if oe & 1 else 1, ls=(out >> 1 & 1) if oe & 2 else 1,
                                   kind=int(u.wkind.value), act=int(u.act.value), pair=int(u.pair_tx.value), cst=int(u.cst.value),
                                   wsw=int(d.wr.value) and int(d.sel.value) in (CTRL, SLNK) and not int(u.stall.value)))

    def start(self):
        self.s, self.on = [], True

    def stop(self):
        self.on = False


def pair_judge(s, frame_start=False, line=False):
    """Bit starts of the probe samples: returns (normal D values, raw lane values, bad edges).
    bad: (sample index, kind, (D, S) before, (D, S) after) where a normal bit start did not change
    exactly one lane. frame_start: also judge the first bit of a frame (from the levels before it).
    line: judge the line levels (ld, ls: open drain, a released lane reads 1) at every bit start."""
    norm, raws, bad = [], [], []
    for i in range(1, len(s)):
        if not s[i - 1]["tb"]:
            continue
        a, b = s[i - 1], s[i]
        if line:
            a = dict(a, d=a["ld"], s=a["ls"], en=True)
            b = dict(b, d=b["ld"], s=b["ls"], en=True)
        if b["kind"] == 3:
            raws.append((b["d"], b["s"]))
            continue
        if not a["pair"]:          # the bit was computed in the clock before its start: pair_tx then
            continue
        norm.append(b["d"])
        if (a["act"] or frame_start) and a["en"] and b["en"]:
            ch = (a["d"] != b["d"]) + (a["s"] != b["s"])
            if ch != 1:
                bad.append((i, b["kind"], (a["d"], a["s"]), (b["d"], b["s"])))
    return norm, raws, bad


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_su_fast_pair_raw_exit(dut):
    """A raw entry on the pair, then data (at DIVI 1 a raw entry in table mode
    has two segments and W = 0 is 256 units, docs/pblock.md, so the window is 1200 clocks): for each path (direct: DIVI 1 + seg1;
    general: DIVI 3, seg1 0), each raw lane value 00, 01, 10, 11 and each first data bit 0 and 1
    after it, a byte, the raw entry and a byte in one frame; and two raw entries in a row (3 and 2
    units) before the byte. Each case push-pull and open drain (CTRL od: judged on the line levels,
    a released lane reads the pull-up). Expected: the raw units show their lane values; every normal bit start,
    also the first after the raw entry, changes exactly one of D and S; the D values are the bytes'
    bits in order (LSB first)."""
    su = Su(dut)
    await su.start()
    pr = PairProbe(dut)
    res, fails = [], []
    cases = [(p, (rl,), b, od) for od in (0, 1) for p in PATHS for rl in range(4) for b in (0, 1)]
    cases += [(p, ("x2",), b, od) for od in (0, 1) for p in PATHS for b in (0, 1)]
    for (name, dv, s1), rl, b, od in cases:
        # two raw entries in a row: 3 and 2 units on the general path; 1 unit each on the direct
        # path, where a raw entry lasts 257 clocks (DIVI 1, table mode, W = 0 of the old meaning)
        x2 = [(2 << 2) | 1, (1 << 2) | 2] if dv != 1 else [1, 2]
        raws = x2 if rl == ("x2",) else [rl[0]]
        before, after = 0xA5, 0x5A | b if b else 0x5A & 0xFE
        await setup_tbl(su, seg1=s1, sym=0)
        await su.w(CTRL, ctrl(en=0, mode=M_TBL, lsb=1, od=od))
        await su.w(DIVI, dv)
        # the TX FIFO holds two entries: the byte and the first raw entry go in before the start,
        # the rest while the frame runs (as raw_frame)
        await su.w(TXD, before)
        await su.w(R_RAW, raws[0])
        pr.start()
        await su.w(CTRL, ctrl(en=1, mode=M_TBL, lsb=1, od=od))
        for r in raws[1:]:
            await su.w(R_RAW, r)
        await su.w(TXD, after)
        await su.wait_clocks(1200)
        pr.stop()
        norm, rv, bad = pair_judge(pr.s, line=bool(od))
        rlen = sum(1 for x in pr.s if x["kind"] == 3 and x["act"])   # clocks a raw entry was shown
        want = [before >> k & 1 for k in range(8)] + [after >> k & 1 for k in range(8)]
        rwant = [(r & 1, r >> 1 & 1) for r in raws]
        rgot = [v for k, v in enumerate(rv) if k == 0 or v != rv[k - 1]]
        ok = not bad and norm == want and rgot == rwant
        res.append((name + ("/od" if od else ""), rl[0], b, "ok" if ok else "BAD", bad[:2], norm == want or (len(norm), first_diff(norm, want), norm[:20]), rgot, rlen))
        if not ok:
            if not fails:
                dut._log.info(f"SU pair raw exit first failing case {res[-1][:3]}: samples (d, s, en, tb, kind, act, pair): "
                              f"{[(x['d'], x['s'], int(x['en']), x['tb'], x['kind'], x['act'], x['pair']) for x in pr.s[:90]]}")
            fails.append(res[-1])
    dut._log.info(f"SU pair raw exit (path, raw lanes, next bit, verdict, bad edges, bits in order, raw values, raw clocks): {res}")
    assert not fails, f"pair_tx line rule broken after a raw entry: {fails}"


async def pair_enable_run(su, pr, dv, s1, how, b, between, ph=0):
    """pair_tx turned on by SLNK (how 'slnk', or 'slnk_diff' from a differential table line, the
    form with a differential line before) or by entering table mode (how 'mode'), with the DS
    table settings, then bytes whose first bit is b. between: the switch is made while no frame
    runs (else inside a running frame: the frame starts before it in clocked mode, one lane, for
    'mode' (the bits stay one a unit, so their order is kept), or in table mode without pair_tx
    for 'slnk'). Returns the probe samples and the bytes."""
    data = [0x3C | b, 0xA5, 0x69] if b else [0x3C, 0xA5, 0x69]
    await su.clear()
    await su.w(PINS, 0x00)
    await su.w(PIN2, 0x00)
    await su.w(CLKC, clkc(didle=0))
    await su.w(DIVI, dv)
    for r, v in ((W00, 1), (W10, 1), (W01, 0), (W11, 0), (LVL, 0xDC)):
        await su.w(r, v)
    slnk_on = (s1 << 5) | 0x04
    mode_way = how in ("mode", "mode_same")
    await su.w(LEN, 0x08)
    await su.w(SLNK, slnk_on if mode_way else (s1 << 5))
    await su.w(LEN, 0x00)
    first = {"mode": ctrl(en=1, mode=M_CLK, lanes=L1, lsb=1), "slnk": ctrl(en=1, mode=M_TBL, lsb=1),
             "slnk_diff": ctrl(en=1, mode=M_TBL, lanes=L2, lsb=1)}["mode" if mode_way else how]   # slnk_diff: table differential before (E)
    await su.w(CTRL, first)
    pr.start()
    if not between:
        await push_bytes(su, [0x96, 0x0F])      # a frame runs before the switch
        await su.wait_clocks(3 * dv + ph)        # ph: the write's phase in the bit (also its first clock)
    elif ph == "end":
        await push_bytes(su, [0x96])
        u, was = su.dut.dut, False             # the write in the first hart slot after the frame ends
        while not (was and not int(u.act.value)):
            was = was or bool(int(u.act.value))
            await RisingEdge(su.dut.clk)
    else:
        await push_bytes(su, [0x96])
        await su.wait_clocks(40 * dv + 20)       # that frame ends: pins hold between frames
    if how == "mode":
        await su.w(CTRL, ctrl(en=1, mode=M_TBL, lsb=1))
    elif how == "mode_same":
        await su.w(CTRL, first)                  # control: the old value written back
    else:
        await su.w(LEN, 0x08)
        await su.w(SLNK, slnk_on)
        await su.w(LEN, 0x00)
    if between:
        await su.wait_clocks(10)
    await push_bytes(su, data)
    await su.wait_clocks(40 * dv + 60)
    pr.stop()
    return pr.s, data


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_su_fast_pair_enable(dut):
    """pair_tx turned on by a SLNK write (the frame starts from the held levels) or by a CTRL write
    into table mode with pair_tx set: for both ways, the switch inside a frame or between frames
    (also in the first hart slot after a frame ends), both paths and a first data bit 0 or 1: every
    bit start on the pair, also the first one after pair_tx turned on and a frame's first bit from
    the levels held before it, changes exactly one of D and S. The D values after pair_tx is on
    must be a piece of the source bits in order. A CTRL write into table mode inside a running
    frame is not taken (CTRL mode refusal): judged there is CTRL read back unchanged, FLAG.late 1
    and the pins, OE, kind and act of the run equal to a control run that writes the old CTRL
    value back in the same clock."""
    su = Su(dut)
    await su.start()
    pr = PairProbe(dut)
    res, fails = [], []
    for name, dv, s1 in PATHS:
        for how in ("slnk", "slnk_diff", "mode"):
            for between, ph in ((True, 0), (True, "end"), (False, 0), (False, 1), (False, 2)):
                for b in (0, 1):
                    s, data = await pair_enable_run(su, pr, dv, s1, how, b, between, ph)
                    if how == "mode" and not between:
                        rb, fl = await su.r(CTRL), await su.r(FLAG)
                        c, _ = await pair_enable_run(su, pr, dv, s1, "mode_same", b, between, ph)
                        flc = await su.r(FLAG)
                        tr = [(x["d"], x["s"], x["en"], x["kind"], x["act"]) for x in s]
                        trc = [(x["d"], x["s"], x["en"], x["kind"], x["act"]) for x in c]
                        same_clk = any(x["wsw"] and x["tb"] for x in s)
                        ok = rb == ctrl(en=1, mode=M_CLK, lanes=L1, lsb=1) and fl & LATE and not flc & LATE and tr == trc
                        res.append((name, how, f"in frame +{ph}", b, "refused ok" if ok else "BAD", f"{rb:02x}", f"{fl:02x}", tr == trc, "same clock" if same_clk else ""))
                        if not ok:
                            fails.append(res[-1])
                        continue
                    norm, _, bad = pair_judge(s, frame_start=True)
                    bits = [x >> k & 1 for x in data for k in range(8)]
                    src = [x >> k & 1 for x in ([0x96, 0x0F] if not between else []) for k in range(8)] + bits
                    tail_ok = len(norm) >= len(bits) and norm[-len(bits):] == bits
                    at, _ = find_run(src, norm)
                    ok = not bad and tail_ok and at is not None
                    same_clk = any(x["wsw"] and x["tb"] for x in s)   # the switching write in a bit-start clock
                    res.append((name, how, (f"between {ph}" if ph else "between") if between else f"in frame +{ph}", b, "ok" if ok else "BAD", bad[:2], tail_ok, at, "same clock" if same_clk else ""))
                    if not ok:
                        fails.append(res[-1])
    dut._log.info(f"SU pair enable (path, way, when, first bit, verdict, bad edges, last bytes in order, run at, write in a bit-start clock): {res}")
    assert any(r[8] for r in res if r[1] == "mode"), "no mode write fell in a bit-start clock"
    assert not fails, f"pair_tx line rule broken where pair_tx is turned on: {fails}"


# A BMC trace of formal/pe_su_fast_props.sv F5 (a raw entry on the pair, then data), replayed clock
# for clock on the hart port (wr, rd, sel, wdata, clear, sl_v, sl_b per step from 1, after the
# reset), with the pin_out/pin_oe values of the trace from step 1 and the step of the judged edge.
REPLAY = {
    "B": ([(1, 0, 4, 3, 0, 0, 0), (1, 0, 13, 12, 0, 0, 0), (1, 0, 31, 1, 0, 0, 0), (1, 0, 10, 1, 0, 0, 0), (1, 0, 0, 176, 0, 0, 0), (1, 0, 27, 45, 0, 0, 0), (0, 0, 27, 88, 0, 1, 0), (1, 1, 12, 220, 0, 0, 0), (1, 1, 8, 1, 0, 1, 1), (0, 0, 1, 176, 0, 0, 1), (0, 0, 31, 33, 0, 1, 0), (1, 0, 4, 32, 0, 0, 0), (1, 0, 27, 1, 0, 0, 0)],
          [(0, 0), (0, 0), (0, 0), (0, 0), (0, 0), (0, 0), (2, 1), (0, 3), (1, 3), (1, 3), (1, 3), (2, 3), (2, 3), (2, 3)]),
}
REPLAY_FAIL = {"B": 12}   # BMC step after the judged edge


@cocotb.test(timeout_time=1, timeout_unit="ms")
async def test_su_fast_pair_replay(dut):
    """The BMC trace B replayed with the same settings in the same clocks. Reported: whether the
    pins follow the trace up to the step before the judged edge. Judged: at that edge one of lanes
    0 (D) and 1 (S) changes, not both (both driven)."""
    su = Su(dut)
    res, bad = [], []
    await su.start()
    for name, (ins, pins) in REPLAY.items():
        if name != "B":
            dut.rst_n.value = 0
            for _ in range(3):
                await RisingEdge(dut.clk)
            dut.rst_n.value = 1
            for _ in range(2):
                await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        got = []
        for wr, rd, sel, wd, cl, slv, slb in ins:
            dut.wr.value, dut.rd.value, dut.sel.value, dut.wdata.value = wr, rd, sel, wd
            dut.clear.value, dut.sl_v.value, dut.sl_b.value = cl, slv, slb
            await RisingEdge(dut.clk)
            await ReadOnly()
            got.append((int(dut.pin_out.value) & 0xFF, int(dut.pin_oe.value) & 0xFF))
            await FallingEdge(dut.clk)
        dut.wr.value, dut.rd.value, dut.clear.value, dut.sl_v.value = 0, 0, 0, 0
        # got[i] is the state after the edge that took input step i + 1: BMC step i + 2 = pins[i + 1]
        pins = pins[1:]
        f = REPLAY_FAIL[name] - 2                 # index of the failing step in got and pins
        same = got[:f] == pins[:f]
        (a, ea), (b, eb) = got[f - 1], got[f]
        both = (ea & 3 == 3) and (eb & 3 == 3) and (a ^ b) & 3 == 3
        res.append((name, "trace followed" if same else f"trace differs at {first_diff(got, pins)}", got[f - 1:f + 1], "BOTH" if both else "one"))
        dut._log.info(f"SU pair replay {name}: got {got}, BMC {pins}")
        # the pins may differ from the trace before the edge (the trace's own lane S moves are not
        # bits): judged is the edge only
        if both:
            bad.append(res[-1])
    dut._log.info(f"SU pair replay (trace, replay vs BMC trace up to the edge, pins (out, oe) at the edge, lanes moved): {res}")
    assert not bad, bad


@cocotb.test(timeout_time=1, timeout_unit="ms")
async def test_su_fast_pair_od(dut):
    """pair_tx with open drain (CTRL od: a lane is driven low or released to the bus pull-up), the
    DS table settings, two bytes in one frame, DIVI 3 and DIVI 1 + seg1. Judged on the bus line
    levels only (the pull-up where released): the first 16 edges of D or S are one lane each, one
    bit time apart, and D after each edge is the bytes' bits (LSB first). With od the output
    register of a driven lane is 0, so the level of lane S must come from the line, not from
    pin_out."""
    su = Su(dut)
    await su.start()
    res, fails = [], []
    data = [0xA5, 0x3C]
    bits = [x >> k & 1 for x in data for k in range(8)]
    for name, dv, s1 in PATHS:
        await setup_tbl(su, seg1=s1, sym=0)
        await su.w(CTRL, ctrl(en=0, mode=M_TBL, lsb=1, od=1))
        await su.w(DIVI, dv)
        await su.w(TXD, data[0])
        await su.w(TXD, data[1])
        su.record(True)
        await su.w(CTRL, ctrl(en=1, mode=M_TBL, lsb=1, od=1))
        await su.wait_clocks(30 * dv + 30)
        su.record(False)
        line = [(bus & 1, bus >> 1 & 1) for _, bus, _, _ in su.trace]
        edges = [(i, line[i]) for i in range(1, len(line)) if line[i] != line[i - 1]]
        first = edges[:16]
        both = [i for i, _ in first if line[i][0] != line[i - 1][0] and line[i][1] != line[i - 1][1]]
        gaps = sorted({b[0] - a[0] for a, b in zip(first, first[1:])})
        dvals = [v[0] for _, v in first]
        ok = len(first) == 16 and not both and gaps == [dv] and dvals == bits
        res.append((name, "ok" if ok else "BAD", len(edges), gaps, both[:3], dvals == bits))
        if not ok:
            fails.append(res[-1])
    dut._log.info(f"SU pair od (path, verdict, line edges, gaps of the first 16, both-lane edges, D = bits): {res}")
    assert not fails, f"open-drain pair line broken: {fails}"


@cocotb.test(timeout_time=1, timeout_unit="ms")
async def test_su_fast_pair_oe_start(dut):
    """The clocks where the pair's lanes start to be driven (the unit off, then on with the DS
    table settings and a byte waiting; push-pull and od; first bit 0 and 1; DIVI 3). Logged per
    clock from the enabling write: (pin_oe, pin_out, bus line) of lanes 0 and 1. Judged (docs/pblock.md
    pair_tx, start contract): push-pull: both enables come on together with outputs 0 one clock
    before the first bit (the line goes from the pull-up 1, 1 to 0, 0), and the first bit then
    changes exactly one lane of 0, 0; od: no lane is driven before the first bit (the line stays
    at the pull-up 1, 1) and the first bit changes exactly one lane of 1, 1. In both, D after the
    first bit is the byte's bit 0, and the pad rule holds."""
    su = Su(dut)
    await su.start()
    res, fails = [], []
    for od in (0, 1):
        for b in (0, 1):
            byte = 0x5A | b if b else 0x5A & 0xFE
            await setup_tbl(su, seg1=0, sym=0)
            await su.w(CTRL, ctrl(en=0, mode=M_TBL, lsb=1, od=od))
            await su.w(DIVI, 3)
            await su.wait_clocks(6)
            await su.w(TXD, byte)
            su.record(True)
            await su.w(CTRL, ctrl(en=1, mode=M_TBL, lsb=1, od=od))
            await su.wait_clocks(20)
            su.record(False)
            seq = [(oe & 3, out & 3, bus & 3) for _, bus, oe, out in su.trace]
            lines = [l for _, _, l in seq]
            on = next((i for i, (oe, _, _) in enumerate(seq) if oe), None)
            ok = on is not None and on > 0 and lines[on - 1] == 3
            if ok and not od:
                ok = seq[on] == (3, 0, 0)
                ref = on
            else:
                ref = on - 1 if ok else None
            fb = next((i for i in range(ref + 1, len(lines)) if lines[i] != lines[ref]), None) if ok else None
            ok = ok and fb is not None and bin(lines[fb] ^ lines[ref]).count("1") == 1 and (lines[fb] & 1) == (byte & 1)
            ok = ok and su.pad_ok()
            res.append(("od" if od else "pp", b, "ok" if ok else "BAD", on, fb, seq[:(fb or 0) + 2]))
            if not ok:
                fails.append(res[-1])
    dut._log.info(f"SU pair oe start (drive, first bit, verdict, first enable clock, first bit clock, (oe, out, line) per clock): {res}")
    assert not fails, f"start of the pair: {fails}"


def ds_model(start, segs):
    """Expected line states of a DS pair, compressed (no repeats): from start (D, S), each bit b
    sets D = b and toggles S when D keeps its level; a ('raw', (d, s)) item puts that state."""
    st, out = start, [start]
    for x in segs:
        if isinstance(x, tuple):
            st = x[1]
        else:
            st = (x, st[1] ^ (st[0] == x))
        if st != out[-1]:
            out.append(st)
    return out


@cocotb.test(timeout_time=4, timeout_unit="ms")
async def test_su_fast_pair_hm(dut):
    """pair_tx with and without half-clock units (CLKC hm: DIVI 5 and 7 are units of 5 or 7 half
    clocks, so bit boundaries fall on rising and falling edges; DIVI 6 even), open drain and
    push-pull, data only (two bytes) and data with a raw entry between them (lane values 01 and
    11). With od and hm the od level must come from the enables the pad takes: a falling-edge
    boundary changes pin_oe only at the next rising edge. Judged on the line sampled at
    rising edges (od: the bus with the pull-ups from the enabling write; push-pull: the bus from
    the clock both lanes are driven), compressed to its changes: equal to the DS model from the
    start state (push-pull 0, 0; od 1, 1), the raw entry putting its lane values."""
    su = Su(dut)
    await su.start()
    res, fails = [], []
    data = [0xA5, 0x3C]
    bits = [[x >> k & 1 for k in range(8)] for x in data]
    for od in (1, 0):
        for hm in (1, 0):
            for dv in (5, 6, 7):
                for raw in (None, 0x01, 0x03):
                    await setup_tbl(su, seg1=0, sym=0)
                    await su.w(CTRL, ctrl(en=0, mode=M_TBL, lsb=1, od=od))
                    await su.w(CLKC, clkc(didle=0) | (0x02 if hm else 0))
                    await su.w(DIVI, dv)
                    await su.w(TXD, data[0])
                    if raw is not None:
                        await su.w(R_RAW, raw)
                    su.record(True)
                    await su.w(CTRL, ctrl(en=1, mode=M_TBL, lsb=1, od=od))
                    await su.w(TXD, data[1])
                    await su.wait_clocks(30 * dv + 60)
                    su.record(False)
                    if od:
                        line = [(bus & 1, bus >> 1 & 1) for _, bus, _, _ in su.trace]
                        start = (1, 1)
                    else:
                        drv = [i for i, (_, _, oe, _) in enumerate(su.trace) if oe & 3 == 3]
                        s0 = drv[0] if drv else len(su.trace)
                        line = [(bus & 1, bus >> 1 & 1) for _, bus, oe, _ in su.trace[s0:] if oe & 3 == 3]
                        start = (0, 0)
                    got = [s for k, s in enumerate(line) if k == 0 or s != line[k - 1]]
                    segs = bits[0] + ([("raw", (raw & 1, raw >> 1 & 1))] if raw is not None else []) + bits[1]
                    want = ds_model(start, segs)
                    ok = got == want
                    res.append(("od" if od else "pp", "hm" if hm else "-", dv, raw, "ok" if ok else "BAD",
                                None if ok else (first_diff(got, want), len(got), len(want))))
                    if not ok:
                        fails.append(res[-1])
                    await su.w(CLKC, clkc(didle=0))
    dut._log.info(f"SU pair hm (drive, half-clock units, DIVI, raw entry, verdict, (first difference, states seen, states expected)): {res}")
    assert not fails, f"pair line broken: {fails}"


@cocotb.test(timeout_time=4, timeout_unit="ms")
async def test_su_fast_pair_rxw(dut):
    """A receive-only entry (RXW, one 8-bit word, lanes released) between two bytes in one pair
    frame, DS table settings, open drain and push-pull, with and without half-clock units (DIVI 5,
    6), also with a 2-unit raw entry before the RXW entry. Judged on the bus (the pull-ups where released): during the RXW bits
    both lanes of the pair are released, and the line, compressed to its changes, is the DS model:
    byte 0, the released 1, 1 of the RXW word, then byte 1 from 1, 1 (push-pull starts with the
    enable clock 0, 0). Also logged, not judged: clocks of the frame where the word shown does not
    drive (wdrv 0) but its kind reads otherwise than RXO (wkind != 2), the kind label of the RXW
    word's later bits."""
    su = Su(dut)
    await su.start()
    res, fails = [], []
    data = [0xA5, 0x3C]
    bits = [[x >> k & 1 for k in range(8)] for x in data]
    for od in (1, 0):
        for hm in (1, 0):
            for dv, praw in ((5, None), (6, None), (5, 0x05), (6, 0x05)):
                await setup_tbl(su, seg1=0, sym=0)
                await su.w(CTRL, ctrl(en=0, mode=M_TBL, lsb=1, od=od))
                await su.w(CLKC, clkc(didle=0) | (0x02 if hm else 0))
                await su.w(DIVI, dv)
                await su.w(TXD, data[0])
                if praw is None:
                    await su.w(RXW, 0)
                else:
                    await su.w(R_RAW, praw)        # a raw entry of 2 units (lanes 1, 0) before the RXW
                rel, lab = [], []

                async def watch():
                    u = dut.dut
                    while True:
                        await RisingEdge(dut.clk)
                        await ReadOnly()
                        if int(u.act.value) and not int(u.wdrv.value):
                            rel.append(int(dut.pin_oe.value) & 3)
                            if int(u.wkind.value) != 2:
                                lab.append(int(u.wkind.value))
                wt = cocotb.start_soon(watch())
                su.record(True)
                await su.w(CTRL, ctrl(en=1, mode=M_TBL, lsb=1, od=od))
                if praw is not None:
                    await su.w(RXW, 0)
                await su.w(TXD, data[1])
                await su.wait_clocks(40 * dv + 80)
                su.record(False)
                wt.cancel()
                line = [(bus & 1, bus >> 1 & 1) for _, bus, _, _ in su.trace]
                got = [s for k, s in enumerate(line) if k == 0 or s != line[k - 1]]
                pre = [] if od else [("raw", (0, 0))]
                mid = ([("raw", (praw & 1, praw >> 1 & 1))] if praw is not None else []) + [("raw", (1, 1))]
                want = ds_model((1, 1), pre + bits[0] + mid + bits[1])
                released = bool(rel) and all(x == 0 for x in rel[2:])   # the first clocks: the pad rule's staging
                ok = got == want and released
                res.append(("od" if od else "pp", "hm" if hm else "-", dv, "raw2" if praw else "", "ok" if ok else "BAD",
                            None if got == want else (first_diff(got, want), got[:6], want[:6]),
                            "released" if released else f"oe {sorted(set(rel))}", f"wdrv 0 clocks {len(rel)}, kind not RXO {len(lab)} {sorted(set(lab))}"))
                if not ok:
                    fails.append(res[-1])
                await su.w(CLKC, clkc(didle=0))
    dut._log.info(f"SU pair rxw (drive, half-clock units, DIVI, verdict, line diff, lanes in the RXW bits, kind label): {res}")
    assert not fails, f"pair line around an RXW entry broken: {fails}"


# ---------------------------------------------------------------- CTRL mode switch inside a frame
# A CTRL write that switches the mode between clocked, table and device while a frame runs is not
# taken and sets FLAG.late.
LATE = 0x10   # FLAG bit 4


def ctrl_refused(st, old, new):
    """The refusal rule, in one place: the unit on, and a word loaded that
    does not end in this clock, or a bit starting in this clock; the mode bits change between
    clocked, table and device (en 1, mode not 3); not device -> master. st: the probe sample of
    the write's clock."""
    mo, mn = old >> 5 & 3, new >> 5 & 3
    return bool(st["on"] and ((st["act"] and not st["tend"]) or st["tb"]) and mn != mo
                and new >> 7 & 1 and mn != 3 and mo != M_EXT)


class CtrlProbe:
    """Per clock, after the edge (the values in force until the next edge): pins, OE, the kind
    shown, act, t_bit, t_end, on, mode, and the CTRL write presented in this clock."""

    def __init__(self, dut):
        self.dut, self.on, self.s = dut, False, []
        try:
            self.rej = dut.dut.ctrl_rej          # absent before the 4f CTRL commit (RED run)
        except AttributeError:
            self.rej = None
        cocotb.start_soon(self._run())

    async def _run(self):
        d = self.dut
        while True:
            await RisingEdge(d.clk)
            await ReadOnly()
            if self.on:
                u = d.dut
                wc = int(d.wr.value) and int(d.sel.value) == CTRL and not int(u.stall.value)
                self.s.append(dict(out=int(d.pin_out.value), oe=int(d.pin_oe.value), kind=int(u.wkind.value),
                                   act=int(u.act.value), tb=int(u.t_bit.value), tend=int(u.t_end.value),
                                   on=int(u.on.value), mode=int(u.ctrl.value) >> 5 & 3, clear=int(d.clear.value),
                                   wc=wc, wd=int(d.wdata.value) if wc else None,
                                   rej=int(self.rej.value) if self.rej is not None else -1, cfg=int(d.cfg_we.value)))

    def start(self):
        self.s, self.on = [], True

    def stop(self):
        self.on = False


def trace_of(s):
    """What the line and the engine show, per clock: pins, OE, kind, act."""
    return [(x["out"], x["oe"], x["kind"], x["act"]) for x in s]


def clock_class(st):
    """The write clock: start (a frame's first bit starts), end (the word ends, no bit starts),
    end+bit (both), in (inside a word), idle."""
    if st["tend"] and st["tb"]:
        return "end+bit"
    if st["tb"] and not st["act"]:
        return "start"
    if st["tend"] and st["act"]:
        return "end"
    if st["act"] or st["tb"]:
        return "in"
    return "idle"


async def ctrl_cfg(su, dv, first):
    await su.clear()
    await su.w(PINS, 0x00)
    await su.w(PIN2, 0x00)
    await su.w(CLKC, clkc(didle=0))
    await su.w(DIVI, dv)
    for r, v in ((W00, 1), (W10, 1), (W01, 0), (W11, 0), (LVL, 0xDC)):
        await su.w(r, v)
    await su.w(CTRL, first)


async def ctrl_write_run(su, pr, dv, first, second, wait, data=(0x96, 0x0F, 0x5A)):
    """A frame of data in mode first; the CTRL write of second wait clocks after the last push.
    Returns the probe samples, the write's sample, CTRL and FLAG read back after the frame."""
    await ctrl_cfg(su, dv, first)
    pr.start()
    await push_bytes(su, list(data))
    await su.wait_clocks(wait)
    await su.w(CTRL, second)
    await su.wait_clocks(len(data) * 8 * 2 * dv + 40)
    pr.stop()
    ws = [x for x in pr.s if x["wc"] and x["wd"] == second]
    rb, fl = await su.r(CTRL), await su.r(FLAG)
    return pr.s, ws[-1] if ws else None, rb, fl


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_su_fast_ctrl_mode_refuse(dut):
    """A CTRL write inside a running frame (a word loaded): a mode switch between clocked, table
    and device, also with other bits, is not taken (CTRL reads the old value), sets FLAG.late,
    and the frame on the pins (pins, OE, kind, act per clock) is that of a control run whose
    write puts the same value back. The same mode with another frame bit, mode 3 and en 0 are
    taken and leave FLAG.late 0."""
    su = Su(dut)
    await su.start()
    pr = CtrlProbe(dut)
    clk1, tbl1 = ctrl(en=1, mode=M_CLK, lsb=1), ctrl(en=1, mode=M_TBL, lsb=1)
    cases = (("clocked -> table", clk1, tbl1, False),
             ("clocked -> device", clk1, ctrl(en=1, mode=M_EXT, lsb=1), False),
             ("table -> clocked", tbl1, clk1, False),
             ("table -> device", tbl1, ctrl(en=1, mode=M_EXT, lsb=1), False),
             ("clocked -> table, two lanes", clk1, ctrl(en=1, mode=M_TBL, lanes=L2, lsb=1), False),
             ("clocked, frame bit", clk1, ctrl(en=1, mode=M_CLK, lsb=1, frame=1), True),
             ("clocked -> off (mode 3)", clk1, ctrl(en=1, mode=3, lsb=1), True),
             ("clocked, en 0", clk1, ctrl(en=0, mode=M_TBL, lsb=1), True))
    res, fails = [], []
    for dv in (1, 3):
        for name, first, second, taken in cases:
            s, ws, rb, fl = await ctrl_write_run(su, pr, dv, first, second, 6 * dv)
            sc, wsc, rbc, flc = await ctrl_write_run(su, pr, dv, first, first, 6 * dv)
            inside = ws is not None and ws["act"] and not ws["tend"]
            if taken:
                ok = inside and rb == second and not fl & LATE
            else:
                ok = inside and rb == first and fl & LATE and trace_of(s) == trace_of(sc) and not flc & LATE
            res.append((dv, name, "taken" if taken else "refused", "ok" if ok else "BAD", inside,
                        f"{rb:02x}", f"{fl:02x}", trace_of(s) == trace_of(sc)))
            if not ok:
                fails.append(res[-1])
    dut._log.info(f"SU CTRL mode refuse (DIVI, case, expected, verdict, write inside a word, CTRL read, FLAG read, trace = control): {res}")
    assert not fails, fails


@cocotb.test(timeout_time=40, timeout_unit="ms")
async def test_su_fast_ctrl_mode_boundary(dut):
    """The clocks around a frame's start and end. A clocked -> table write
    is moved over every clock from the push to after the frame's end (hart writes land on even
    clocks; DIVI 1, 2, 3 and one or two bytes move the frame's clocks under them), and one byte
    more is pushed in the next hart slot after it. Judged at each write, separately:
    (1) taken or refused as ctrl_refused says (CTRL read, FLAG.late, the RTL's ctrl_rej);
    (2) the old frame is kept: with the write refused the whole run (pins, OE, kind, act per
    clock) equals a control run that writes the old value back; with it taken, the run up to the
    clock after the write does;
    (3) no frame mixes modes: every bit start decided up to the write's clock is clocked, and
    after a taken write every bit start, from the first real start of the next frame, is table.
    A frame cannot start in the clock after the write through the hart port: the next byte is a
    hart write too, and a write in the clock before blocks a start (pe_pblock.v start_c `!wr_q`,
    wr_q <= wr_ok); the logged distance from a taken end-clock write to the next bit start is
    the earliest the port allows.
    Covered: a write in a frame's start clock (refused) and in its end clock (taken). A clock
    with t_end and t_bit is reported if it occurs; it is counted as a contract case only where it
    occurs without forcing."""
    su = Su(dut)
    await su.start()
    pr = CtrlProbe(dut)
    clk1, tbl1 = ctrl(en=1, mode=M_CLK, lsb=1), ctrl(en=1, mode=M_TBL, lsb=1)
    res, fails, seen = [], [], {}

    async def run(dv, data, k, second):
        await ctrl_cfg(su, dv, clk1)
        pr.start()
        await push_bytes(su, list(data))
        await su.wait_clocks(k)
        await su.w(CTRL, second)
        await push_bytes(su, [0x69])            # the next byte in the next hart slot
        await su.wait_clocks((len(data) + 1) * 8 * 2 * dv + 30)
        pr.stop()
        return pr.s, await su.r(CTRL), await su.r(FLAG)

    for dv in (1, 2, 3):
        for data in ((0xA5,), (0xA5, 0x3C)):
            for k in range(0, len(data) * 8 * 2 * dv + 12):
                s, rb, fl = await run(dv, data, k, tbl1)
                c, _, _ = await run(dv, data, k, clk1)
                wi = next(i for i, x in enumerate(s) if x["wc"])
                st = s[wi]
                cl = clock_class(st)
                rej = ctrl_refused(st, clk1, tbl1)
                ok1 = (rb == (clk1 if rej else tbl1)) and bool(fl & LATE) == rej and bool(st["rej"]) == rej
                ok2 = trace_of(s) == trace_of(c) if rej else trace_of(s[:wi + 2]) == trace_of(c[:wi + 2])
                starts = [(i, x["mode"]) for i, x in enumerate(s) if x["tb"]]
                ok3 = all(m == M_CLK for i, m in starts if i <= wi or rej) and \
                    all(m == M_TBL for i, m in starts if i > wi and not rej)
                gap = next((i - wi for i, m in starts if i > wi), None) if not rej else None
                if cl in ("start", "end", "end+bit"):
                    seen.setdefault(cl, []).append((dv, len(data), k, "refused" if rej else "taken", gap))
                res.append((dv, len(data), k, cl, "refused" if rej else "taken", ok1, ok2, ok3, gap))
                if not (ok1 and ok2 and ok3):
                    fails.append(res[-1])
    dut._log.info(f"SU CTRL mode boundary clocks seen (class: DIVI, bytes, k, result, clocks to the next bit start): {seen}")
    dut._log.info(f"SU CTRL mode boundary (DIVI, bytes, k, clock class, rule, taken/refused ok, old frame kept, no mixed frame, clocks to the next start): {res}")
    assert "start" in seen and all(r[3] == "refused" for r in seen["start"]), f"start clock not covered or taken: {seen.get('start')}"
    assert "end" in seen and all(r[3] == "taken" for r in seen["end"]), f"end clock not covered or refused: {seen.get('end')}"
    assert not fails, fails[:6]


@cocotb.test(timeout_time=1, timeout_unit="ms")
async def test_su_fast_ctrl_mode_same_clock(dut):
    """Two inputs in the clock of a refused mode switch. (1) soft reset
    (clear) in the same clock: CTRL is its reset value 0 and FLAG.late 0; logged is whether
    ctrl_rej was 1 in that clock ('refusal raised, reset clears the flag') or 0 ('reset keeps the
    write from being judged': on includes !clear). (2) a line setting write of cfg sel 15 from the
    host port (pe_hostif lw_we -> su_cfg_we, the second write port of pe_pblock) in the same
    clock: the set wins, FLAG.late 1; the same cfg write alone clears it (control)."""
    su = Su(dut)
    await su.start()
    pr = CtrlProbe(dut)
    d = dut
    clk1, tbl1 = ctrl(en=1, mode=M_CLK, lsb=1), ctrl(en=1, mode=M_TBL, lsb=1)
    res = []

    async def write_with(extra):
        await su.tick()
        d.wr.value, d.sel.value, d.wdata.value = 1, CTRL, tbl1
        extra(1)
        await ReadOnly()
        st = int(d.stall.value)
        await RisingEdge(d.clk)
        d.wr.value = 0
        extra(0)
        return st

    def clear_in(v):
        d.clear.value = v

    def cfg15(v):
        d.cfg_sel.value, d.cfg_d.value, d.cfg_we.value = 15, 0, v

    # (1) soft reset in the clock of the write
    await ctrl_cfg(su, 3, clk1)
    pr.start()
    await push_bytes(su, [0x96, 0x0F])
    await su.wait_clocks(18)
    stall = await write_with(clear_in)
    await su.wait_clocks(4)
    pr.stop()
    w = [x for x in pr.s if x["clear"]]
    rb, fl = await su.r(CTRL), await su.r(FLAG)
    ok1 = not stall and rb == 0 and not fl & LATE
    res.append(("clear", "ok" if ok1 else "BAD", f"{rb:02x}", f"{fl:02x}", "ctrl_rej 1 in that clock" if w and w[0]["rej"] else "ctrl_rej 0 in that clock"))

    # (2) cfg sel 15 alone after a refusal clears FLAG.late (control), then with a refusal in one clock
    await ctrl_cfg(su, 3, clk1)
    pr.start()
    await push_bytes(su, [0x96, 0x0F, 0x5A, 0x3C])
    await su.wait_clocks(18)
    await su.w(CTRL, tbl1)                  # refused: late 1
    f1 = await su.r(FLAG)
    await su.tick()
    cfg15(1)
    await RisingEdge(d.clk)
    cfg15(0)
    f2 = await su.r(FLAG)                   # cleared by the cfg write alone
    act = int(d.dut.act.value)
    stall = await write_with(cfg15)         # refusal and cfg sel 15 in one clock
    both = [x for x in pr.s if x["cfg"] and x["wc"]]
    f3 = await su.r(FLAG)
    pr.stop()
    ok2 = bool(f1 & LATE) and not f2 & LATE and act and not stall and both and both[-1]["rej"] and bool(f3 & LATE)
    res.append(("cfg sel 15", "ok" if ok2 else "BAD", f"{f1:02x} {f2:02x} {f3:02x}", f"act {act}", f"same clock {bool(both)}"))
    dut._log.info(f"SU CTRL mode same clock (input, verdict, CTRL or FLAG reads, ...): {res}")
    assert ok1 and ok2, res


# ---------------------------------------------------------------- rbstop with pair_tx
# CLKC rbstop (bit 2) and pair_tx (SLNK bit 2 in table mode) together are not supported; the write
# that would complete the pair is not taken and sets FLAG.late.
RBSTOP = 0x04


async def slnk_w(su, v):
    await su.w(LEN, 0x08)
    await su.w(SLNK, v)
    await su.w(LEN, 0x00)


async def slnk_r(su):
    await su.w(LEN, 0x08)
    v = await su.r(SLNK)
    await su.w(LEN, 0x00)
    return v   # all of SLNK: pair and link bits, seg1 and the flags


async def rbp_regs(su):
    return await su.r(CTRL), await su.r(CLKC), await slnk_r(su), await su.r(FLAG)


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_su_fast_rbstop_pair_refuse(dut):
    """The three writes that would complete rbstop with pair_tx (CLKC rbstop while pair_tx is on,
    SLNK pair_tx while rbstop is on in table mode, CTRL into table mode with SLNK pair_tx while
    rbstop is on), each after the other two settings in both orders: not taken (the register
    reads its old value, the other two too), FLAG.late 1. CLKC and SLNK are also written inside a
    running table frame: the pins, OE, kind and act of the run equal a control run that writes
    the old value back. A write that turns either off (CLKC without rbstop while pair_tx is on,
    SLNK without pair_tx while rbstop is on, CTRL out of table mode while pair_tx is on) is taken
    and leaves FLAG.late 0.
    Also with en 0 (pair_tx does not depend on en: the three refusals
    with every write at en 0 in table mode, then CTRL en 1 is taken without the pair), the SLNK
    write that is refused carries seg1 and the other SLNK bits too and none of them changes, and
    'taken' for the undoing writes means this guard does not block them (the CTRL mode refusal
    inside a frame still applies; the undoing writes here are made between frames). Each refusal
    path is judged from outside (FLAG.late and the read-back) and its RTL wire (rbp_clk, rbp_slnk,
    rbp_ctrl) is logged in the write's clock."""
    su = Su(dut)
    await su.start()
    pr = CtrlProbe(dut)
    rbpw = {}
    for k in ("rbp_clk", "rbp_slnk", "rbp_ctrl"):
        try:
            rbpw[k] = getattr(dut.dut, k)        # absent before the commit (RED run)
        except AttributeError:
            pass
    tbl1, clk1 = ctrl(en=1, mode=M_TBL, lsb=1), ctrl(en=1, mode=M_CLK, lsb=1)
    rb_on, rb_off = clkc(didle=0, rbstop=1), clkc(didle=0)
    pair_on, pair_off = 0x24, 0x00   # pair_tx with seg1: a refused write must not set seg1 either
    steps = {"ctrl": (CTRL, tbl1), "clkc": (CLKC, rb_on), "slnk": (SLNK, pair_on)}

    async def put(name):
        reg, v = steps[name]
        if reg == SLNK:
            await slnk_w(su, v)
        else:
            await su.w(reg, v)

    res, fails = [], []
    # the completing write between frames, the other two before it in both orders
    seen = {k: 0 for k in rbpw}

    async def watch(task):
        while not task.done():
            await RisingEdge(dut.clk)
            await ReadOnly()
            for k, h in rbpw.items():
                seen[k] += int(h.value)

    for en in (1, 0):
        steps["ctrl"] = (CTRL, ctrl(en=en, mode=M_TBL, lsb=1))
        for last, pre in (("clkc", ("ctrl", "slnk")), ("slnk", ("ctrl", "clkc")), ("ctrl", ("clkc", "slnk"))):
            for order in (pre, pre[::-1]):
                await ctrl_cfg(su, 3, ctrl(en=en, mode=M_CLK, lsb=1))
                for n in order:
                    await put(n)
                before = await rbp_regs(su)
                for k in seen:
                    seen[k] = 0
                t = cocotb.start_soon(put(last))
                await watch(t)
                fired = [k for k, v in seen.items() if v]
                after = await rbp_regs(su)
                ok = after[:3] == before[:3] and bool(after[3] & LATE) and not before[3] & LATE
                if rbpw:
                    ok = ok and fired == ["rbp_" + {"clkc": "clk", "slnk": "slnk", "ctrl": "ctrl"}[last]]
                res.append((f"between, en {en}", last, "->".join(order), "refused ok" if ok else "BAD",
                            " ".join(f"{x:02x}" for x in before), " ".join(f"{x:02x}" for x in after), fired))
                if not ok:
                    fails.append(res[-1])
        if en == 0:
            # the unit turned on in table mode: CLKC rbstop and SLNK pair_tx cannot both be set
            # (one of the two was refused), so CTRL en 1 is not a completing write
            await ctrl_cfg(su, 3, ctrl(en=0, mode=M_TBL, lsb=1))
            await put("clkc")
            await put("slnk")                       # refused (rbstop on, table mode, en 0)
            f0 = await su.r(FLAG)
            await su.w(CTRL, tbl1)                  # en 1: no pair to complete, taken
            regs = await rbp_regs(su)
            ok = regs[0] == tbl1 and regs[1] == rb_on and regs[2] & 0x04 == 0 and bool(f0 & LATE)
            res.append(("en 0 -> en 1", "ctrl", "clkc->slnk(refused)", "ok" if ok else "BAD",
                        " ".join(f"{x:02x}" for x in regs), "", []))
            if not ok:
                fails.append(res[-1])
    steps["ctrl"] = (CTRL, tbl1)
    # inside a running table frame: CLKC (pair_tx on) and SLNK (rbstop on)
    for last, first_regs in (("clkc", ((SLNK, pair_on),)), ("slnk", ((CLKC, rb_on),))):
        runs = []
        for value in ("complete", "control"):
            await ctrl_cfg(su, 3, tbl1)
            for reg, v in first_regs:
                if reg == SLNK:
                    await slnk_w(su, v)
                else:
                    await su.w(reg, v)
            reg, v = steps[last]
            if value == "control":
                v = pair_off if reg == SLNK else rb_off
            pr.start()
            await push_bytes(su, [0x96, 0x0F, 0x5A])
            await su.wait_clocks(20)
            inside = bool(int(dut.dut.act.value))
            if reg == SLNK:
                await slnk_w(su, v)
            else:
                await su.w(reg, v)
            await su.wait_clocks(3 * 8 * 2 * 3 + 40)
            pr.stop()
            runs.append((trace_of(pr.s), await rbp_regs(su), inside))
        (tr, regs, inside), (trc, regsc, _) = runs
        ok = inside and tr == trc and bool(regs[3] & LATE) and not regsc[3] & LATE
        res.append(("in frame", last, "", "refused ok" if ok else "BAD", f"trace = control {tr == trc}",
                    " ".join(f"{x:02x}" for x in regs)))
        if not ok:
            fails.append(res[-1])
    # writes that undo the pair are taken
    for name, setup, w in (("CLKC rbstop off", (("slnk", None),), (CLKC, rb_off)),
                           ("SLNK pair_tx off", (("clkc", None),), (SLNK, pair_off)),
                           ("CTRL out of table", (("slnk", None),), (CTRL, clk1))):
        await ctrl_cfg(su, 3, tbl1)
        for n, _ in setup:
            await put(n)
        reg, v = w
        if reg == SLNK:
            await slnk_w(su, v)
        else:
            await su.w(reg, v)
        regs = await rbp_regs(su)
        got = {CTRL: regs[0], CLKC: regs[1], SLNK: regs[2]}[reg]
        ok = got == v and not regs[3] & LATE
        res.append(("undo", name, "", "taken ok" if ok else "BAD", " ".join(f"{x:02x}" for x in regs), ""))
        if not ok:
            fails.append(res[-1])
    dut._log.info(f"SU rbstop pair refuse (when, completing write, order, verdict, CTRL CLKC SLNK FLAG before, after, RTL refusal wires seen): {res}")
    assert not fails, fails



# ---------------------------------------------------------------- STUF written inside a frame
# Transmit stuffing is set between frames: a STUF write that leaves transmit stuffing on with
# another setting, inside a frame that is not on the direct path, is not taken and sets FLAG.late.


def stuf_bad(old, new):
    """The field part of the rule, in one place: the write turns an enable on (stx or srx 0 -> 1),
    or changes rule or n while stx or srx is on after it."""
    on_up = (not old >> 7 & 1 and new >> 7 & 1) or (not old >> 6 & 1 and new >> 6 & 1)
    return bool(on_up or ((new >> 6 & 3) != 0 and (new & 0x3F) != (old & 0x3F)))


def stuf_refused(st, old, new):
    """The refusal rule, in one place: a frame runs (a word loaded that does not end in this clock,
    or a bit starts), it is not on the direct path (dir_f; at a first bit: dir), and the write
    leaves transmit stuffing on with a transmit setting other than the one held."""
    inside = (st["act"] and not st["tend"]) or st["tb"]
    live = st["dirf"] if st["act"] else st["dir"]
    txa = bool(new >> 7 & 1) and (new >> 4 & 3) != 3 and (new & 15) != 0   # transmit stuffing active after it
    return bool(st["on"] and inside and (stuf_bad(old, new) if not live else (st["pair"] and txa)))


async def stuf_run(su, dut, seg1, first, second, divi=1, seg1_off_first=False, wait=6, clear_same=False, pair=False):
    """A clocked one-lane frame of four bytes, SLNK seg1 as given and DIVI as given, STUF first
    set before it; STUF second written wait clocks after the second push (after a SLNK write that
    clears seg1 inside the frame when seg1_off_first). Returns the per-clock pins, OE and act, the
    write's clock state, STUF and FLAG read back after the frame."""
    await setup(su, seg1=seg1, lanes=L1)
    await su.w(DIVI, divi)
    if pair:
        # table mode, one segment a bit, the lane pair (pair_tx): the direct path with pair_tx
        for r, v in ((W00, 1), (W10, 1), (W01, 0), (W11, 0), (LVL, 0xDC)):
            await su.w(r, v)
        await su.w(LEN, 0x08)
        await su.w(SLNK, (seg1 << 5) | 0x04)
        await su.w(LEN, 0x00)
        await su.w(CTRL, ctrl(en=1, mode=M_TBL, lsb=1))
    await su.w(STUF, first)
    trace, ws = [], []

    async def probe():
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            u = dut.dut
            trace.append((int(dut.pin_out.value), int(dut.pin_oe.value), int(u.act.value)))
            if int(dut.wr.value) and int(dut.sel.value) == STUF and not int(u.stall.value):
                ws.append(dict(act=int(u.act.value), tb=int(u.t_bit.value), tend=int(u.t_end.value),
                               on=int(u.on.value), dirf=int(u.dir_f.value), dir=int(u.dir.value),
                               pair=int(u.pair_tx.value), clear=int(dut.clear.value)))

    t = cocotb.start_soon(probe())
    if wait < 0:
        # the write in the clocks around the frame start: right after the first push
        await push_bytes(su, [0x96])
        await su.wait_clocks(wait + 4)
        await su.w(STUF, second)
        await push_bytes(su, [0x0F, 0x5A, 0x3C])
        await su.wait_clocks(160)
        t.kill()
        return trace, ws[-1] if ws else None, await su.r(STUF), await su.r(FLAG)
    await push_bytes(su, [0x96, 0x0F])
    if seg1_off_first:
        await su.w(LEN, 0x08)
        await su.w(SLNK, 0x00)
        await su.w(LEN, 0x00)
    await su.wait_clocks(wait)
    if clear_same:
        await su.tick()
        dut.wr.value, dut.sel.value, dut.wdata.value, dut.clear.value = 1, STUF, second, 1
        await RisingEdge(dut.clk)
        dut.wr.value, dut.clear.value = 0, 0
    else:
        await su.w(STUF, second)
    await push_bytes(su, [0x5A, 0x3C])
    await su.wait_clocks(160)
    t.kill()
    return trace, ws[-1] if ws else None, await su.r(STUF), await su.r(FLAG)


@cocotb.test(timeout_time=5, timeout_unit="ms")
async def test_su_fast_stuf_refuse(dut):
    """STUF written while a frame runs (refused as stuf_refused says: CTRL-like, the whole write,
    STUF reads its old value, FLAG.late 1, and the pins, OE and act of the run equal a control run
    that writes the old value back).
    Not on the direct path, refused: turning transmit stuffing on (0 -> X), changing it (X -> Y);
    the same with seg1 1 but DIVI 3 (not direct); with seg1 1 and DIVI 1 but stuffing on at the
    start (the frame runs on the old path, X -> Y); after seg1 is cleared inside a direct frame.
    Field rule (stuf_bad): refused when the write turns an enable on (stx or srx 0 -> 1) or changes
    rule or n while stx or srx is on after it; taken when stx and srx are both off after it, and the
    same value. Table: 0x91 -> 0x00 taken, 0x91 -> 0x13 taken, 0x91 -> 0x92 refused, 0x00 -> 0x40
    refused, 0x91 -> 0xD1 refused. Taken also: any write inside a direct frame without pair_tx
    (0 -> X), and between frames. Inside a direct frame with pair_tx (table mode, one segment a
    bit) a write that makes transmit stuffing active (0 -> 0x81) is refused; srx only (0 -> 0x41)
    and 0 are taken. The write is moved over the clocks of a frame's start and end (judged by the rule from
    the RTL state of the write's clock: start clock refused, end clock taken). A soft reset in the
    write's clock wins (STUF 0, late 0)."""
    su = Su(dut)
    await su.start()
    X, Y = stuf(1, 1, 0, 5), stuf(1, 1, 1, 4)
    res, fails = [], []
    cases = (("0x91 -> 0x00, seg1 0", 0, 1, False, 0x91, 0x00),
             ("0x91 -> 0x13, seg1 0", 0, 1, False, 0x91, 0x13),
             ("0x91 -> 0x92, seg1 0", 0, 1, False, 0x91, 0x92),
             ("0x00 -> 0x40, seg1 0", 0, 1, False, 0x00, 0x40),
             ("0x91 -> 0xD1, seg1 0", 0, 1, False, 0x91, 0xD1),
             ("on, seg1 0", 0, 1, False, 0, X),
             ("change, seg1 0", 0, 1, False, X, Y),
             ("same value, seg1 0", 0, 1, False, X, X),
             ("on, seg1 1 DIVI 3 (not direct)", 1, 3, False, 0, X),
             ("change, seg1 1 DIVI 1 stuffed start (old path)", 1, 1, False, X, Y),
             ("off to 0, seg1 1 DIVI 1 stuffed start", 1, 1, False, X, 0),
             ("on, direct frame", 1, 1, False, 0, X),
             ("on, after seg1 cleared in a direct frame", 1, 1, True, 0, X),
             ("on, direct frame with pair_tx", 1, 1, False, 0, 0x81),
             ("rx only, direct frame with pair_tx", 1, 1, False, 0, 0x41),
             ("0, direct frame with pair_tx", 1, 1, False, 0x41, 0))
    for name, seg1, divi, off1, first, second in cases:
        pr_ = "pair_tx" in name
        tr, ws, rb, fl = await stuf_run(su, dut, seg1, first, second, divi, off1, pair=pr_)
        inside = ws is not None and ((ws["act"] and not ws["tend"]) or ws["tb"])
        rej = ws is not None and stuf_refused(ws, first, second)
        if rej:
            trc, _, rbc, flc = await stuf_run(su, dut, seg1, first, first, divi, off1, pair=pr_)
            same = tr == trc
            ok = inside and rb == first and bool(fl & LATE) and same and not flc & LATE
        else:
            same = None
            ok = inside and rb == second and not fl & LATE
        res.append((name, "refused" if rej else "taken", "ok" if ok else "BAD", inside,
                    ws and (ws["dirf"], ws["dir"]), f"{rb:02x}", f"{fl:02x}", same))
        if not ok:
            fails.append(res[-1])
    expect = {"0x91 -> 0x92, seg1 0": True, "0x00 -> 0x40, seg1 0": True, "0x91 -> 0xD1, seg1 0": True,
              "on, seg1 0": True, "change, seg1 0": True, "on, seg1 1 DIVI 3 (not direct)": True,
              "change, seg1 1 DIVI 1 stuffed start (old path)": True,
              "on, after seg1 cleared in a direct frame": True, "on, direct frame with pair_tx": True}
    for r in res:
        if (r[1] == "refused") != expect.get(r[0], False):
            fails.append(("rule differs from the expected case", r))
    # the write over a frame's start and end: the rule from the write's clock, start and end covered
    seen = {}
    for k in list(range(-4, 40)):
        tr, ws, rb, fl = await stuf_run(su, dut, 0, 0, X, 1, False, wait=k)
        cl = "start" if ws["tb"] and not ws["act"] else "end" if ws["tend"] and ws["act"] and not ws["tb"] else "in" if ws["act"] else "idle"
        rej = stuf_refused(ws, 0, X)
        ok = (rb == (0 if rej else X)) and bool(fl & LATE) == rej
        seen.setdefault(cl, set()).add(rej)
        if not ok:
            fails.append(("sweep", k, cl, rej, f"{rb:02x}", f"{fl:02x}"))
    if not (seen.get("start") == {True} and seen.get("end") == {False}):
        fails.append(("start/end not covered or not as the rule", {k: sorted(v) for k, v in seen.items()}))
    # a soft reset in the write's clock
    tr, ws, rb, fl = await stuf_run(su, dut, 0, X, Y, 1, False, clear_same=True)
    ok = rb == 0 and not fl & LATE
    res.append(("clear in the same clock", "reset", "ok" if ok else "BAD", None, None, f"{rb:02x}", f"{fl:02x}", None))
    if not ok:
        fails.append(res[-1])
    # between frames: taken
    await setup(su, seg1=0, lanes=L1)
    await su.w(STUF, X)
    rb, fl = await su.r(STUF), await su.r(FLAG)
    ok = rb == X and not fl & LATE
    res.append(("between frames", "taken", "ok" if ok else "BAD", False, None, f"{rb:02x}", f"{fl:02x}", None))
    if not ok:
        fails.append(res[-1])
    dut._log.info(f"SU STUF refuse sweep (clock class: rule results): { {k: sorted(v) for k, v in seen.items()} }")
    dut._log.info(f"SU STUF refuse (case, rule, verdict, write inside a frame, (dir_f, dir) at the write, STUF read, FLAG read, run = control): {res}")
    assert not fails, fails


# Two BMC traces of formal/pe_su_fast_props.sv F5 with every write free, from the same model
# before the STUF rule (a table frame with pair_tx, a STUF write inside it that turns stuffing on,
# then a bit start that moved both lanes): per BMC step from 1 after the reset, the hart port and
# pin inputs (wr, rd, sel, wdata, clear, sl_v, sl_b, pins_in, pins_pre, pins_fin).
STUF_CEX = {
    "m": [(1, 1, 13, 76, 0, 0, 0, 3, 0, 1), (1, 0, 27, 175, 0, 0, 0, 1, 0, 0), (1, 1, 4, 3, 0, 0, 0, 4, 1, 1),
          (1, 0, 0, 160, 0, 0, 1, 2, 1, 1), (1, 1, 10, 1, 0, 1, 1, 8, 0, 0), (0, 0, 16, 36, 0, 0, 0, 2, 0, 0),
          (1, 1, 31, 145, 0, 0, 0, 10, 1, 0), (1, 1, 8, 1, 0, 1, 1, 5, 0, 1), (1, 0, 14, 145, 0, 1, 0, 3, 1, 1),
          (1, 0, 1, 136, 0, 0, 1, 2, 1, 1), (1, 0, 1, 64, 0, 0, 0, 0, 0, 9), (1, 0, 1, 1, 0, 0, 0, 2, 0, 1)],
    "n": [(1, 0, 13, 56, 0, 0, 0, 2, 1, 0), (1, 0, 27, 15, 0, 0, 0, 1, 1, 2), (1, 1, 10, 1, 0, 1, 1, 4, 1, 1),
          (1, 1, 0, 160, 0, 0, 0, 66, 1, 1), (1, 0, 4, 3, 0, 0, 1, 8, 17, 0), (0, 1, 19, 2, 0, 0, 0, 2, 4, 1),
          (1, 0, 31, 17, 0, 0, 0, 2, 20, 0), (1, 0, 8, 1, 0, 1, 0, 5, 5, 4), (1, 1, 14, 129, 0, 0, 0, 4, 1, 1),
          (1, 1, 28, 36, 0, 0, 1, 2, 1, 0), (1, 0, 2, 132, 0, 0, 0, 6, 0, 0), (0, 0, 0, 1, 0, 0, 0, 2, 1, 0)],
    # stuffing turned on in the start clock of a direct table frame with pair_tx (step 10), seg1
    # cleared (step 11), then a stuff bit on the general path (the edge after step 12)
    "p4": [(1, 0, 10, 1, 0, 0, 0, 0, 1, 1), (1, 0, 4, 1, 0, 0, 0, 0, 0, 0), (1, 0, 0, 164, 0, 0, 0, 6, 1, 2),
           (1, 0, 13, 42, 0, 0, 1, 2, 1, 5), (1, 1, 8, 1, 0, 0, 1, 5, 1, 13), (1, 0, 27, 61, 0, 0, 0, 5, 1, 0),
           (1, 0, 17, 5, 0, 0, 0, 3, 9, 0), (1, 1, 31, 139, 0, 0, 0, 5, 1, 0), (0, 1, 19, 1, 0, 0, 1, 6, 1, 4),
           (1, 1, 14, 129, 0, 0, 0, 1, 0, 0), (1, 1, 27, 13, 0, 1, 1, 1, 1, 0), (1, 1, 14, 176, 0, 0, 0, 1, 0, 0),
           (1, 0, 1, 72, 1, 0, 0, 5, 0, 0), (1, 1, 19, 1, 0, 0, 0, 5, 1, 0)],
}


# A BMC trace of F5 with every write free on the unit with the STUF rule: stuffing turned on in the
# start clock of a direct table frame without pair_tx (step 10, taken: a direct frame without
# pair_tx), then one SLNK write (0x0D, step 11, in a bit start clock) that clears seg1 and turns
# pair_tx (and sym_tx) on; the stuff bit after it (the edge into step 13) moved both lanes.
# Same columns as STUF_CEX.
SLNK_CEX = [(1, 0, 13, 26, 0, 0, 1, 2, 1, 1), (1, 0, 16, 166, 0, 0, 1, 2, 0, 0), (1, 0, 4, 1, 0, 0, 1, 1, 0, 0),
            (1, 0, 31, 29, 0, 0, 1, 1, 0, 1), (1, 1, 27, 42, 0, 0, 1, 3, 0, 1), (1, 1, 0, 172, 0, 0, 1, 1, 0, 1),
            (1, 0, 8, 1, 0, 0, 0, 2, 0, 2), (1, 1, 10, 1, 0, 1, 0, 0, 0, 4), (1, 0, 18, 0, 0, 0, 0, 2, 0, 2),
            (1, 1, 14, 129, 0, 0, 1, 3, 1, 4), (1, 1, 27, 13, 0, 1, 1, 0, 1, 1), (1, 0, 15, 129, 0, 1, 1, 9, 0, 0),
            (0, 0, 26, 8, 0, 0, 1, 11, 0, 0)]


@cocotb.test(timeout_time=1, timeout_unit="ms")
async def test_su_fast_stuf_cex_replay(dut):
    """The traces replayed clock for clock. Judged: the first STUF write of the trace is not
    taken (STUF reads its value from before it, FLAG.late 1), and no edge from that step on moves
    lanes 0 and 1 together while both are driven, with pair_tx on and not into a raw entry (as F5).
    Logged per step: pin_out, pin_oe, wkind, pair_tx."""
    from cocotb.handle import Force, Release
    su = Su(dut)
    await su.start()
    res, bad = [], []
    for name, ins in STUF_CEX.items():
        dut.rst_n.value = 0
        for _ in range(3):
            await RisingEdge(dut.clk)
        dut.rst_n.value = 1
        for _ in range(2):
            await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        pins, stuf_before = [], None
        first_stuf = next(i for i, x in enumerate(ins, start=1) if x[0] and x[2] == STUF)
        for i, (wr, rd, sel, wd, cl, slv, slb, pin, pre, fin) in enumerate(ins, start=1):
            if i == first_stuf:
                stuf_before = int(dut.dut.stuf.value)
            dut.wr.value, dut.rd.value, dut.sel.value, dut.wdata.value = wr, rd, sel, wd
            dut.clear.value, dut.sl_v.value, dut.sl_b.value = cl, slv, slb
            dut.pins_s.value, dut.pins_m.value, dut.pins_fs.value = Force(pin), Force(pre), Force(fin)
            await RisingEdge(dut.clk)
            await ReadOnly()
            pins.append((int(dut.pin_out.value) & 3, int(dut.pin_oe.value) & 3, int(dut.dut.wkind.value),
                         int(dut.dut.pair_tx.value)))
            if i == first_stuf:
                # p4 soft-resets at step 13: STUF and cfg_late are read right after the STUF write
                stuf_seen, late_seen = int(dut.dut.stuf.value), int(dut.dut.cfg_late.value)
            await FallingEdge(dut.clk)
        dut.wr.value, dut.rd.value, dut.clear.value, dut.sl_v.value = 0, 0, 0, 0
        dut.pins_s.value, dut.pins_m.value, dut.pins_fs.value = Release(), Release(), Release()
        await RisingEdge(dut.clk)
        stuf_after = stuf_seen if name == "p4" else int(dut.dut.stuf.value)
        late = late_seen if name == "p4" else int(dut.dut.cfg_late.value)
        # as F5: both lanes driven before and after, pair_tx on, the edge not into a raw entry
        # (wkind 3 after it: the raw entry's own lane values are the user's line state)
        both = [i + 2 for i in range(first_stuf - 1, len(pins) - 1)
                if pins[i][1] == 3 and pins[i + 1][1] == 3 and (pins[i][0] ^ pins[i + 1][0]) == 3
                and pins[i + 1][3] and pins[i + 1][2] != 3]
        res.append((name, f"STUF {stuf_before:02x} -> {stuf_after:02x}", f"late {late}", f"both-lane edges at steps {both}", pins))
        if stuf_after != stuf_before or not late or both:
            bad.append(res[-1][:4])
    dut._log.info(f"SU STUF cex replay (trace, STUF before -> after, cfg_late, both-lane edges, (pin_out, pin_oe) per step): {res}")
    assert not bad, bad


async def stp_slnk_run(su, dut, stv, slnk0, slnk1, inside=True):
    """A table frame on the general path (seg1 0, DIVI 3, both segments 1 unit, LVL 0xDC, one
    lane) with STUF stv and SLNK slnk0 set between frames; SLNK slnk1 written while it runs (or
    after it ended with inside False). Returns (act at the write, SLNK read, FLAG read)."""
    await setup(su, seg1=0, en=0, lanes=L1)
    await su.w(DIVI, 3)
    for r, v in ((W00, 1), (W10, 1), (W01, 1), (W11, 1), (LVL, 0xDC)):
        await su.w(r, v)
    await su.w(STUF, stv)
    await su.w(LEN, 0x08)
    await su.w(SLNK, slnk0)
    await su.w(LEN, 0x00)
    await su.w(CTRL, ctrl(en=1, mode=M_TBL, lsb=1))
    await push_bytes(su, [0x3C, 0xF0, 0x5A])
    await su.wait_clocks(30 if inside else 600)
    await su.w(LEN, 0x08)
    act = int(dut.dut.act.value)
    await su.w(SLNK, slnk1)
    await su.wait_clocks(600)
    rb = await su.r(SLNK)
    await su.w(LEN, 0x00)
    return act, rb & 0x0F, await su.r(FLAG)


async def stp_ctrl_run(su, dut, stv):
    """A device-mode frame (clock pin P4 driven by the bench, one lane) with STUF stv and SLNK
    pair_tx set between frames; CTRL into table mode written after 3 clock edges of the frame.
    Returns (act at the write, CTRL read, FLAG read)."""
    await setup(su, seg1=0, en=0, lanes=L1)
    su.drive(4, 0)
    await su.w(PIN2, pin2(ckp=4, ckoe=0))
    await su.w(STUF, stv)
    await su.w(LEN, 0x08)
    await su.w(SLNK, 0x04)
    await su.w(LEN, 0x00)
    ext = ctrl(en=1, mode=M_EXT, lanes=L1, lsb=1)
    await su.w(CTRL, ext)
    await push_bytes(su, [0x3C, 0xF0])
    for _ in range(3):
        su.drive(4, 1)
        await su.wait_clocks(4)
        su.drive(4, 0)
        await su.wait_clocks(4)
    act = int(dut.dut.act.value)
    await su.w(CTRL, ctrl(en=1, mode=M_TBL, lanes=L1, lsb=1))
    rb, fl = await su.r(CTRL), await su.r(FLAG)
    su.drive(4, None)
    await su.clear()
    return act, rb, fl, ext


@cocotb.test(timeout_time=3, timeout_unit="ms")
async def test_su_fast_stuf_pair_refuse(dut):
    """Inside a frame a write that turns pair_tx on while transmit stuffing is active (STUF 0x83:
    tx, equal-run rule, n 3) is not taken (no bit of it) and sets FLAG.late, at both entries:
    SLNK with pair_tx in table mode, and CTRL into table mode with SLNK pair_tx (from device mode,
    the one mode switch a running frame takes). Taken, FLAG.late 0: the same writes with STUF 0,
    the SLNK write between frames, a SLNK write that keeps pair_tx on, and one that turns it off."""
    su = Su(dut)
    await su.start()
    res, fails = [], []
    for name, stv, s0, s1, inside, want in (
            ("SLNK pair_tx on, stuffing on", 0x83, 0x00, 0x04, True, 0x00),
            ("SLNK pair_tx on, stuffing off", 0x00, 0x00, 0x04, True, 0x04),
            ("SLNK pair_tx on between frames", 0x83, 0x00, 0x04, False, 0x04),
            ("SLNK pair_tx kept on", 0x83, 0x04, 0x05, True, 0x05),
            ("SLNK pair_tx off", 0x83, 0x04, 0x01, True, 0x01)):
        act, rb, fl = await stp_slnk_run(su, dut, stv, s0, s1, inside)
        refused = want == s0 and s1 != s0
        ok = act == int(inside) and rb == want and bool(fl & LATE) == refused
        res.append((name, "refused" if refused else "taken", "ok" if ok else "BAD", act, f"{rb:02x}", f"{fl:02x}"))
        if not ok:
            fails.append(res[-1])
    for name, stv, refused in (("CTRL device -> table, stuffing on", 0x83, True),
                               ("CTRL device -> table, stuffing off", 0x00, False)):
        act, rb, fl, ext = await stp_ctrl_run(su, dut, stv)
        want = ext if refused else ctrl(en=1, mode=M_TBL, lanes=L1, lsb=1)
        ok = act == 1 and rb == want and bool(fl & LATE) == refused
        res.append((name, "refused" if refused else "taken", "ok" if ok else "BAD", act, f"{rb:02x}", f"{fl:02x}"))
        if not ok:
            fails.append(res[-1])
    dut._log.info(f"SU STUF pair refuse (case, expected, verdict, act at the write, read, FLAG read): {res}")
    assert not fails, fails


R_CMD = 23


class PstProbe:
    """Per clock, in the read-only phase after the falling edge (the inputs of the next rising
    edge are set then): the hart port (wr, sel, wdata), t_bit, act, pst_f, st_sup, tpop, cst,
    pair_tx, cfg_late, the stuffing setting active (st_cfg) and the pins (D, S, both driven)."""

    def __init__(self, dut):
        self.dut, self.on, self.s = dut, False, []
        cocotb.start_soon(self._run())

    async def _run(self):
        d = self.dut
        while True:
            await FallingEdge(d.clk)
            await ReadOnly()
            if self.on:
                u = d.dut
                out, oe = int(d.pin_out.value), int(d.pin_oe.value)
                self.s.append(dict(wr=int(d.wr.value), sel=int(d.sel.value), wd=int(d.wdata.value),
                                   tb=int(u.t_bit.value), act=int(u.act.value), pst=int(u.pst_f.value),
                                   sup=int(u.st_sup.value), pop=int(u.tpop.value), cst=int(u.cst.value),
                                   pair=int(u.pair_tx.value), late=int(u.cfg_late.value), stc=int(u.st_cfg.value),
                                   kind=int(u.wkind.value), d=out & 1, s=out >> 1 & 1, en=(oe & 3) == 3,
                                   fl=int(u.tflush.value), tc=int(u.tcnt.value)))

    def start(self):
        self.s, self.on = [], True

    def stop(self):
        self.on = False


async def pst_tbl(su, stv, slnk0):
    """Table mode on the general path (seg1 0, DIVI 3, both segments 1 unit, LVL 0xDC, one lane),
    STUF stv and SLNK slnk0 set between frames."""
    await setup(su, seg1=0, en=0, lanes=L1)
    await su.w(DIVI, 3)
    for r, v in ((W00, 1), (W10, 1), (W01, 1), (W11, 1), (LVL, 0xDC)):
        await su.w(r, v)
    await su.w(STUF, stv)
    await su.w(LEN, 0x08)
    await su.w(SLNK, slnk0)
    await su.w(LEN, 0x00)
    await su.w(CTRL, ctrl(en=1, mode=M_TBL, lsb=1))


def frames_pst(s):
    """pst_f in each frame (the samples with act 1 after a first bit), as a list per frame."""
    out, cur = [], None
    for i in range(1, len(s)):
        if s[i]["act"] and not s[i - 1]["act"]:
            cur = set()
            out.append(cur)
        if s[i]["act"] and cur is not None:
            cur.add(s[i]["pst"])
    return [sorted(c) for c in out]


@cocotb.test(timeout_time=4, timeout_unit="ms")
async def test_su_fast_pst_latch(dut):
    """pst_f (pair_tx with transmit stuffing at a frame's first bit) is set again at every frame's
    first bit, from the settings before a write in that clock:
    (1) frames in a row with STUF 0x83 (stuffing on), 0 and 0x83 again, written between frames,
    SLNK pair_tx on: pst_f 1, 0, 1 (no value of the frame before kept); in the frames with pst_f 1
    stuff bits go out on the pair, every normal bit start changes one of D and S, no FLAG.late;
    (2) the same around a TX flush (CMD bit 0) inside a frame with pst_f 1: the next frame, with
    STUF 0 written after the flush, has pst_f 0; and a flushed frame with pst_f 0 followed by
    STUF 0x83: pst_f 1;
    (3) a STUF 0 write and a SLNK pair_tx off write (both taken) moved over the clocks around a
    frame's first bit with pair_tx and stuffing on: where the write is in the first bit's clock,
    pst_f is 1 in that frame (the value before the write)."""
    su = Su(dut)
    await su.start()
    pr = PstProbe(dut)
    res, fails = [], []
    # (1) frames in a row
    await pst_tbl(su, 0x83, 0x04)
    pr.start()
    for stv in (0x83, 0x00, 0x83):
        await su.w(STUF, stv)
        await push_bytes(su, [0x3C, 0xFF])
        while int(dut.dut.act.value) or int(dut.dut.tcnt.value):
            await su.wait_clocks(10)
        await su.wait_clocks(10)
    pr.stop()
    fp = frames_pst(pr.s)
    _, _, bad = pair_judge([dict(x, tb=x["tb"]) for x in pr.s])
    nst = sum(1 for i in range(1, len(pr.s)) if pr.s[i - 1]["tb"] and pr.s[i]["cst"])
    ok = fp == [[1], [0], [1]] and not bad and nst > 0 and not any(x["late"] for x in pr.s)
    res.append(("frames in a row 83, 0, 83", "ok" if ok else "BAD", fp, len(bad), nst))
    if not ok:
        fails.append(res[-1])
    # (2) around a TX flush
    for stv0, stv1, want in ((0x83, 0x00, [[1], [0]]), (0x00, 0x83, [[0], [1]])):
        await pst_tbl(su, stv0, 0x04)
        pr.start()
        await push_bytes(su, [0x3C, 0xFF, 0x5A])
        await su.wait_clocks(40)
        await su.w(R_CMD, 0x01)
        await su.wait_clocks(10)
        await su.w(STUF, stv1)
        await push_bytes(su, [0x3C])
        await su.wait_clocks(4)
        while int(dut.dut.act.value) or int(dut.dut.tcnt.value):
            await su.wait_clocks(10)
        pr.stop()
        fp = frames_pst(pr.s)
        ok = fp == want
        ev = [(i, x["act"], x["fl"], x["tc"], x["wr"] and x["sel"]) for i, x in enumerate(pr.s)
              if i == 0 or x["act"] != pr.s[i - 1]["act"] or x["fl"] or (x["wr"] and x["sel"] in (R_CMD, STUF, TXD))]
        res.append((f"flush, STUF {stv0:02x} then {stv1:02x}", "ok" if ok else "BAD", fp, ev[:16]))
        if not ok:
            fails.append(res[-1])
    # (3) a taken write in the first bit's clock
    hit = {}
    for name, reg, val in (("STUF 0", STUF, 0x00), ("SLNK pair_tx off", SLNK, 0x00)):
        for k in range(8):
            await pst_tbl(su, 0x83, 0x04)
            if reg == SLNK:
                await su.w(LEN, 0x08)
            pr.start()
            await su.w(TXD, 0x3C)
            await su.wait_clocks(k)
            await su.w(reg, val)
            while int(dut.dut.act.value) or int(dut.dut.tcnt.value):
                await su.wait_clocks(10)
            pr.stop()
            if reg == SLNK:
                await su.w(LEN, 0x00)
            w = [i for i, x in enumerate(pr.s) if x["wr"] and x["sel"] == reg and x["wd"] == val]
            first = [i for i, x in enumerate(pr.s) if x["tb"] and not x["act"]]
            fp = frames_pst(pr.s)
            if w and first and w[0] == first[0]:
                ok = fp == [[1]]
                hit[name] = hit.get(name, 0) + 1
                res.append((f"{name} in the first bit's clock (delay {k})", "ok" if ok else "BAD", fp))
                if not ok:
                    fails.append(res[-1])
    for name in ("STUF 0", "SLNK pair_tx off"):
        if not hit.get(name):
            fails.append((name, "no run put the write in a first bit's clock"))
    dut._log.info(f"SU pst_f latch (case, verdict, pst_f per frame, ...): {res}")
    assert not fails, fails


@cocotb.test(timeout_time=2, timeout_unit="ms")
async def test_su_fast_stuf_pair_suppress(dut):
    """The suppression (st_sup), for a unit where the SLNK refusal does not act (a control with
    stp_slnk removed; the unit as built refuses the write and is judged on that: SLNK refused,
    FLAG.late, no st_sup, the data and the pops as below): a direct table frame with STUF 0x83 taken inside it (pair_tx off), then SLNK 0x04
    (pair_tx on, seg1 0) taken while the frame runs, so pair_tx and transmit stuffing hold
    without pst_f. Judged separately: (1) every normal bit start with pair_tx changes exactly one
    of D and S; (2) no stuff bit after pair_tx is on, the data bits are the 32 source bits in
    order, none lost or doubled; (3) the TX FIFO pops (tpop) are 4, one per byte, each in a bit
    start clock, and the frame ends with the FIFO empty; (4) FLAG.late is 0 up to the first clock
    with st_sup and 1 from the clock after it; st_sup only in bit start clocks with pair_tx,
    stuffing on and pst_f 0."""
    su = Su(dut)
    await su.start()
    pr = PstProbe(dut)
    data = (0x96, 0x0F, 0x5A, 0x3C)
    bits = [x >> k & 1 for x in data for k in range(8)]
    await setup(su, seg1=1, lanes=L1)
    await su.w(DIVI, 1)
    for r, v in ((W00, 1), (W10, 1), (W01, 0), (W11, 0), (LVL, 0xDC)):
        await su.w(r, v)
    await su.w(LEN, 0x08)
    await su.w(SLNK, 0x20)
    await su.w(LEN, 0x00)
    await su.w(CTRL, ctrl(en=1, mode=M_TBL, lsb=1))
    pr.start()
    await push_bytes(su, list(data[:2]))
    await su.w(STUF, 0x83)
    await su.w(LEN, 0x08)
    await su.w(SLNK, 0x04)
    await su.wait_clocks(2)
    taken = int(dut.dut.pair_tx.value)
    await su.w(LEN, 0x00)
    await push_bytes(su, list(data[2:]))
    for _ in range(150):
        await su.wait_clocks(100)
        if not int(dut.dut.act.value) and not int(dut.dut.tcnt.value):
            break
    await su.wait_clocks(20)
    pr.stop()
    s = pr.s
    _, _, bad = pair_judge(s)
    starts = [(s[i], s[i - 1]["pair"]) for i in range(1, len(s)) if s[i - 1]["tb"] and s[i]["kind"] != 3]
    dv = [b["d"] for b, _ in starts if not b["cst"]]
    nst_pair = sum(b["cst"] for b, p in starts if p)
    pops = [i for i, x in enumerate(s) if x["pop"]]
    pops_ok = len(pops) == 4 and all(s[i]["tb"] for i in pops)
    sup = [i for i, x in enumerate(s) if x["sup"]]
    sup_ok = bool(sup) and all(s[i]["tb"] and s[i]["pair"] and s[i]["stc"] and not s[i]["pst"] for i in sup)
    late_ok = bool(sup) and not any(x["late"] for x in s[:sup[0] + 1]) and all(x["late"] for x in s[sup[0] + 1:])
    if not taken:
        # the unit as built: the SLNK write is refused (stp_slnk), so no suppression is reached
        ok = not bad and dv == bits and pops_ok and not sup and any(x["late"] for x in s)
    else:
        ok = not bad and nst_pair == 0 and dv == bits and pops_ok and sup_ok and late_ok
    dut._log.info(f"SU STUF pair suppress: SLNK write {'taken' if taken else 'refused'}, bad edges {bad[:3]}, stuff bits on the pair {nst_pair}, data bits "
                  f"{len(dv)} equal {dv == bits}, pops at {pops} (bit starts {pops_ok}), st_sup at {sup[:6]} "
                  f"({len(sup)}, ok {sup_ok}), late from {next((i for i, x in enumerate(s) if x['late']), None)} (ok {late_ok})")
    assert ok


@cocotb.test(timeout_time=1, timeout_unit="ms")
async def test_su_fast_slnk_cex_replay(dut):
    """SLNK_CEX replayed clock for clock. Judged as F5: no edge from the SLNK write on moves lanes
    0 and 1 together while both are driven, with pair_tx on and not into a raw entry. Logged per
    step: pin_out, pin_oe, wkind, pair_tx, stuff bit (cst), SLNK and cfg_late after the step."""
    from cocotb.handle import Force, Release
    su = Su(dut)
    await su.start()
    dut.rst_n.value = 0
    for _ in range(3):
        await RisingEdge(dut.clk)
    dut.rst_n.value = 1
    for _ in range(2):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    pins = []
    for wr, rd, sel, wd, cl, slv, slb, pin, pre, fin in SLNK_CEX:
        dut.wr.value, dut.rd.value, dut.sel.value, dut.wdata.value = wr, rd, sel, wd
        dut.clear.value, dut.sl_v.value, dut.sl_b.value = cl, slv, slb
        dut.pins_s.value, dut.pins_m.value, dut.pins_fs.value = Force(pin), Force(pre), Force(fin)
        await RisingEdge(dut.clk)
        await ReadOnly()
        u = dut.dut
        pins.append((int(dut.pin_out.value) & 3, int(dut.pin_oe.value) & 3, int(u.wkind.value), int(u.pair_tx.value),
                     int(u.cst.value), int(u.slnk.value), int(u.seg1.value), int(u.cfg_late.value)))
        await FallingEdge(dut.clk)
    dut.wr.value, dut.rd.value, dut.clear.value, dut.sl_v.value = 0, 0, 0, 0
    dut.pins_s.value, dut.pins_m.value, dut.pins_fs.value = Release(), Release(), Release()
    await RisingEdge(dut.clk)
    first = 11                                   # the SLNK write (step 11)
    both = [i + 2 for i in range(first - 1, len(pins) - 1)
            if pins[i][1] == 3 and pins[i + 1][1] == 3 and (pins[i][0] ^ pins[i + 1][0]) == 3
            and pins[i + 1][3] and pins[i + 1][2] != 3]
    dut._log.info(f"SU SLNK cex replay (both-lane edges at steps {both}; per step (pin_out, pin_oe, wkind, pair_tx, "
                  f"cst, slnk, seg1, cfg_late)): {pins}")
    assert not both, f"both lanes moved at steps {both}"



async def stuf_pair_order(su, dut, pr, order, data=(0x96, 0x0F, 0x5A, 0x3C)):
    """A table frame on the direct path (seg1, one segment a bit, LVL 0xDC), stuffing turned on
    inside it, then the frame leaves the direct path while pair_tx is on. order 'stuf then seg1
    off': pair_tx on from the start, STUF 0x83 written inside the frame, then SLNK with seg1 0
    (pair_tx kept). order 'reverse': pair_tx off at the start, STUF 0x83 inside the frame, then one
    SLNK write that turns pair_tx on and seg1 off. Returns the probe samples, STUF and FLAG read
    back, and the data bits."""
    await setup(su, seg1=1, lanes=L1)
    await su.w(DIVI, 1)
    for r, v in ((W00, 1), (W10, 1), (W01, 0), (W11, 0), (LVL, 0xDC)):
        await su.w(r, v)
    await su.w(LEN, 0x08)
    await su.w(SLNK, 0x24 if order == "stuf then seg1 off" else 0x20)
    await su.w(LEN, 0x00)
    await su.w(CTRL, ctrl(en=1, mode=M_TBL, lsb=1))
    pr.start()
    await push_bytes(su, list(data[:2]))
    await su.w(STUF, 0x83)                      # equal-run rule, n 3 (n 1 stuffs after every bit)
    await su.w(LEN, 0x08)
    await su.w(SLNK, 0x04)                      # seg1 off; pair_tx on (kept, or turned on)
    await su.w(LEN, 0x00)
    await push_bytes(su, list(data[2:]))
    # after seg1 0 a bit has its second segment, W01 = W11 = 0: 256 units (about 40 bits of 257 clocks)
    for _ in range(150):
        await su.wait_clocks(100)
        if not int(dut.dut.act.value) and not int(dut.dut.tcnt.value):
            break
    await su.wait_clocks(20)
    pr.stop()
    return pr.s, await su.r(STUF), await su.r(FLAG), [x >> k & 1 for x in data for k in range(8)]


@cocotb.test(timeout_time=2, timeout_unit="ms")
async def test_su_fast_stuf_pair_paths(dut):
    """Stuffing turned on inside a direct table frame, then the frame leaves the direct path with
    pair_tx on, in both orders (pair_tx on before the STUF write, or turned on by the SLNK write
    that clears seg1). Judged on the pins: every normal bit start with pair_tx changes exactly one
    of D and S (pair_judge), also at stuff bits, and the D values of the frame's bits that are not
    stuff bits are the source bits in order with none lost or doubled, and no stuff bit goes out with
    pair_tx on. Expected: in the first order the STUF write is refused (STUF reads 0, FLAG
    cfg_late); in the reverse order the STUF write is taken (the frame has pair_tx off then) and
    the SLNK write that would turn pair_tx on with stuffing active is refused (FLAG cfg_late), so
    the frame stays on the direct path with no stuff bit."""
    su = Su(dut)
    await su.start()
    pr = PairProbe(dut)
    res, fails = [], []
    for order, want_stuf in (("stuf then seg1 off", 0x00), ("reverse", 0x83)):
        s, rb, fl, bits = await stuf_pair_order(su, dut, pr, order)
        _, _, bad = pair_judge(s)
        # every bit start of the frame (before the SLNK write in the reverse order pair_tx is off:
        # one lane, D = the bit through LVL); the stuff bits counted where pair_tx is on
        starts = [(s[i], s[i - 1]["pair"]) for i in range(1, len(s)) if s[i - 1]["tb"] and s[i]["kind"] != 3]
        dv = [b["d"] for b, _ in starts if not b["cst"]]
        nst = sum(b["cst"] for b, p in starts if p)
        ok = not bad and dv == bits and rb == want_stuf and fl & 0x10 and nst == 0
        res.append((order, "ok" if ok else "BAD", f"STUF {rb:02x}", f"FLAG {fl:02x}", bad[:3], len(dv), nst))
        if not ok:
            fails.append(res[-1])
    dut._log.info(f"SU STUF pair paths (order, verdict, STUF read, FLAG read, bad edges, data bits, stuff bits): {res}")
    assert not fails, fails


@cocotb.test()
async def test_su_tbl_divi_sweep(dut):
    """Every RUNL of spw_pb.pe from 2 to 255 is written to DIVI as it is, with the settings of
    setup_tbl and seg1 0 (SLNK pair_tx and sym_tx; spw_pb.pe also sets pair_rx and sym_rx, receive
    only, and sets seg1 only for RUNL 1). For each DIVI n from 2 to 255: 12 one-bit entries from the symbol-layer stand-in;
    between the second and the last bit edge every edge of the pair is n clocks after the one
    before, exactly one lane changes at each, and D carries the bits in order. RUNL 0 (read as 5)
    and 1 (seg1, one clock) are in test_spw_pb_runl_bits and test_su_fast_tbl."""
    su = Su(dut)
    await su.start()
    rnd = random.Random(255)
    bad = []
    for n in range(2, 256):
        src = [rnd.randrange(2) for _ in range(14)]
        await setup_tbl(su, seg1=0)
        await su.w(DIVI, n)
        su.record(True)
        pos = 0
        dut.sl_v.value = 1
        dut.sl_b.value = src[0]
        for _ in range(13 * n + 40):
            await ReadOnly()
            took = int(dut.st_req.value)
            await RisingEdge(dut.clk)
            if took:
                pos += 1
                if pos >= 12:
                    dut.sl_v.value = 0
                else:
                    dut.sl_b.value = src[pos]
        su.record(False)
        dut.sl_v.value = 0
        tr = [(c, bus & 3, oe & 3) for c, bus, oe, _ in su.trace]
        edges = [(c1, a, b) for (c0, a, o0), (c1, b, o1) in zip(tr, tr[1:]) if a != b and o0 == 3 and o1 == 3]
        both = [e for e in edges if (e[1] ^ e[2]) == 3]
        gaps = sorted({e1[0] - e0[0] for e0, e1 in zip(edges[1:], edges[2:-1])})
        dbits = [b & 1 for _, _, b in edges]
        ok = len(edges) >= 10 and gaps == [n] and not both and find_run(dbits, src[2:10])[0] is not None
        if not ok:
            bad.append((n, len(edges), gaps, both[:2], dbits[:14], src))
    dut._log.info(f"SU tbl DIVI sweep: 254 values (2 to 255), failures {len(bad)}: {bad[:4]}")
    assert su.pad_ok()
    assert not bad, bad[:4]

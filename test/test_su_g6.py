# 칩 uio 핀에서 Protocol Block 의 시작 패턴(이 패턴 뒤부터 단어)과 무전이 감시(n clock 동안 변화 없음)를 판정하는 시험
"""G6 (PE_SU_ABSORB_PLAN 28.13): start pattern and quiet watch, page 3 (LEN 0x88) of the unit:
sel 24 SPVL, 25 {sp_on, 0, 0, 0, SPV[11:8]}, 26 SPML, 27 SPM[11:8], 28 QIET.

- test_su_g6_start_pattern: the bench drives bits on P6/P7 with the lane pair code (SLNK pair_rx,
  as test_su_sym), a 9-bit pattern 0x1D5 under mask 0x1FF (no protocol's): first noise and the
  pattern with one bit wrong and a byte 0x99, then noise, the pattern and three bytes. Only the
  three bytes come out (the wrong pattern opens nothing, the noise and the pattern are not data).
  An RX flush undoes the match: the next burst (noise, pattern, two bytes) gives just its bytes.
- test_su_g6_quiet: QIET 40 on lane rxp (P6). The bench changes P6 every 40 clocks (39 clocks
  without a change) for a while: FLAG bit 7 stays 0; then it holds P6: the flag rises exactly 44
  clocks after the bench's last change (40 plus two synchronizer stages, the Protocol Block's
  input retiming flip-flop since 2026-11-26, and the flag register), and the firmware reads
  it and clears it.
Run: make -B COCOTB_TEST_MODULES=test_su_g6"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from test import Bench  # noqa: E402
from test_su_chip import GL, mem, start_fw, wait_halt  # noqa: E402
from test_su_sym import RXP, drive_pair  # noqa: E402

PAT, MSK, PLEN = 0x1D5, 0x1FF, 9


def pat_bits(v):
    """The pattern on the line: oldest first, so the last bit lands in history bit 0."""
    return [v >> (PLEN - 1 - i) & 1 for i in range(PLEN)]


def byte_bits(xs):
    return [x >> i & 1 for x in xs for i in range(8)]


def noise(rnd, n):
    while True:
        b = [rnd.randrange(2) for _ in range(n)]
        h, ok = 0, True
        for x in b:
            h = ((h << 1) | x) & 0xFFF
            if (h ^ PAT) & MSK == 0:
                ok = False
        if ok:
            return b


PATTERN_FW = f"""
        ldi r0, 0x06
        pbwrite PINS, r0        ; rxp 6
        ldi r0, 0x88
        pbwrite LEN, r0         ; page 3, 8-bit words
        ldi r0, {PAT & 0xFF}
        pbwrite 24, r0          ; SPVL
        ldi r0, {MSK & 0xFF}
        pbwrite 26, r0          ; SPML
        ldi r0, {MSK >> 8}
        pbwrite 27, r0          ; SPMH
        ldi r0, {0x80 | PAT >> 8}
        pbwrite 25, r0          ; SPVH, sp_on
        ldi r0, 0x08
        pbwrite LEN, r0         ; page 2
        ldi r0, 0x08
        pbwrite 27, r0          ; SLNK pair_rx
        ldi r0, 0x84
        pbwrite CTRL, r0        ; on, LSB first
        ldi r4, 0xC0
        ldi r5, 3
rd1:    pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        djnz r5, rd1
        ldi r0, 0x02
        pbwrite CMD, r0         ; RX flush: the match is undone
        ldi r5, 2
rd2:    pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        djnz r5, rd2
        halt
"""


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_g6_start_pattern(dut):
    rnd = random.Random(606)
    b = Bench(dut)
    await b.start()
    b.drive(RXP, 0)
    b.drive(RXP + 1, 0)
    await start_fw(b, PATTERN_FW)
    await ClockCycles(dut.clk, 800)
    wrong = PAT ^ 0x010
    burst0 = noise(rnd, 23) + pat_bits(wrong) + byte_bits([0x99])
    burst1 = noise(rnd, 17) + pat_bits(PAT) + byte_bits([0x3C, 0xA5, 0x0F])
    burst2 = noise(rnd, 29) + pat_bits(PAT) + byte_bits([0x6E, 0x81])
    for k, bits in enumerate((burst0, burst1)):
        await drive_pair(b, bits, 73_000)
        await ClockCycles(dut.clk, 200)
    await ClockCycles(dut.clk, 2000)                 # the firmware flushes after the third word
    await drive_pair(b, burst2, 73_000)
    await wait_halt(b, timeout_us=200)
    got = await mem(b, 0xC0, 5)
    dut._log.info(f"SU G6 start pattern: words {[hex(x) for x in got]}")
    assert got == [0x3C, 0xA5, 0x0F, 0x6E, 0x81], [hex(x) for x in got]


QUIET_FW = """
        ldi r0, 0x06
        pbwrite PINS, r0        ; rxp 6
        ldi r0, 0x88
        pbwrite LEN, r0         ; page 3
        ldi r0, 40
        pbwrite 28, r0          ; QIET 40
        ldi r0, 0x84
        pbwrite CTRL, r0
        ldi r6, 0x80
wq:     pbread r1, FLAG
        and r1, r6
        jz wq
        ldi r4, 0xC0
        st r1, [r4]         ; FLAG bit 7 seen
        ldi r0, 0
        pbwrite 28, r0          ; watch off (the line is still quiet: a clear alone would set it again)
        ldi r0, 0x80
        pbwrite FLAG, r0        ; clear it
        pbread r1, FLAG
        addi r4, 1
        st r1, [r4]
        halt
"""


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_g6_quiet(dut):
    b = Bench(dut)
    await b.start()
    b.drive(RXP, 0)
    await start_fw(b, QUIET_FW)
    q = dut.user_project.u_pblock.qflag
    level, rise_at, last_change = 0, None, None
    for c in range(40 * 30 + 200):
        await RisingEdge(dut.clk)
        await ReadOnly()
        if int(q.value) and rise_at is None:
            rise_at = c
        await Timer(1, "ns")
        if c < 40 * 30 and c % 40 == 0:
            level ^= 1
            b.drive(RXP, level)
            last_change = c
    await wait_halt(b, timeout_us=200)
    seen = await mem(b, 0xC0, 2)
    delay = None if rise_at is None or last_change is None else rise_at - last_change
    dut._log.info(f"SU G6 quiet: flag rose {delay} clocks after the last change (QIET 40), "
                  f"FLAG read {hex(seen[0])}, after the clear {hex(seen[1])}")
    assert rise_at is not None and rise_at > 40 * 29, rise_at
    # 40 clocks without a change, plus the input synchronizer (two flip-flops), the Protocol Block's
    # input retiming flip-flop (su_pin_s, 2026-11-26: 43 before it) and the flag register
    assert delay == 44, delay
    assert seen[0] & 0x80 and not seen[1] & 0x80, seen


LOWER_FW = """
        ldi r0, 0x06
        pbwrite PINS, r0        ; rxp 6
        ldi r0, 0x84
        pbwrite CTRL, r0
        ldi r0, 0x88
        pbwrite LEN, r0         ; page 3
        ldi r0, 40
        pbwrite 28, r0          ; QIET 40 on a quiet line: counts from this write
        ldi r0, 0x80
w1:     pbread r1, FLAG
        and r1, r0
        jz w1
        ldi r1, 250
        pbwrite 28, r1          ; QIET 250 first (with 40 the flag would set again: the line is still quiet)
        pbwrite FLAG, r0        ; then clear
        ldi r5, {loops}
dl:     djnz r5, dl         ; the count passes 40
        ldi r0, 40
        pbwrite 28, r0          ; lowered below the count: the flag in the next clock
        ldi r0, 0x80
w2:     pbread r1, FLAG
        and r1, r0
        jz w2
        halt
"""


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_g6_quiet_lowered(dut):
    """Review of 8b935645 (sub2): the count starts at the QIET write on a quiet line (the flag
    40 clocks after writing 40), and QIET lowered below the running count sets the flag in the
    next clock (control g6_quiet_equal_only: an equality compare would wait for a change)."""
    b = Bench(dut)
    await b.start()
    b.drive(RXP, 1)
    await start_fw(b, LOWER_FW.format(loops=40))
    u = dut.user_project.u_pblock
    events, last_q, last_f, c = [], 0, 0, 0
    while c < 6000:
        await RisingEdge(dut.clk)
        await ReadOnly()
        q, f, cnt = int(u.qiet.value), int(u.qflag.value), int(u.q_cnt.value)
        if q != last_q:
            events.append(("qiet", c, q, cnt))
            last_q = q
        if f and not last_f:
            events.append(("flag", c, q, cnt))
        last_f = f
        c += 1
        if len([e for e in events if e[0] == "flag"]) == 2:
            break
    await Timer(1, "ns")
    await wait_halt(b, timeout_us=200)
    dut._log.info(f"SU G6 quiet lowered: events {events}")
    w40 = next(e for e in events if e[0] == "qiet" and e[2] == 40)
    f1 = next(e for e in events if e[0] == "flag" and e[1] >= w40[1])
    low = [e for e in events if e[0] == "qiet" and e[2] == 40 and e[1] > f1[1]][0]
    f2 = next(e for e in events if e[0] == "flag" and e[1] >= low[1])
    assert f1[1] - w40[1] == 40, (w40, f1)
    assert low[3] >= 40 and f2[1] - low[1] <= 1, (low, f2)


QPAIR_FW = """
        ldi r0, 0x06
        pbwrite PINS, r0        ; rxp 6 (the pair is P6, P7)
        ldi r0, 0x88
        pbwrite LEN, r0         ; page 3
        ldi r0, 0x30
        pbwrite 27, r0          ; SPMH bit 4 qpair (P6 XOR P7), bit 5 qarm1 (count from the first change)
        ldi r0, 40
        pbwrite 28, r0          ; QIET 40
        ldi r0, 0x84
        pbwrite CTRL, r0
        halt
"""


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_g6_quiet_pair(dut):
    """QUIET-PAIR (re-map spw 33): with the pair source the watch counts clocks without a change
    of P6 XOR P7, from the first change after the watch is set. A quiet line before the first
    change sets nothing; P6 alone held while P7 toggles (one lane changing) sets nothing; both held
    sets the flag 40 clocks (+ synchronizer and flag register) after the last change."""
    b = Bench(dut)
    await b.start()
    b.drive(RXP, 0)
    b.drive(RXP + 1, 0)
    await start_fw(b, QPAIR_FW)
    await wait_halt(b)
    q = dut.user_project.u_pblock.qflag
    await ClockCycles(dut.clk, 300)                  # quiet before the first change
    before = int(q.value)
    level7, rise_at, last_change = 0, None, None
    for c in range(40 * 20 + 200):
        await RisingEdge(dut.clk)
        await ReadOnly()
        if int(q.value) and rise_at is None:
            rise_at = c
        await Timer(1, "ns")
        if c < 40 * 20 and c % 30 == 0:               # P7 toggles, P6 held: the XOR changes
            level7 ^= 1
            b.drive(RXP + 1, level7)
            last_change = c
    delay = None if rise_at is None or last_change is None else rise_at - last_change
    dut._log.info(f"SU G6 quiet pair: flag before the first change {before}; flag rose {delay} clocks "
                  f"after the last change")
    assert before == 0, "counted before the first change"
    assert rise_at is not None and rise_at > 40 * 20 - 30, rise_at
    assert delay == 44, delay   # as test_su_g6_quiet: 43 before the input retiming flip-flop

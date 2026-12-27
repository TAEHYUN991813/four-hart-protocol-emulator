# edge 모드(간격 합, 간격 분류 수신, 재동기 표본)의 경계값을 칩 핀에서 보는 새 시험
"""New tests for undecided mutants of the edge modes (docs/pblock.md, sel 24..28 of page 1 and
"Edge-resynchronized sampling"). Everything is driven and read at the pins of the chip and over
the host link; waveforms are given in half clocks (10 ns) and started 2 ns after a rising clock
edge and 2 ns after a falling one, so that both of the two samples of a clock see the edges."""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, RisingEdge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
from test import Bench  # noqa: E402
from test_su_chip import mem, start_fw, wait_halt  # noqa: E402
from test_su_edge import drive_edges, manchester_edges, page1  # noqa: E402

H = 10_000                       # a half clock in ps
PHASES = (2_000, 12_000)         # the start of a waveform after a rising clock edge
LANE = 4
QUIET, FLEV, FEND, LATE, UNDER, OVER, LOST, SERR = 0x80, 0x40, 0x20, 0x10, 8, 4, 2, 1
SYNC = [1, 0] * 8 + [1, 1]       # alternating bits, then a repeated one


def lsb(data):
    return [x >> i & 1 for x in data for i in range(8)]


def pg2(regs):
    """Firmware: page 2 registers (sel, value), then back to page 1."""
    return "        ldi r1, 0x08\n        pbwrite LEN, r1\n" + "".join(
        f"        ldi r1, {v}\n        pbwrite {s}, r1\n" for s, v in regs) + "        ldi r1, 0x80\n        pbwrite LEN, r1\n"


def wr(sel, val):
    return f"        ldi r1, {val}\n        pbwrite {sel}, r1\n"


def frames_fw(n):
    """Firmware: n frames. The words go to 0xC0 and up; per frame 0xA0 + 4k holds the end pointer,
    FLAG, SLNK (page 2) and STAT, read after FLAG.fend and an empty FIFO; then both are cleared."""
    return f"""
        ldi r4, 0xC0
        ldi r2, 0xA0
        ldi r3, {n}
fr:     pbread r1, STAT
        ldi r5, 0x04
        and r1, r5
        jnz chk
        pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        jmp fr
chk:    pbread r1, FLAG
        ldi r5, 0x20
        and r1, r5
        jz fr
dr:     pbread r1, STAT
        ldi r5, 0x04
        and r1, r5
        jnz done
        pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        jmp dr
done:   st r4, [r2]
        addi r2, 1
        pbread r1, FLAG
        st r1, [r2]
        addi r2, 1
        ldi r1, 0x08
        pbwrite LEN, r1
        pbread r1, 27
        st r1, [r2]
        addi r2, 1
        ldi r1, 0x80
        pbwrite 27, r1
        ldi r1, 0x80
        pbwrite LEN, r1
        pbread r1, STAT
        st r1, [r2]
        addi r2, 1
        ldi r1, 0xFF
        pbwrite FLAG, r1
        djnz r3, fr
        halt
"""


async def records(b, n):
    """[(words, FLAG, SLNK, STAT)] of the n frames of frames_fw."""
    rec, data = await mem(b, 0xA0, 4 * n), await mem(b, 0xC0, 64)
    out, at = [], 0
    for k in range(n):
        end = rec[4 * k] - 0xC0
        out.append((data[at:end], *rec[4 * k + 1:4 * k + 4]))
        at = end
    return out


async def begin(b, fw, pins=(LANE,), levels=(1,)):
    for p, v in zip(pins, levels):
        b.drive(p, v)
    await start_fw(b, fw)
    await ClockCycles(b.dut.clk, 400)


async def play(b, pin, level, times, phase):
    await RisingEdge(b.dut.clk)
    await Timer(phase, "ps")
    await drive_edges(b, pin, level, times)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_edge_sums_scaled_and_long(dut):
    """EDGE emode 1: the sum of n intervals in half clocks shifted right by `scale`. For every
    scale one sum that is an exact multiple of 2^scale and one that is one half clock short of the
    next multiple, and pulses of one half clock, with the first edge seen by either of the two
    samples of a clock; and one interval of 33,000 half clocks (above 0x8000)."""
    b = Bench(dut)
    await b.start()
    sums = [(1, 0, [1]), (1, 1, [1])]
    for s in range(1, 8):
        sums += [(1, s, [5 << s]), (1, s, [(6 << s) - 1])]
    sums += [(3, 2, [7, 8, 9]), (3, 0, [1, 1, 1])]
    for phase in PHASES:
        if phase == PHASES[1]:
            sums = sums + [(1, 0, [33_000])]
        want = [sum(iv) >> s for _, s, iv in sums]
        fw = page1(edge=0x40, ecnt=0, rxp=LANE) + "        ldi r4, 0xC0\n"
        for n, s, _ in sums:
            fw += (f"        ldi r0, {s << 5 | n}\n        pbwrite 25, r0\n"
                   + "        pbread r1, RXD\n        st r1, [r4]\n        addi r4, 1\n" * 2)
        await begin(b, fw + "        halt\n")
        t, times = 0, []
        for _, _, iv in sums:
            t += 400 * H
            times.append(t)
            for x in iv:
                t += x * H
                times.append(t)
        await play(b, LANE, 1, times, phase)
        await wait_halt(b)
        w = await mem(b, 0xC0, 2 * len(sums))
        got = [w[2 * i] | w[2 * i + 1] << 8 for i in range(len(sums))]
        assert got == want, (phase, [(x, g, v) for x, g, v in zip(sums, got, want) if g != v])


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_middle_edges_at_every_limit(dut):
    """EDGE emode 2 with MIDMIN = MIDWIN = the bit itself (12 half clocks), ENDGAP 255 and glitch 2:
    a regular Manchester frame comes out whole and ends 255 half clocks after its last edge. A
    pulse of one half clock right after a middle edge is noise closer than `glitch`: the data are
    right and SLNK bit 7 (cviol) is set; the same pulse two half clocks after the middle edge does not set it."""
    b = Bench(dut)
    await b.start()
    data = [0x3C, 0xA5, 0x0F]
    _, rel = manchester_edges(SYNC + lsb(data), 6 * H)
    mid = (len(SYNC) + 10) * 12 * H + 6 * H             # the middle edge of data bit 10
    assert mid in rel
    fw = page1(edge=0x82, ecnt=12, midmin=12, midwin=12, endgap=255, rxp=LANE) + frames_fw(3)
    for phase in PHASES:
        await begin(b, fw)
        for off in (None, 1, 2):
            extra = [] if off is None else [mid + off * H, mid + (off + 1) * H]
            await play(b, LANE, 1, sorted([20 * H + t for t in rel + extra]), phase)
            await Timer(400 * H, "ps")
            # the line is left at the level of the last bit: bring it back to 1 between frames
            await RisingEdge(dut.clk)
            b.drive(LANE, 1)
            await Timer(400 * H, "ps")
        await wait_halt(b)
        got = await records(b, 3)
        assert [r[0] for r in got] == [data] * 3, (phase, got)
        assert [r[1] for r in got] == [FEND] * 3 and [r[3] & 1 for r in got] == [0] * 3, (phase, got)
        assert [r[2] for r in got] == [0, 0x80, 0], (phase, got)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_emode2_nrzi_after_a_two_lane_word(dut):
    """EDGE emode 2 with SMP `nrzi` right after a word on two lanes: one bit per middle edge from one
    lane, no transition = 1, the sync bits are not data, and FLAG shows the frame end alone."""
    b = Bench(dut)
    await b.start()
    data = [0x96, 0x0F, 0xE1]
    level, line = 1, []
    for d in lsb(data):
        level ^= 1 - d
        line.append(level)
    _, rel = manchester_edges(SYNC + line, 6 * H)
    two = wr("DIVI", 2) + wr("W00", 1) + wr("W01", 1) + wr("W10", 1) + wr("W11", 1) + wr("PINS", 0x80 | LANE) + wr("CTRL", 0x8C) \
        + wr("RXW", 0) + "        pbread r1, RXD\n        pbwrite SYNC, r1\n" + wr("CTRL", 0)
    fw = two + wr("SMP", 0x80) + page1(edge=0x80, ecnt=12, midmin=9, midwin=15, endgap=24, rxp=LANE, pins=0x80 | LANE) + frames_fw(1)
    for phase in PHASES:
        await begin(b, fw)
        await play(b, LANE, 1, [40 * H + t for t in rel], phase)
        await wait_halt(b)
        got = await records(b, 1)
        assert got == [(data, FEND, 0, 0x54)], (phase, got)


def nrz(bits, bit_ps, idle=1):
    """Edge times of a level-coded line: the level of each bit for bit_ps."""
    lv, out = idle, []
    for i, x in enumerate(bits):
        if x != lv:
            out.append(round(i * bit_ps))
            lv = x
    return out


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_resync_with_a_large_fraction_base(dut):
    """EDGE emode 3 with a bit of 8 + 100/4000 half clocks: runs of eight equal bits are
    counted right (the fraction carries once in 40 bits, not at every bit), and FLAG shows the frame end alone."""
    b = Bench(dut)
    await b.start()
    data = [0x00, 0xFF, 0x00, 0xC5]
    times = nrz(SYNC[1:] + lsb(data) + [1], 8.025 * H)
    fw = (wr("DIVI", 8) + wr("DIVK", 100) + wr("DIVM", 4000 & 255) + wr("DIVH", (4000 >> 8) << 4)
          + page1(edge=0xC0, ecnt=5, endgap=100, rxp=LANE) + frames_fw(1))
    for phase in PHASES:
        await begin(b, fw)
        await play(b, LANE, 1, [40 * H + t for t in times], phase)
        await wait_halt(b)
        got = await records(b, 1)
        # the idle level after the last byte is taken as bits until ENDGAP: whole words of ones may follow
        assert got[0][0][:4] == data and got[0][0][4:] in ([], [0xFF]) and got[0][1:] == (FEND, 0, 0x54), (phase, got)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_valid_lane_opens_and_closes_frames(dut):
    """LMOD `vln` with a lane rule that rearms: a sync while the valid lane is low starts no frame;
    after a frame that the rule ended, a second sync while the valid lane is still high starts none
    either; after two bits with the valid lane low the next frame is taken."""
    b = Bench(dut)
    await b.start()
    rule, valid = LANE + 1, LANE + 2
    fw = (wr("DIVI", 8) + wr("LEN", 0x08) + wr(24, 0x60) + wr(25, 0x2A) + wr(24, 0x61) + wr(25, 3) + wr(26, 0x10)
          + page1(edge=0xC0, ecnt=5, endgap=200, rxp=LANE) + frames_fw(2))
    bit = 8 * H

    def line(data):
        return nrz(SYNC[1:] + lsb(data) + [1], bit)

    for phase in PHASES:
        await begin(b, fw, (LANE, rule, valid), (1, 0, 0))
        await play(b, LANE, 1, line([0x11, 0x92]), phase)              # valid low: nothing
        await Timer(40 * bit, "ps")
        b.drive(valid, 1)
        await Timer(3 * bit, "ps")
        await play(b, LANE, 1, line([0x35, 0xCA]), phase)              # frame 1, ended by the rule
        await Timer(bit, "ps")
        b.drive(rule, 1)
        await Timer(2 * bit, "ps")
        b.drive(rule, 0)
        await Timer(4 * bit, "ps")
        await play(b, LANE, 1, line([0x5A, 0xA3]), phase)              # valid still high: nothing
        await Timer(4 * bit, "ps")
        b.drive(valid, 0)
        await Timer(6 * bit, "ps")
        b.drive(valid, 1)
        await Timer(3 * bit, "ps")
        await play(b, LANE, 1, line([0x69, 0x87]), phase)              # frame 2, ended by the valid lane
        b.drive(valid, 0)
        await wait_halt(b)
        got = await records(b, 2)
        assert [r[0] for r in got] == [[0x35, 0xCA], [0x69, 0x87]], (phase, got)
        assert got[0][1] & ~FLEV == FEND and got[1][1] & ~FLEV == FEND, (phase, got)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_valid_lane_is_sampled_with_the_bit(dut):
    """LMOD `vln`: "a bit is data while that lane is 1 at it or at the bit before". The valid lane
    falls 5 ns after or 5 ns before the sample of data bit 14 of 16: then bit 15 is data (two words) or
    not (one word), whether the bits are sampled at the rising or the falling clock edge."""
    b = Bench(dut)
    await b.start()
    valid = LANE + 2
    fw = (wr("DIVI", 8) + wr("LEN", 0x08) + wr(26, 0x10)
          + page1(edge=0xC0, ecnt=5, endgap=200, rxp=LANE) + frames_fw(1))
    bits = SYNC[1:] + lsb([0x00, 0xFF])
    times = nrz(bits, 8 * H)
    last = (len(SYNC) - 1 + 8) * 8 * H                     # the edge at the start of data bit 8
    assert last == times[-1]
    seen = {}
    for phase in PHASES:
        # the edge is seen by the next half-clock sample (8 ns later), bit 8 + j is sampled 4 + 8 j half clocks after that
        smp = last + 8_000 + (4 + 8 * 6) * H
        for off in (5_000, -5_000):
            await begin(b, fw, (LANE, LANE + 1, valid), (1, 0, 1))
            await RisingEdge(dut.clk)
            await Timer(phase, "ps")
            t = cocotb.start_soon(drive_edges(b, LANE, 1, times))
            await Timer(smp + off, "ps")
            b.drive(valid, 0)
            await t
            await wait_halt(b)
            seen[phase, off] = (await records(b, 1))[0][0]
    assert seen == {(p, o): [0x00, 0xFF][:2 if o > 0 else 1] for p in PHASES for o in (5_000, -5_000)}, seen


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_lane_event_ends_the_frame_only_with_eend(dut):
    """EDGE bit 4 (`eend`): the lane rule's event (`report`, no `rearm`) ends an emode 3 frame long before
    ENDGAP (255 units of 128 half clocks). With bit 4 off and glitch 8 the same event ends nothing: all
    four bytes come out."""
    b = Bench(dut)
    await b.start()
    rule = LANE + 1
    bit = 8 * H

    def fw(edge, k, gap):
        return (wr("DIVI", 8) + wr("LEN", 0x08) + wr(24, 0x60) + wr(25, 0x4A) + wr(24, 0x61) + wr(25, 3) + wr(26, k)
                + page1(edge=edge, ecnt=5, endgap=gap, rxp=LANE) + frames_fw(1))

    for phase in PHASES:
        for edge, gap, want in ((0xD0, 255, [0x35, 0xCA]), (0xC8, 100, [0x35, 0xCA, 0x5A, 0x96])):
            k = 0
            await begin(b, fw(edge, k, gap), (LANE, rule), (1, 0))
            times = nrz(SYNC[1:] + lsb([0x35, 0xCA, 0x5A, 0x96]) + [1], bit)
            await RisingEdge(dut.clk)
            await Timer(phase, "ps")
            t = cocotb.start_soon(drive_edges(b, LANE, 1, times))
            await Timer((len(SYNC) - 1 + 18) * bit, "ps")      # in data bit 18: two bytes are in
            b.drive(rule, 1)
            await Timer(2 * bit, "ps")
            b.drive(rule, 0)
            await t
            await wait_halt(b)
            got = await records(b, 1)
            words = got[0][0]
            assert words[:len(want)] == want and all(x == 0xFF for x in words[len(want):]), (phase, hex(edge), got)
            assert got[0][1] == FEND | FLEV, (phase, hex(edge), got)

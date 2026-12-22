# 칩 uio 핀에서 출발해 Protocol Block 의 edge 시간 측정과 edge 간격 분류 수신을 외부 파형 기준으로 판정하는 시험
"""G5-a first acceptance test (PE_SU_ABSORB_PLAN 27.3, Hermes 2026-11-25): independent edge-time
checks that start at the chip's uio pins.

The bench drives waveforms that are not Ethernet onto two uio lanes at once, each lane its own
waveform, and the firmware chooses the lane to watch with PINS rxp; only the RX settings change
between runs. Every edge time is known to the bench (the external reference). The start of each
waveform is moved over one clock in 1 ns steps against the rising clock edge, so the edges fall
before and after both sample edges (rising and falling, 10 ns apart). Two checks:

- edge interval sum (EDGE emode 1): the sum of n edge-to-edge intervals, in half clocks, read
  as two RXD words; the intervals are whole half clocks, so it must equal the bench's sum exactly
  (both ends move with the phase on a 10 ns grid), for every phase and for both lanes, while the other lane carries other edges.
- interval classification receive (EDGE emode 2): a Manchester waveform (half bit 60 ns, not a
  10BASE-T rate) with a sync of alternating bits; the bytes read from RXD must equal the bytes
  the bench sent, for every phase and both lanes.

Registers (docs/pblock.md, page 1 = LEN bit 7): sel 24 EDGE {emode[1:0], inv, 0, glitch[3:0]},
25 ECNT {scale[2:0], n[4:0]}, 26 MIDMIN, 27 MIDWIN, 28 ENDGAP (half clocks).
This is RTL simulation evidence only; the physical side (synchronizer flip-flops, the falling
path's setup and hold) is checked by the layout runs, not here.
Run: make -B COCOTB_TEST_MODULES=test_su_edge"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from test import Bench, CLK_PS  # noqa: E402
from test_su_chip import GL, PadWatch, mem, start_fw, wait_halt  # noqa: E402

HALF_PS = CLK_PS // 2
LANES = (4, 6)          # the two uio lanes, used in turn as the watched lane
PHASES = range(0, CLK_PS // 1000)   # start of the waveform after a rising edge, ns


def page1(edge, ecnt=0, midmin=0, midwin=0, endgap=0, rxp=4, rxlen=0, lsb=True, pins=None):
    """Firmware: watch lane rxp (PINS = pins if given), write the page-1 settings, switch the unit on."""
    return f"""
        ldi r0, {rxp if pins is None else pins}
        pbwrite PINS, r0
        ldi r0, {0x80 | (rxlen & 7) << 4}
        pbwrite LEN, r0             ; page 1, rxlen
        ldi r0, {ecnt}
        pbwrite 25, r0
        ldi r0, {midmin}
        pbwrite 26, r0
        ldi r0, {midwin}
        pbwrite 27, r0
        ldi r0, {endgap}
        pbwrite 28, r0
        ldi r0, {edge}
        pbwrite 24, r0
        ldi r0, {0x84 if lsb else 0x80}
        pbwrite CTRL, r0            ; on, clocked, one lane
"""


def read_fw(words):
    """Firmware: read `words` RXD words into data memory from 0xC0, then halt."""
    return f"""
        ldi r4, 0xC0
        ldi r5, {words}
rd:     pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        djnz r5, rd
        halt
"""


async def drive_edges(b, pin, start_level, times_ps):
    """Drive `pin` from `start_level`, toggling at the given times (ps after the call)."""
    level, t0 = start_level, 0
    for t in times_ps:
        if t > t0:
            await Timer(t - t0, "ps")
        level ^= 1
        b.drive(pin, level)
        t0 = t


def manchester_edges(bits, half_ps, idle=1):
    """Edge times (ps from the start) and the start level for Manchester bits: the level after
    the middle edge of a cell is the bit; a cell boundary has an edge when two bits are equal."""
    level, times, t = idle, [], 0
    for b in bits:
        first = 1 - b                 # first half of the cell
        if level != first:
            times.append(t)
            level = first
        times.append(t + half_ps)     # middle edge
        level = b
        t += 2 * half_ps
    return level, times


async def run_once(b, fw, lane, phase_ns, edges_lane, edges_other, words):
    """Load fw, wait until it runs, then drive both lanes from the same rising edge plus
    phase_ns; return the RXD words the firmware stored."""
    other = LANES[1] if lane == LANES[0] else LANES[0]
    b.drive(lane, 1)
    b.drive(other, 1)
    await start_fw(b, fw)
    await ClockCycles(b.dut.clk, 300)          # settings written, unit on
    await RisingEdge(b.dut.clk)
    if phase_ns:
        await Timer(phase_ns * 1000, "ps")
    t1 = cocotb.start_soon(drive_edges(b, lane, 1, edges_lane))
    t2 = cocotb.start_soon(drive_edges(b, other, 1, edges_other))
    await t1
    await t2
    await wait_halt(b, timeout_us=200)
    return await mem(b, 0xC0, words)


# irregular intervals (ns), not a protocol's grid; the other lane gets another set
INTERVALS = [130, 70, 250, 90, 170, 60, 310, 110]
OTHER = [55, 85, 65, 140, 75, 95, 120, 45, 160, 80]


def cumulative(ns):
    t, out = 200_000, []
    for d in ns:
        t += d * 1000
        out.append(t)
    return out


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_interval_sum(dut):
    """Edge interval sum (EDGE emode 1, scale 0, n = 8) from the chip pins: for both lanes and
    every 1 ns phase over a clock, the sum of the eight intervals after the first edge equals
    the bench's 1,190 ns exactly. Every interval is a whole number of half clocks and both ends
    move with the phase, so on a 10 ns sample grid the sum is exact for every phase; with one
    sample per clock (20 ns grid) it reads 1,180 or 1,200 at some phases (control edge_no_fall
    in controls_su.sh)."""
    b = Bench(dut)
    await b.start()
    n = len(INTERVALS)
    want = sum(INTERVALS)
    fw = lambda lane: page1(edge=0x40, ecnt=n, rxp=lane) + read_fw(2)
    edges = [200_000] + cumulative(INTERVALS)
    bad, seen = [], set()
    for lane in LANES:
        for ph in PHASES:
            w = await run_once(b, fw(lane), lane, ph, edges, cumulative(OTHER), 2)
            got = (w[0] | w[1] << 8) * HALF_PS // 1000
            seen.add(got)
            if got != want:
                bad.append((lane, ph, got))
    dut._log.info(f"SU EDGE interval sum: want {want} ns, measured {sorted(seen)} ns over "
                  f"{len(LANES)} lanes x {len(PHASES)} phases, {len(bad)} different {bad[:4]}")
    assert not bad, bad


SYNC_BITS = [1, 0] * 8 + [1, 1]             # alternating bits, then a repeated bit
DATA = [0x3C, 0xA5, 0x00, 0xFF, 0x96]
HALF_BIT_PS = 60_000


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_classify_receive(dut):
    """Interval classification receive (EDGE emode 2) of a Manchester waveform with a 60 ns half
    bit from the chip pins: the middle edge after at least MIDMIN (9 half clocks, 0.75 bit) is
    the next bit's edge, MIDWIN 15 (1.25 bit) the latest, ENDGAP 24 ends; sync after n = 12
    alternating bits ends at the first repeated bit. For both lanes and every 1 ns phase the
    five bytes read equal the bytes sent (LSB first)."""
    b = Bench(dut)
    await b.start()
    bits = SYNC_BITS + [x >> i & 1 for x in DATA for i in range(8)]
    _, rel = manchester_edges(bits, HALF_BIT_PS)
    edges = [200_000 + t for t in rel]
    fw = lambda lane: (page1(edge=0x80 | 2, ecnt=12, midmin=9, midwin=15, endgap=24, rxp=lane)
                       + read_fw(len(DATA)))
    bad = []
    for lane in LANES:
        for ph in PHASES:
            got = await run_once(b, fw(lane), lane, ph, edges, cumulative(OTHER), len(DATA))
            if got != DATA:
                bad.append((lane, ph, [hex(x) for x in got]))
    dut._log.info(f"SU EDGE classify receive: {len(LANES)} lanes x {len(PHASES)} phases, "
                  f"{len(bad)} wrong {bad[:4]}")
    assert not bad, bad


# Page and owner (director condition, 2026-11-25): hart 0 owns the unit and leaves it on page 1
# with EDGE = 0x0A; the host hands the unit to hart 1 (SU_OWN 1); hart 0, no longer the owner,
# tries LEN 0x80 and EDGE 0x77; then hart 1 reads LEN, writes and reads sel 24 on page 0, and
# reads EDGE on page 1. Hand-offs: data memory 0x10 = 1 when hart 0 is done (the host reads it;
# a DATA_W while harts run is dropped), P7 high from the host when the owner has changed, event 4
# from hart 0 to hart 1 after hart 0's later writes; results at 0x00..0x03.
PAGE_FW = """
        ldi r0, 0x80
        pbwrite LEN, r0         ; page 1
        ldi r0, 0x0A
        pbwrite 24, r0          ; EDGE = 0x0A (emode 0)
        ldi r0, 1
        st r0, 0x10
        waitp 7, 1          ; the host has moved the unit to hart 1
        ldi r0, 0x80
        pbwrite LEN, r0         ; not the owner any more: no effect
        ldi r0, 0x77
        pbwrite 24, r0          ; no effect
        evs 4
        halt
hart1:  ldi r0, 0x10
        waite r0            ; hart 0's later writes are done
        pbread r1, LEN
        st r1, 0x00         ; bit 7 0: the owner change put the unit on page 0
        ldi r0, 0x33
        pbwrite 24, r0          ; page 0: immediate table byte 0
        pbread r1, 24
        st r1, 0x01
        ldi r0, 0x80
        pbwrite LEN, r0         ; page 1
        pbread r1, 24
        st r1, 0x02         ; EDGE kept from hart 0 (0x0A), not 0x77
        ldi r0, 0x00
        pbwrite LEN, r0
        pbread r1, 24
        st r1, 0x03         ; page 0 again: 0x33
        halt
"""


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_page_owner(dut):
    """A new owner starts on page 0: after SU_OWN moves the unit from hart 0 (which left it on
    page 1) to hart 1, LEN bit 7 reads 0 and sel 24 is the immediate table; the page-1 EDGE keeps
    hart 0's value; writes of hart 0 after it lost the unit (LEN 0x80, EDGE 0x77) have no effect."""
    b = Bench(dut)
    await b.start()
    await b.xfer([0x01, 0])
    b.drive(7, 0)
    await b.xfer([0x46, 0])                        # SU_OWN hart 0
    await b.run_program(text=PAGE_FW, harts=3)
    for _ in range(200):
        if (await mem(b, 0x10, 1))[0] == 1:
            break
        await ClockCycles(dut.clk, 50)
    await b.xfer([0x46, 1])                        # SU_OWN hart 1
    b.drive(7, 1)
    await wait_halt(b, 0xC0)
    got = await mem(b, 0x00, 4)
    dut._log.info(f"SU EDGE page and owner: LEN after the change {got[0]:#04x}, sel 24 page 0 {got[1]:#04x}, "
                  f"EDGE {got[2]:#04x}, sel 24 page 0 again {got[3]:#04x}")
    assert got[0] & 0x80 == 0 and got[1] == 0x33 and got[2] == 0x0A and got[3] == 0x33, [hex(x) for x in got]


# Frame status (STAT bit 0 `frame`), end sticky (FLAG bit 5 `fend`) and noise: the firmware
# waits for `frame`, reads RXD until `fend`, drains the FIFO, then stores the end address at
# 0x08 and STAT at 0x09 (frame must read 0 after the end).
FRAME_FW = """
        ldi r6, 0x01
wf:     pbread r1, STAT
        and r1, r6
        jz wf               ; wait for the frame bit
        ldi r4, 0xC0
        ldi r6, 0x04        ; STAT rx empty
        ldi r7, 0x20        ; FLAG fend
lp:     pbread r1, STAT
        and r1, r6
        jnz chk
        pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        jmp lp
chk:    pbread r1, FLAG
        and r1, r7
        jz lp
dr:     pbread r1, STAT
        and r1, r6
        jnz done
        pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        jmp dr
done:   pbread r1, STAT
        st r1, 0x09
        mov r1, r4
        st r1, 0x08
        halt
"""


def noise_edges(t0_ps, t1_ps, seed):
    """Edges between t0 and t1 whose gaps avoid the middle-edge window (90 to 150 ns): 20 to
    80 ns or 160 to 400 ns, so no run of middle edges can form a sync."""
    import random
    r, t, out = random.Random(seed), t0_ps, []
    while True:
        t += (r.randint(20, 80) if r.random() < 0.6 else r.randint(160, 400)) * 1000
        if t >= t1_ps:
            return out
        out.append(t)


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_frame_noise(dut):
    """emode 2 frame status and end, from the chip pins (plan 25 and 27.6): noise edges before
    the frame (gaps outside the middle-edge window) do not start a frame; then a Manchester frame
    of five bytes followed by 0, 1, 8 or 20 more bits ends either by ENDGAP (no more edges) or
    by a middle edge later than MIDWIN (one edge 200 ns after the last). The firmware sees STAT
    `frame` set, reads 5 + bits // 8 bytes (an unfinished word is dropped), the first five equal
    to the bytes sent, sees FLAG `fend`, and STAT `frame` reads 0 after the end."""
    import random
    b = Bench(dut)
    await b.start()
    lane = LANES[0]
    fw = page1(edge=0x80 | 2, ecnt=12, midmin=9, midwin=15, endgap=24, rxp=lane) + FRAME_FW
    bad, n = [], 0
    for tail in (0, 1, 8, 20):
        for end in ("endgap", "late"):
            for ph in (0, 7, 13):
                r = random.Random(tail * 100 + ph)
                extra = [r.randrange(2) for _ in range(tail)]
                bits = SYNC_BITS + [x >> i & 1 for x in DATA for i in range(8)] + extra
                level, rel = manchester_edges(bits, HALF_BIT_PS)
                start = 3_000_000
                pre = noise_edges(200_000, start - 400_000, tail * 10 + ph)
                # the line level before the frame must be 1 (manchester_edges starts from 1)
                if len(pre) % 2:
                    pre.append(start - 300_000)
                edges = pre + [start + t for t in rel]
                if end == "late":
                    edges.append(edges[-1] + 200_000)
                got_b, cnt_st = await run_frame(b, fw, lane, ph, edges, 5 + tail // 8)
                n += 1
                want_n = 5 + tail // 8
                ok = (cnt_st[0] - 0xC0 == want_n and got_b[:5] == DATA and cnt_st[1] & 1 == 0)
                if not ok:
                    bad.append((tail, end, ph, cnt_st[0] - 0xC0, [hex(x) for x in got_b], hex(cnt_st[1])))
    dut._log.info(f"SU EDGE frame and noise: {n} cases (tail 0/1/8/20 bits, end by ENDGAP or a late "
                  f"middle edge, 3 phases, noise before), {len(bad)} wrong {bad[:3]}")
    assert not bad, bad


async def run_frame(b, fw, lane, phase_ns, edges, words):
    other = LANES[1] if lane == LANES[0] else LANES[0]
    b.drive(lane, 1)
    b.drive(other, 1)
    await start_fw(b, fw)
    await ClockCycles(b.dut.clk, 300)
    await RisingEdge(b.dut.clk)
    if phase_ns:
        await Timer(phase_ns * 1000, "ps")
    await drive_edges(b, lane, 1, edges)
    await wait_halt(b, timeout_us=200)
    return await mem(b, 0xC0, words), await mem(b, 0x08, 2)


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_same_pin_released(dut):
    """Receive on the transmit lane (txp = rxp = 6) with PINS bit 7 rel_idle: between frames the
    unit releases its data lane, so the edges driven from outside reach the receiver (half
    duplex on one pin). Without rel_idle the unit would drive the lane at its idle level."""
    b = Bench(dut)
    await b.start()
    lane = 6
    bits = SYNC_BITS + [x >> i & 1 for x in DATA for i in range(8)]
    _, rel = manchester_edges(bits, HALF_BIT_PS)
    edges = [200_000 + t for t in rel]
    fw = (page1(edge=0x80 | 2, ecnt=12, midmin=9, midwin=15, endgap=24, rxp=lane,
                pins=0x80 | lane << 4 | lane) + read_fw(len(DATA)))
    bad = []
    for ph in (0, 5, 10, 15):
        got = await run_once(b, fw, lane, ph, edges, cumulative(OTHER), len(DATA))
        if got != DATA:
            bad.append((ph, [hex(x) for x in got]))
    dut._log.info(f"SU EDGE same pin, rel_idle: 4 phases, {len(bad)} wrong {bad[:2]}")
    assert not bad, bad


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_interval_scale(dut):
    """Edge interval sum with a scale and at saturation (EDGE emode 1): the eight intervals of
    INTERVALS (119 half clocks) with scale 0 to 3 read floor(119 / 2^scale) for both lanes and
    three phases; one interval of 700 us (70,000 half clocks) with scale 0 reads 0xFFFF and with
    scale 1 reads 35,000."""
    b = Bench(dut)
    await b.start()
    halfs = sum(INTERVALS) * 1000 // HALF_PS
    edges = [200_000] + cumulative(INTERVALS)
    bad = []
    for scale in range(4):
        for lane in LANES:
            for ph in (0, 9, 17):
                fw = page1(edge=0x40, ecnt=scale << 5 | len(INTERVALS), rxp=lane) + read_fw(2)
                w = await run_once(b, fw, lane, ph, edges, cumulative(OTHER), 2)
                got, want = w[0] | w[1] << 8, halfs >> scale
                if got != want:
                    bad.append((scale, lane, ph, got, want))
    for scale, want in ((0, 0xFFFF), (1, 35_000)):
        fw = page1(edge=0x40, ecnt=scale << 5 | 1, rxp=LANES[0]) + read_fw(2)
        w = await run_once(b, fw, LANES[0], 3, [200_000, 200_000 + 700_000_000], [], 2)
        got = w[0] | w[1] << 8
        if got != want:
            bad.append(("long", scale, got, want))
    dut._log.info(f"SU EDGE interval scale and saturation: {len(bad)} wrong {bad[:4]}")
    assert not bad, bad


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_board_examples(dut):
    """The two G5-a board examples run as written (plan 29.1): firmware/edge_rx.pe receives two
    Manchester frames with a 120 ns half bit on P6 (five bytes, then three) and stores each frame's
    bytes at 0xA0, the count at 0x00 and the frame count at 0x01; firmware/edge_learn.pe measures
    a 1 Mbit/s 0x55 UART stream on P6 as eight sums of eight one-bit intervals, each 800 half
    clocks (8 us). The unit drives no uio pin in either (uio_oe stays 0)."""
    b = Bench(dut)
    await b.start()
    lane = 6
    oe_seen = [0]

    async def watch_oe():
        while True:
            await RisingEdge(dut.clk)
            oe_seen[0] |= int(dut.uio_oe.value)
    w = cocotb.start_soon(watch_oe())
    # edge_rx.pe
    b.drive(lane, 1)
    b.drive(4, 1)
    await b.xfer([0x01, 0])
    await b.xfer([0x46, 0])
    await b.run_program(name="edge_rx.pe")
    await ClockCycles(dut.clk, 300)
    frames = [DATA, [0x81, 0x42, 0x7E]]
    for k, data in enumerate(frames):
        bits = SYNC_BITS + [x >> i & 1 for x in data for i in range(8)]
        _, rel = manchester_edges(bits, 120_000)
        await RisingEdge(dut.clk)
        await drive_edges(b, lane, 1, [100_000 + t for t in rel])
        await Timer(3, "us")
        head = await mem(b, 0x00, 2)
        got = await mem(b, 0xA0, len(data))
        assert head == [len(data), k + 1] and got == data, (k, head, [hex(x) for x in got])
    rx_oe = oe_seen[0]
    # edge_learn.pe
    await b.xfer([0x01, 0])
    await b.run_program(name="edge_learn.pe")
    await ClockCycles(dut.clk, 300)
    bit_ps, edges, t = 1_000_000, [], 100_000
    level = 1
    for _ in range(9):
        for v in [0] + [0x55 >> i & 1 for i in range(8)] + [1]:
            if v != level:
                edges.append(t)
                level = v
            t += bit_ps
    await RisingEdge(dut.clk)
    await drive_edges(b, lane, 1, edges)
    await wait_halt(b, timeout_us=400)
    raw = await mem(b, 0x00, 18)
    sums = [raw[2 + 2 * k] | raw[3 + 2 * k] << 8 for k in range(8)]
    w.kill()
    dut._log.info(f"SU EDGE board examples: edge_rx.pe {len(frames)} frames right, edge_learn.pe count {raw[0]}, "
                  f"sums {sums} half clocks; uio_oe seen {oe_seen[0]:#04x} (receive {rx_oe:#04x})")
    assert raw[0] == 8 and sums == [800] * 8, (raw[0], sums)
    assert oe_seen[0] == 0, hex(oe_seen[0])


# Page 2 window to the shared sub-modules (PE_SU_ABSORB_PLAN 28.1): XIDX at sel 24, XDAT at
# sel 25 (a read or a write steps XIDX). pe_pulse at 0x00.. (A_PER0, A_PER1), pe_frule at 0x40..
# (val[0], val[1]), pe_sym at 0x80.. (0x88 A_FAL, 0x89 A_FAH). Results at 0x00..0x0B.
WINDOW_FW = """
        ldi r0, 0x08
        pbwrite LEN, r0         ; page 2
        ldi r0, 0x00
        pbwrite 24, r0          ; XIDX pe_pulse 0
        ldi r0, 0x11
        pbwrite 25, r0
        ldi r0, 0x22
        pbwrite 25, r0          ; XIDX stepped to 1
        ldi r0, 0x40
        pbwrite 24, r0
        ldi r0, 0x33
        pbwrite 25, r0
        ldi r0, 0x34
        pbwrite 25, r0
        ldi r0, 0x88
        pbwrite 24, r0
        ldi r0, 0x44
        pbwrite 25, r0
        ldi r0, 0x45
        pbwrite 25, r0
        ldi r0, 0x00
        pbwrite 24, r0
        pbread r1, 25
        st r1, 0x00
        pbread r1, 25
        st r1, 0x01
        ldi r0, 0x40
        pbwrite 24, r0
        pbread r1, 25
        st r1, 0x02
        pbread r1, 25
        st r1, 0x03
        ldi r0, 0x88
        pbwrite 24, r0
        pbread r1, 25
        st r1, 0x04
        pbread r1, 25
        st r1, 0x05
        pbread r1, 24
        st r1, 0x06         ; XIDX after two reads: 0x8A
        pbread r1, 26
        st r1, 0x07         ; page 2 sel 26: 0
        ldi r0, 0x00
        pbwrite LEN, r0         ; page 0
        ldi r0, 0x5A
        pbwrite 24, r0          ; immediate table byte 0
        pbread r1, 24
        st r1, 0x08
        ldi r0, 0x80
        pbwrite LEN, r0         ; page 1
        pbread r1, 24
        st r1, 0x09         ; EDGE untouched: 0
        ldi r0, 0x88
        pbwrite LEN, r0         ; page 3 (G6)
        ldi r0, 0x77
        pbwrite 24, r0          ; SPVL
        pbread r1, 24
        st r1, 0x0A         ; reads 0x77
        ldi r0, 0x00
        pbwrite LEN, r0
        pbread r1, 24
        st r1, 0x0B         ; page 0 table byte still 0x5A
        halt
"""


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_page2_window(dut):
    """The page 2 window reaches the three shared sub-modules: writes through XDAT step XIDX and
    land in pe_pulse, pe_frule and pe_sym; reads give them back and step XIDX too; page 2 sel 26
    reads 0; pages 0 and 1 keep their registers; page 3 (G6 start pattern, since 2026-11-26)
    keeps its own register (SPVL) and leaves page 0's table byte alone."""
    b = Bench(dut)
    await b.start()
    await start_fw(b, WINDOW_FW)
    await wait_halt(b)
    got = await mem(b, 0x00, 12)
    # pe_sym FAH holds fill symbol bits [9:8] only (docs/pblock.md G12 table): 0x45 reads 0x01
    want = [0x11, 0x22, 0x33, 0x34, 0x44, 0x01, 0x8A, 0x00, 0x5A, 0x00, 0x77, 0x5A]
    dut._log.info(f"SU EDGE page 2 window: {[hex(x) for x in got]}")
    assert got == want, ([hex(x) for x in got], [hex(x) for x in want])


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_page2_owner(dut):
    """The owner change clears both page bits (LEN 7 and 3): PAGE_FW with hart 0 leaving the unit on
    page 2 (LEN 0x08; its write of 0x0A goes to XIDX); after SU_OWN 1 hart 1 reads LEN with bits
    7 and 3 at 0, writes and reads 0x33 on page 0, and page 1 EDGE reads 0."""
    b = Bench(dut)
    await b.start()
    fw = PAGE_FW.replace("        ldi r0, 0x80\n        pbwrite LEN, r0         ; page 1\n        ldi r0, 0x0A",
                         "        ldi r0, 0x08\n        pbwrite LEN, r0         ; page 2\n        ldi r0, 0x0A", 1)
    assert fw != PAGE_FW
    b.drive(7, 0)
    await b.xfer([0x01, 0])
    await b.xfer([0x46, 0])
    await b.run_program(text=fw, harts=3)
    for _ in range(200):
        if (await mem(b, 0x10, 1))[0] == 1:
            break
        await ClockCycles(dut.clk, 50)
    await b.xfer([0x46, 1])
    b.drive(7, 1)
    await wait_halt(b, 0xC0)
    got = await mem(b, 0x00, 4)
    dut._log.info(f"SU EDGE page 2 and owner: {[hex(x) for x in got]}")
    assert got[0] & 0x88 == 0 and got[1] == 0x33 and got[2] == 0x00 and got[3] == 0x33, [hex(x) for x in got]


# Frame rules in the chip (pe_frule through the page 2 window, G10): line 0 = first byte must
# be 0x3C, else drop the rest (neg, drop, len 1, slot 0); line 1 = report when the second byte
# is 0xA5 (report, len 1, slot 1). Per frame k: the word count at 0x10 + k, the hits (page 2
# sel 26) at 0x18 + k.
FRULE_CFG = [(0x40, [0x3C, 0xA5]), (0x48, [0xFF, 0xFF]), (0x50, [0, 0, 0x91]), (0x54, [1, 1, 0x41])]


def frule_fw(nframes, rules=None):
    cfg = "".join(f"        ldi r0, {a}\n        pbwrite 24, r0\n" + "".join(f"        ldi r0, {v}\n        pbwrite 25, r0\n" for v in vals)
                  for a, vals in (FRULE_CFG if rules is None else rules))
    return ("        ldi r0, 0x08\n        pbwrite LEN, r0         ; page 2\n" + cfg
            + page1(edge=0x80 | 2, ecnt=12, midmin=9, midwin=15, endgap=24, rxp=LANES[0]) + f"""
        ldi r5, 0x10
        ldi r3, {nframes}
fr:     ldi r6, 0x01
wf:     pbread r1, STAT
        and r1, r6
        jz wf
        ldi r2, 0
        ldi r6, 0x04
        ldi r7, 0x20
lp:     pbread r1, STAT
        and r1, r6
        jnz chk
        pbread r1, RXD
        addi r2, 1
        jmp lp
chk:    pbread r1, FLAG
        and r1, r7
        jz lp
dr:     pbread r1, STAT
        and r1, r6
        jnz done
        pbread r1, RXD
        addi r2, 1
        jmp dr
done:   st r2, [r5]
        ldi r0, 0x08
        pbwrite LEN, r0
        pbread r1, 26          ; page 2: the hits of this frame
        ldi r0, 0x80
        pbwrite LEN, r0
        mov r4, r5
        addi r4, 8
        st r1, [r4]
        ldi r1, 0x20
        pbwrite FLAG, r1
        addi r5, 1
        djnz r3, fr
        halt
""")


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_frame_rules(dut):
    """The shared frame-rule module on the classification receive: a frame whose first byte is
    0x3C keeps its five bytes, one whose first byte differs keeps only that byte (the rule drops
    the rest); the report line marks the frames whose second byte is 0xA5, also a dropped one
    (the rule still sees the dropped bytes)."""
    b = Bench(dut)
    await b.start()
    lane = LANES[0]
    frames = [DATA, [0x99] + DATA[1:], [0x3C, 0x11, 0x22, 0x33, 0x44]]
    b.drive(lane, 1)
    b.drive(LANES[1], 1)
    await start_fw(b, frule_fw(len(frames)))
    await ClockCycles(dut.clk, 600)
    for data in frames:
        bits = SYNC_BITS + [x >> i & 1 for x in data for i in range(8)]
        _, rel = manchester_edges(bits, HALF_BIT_PS)
        await RisingEdge(dut.clk)
        await drive_edges(b, lane, 1, [100_000 + t for t in rel])
        await Timer(3, "us")
    await wait_halt(b, timeout_us=200)
    cnt = await mem(b, 0x10, 3)
    hit = await mem(b, 0x18, 3)
    dut._log.info(f"SU EDGE frame rules: words per frame {cnt}, hits {[bin(h) for h in hit]}")
    assert cnt == [5, 1, 5] and hit == [0b10, 0b10, 0b00], (cnt, hit)


# Pulse in the chip (pe_pulse through page 2, G8): RS_WR with VAL lane 0 = 1, lane 1 = 0, then
# P = 500 clocks (the last PER write restarts the count), W = 5; the unit drives no frame and
# releases its lanes between frames (PINS rel_idle, txp 4), so the pulse alone drives P4, P5.
PULSE_FW = """
        ldi r0, 0xC0
        pbwrite PINS, r0        ; rel_idle, txp 4
        ldi r0, 0x08
        pbwrite LEN, r0         ; page 2
        ldi r0, 0x06
        pbwrite 24, r0
        ldi r0, 0x11
        pbwrite 25, r0          ; CTL: RS_WR, VAL = 01
        ldi r0, 0x03
        pbwrite 24, r0
        ldi r0, 5
        pbwrite 25, r0          ; WID 5
        ldi r0, 0x00
        pbwrite 24, r0
        ldi r0, 0xF4
        pbwrite 25, r0
        ldi r0, 0x01
        pbwrite 25, r0
        ldi r0, 0x00
        pbwrite 25, r0          ; PER 500 (this write restarts the count)
        ldi r0, 0x80
        pbwrite CTRL, r0        ; on
        halt
"""


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_pulse_pins(dut):
    """The shared pulse module drives the unit's lanes between frames: P5 is driven low for 5
    clocks every 500 clocks and P4 high (the value 01) while both are enabled, both released
    otherwise; the pad rule holds (P4's rise from released is staged, so both lanes are enabled
    for fewer clocks than W)."""
    b = Bench(dut)
    await b.start()
    pads = PadWatch(b)
    await start_fw(b, PULSE_FW)
    await wait_halt(b)
    rows, c = [], 0
    for _ in range(2200):
        await RisingEdge(dut.clk)
        await ReadOnly()
        rows.append((c, int(dut.uio_oe.value) >> 4 & 3, int(dut.uio_out.value) >> 4 & 3))
        c += 1
    # P5 driven low (enable on, value 0) marks the pulse: a lane going low or released low changes
    # in one edge; P4 going high is staged by the pad rule (value first, enable one clock later)
    low5 = [r[1] >> 1 & 1 and not r[2] >> 1 & 1 for r in rows]
    starts = [r[0] for i, r in enumerate(rows) if low5[i] and (i == 0 or not low5[i - 1])]
    widths = []
    for s0 in starts:
        w = 0
        while s0 + w < len(rows) and low5[s0 + w]:
            w += 1
        widths.append(w)
    vals = {r[2] for r in rows if r[1] == 3}
    gaps = [b2 - a for a, b2 in zip(starts, starts[1:])]
    dut._log.info(f"SU EDGE pulse pins: starts {starts[:5]}, gaps {gaps[:4]}, widths {widths[:4]}, "
                  f"values while enabled {vals}, enables seen {sorted({r[1] for r in rows})}")
    pads.check(dut._log.info, "pulse")
    assert len(starts) >= 4 and set(gaps) == {500} and set(widths[:-1] or widths) == {5} and vals == {1}, \
        (starts, gaps, widths, vals)


# Lane rule with rearm (pe_frule LPAT 0x20 = 0x22: rearm, lane 1 value 0, mask lane 1; LRUN 0x21 = 20):
# P5 (lane rxp + 1) low for 20 clocks in a row ends the frame on P4. Since the loop fix the unit
# takes the rearm one clock after the rules give it (fr_rq); the frame must still end there.
LANE_REARM = [(0x60, [0x22, 20])]


@cocotb.test(timeout_time=400, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_lane_rearm(dut):
    """Frame 1: P5 goes low for 36 clocks from data bit 18 on; the lane rule rearms after 20 of them,
    in byte 2, so only bytes 0 and 1 come out and the rest of the frame is not taken as a sync.
    Frame 2 (P5 high throughout) comes out whole: the rearm left the receiver hunting, not stuck."""
    b = Bench(dut)
    await b.start()
    lane, other = LANES[0], LANES[0] + 1
    b.drive(lane, 1)
    b.drive(other, 1)
    b.drive(LANES[1], 1)
    await start_fw(b, frule_fw(2, LANE_REARM))
    await ClockCycles(dut.clk, 600)
    bits = SYNC_BITS + [x >> i & 1 for x in DATA for i in range(8)]
    _, rel = manchester_edges(bits, HALF_BIT_PS)
    t_low = (len(SYNC_BITS) + 18) * 2 * HALF_BIT_PS

    async def p5_low():
        await Timer(100_000 + t_low, "ps")
        b.drive(other, 0)
        await ClockCycles(dut.clk, 36)
        b.drive(other, 1)

    for k in range(2):
        await RisingEdge(dut.clk)
        t = cocotb.start_soon(p5_low()) if k == 0 else None
        await drive_edges(b, lane, 1, [100_000 + x for x in rel])
        if t:
            await t
        await Timer(3, "us")
    await wait_halt(b, timeout_us=200)
    cnt = await mem(b, 0x10, 2)
    dut._log.info(f"SU EDGE lane rearm: words per frame {cnt}")
    assert cnt == [2, 5], cnt


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_pulse_soft_reset(dut):
    """A soft reset while the pulse drives P4, P5 (W = 250 of P = 500): both enables drop at the
    edge that ends the reset clock, as for the unit's own lanes (docs/pblock.md, Soft reset). The
    reset is retried at other offsets until its clock falls inside a pulse."""
    b = Bench(dut)
    await b.start()
    u = dut.user_project
    fw = PULSE_FW.replace("        ldi r0, 5\n        pbwrite 25, r0          ; WID 5",
                          "        ldi r0, 250\n        pbwrite 25, r0          ; WID 250")
    assert fw != PULSE_FW
    hit = None
    for k in range(6):
        await start_fw(b, fw)
        await wait_halt(b)
        await ClockCycles(dut.clk, 600 + 137 * k)
        seen = []

        async def watch():
            while True:
                await RisingEdge(dut.clk)
                await ReadOnly()
                seen.append((int(u.soft_rst.value), int(u.p_drv.value),   # the pulse's own drive request
                             int(dut.uio_oe.value) >> 4 & 3))

        w = cocotb.start_soon(watch())
        await b.xfer([0x01, 4])
        await ClockCycles(dut.clk, 4)
        w.cancel()
        i = next(j for j, s in enumerate(seen) if s[0])
        if seen[i][1]:
            hit = (k, seen[i - 1:i + 4])
            break
    assert hit is not None, "no soft reset clock fell inside a pulse"
    k, rows = hit
    oe_after = [r[2] for r in rows[2:]]
    dut._log.info(f"SU EDGE pulse soft reset (try {k}): (soft_rst, p_drv, P5P4 enable) from the clock "
                  f"before the reset clock {rows}")
    assert rows[0][2] != 0, rows
    assert all(e == 0 for e in oe_after), f"P4/P5 still enabled after the reset clock: {rows}"


@cocotb.test(timeout_time=50, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_su_edge_pulse_unit_off(dut):
    """The pulse configured but the unit never switched on (no CTRL write, CTRL 0): the unit
    drives no pin, so P4 and P5 stay released (por: CTRL never written -> no unit pin)."""
    b = Bench(dut)
    await b.start()
    fw = PULSE_FW.replace("        ldi r0, 0x80\n        pbwrite CTRL, r0        ; on\n", "")
    assert fw != PULSE_FW
    await start_fw(b, fw)
    await wait_halt(b)
    u = dut.user_project
    drv = oe = 0
    for _ in range(1200):
        await RisingEdge(dut.clk)
        await ReadOnly()
        drv += int(u.p_drv.value)
        oe |= int(dut.uio_oe.value) >> 4 & 3
    dut._log.info(f"SU EDGE pulse unit off: pulse drive requests {drv} clocks, P5P4 enables seen {oe}")
    assert drv > 0, "the pulse did not run, the check sees nothing"
    assert oe == 0, f"P4/P5 driven while the unit is off: {oe}"

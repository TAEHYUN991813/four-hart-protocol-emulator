# 줄 모드(프레임 버퍼 송수신), lane 쌍 수신, 수신 FIFO 의 잘 안 쓰이는 설정을 칩 핀과 호스트 링크에서 보는 새 시험
"""New tests for undecided mutants of the line mode (docs/pblock.md, "Line mode in the chip"), the
lane pair receive (`SLNK` pair_rx) and the flags. Everything is driven and read at the pins of the
chip and over the host link."""
import cocotb
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge, Timer
from late_check import no_late_at_end

from test import Bench  # noqa: E402
from test_su_chip import mem, start_fw, wait_halt  # noqa: E402
from test_su_linemode import (CAP_R, FRAME_W, LINE_W, RX_ARM, RX_DATA, RX_FW, RX_STATUS, TX_FW,  # noqa: E402
                              assemble, bits_of, eth_w, rx_frame)
from test_su_pair import pair_edges  # noqa: E402

DATA = [0x3C, 0xA5, 0x0F, 0x81, 0x00, 0xFF]
QUIET, FLEV, FEND, LATE, UNDER, OVER, LOST, SERR = 0x80, 0x40, 0x20, 0x10, 8, 4, 2, 1
SEND = TX_FW.replace("0xA4", "{ctrl}").replace("        halt\n", """
        ldi r1, {n}
        txframe r1
        txframe r1              ; starts in the first clock the line is free
        halt
""")


async def load(b, fw):
    words, _ = assemble(fw)
    await b.xfer([0x01, 0])
    await b.load(words)


async def pin_rows(b, pins, clocks):
    """Per clock from the call: (enables, values) of the pins as tuples."""
    rows = []
    for _ in range(clocks):
        await RisingEdge(b.dut.clk)
        await ReadOnly()
        oe, out = int(b.dut.uio_oe.value), int(b.dut.uio_out.value)
        rows.append((tuple(oe >> p & 1 for p in pins), tuple(out >> p & 1 for p in pins)))
    return rows


def stretches(rows):
    """[(first clock, [values while the first pin is enabled])]."""
    out, k = [], 0
    while k < len(rows):
        if not rows[k][0][0]:
            k += 1
            continue
        j = k
        while j < len(rows) and rows[j][0][0]:
            j += 1
        out.append((k, [v for _, v in rows[k:j]]))
        k = j
    return out


async def run_frames(b, sets, clocks, pins=(4,)):
    """Soft reset, the line settings, run; the enabled stretches of the pins from the run command on."""
    await b.xfer([0x01, 0])
    await b.xfer([0x01, 4])
    for s in sets:
        await b.xfer([LINE_W, *s])
    t = cocotb.start_soon(pin_rows(b, pins, clocks))
    await b.xfer([0x01, 1])
    rows = await t
    await Timer(1, "ns")
    await wait_halt(b)
    return stretches(rows)


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_fast_start_and_the_free_line(dut):
    """Fast start (line setting 10 bit 7): with the prefix on the first enabled clock comes 3 clocks
    earlier with `lead1` and 2 without, and the frame is the same bit for bit; without the prefix nothing
    changes, also when a prefix count is left in setting 11. The second `txframe` waits until the line is
    free: the two frames never touch."""
    b = Bench(dut)
    await b.start()
    pre_b, pre_l = 0x55, 0xD5
    bad = []
    for lead, cases in ((1, ((1, 0), (1, 1), (1, 3), (0, 1))), (0, ((1, 1),))):
        await load(b, SEND.format(pins=0xCE if lead else 0xC6, ctrl="0xA4", n=len(DATA)))
        await eth_w(b, DATA)
        for on, n in cases:
            sent = ([pre_b] * n + [pre_l] if on else []) + DATA
            got = {}
            for fast in (0, 1):
                got[fast] = await run_frames(b, ([0, 0x80 | on << 1], [10, fast << 7], [11, n << 4, pre_b, pre_l, 0]),
                                             400 + 2 * 32 * len(sent) + 200)
            name = f"lead1 {lead} prefix {on} count {n}"
            if any(len(f) != 2 for f in got.values()):
                bad.append((name, "frames", {k: [(at, len(v)) for at, v in f] for k, f in got.items()}))
                continue
            # without lead1 a first bit of 1 is enabled two clocks late (the output bit goes first, in the
            # unit and again in the pad register)
            k0 = 3 if lead else (1 if sent[0] & 1 else 2)
            size = 32 * len(sent) + (1 if lead else -2 * (sent[0] & 1))
            for fast, fr in got.items():
                for i, (_, v) in enumerate(fr):
                    if len(v) != size or [x[0] for x in v[k0::4]] != bits_of(sent):
                        bad.append((name, f"fast {fast} frame {i + 1}", len(v), size))
            (a0, v0), (a1, _) = got[0]
            (b0, w0), (b1, _) = got[1]
            early = (3 if lead else 2) if on else 0
            if a0 - b0 != early:
                bad.append((name, "clocks", (a0, a1 - a0 - len(v0)), (b0, b1 - b0 - len(w0))))
            dut._log.info(f"OPEN LINE fast: {name}: first enabled clock {a0} and {b0}, gap {a1 - a0 - len(v0)} and {b1 - b0 - len(w0)}")
    assert not bad, bad


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_msb_first_and_two_lanes(dut):
    """The frame feeder with CTRL.lsb 0 sends the high bit of every byte first; with LMOD `llan` and two
    lanes a byte goes out as four pairs, bit 0 on the first lane."""
    b = Bench(dut)
    await b.start()
    data = [0x3C, 0xA5, 0x0F, 0x81, 0x1E, 0xD2]
    await load(b, SEND.format(pins=0xCE, ctrl="0xA0", n=len(data)))
    await eth_w(b, data)
    fr = await run_frames(b, ([0, 0x80], [10, 0]), 1200)
    msb = [x >> i & 1 for x in data for i in range(7, -1, -1)]
    assert [[x[0] for x in v[3::4]] for _, v in fr] == [msb, msb], fr
    # clocked mode, two lanes, LSB first: a pair of bits = two units of 2 clocks
    await load(b, """
        ldi r0, 0xCE
        pbwrite PINS, r0
        ldi r0, 2
        pbwrite DIVI, r0
        ldi r0, 0x08
        pbwrite LEN, r0         ; page 2
        ldi r0, 0x80
        pbwrite 26, r0          ; LMOD llan
        ldi r0, 0
        pbwrite LEN, r0
        ldi r0, 0x8C
        pbwrite CTRL, r0        ; on, clocked, two lanes, LSB first
        ldi r1, 6
        txframe r1
        halt
""")
    fr = await run_frames(b, ([0, 0x80], [10, 0]), 900, pins=(4, 5))
    bits = bits_of(data)
    assert len(fr) == 1 and fr[0][1][3::4] == list(zip(bits[0::2], bits[1::2])), fr


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_crc_skip_of_eight_bytes(dut):
    """Line setting 11 bits 3..0: the first 8 bytes of a frame are not in its CRC."""
    import zlib
    b = Bench(dut)
    await b.start()
    data = [0x3C, 0xA5, 0x0F, 0x81, 0x1E, 0xD2, 0x77, 0x01, 0x4B, 0xE8]
    await load(b, SEND.format(pins=0xCE, ctrl="0xA4", n=len(data)))
    await eth_w(b, data)
    crc32 = [31] + list((0xEDB88320).to_bytes(4, "little")) + list((0xDEBB20E3).to_bytes(4, "little"))
    for skip in (8, 1):
        fr = await run_frames(b, ([0, 0xAC], [1, *crc32], [10, 0, skip]), 1500)
        want = data + list(zlib.crc32(bytes(data[skip:])).to_bytes(4, "little"))
        assert [[x[0] for x in v[3::4]] for _, v in fr] == [bits_of(want)] * 2, (skip, fr)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_tail2_between_and_in_frames(dut):
    """TAIL2 written while the line is free is taken and leaves FLAG `late` 0; written while a frame is
    fed it is refused and sets `late`."""
    b = Bench(dut)
    await b.start()
    await load(b, TX_FW.replace("        halt\n", """
        ldi r4, 0xC0
        ldi r0, 0x08
        pbwrite LEN, r0         ; page 2
        ldi r0, 0x88
        pbwrite 28, r0          ; TAIL2: three units at 0
        pbread r2, FLAG
        st r2, [r4]
        addi r4, 1
        ldi r1, 6
        txframe r1
        ldi r0, 0x9C
        pbwrite 28, r0          ; in the frame
        pbread r2, FLAG
        st r2, [r4]
        halt
""").format(pins=0xCE))
    await eth_w(b, DATA)
    fr = await run_frames(b, ([0, 0x80], [10, 0], [14, 0x91]), 900)
    flags = await mem(b, 0xC0, 2)
    assert len(fr) == 1, fr
    v = [x[0] for x in fr[0][1]]
    assert v[3:3 + 32 * len(DATA):4] == bits_of(DATA) and v[1 + 32 * len(DATA):] == [1] * 20 + [0] * 12, v
    assert flags[0] & LATE == 0 and flags[1] & LATE == LATE, flags


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_receive_buffer_word_by_word(dut):
    """Without SPMH `rbw` a received byte is written together with its pair: after a receive that is
    cancelled in its fourth byte, bytes 0 and 1 are in the buffer and bytes 2 and 3 are as before. The
    odd last byte of a 65-byte frame goes to byte 64."""
    b = Bench(dut)
    await b.start()
    b.drive(6, 1)
    await start_fw(b, RX_FW.replace("ldi r0, 8\n", "ldi r0, 40\n").replace("ldi r0, 40\n        pbwrite 28", "ldi r0, 200\n        pbwrite 28"))
    await wait_halt(b)
    await b.xfer([FRAME_W, 0] + [0xEE] * 8)
    await b.xfer([LINE_W, 0, 0x40])
    await b.xfer([RX_ARM, 1])
    level = 1
    bits = [1, 0, 1, 0, 1, 0, 1, 1] + bits_of(RX_DATA)
    cancel = None
    for k, bit in enumerate(bits):
        if k == 8 + 8 * 3 - 6:             # the command takes effect about 3.4 us from here, in the fourth byte
            cancel = cocotb.start_soon(b.xfer([RX_ARM, 0]))
        if bit != level:
            b.drive(6, bit)
            level = bit
        await Timer(400, "ns")
    await cancel
    b.drive(6, 1)
    await Timer(5, "us")
    st = await b.xfer([RX_STATUS, 0, 0])
    buf = list((await b.xfer([CAP_R, 0] + [0] * 8))[2:])
    assert st[1] & 0xC0 == 0, st
    assert buf == RX_DATA[:2] + [0xEE] * 6, buf
    await start_fw(b, RX_FW)
    await wait_halt(b)
    data = (RX_DATA * 11)[:65]
    done, n, buf = await rx_frame(b, data, 0)
    assert (done, n) == (1, 65) and buf[:66] == data + [0], (done, n, buf[:2], buf[62:66])


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_stuffing_error_of_a_line_mode_frame(dut):
    """FLAG `serr` after a line-mode receive: 1 when a stuff bit was wrong, 0 for the next good frame."""
    b = Bench(dut)
    await b.start()
    b.drive(6, 0)
    fw = RX_FW.replace("        halt\n", """
        ldi r4, 0xC0
        ldi r3, 3
        ldi r5, 0x20
fr:     pbread r1, FLAG
        mov r2, r1
        and r2, r5
        jz fr
        st r1, [r4]
        addi r4, 1
        ldi r1, 0xFF
        pbwrite FLAG, r1
        djnz r3, fr
        halt
""").replace("        ldi r0, 0x84\n", "        ldi r0, 0x54\n        pbwrite STUF, r0        ; receive, a 0 after four ones\n        ldi r0, 0x84\n")
    fw = fw.replace("ldi r0, 40\n", "ldi r0, 52\n")          # ENDGAP 6.5 bits
    await start_fw(b, fw)
    await b.xfer([LINE_W, 0, 0x40])
    good = [0, 1, 1, 1, 1, 0, 0, 1, 0] + [0, 1, 0, 1, 1, 0, 1, 0]          # 0x5E with its stuff bit, then 0x5A
    wrong = [0, 1, 1, 1, 1, 1, 0, 1, 0] + [0, 1, 0, 1, 1, 0, 1, 0]
    for frame in (good, wrong, good):
        await b.xfer([RX_ARM, 1])
        level = 0
        for bit in [1, 0, 1, 0, 1, 0, 1, 1] + frame + [0]:
            if bit != level:
                b.drive(6, bit)
                level = bit
            await Timer(80, "ns")
        await Timer(3, "us")
    await wait_halt(b)
    flags = await mem(b, 0xC0, 3)
    assert [f & (FEND | SERR | OVER) for f in flags] == [FEND, FEND | SERR, FEND], [hex(f) for f in flags]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_quiet_event_at_the_longest_count(dut):
    """SPMH `qevt` with QIET 255: an armed line-mode receive ends with length 0 when the lane has been 0
    for 255 clocks, not while it is 1 and not after 200 clocks."""
    b = Bench(dut)
    await b.start()
    b.drive(6, 1)
    await start_fw(b, RX_FW.replace("        halt\n", """
        ldi r0, 0x88
        pbwrite LEN, r0         ; page 3
        ldi r0, 0x40
        pbwrite 27, r0          ; SPMH qevt
        ldi r0, 255
        pbwrite 28, r0          ; QIET
        halt
"""))
    await wait_halt(b)
    await b.xfer([LINE_W, 0, 0x40])
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 600)
    st = [(await b.xfer([RX_STATUS, 0, 0]))[1:3]]
    for low in (200, 300):
        b.drive(6, 0)
        await ClockCycles(dut.clk, low)
        b.drive(6, 1)
        await ClockCycles(dut.clk, 20)
        st.append((await b.xfer([RX_STATUS, 0, 0]))[1:3])
    assert [(hi >> 6, hi & 7, lo) for hi, lo in st] == [(2, 0, 0), (2, 0, 0), (1, 0, 0)], st


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_residue_setting_is_zero_after_power_on(dut):
    """After power-on, with no soft reset and the residue registers (line settings 6 to 9) not written, a
    frame whose CRC-16 (start value 0, sent as it is) leaves 0 reads crc ok 1."""
    b = Bench(dut)
    await b.start()
    b.drive(6, 1)
    words, _ = assemble(RX_FW)
    await b.load(words)
    await b.xfer([0x01, 1])
    await wait_halt(b)
    await b.xfer([LINE_W, 1, 15, 0x01, 0xA0, 0, 0])
    await b.xfer([LINE_W, 0, 0x50])          # fb_rx, crc_rx, start value 0

    def crc16(data):
        c = 0
        for x in data:
            c ^= x
            for _ in range(8):
                c = c >> 1 ^ (0xA001 if c & 1 else 0)
        return c

    for data in ([0x3C, 0xA5, 0x96], [0x69, 0x5A, 0xA6]):
        for flip in (0, 0x08):
            frame = data + [crc16(data) & 0xFF, crc16(data) >> 8 ^ flip]
            await b.xfer([RX_ARM, 1])
            level = 1
            for bit in [1, 0, 1, 0, 1, 0, 1, 1] + bits_of(frame):
                if bit != level:
                    b.drive(6, bit)
                    level = bit
                await Timer(80, "ns")
            b.drive(6, 1)
            await Timer(3, "us")
            try:
                hi, lo = (await b.xfer([RX_STATUS, 0, 0]))[1:3]
            except ValueError as e:          # an unknown bit on the host link
                raise AssertionError(f"RX_STATUS has no known value: {e}") from None
            assert (hi >> 5, lo) == (2 if flip else 3, 5), (data, flip, hex(hi), lo)


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_lane_pair_flags(dut):
    """Data-strobe bits on two lanes (SLNK `pair_rx`): four bytes with every kind of bit change come out
    and leave SLNK `pdbl` and FLAG `lost` and `over` 0; a change of both lanes at once sets `pdbl`."""
    b = Bench(dut)
    await b.start()
    b.drive(4, 0)
    b.drive(5, 0)
    await start_fw(b, """
        ldi r0, 0xC4
        pbwrite PINS, r0        ; rxp 4, lanes released
        ldi r0, 0x08
        pbwrite LEN, r0         ; page 2, 8-bit words
        ldi r0, 0x08
        pbwrite 27, r0          ; SLNK pair_rx
        ldi r0, 0x84
        pbwrite CTRL, r0
        ldi r4, 0xC0
        ldi r3, 4
w1:     pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        djnz r3, w1
        pbread r1, 27
        st r1, [r4]
        addi r4, 1
        pbread r1, FLAG
        st r1, [r4]
        addi r4, 1
        pbread r1, RXD          ; the byte after both lanes changed at once
        pbread r1, 27
        st r1, [r4]
        halt
""")
    await ClockCycles(dut.clk, 300)
    data = [0x35, 0x00, 0xFF, 0x96]
    bits = bits_of(data)
    t = d = s = 0
    for at, lane, lv in pair_edges(bits, 100_000, 0):
        if at > t:
            await Timer(at - t, "ps")
            t = at
        b.drive(4 + lane, lv)
        d, s = (lv, s) if lane == 0 else (d, lv)
    await Timer(6, "us")
    b.drive(4, d ^ 1)
    b.drive(5, s ^ 1)
    await Timer(400, "ns")
    for k in range(8):
        s ^= 1                                  # eight changes of the second lane: eight equal bits
        b.drive(5, s ^ 1)
        await Timer(100, "ns")
    await wait_halt(b)
    got = await mem(b, 0xC0, 7)
    assert got[:4] == data and got[4] == 0x08 and got[5] & (LOST | OVER) == 0 and got[6] == 0x18, [hex(x) for x in got]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_batch_read_of_an_empty_fifo(dut):
    """RXN (page 2 sel 29): 20 words are received and taken one by one with RXN, each with 0 repeats; the
    RXN of the empty FIFO then reads 0x80."""
    b = Bench(dut)
    await b.start()
    b.drive(6, 1)
    await start_fw(b, """
        ldi r0, 0xC6
        pbwrite PINS, r0        ; rxp 6
        ldi r0, 2
        pbwrite DIVI, r0
        ldi r0, 0x08
        pbwrite LEN, r0         ; page 2, 8-bit words
        ldi r0, 0x84
        pbwrite CTRL, r0        ; clocked mode: a word in for every word out
        ldi r4, 0xC0
        ldi r3, 20
        ldi r5, 0x04
wd:     pbwrite TXD, r3
wt:     pbread r1, STAT
        and r1, r5
        jnz wt
        pbread r1, 29
        st r1, [r4]
        addi r4, 1
        pbread r1, 29
        st r1, [r4]
        addi r4, 1
        djnz r3, wd
        halt
""")
    await wait_halt(b)
    got = await mem(b, 0xC0, 40)
    assert got == [0x00, 0x80] * 20, [hex(x) for x in got]

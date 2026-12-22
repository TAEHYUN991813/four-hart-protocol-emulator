# 독립 Manchester 부호기 모델로 ui[7] 선로를 만들어 10BASE-T 수신기의 복호, FCS, 잡음 무시, 버퍼 상호 차단을 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
import os
import random
import struct
import sys
import zlib

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from eth_frame import build_frame, spi_sequence  # noqa: E402
from test import Bench  # noqa: E402

BIT_PS = 100000  # 10 Mb/s
RXC, RXS, CAP_R = 0x43, 0x44, 0x32


def crc_register(data):
    """Reflected CRC-32 register after data, without the final complement."""
    crc = 0xFFFFFFFF
    for byte in data:
        for k in range(8):
            bit = (byte >> k) & 1
            crc = (crc >> 1) ^ (0xEDB88320 if (crc ^ bit) & 1 else 0)
    return crc


def manchester(frame, ppm=0.0, jitter_ps=0, preamble=7, rng=None):
    """Line level changes (time ps from the frame start, level) for one frame.

    Level 1 is the positive line (TD+ above TD-), as an LVDS receiver reports it.
    Each cell: first half the complement of the bit, second half the bit. After the
    last cell the line is held positive for 300 ns (start of TP_IDL), then idle 0.
    """
    rng = rng or random.Random(1)
    bitp = BIT_PS * (1 + ppm * 1e-6)
    bits = []
    for byte in [0x55] * preamble + [0xD5] + list(frame):
        bits += [(byte >> k) & 1 for k in range(8)]
    ev = []
    level = 0
    t = 0.0

    def put(time, lv):
        nonlocal level
        if lv != level:
            j = rng.uniform(-jitter_ps, jitter_ps) if jitter_ps else 0
            ev.append((time + j, lv))
            level = lv
    for b in bits:
        put(t, 1 - b)
        put(t + bitp / 2, b)
        t += bitp
    put(t, 1)
    put(t + 300000, 0)
    return ev


async def drive_line(b, events, t0_offset_ps=0):
    """Play (time ps, level) changes on ui[7] relative to now (plus an offset)."""
    now = 0.0
    if t0_offset_ps:
        await Timer(int(t0_offset_ps), unit="ps")
    for t, lv in sorted(events):
        dt = int(round(t - now))
        if dt > 0:
            await Timer(dt, unit="ps")
        now = t
        b.ui = (b.ui & 0x7F) | (0x80 if lv else 0)
        b.dut.ui_in.value = b.ui


async def rx_status(b):
    r = await b.xfer([RXS, 0, 0])
    hi, lo = r[1], r[2]
    return {"own": hi >> 7 & 1, "done": hi >> 6 & 1, "fcs_ok": hi >> 5 & 1, "len": (hi & 7) << 8 | lo}


async def read_buffer(b, nbytes):
    nwords = (nbytes + 1) // 2
    r = await b.xfer([CAP_R, 0] + [0] * (2 * nwords))
    return bytes(r[2:2 + 2 * nwords])[:nbytes]


async def receive(b, frame, **kw):
    """Arm, play one frame, wait for the end, return the status."""
    await b.xfer([RXC, 1])
    st = await rx_status(b)
    assert st["own"] == 1 and st["done"] == 0, f"not armed: {st}"
    await drive_line(b, manchester(frame, **kw), t0_offset_ps=kw.get("rng", random.Random(3)).uniform(0, 20000))
    await Timer(2, unit="us")
    return await rx_status(b)


def frame_of(n, seed=0):
    """A frame of n bytes: n-4 data bytes plus a correct FCS."""
    rng = random.Random(seed)
    body = bytes(rng.randrange(256) for _ in range(n - 4))
    return body + struct.pack("<I", zlib.crc32(body))


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_rx_minimum_frame(dut):
    """A 64-byte Ethernet frame: length 64, FCS good, the whole frame in the buffer."""
    assert crc_register(frame_of(64)) == 0xDEBB20E3, "residue of a frame with its FCS"
    b = Bench(dut)
    await b.start()
    frame = build_frame(bytes.fromhex("020000000001"), bytes.fromhex("0a0b0c0d0e0f"), 0x88B5, b"rx test")
    st = await receive(b, frame)
    dut._log.info(f"status {st}")
    assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": 64}, st
    assert await read_buffer(b, 64) == frame


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_rx_long_frame_keeps_first_128(dut):
    """1518 bytes (largest Ethernet frame): len 1518, FCS good, first 128 bytes stored."""
    b = Bench(dut)
    await b.start()
    frame = frame_of(1518, seed=5)
    st = await receive(b, frame)
    assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": 1518}, st
    assert await read_buffer(b, 128) == frame[:128]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_rx_bad_fcs_and_odd_length(dut):
    b = Bench(dut)
    await b.start()
    frame = bytearray(frame_of(100, seed=7))
    frame[40] ^= 0x10
    st = await receive(b, bytes(frame))
    assert st == {"own": 0, "done": 1, "fcs_ok": 0, "len": 100}, st
    # Odd length inside the buffer: the last even byte lands in a word with a 0 low byte.
    odd = frame_of(61, seed=8)
    st = await receive(b, odd)
    assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": 61}, st
    got = await read_buffer(b, 62)
    assert got == odd + b"\x00", f"\n got {got.hex()}\nwant {(odd + bytes(1)).hex()}"


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_rx_clock_offset_jitter_phase(dut):
    """Frames at -1000..+1000 ppm (spec +-100), +-8 ns jitter, random phase to the chip clock."""
    b = Bench(dut)
    await b.start()
    rng = random.Random(11)
    for i, ppm in enumerate([-1000, -100, 0, 100, 1000, 500, -500]):
        frame = frame_of(64 + 2 * i, seed=20 + i)
        st = await receive(b, frame, ppm=ppm, jitter_ps=8000, rng=rng)
        dut._log.info(f"ppm {ppm}: {st}")
        assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": len(frame)}, (ppm, st)
        assert await read_buffer(b, len(frame)) == frame, ppm


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_rx_ignores_link_pulses_and_noise(dut):
    """Link pulses, an FLP burst and short glitches before the frame must not start or end it."""
    b = Bench(dut)
    await b.start()
    await b.xfer([RXC, 1])
    rng = random.Random(4)
    ev = []
    t = 1e6
    for _ in range(3):  # normal link pulses, 100 ns
        ev += [(t, 1), (t + 100000, 0)]
        t += 50e6
    for k in range(33):  # an FLP burst: 100 ns pulses 62.5 us apart
        ev += [(t, 1), (t + 100000, 0)]
        t += 62.5e6
    for _ in range(300):  # glitches 10 to 60 ns wide, random gaps
        w = rng.uniform(10000, 60000)
        ev += [(t, 1), (t + w, 0)]
        t += rng.uniform(30000, 400000)
    await drive_line(b, ev)
    st = await rx_status(b)
    assert st["own"] == 1 and st["done"] == 0, f"noise ended or started a frame: {st}"
    # Only one preamble byte is too short to lock; still hunting afterwards.
    await drive_line(b, manchester(b"", preamble=0)[:0] + [(0, 0)])
    short = manchester(bytes(4), preamble=1)
    short = [(t_, lv) for t_, lv in short if t_ < 16 * BIT_PS]  # 16 bits: 1 byte 0x55 + SFD
    await drive_line(b, short)
    await drive_line(b, [(1e6, 0)])
    st = await rx_status(b)
    assert st["own"] == 1 and st["done"] == 0, f"short preamble accepted: {st}"
    frame = frame_of(64, seed=9)
    await drive_line(b, manchester(frame, preamble=3))  # 3 preamble bytes are enough
    await Timer(2, unit="us")
    st = await rx_status(b)
    assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": 64}, st
    assert await read_buffer(b, 64) == frame


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_rx_buffer_interlocks(dut):
    """While the receiver owns the buffer, FRAME_W, FRAME_TX and capture arming are ignored;
    arming is ignored while the transmitter is busy; cancel releases the buffer."""
    b = Bench(dut)
    await b.start()
    old = build_frame(b"\xff" * 6, bytes(6), 0x0800, b"old")
    cfg, wr, tx = spi_sequence(old, link_pulses=False)
    await b.xfer(cfg)
    await b.xfer(wr)
    await b.xfer([RXC, 1])
    await b.xfer([0x40, 0] + [0xEE] * 8)          # FRAME_W ignored
    await b.xfer(tx)                              # FRAME_TX ignored
    assert not ((await b.status())[0] & 0x08), "transmitter started while receiving"
    await b.xfer([0x30, 0xFF, 0])
    await b.xfer([0x31])                          # capture arm ignored
    assert (await b.status())[0] & 3 == 0, "capture armed while receiving"
    await b.xfer([RXC, 0])                        # cancel
    st = await rx_status(b)
    assert st["own"] == 0 and st["done"] == 0, st
    assert await read_buffer(b, 64) == old, "buffer changed while the receiver owned it"
    # Transmitter busy: arming is ignored.
    await b.xfer(tx)
    assert (await b.status())[0] & 0x08
    await b.xfer([RXC, 1])
    assert (await rx_status(b))["own"] == 0, "armed while transmitting"
    while (await b.status())[0] & 0x08:
        await Timer(5, unit="us")
    # Capture armed: arming is ignored.
    await b.xfer([0x31])
    await b.xfer([RXC, 1])
    assert (await rx_status(b))["own"] == 0, "armed while the capture is armed"
    await b.xfer([0x33])
    # Soft reset clears the receiver.
    await b.xfer([RXC, 1])
    assert (await rx_status(b))["own"] == 1
    await b.xfer([0x01, 0x04])
    await ClockCycles(dut.clk, 4)
    assert (await rx_status(b)) == {"own": 0, "done": 0, "fcs_ok": 0, "len": 0}


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_rx_jitter_margin_monte_carlo(dut):
    """30 frames, each edge moved by up to +-9 ns, random +-200 ppm and phase: all good.
    The design limit is about +-10 ns per edge (10 ns samples, 75 ns middle/boundary split).
    The same 30 frames with +-14 ns: at least one is not received good."""
    b = Bench(dut)
    await b.start()
    rng = random.Random(2026)
    bad = []
    for i in range(30):
        frame = frame_of(64, seed=100 + i)
        ppm = rng.uniform(-200, 200)
        st = await receive(b, frame, ppm=ppm, jitter_ps=9000, rng=rng)
        ok = st == {"own": 0, "done": 1, "fcs_ok": 1, "len": 64} and await read_buffer(b, 64) == frame
        if not ok:
            bad.append((i, round(ppm), st))
    dut._log.info(f"bad frames: {bad}")
    assert not bad, bad
    # Beyond the design limit: +-14 ns per edge. docs/verification.md says the receiver
    # fails there; at least one of the same 30 frames must be lost or damaged.
    rng = random.Random(2026)
    bad14 = []
    for i in range(30):
        frame = frame_of(64, seed=100 + i)
        ppm = rng.uniform(-200, 200)
        st = await receive(b, frame, ppm=ppm, jitter_ps=14000, rng=rng)
        ok = st == {"own": 0, "done": 1, "fcs_ok": 1, "len": 64} and await read_buffer(b, 64) == frame
        if not ok:
            bad14.append((i, round(ppm), st))
    dut._log.info(f"+-14 ns: {len(bad14)} of 30 frames bad: {bad14}")
    assert bad14, "all 30 frames good at +-14 ns of jitter, beyond the +-10 ns design limit"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_rx_address_filter(dut):
    """LINE_CFG bit 3 with RX_MATCH: frames for another unicast or a multicast address are
    dropped and the receiver hunts again by itself; frames for the chip's address and
    broadcast are taken. With bit 3 clear every frame is taken again."""
    b = Bench(dut)
    await b.start()
    mac = bytes.fromhex("02aabbccddee")
    src = bytes.fromhex("0a0b0c0d0e0f")
    await b.xfer([0x45] + list(mac))
    await b.xfer([0x42, 0x08])  # filter on, line driver off
    other = build_frame(bytes.fromhex("02aabbccddef"), src, 0x88B5, b"last byte differs")
    multi = build_frame(bytes.fromhex("01005e000001"), src, 0x0800, b"multicast")
    mine = build_frame(mac, src, 0x88B5, b"for this chip")
    bcast = build_frame(b"\xff" * 6, src, 0x0806, b"broadcast")
    await b.xfer([RXC, 1])
    for f in (other, multi):
        await drive_line(b, manchester(f))
        await Timer(2, unit="us")
        st = await rx_status(b)
        assert st["own"] == 1 and st["done"] == 0, f"dropped frame ended the receive: {st}"
    await drive_line(b, manchester(mine))
    await Timer(2, unit="us")
    st = await rx_status(b)
    assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": 64}, st
    assert await read_buffer(b, 64) == mine
    st = await receive(b, bcast)
    assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": 64}, st
    assert await read_buffer(b, 64) == bcast
    await b.xfer([0x42, 0x00])  # filter off: any destination
    st = await receive(b, other)
    assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": 64}, st
    assert await read_buffer(b, 64) == other


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_rx_address_filter_every_byte(dut):
    """The filter compares all six destination bytes: a destination that differs from the
    chip's address only in its first byte, or that ends in 0xFF without being broadcast,
    is dropped too (found by mutation testing, docs/mutation.md)."""
    b = Bench(dut)
    await b.start()
    mac = bytes.fromhex("02aabbccddee")
    src = bytes.fromhex("0a0b0c0d0e0f")
    await b.xfer([0x45] + list(mac))
    await b.xfer([0x42, 0x08])  # filter on, line driver off
    await b.xfer([RXC, 1])
    for dst in ("03aabbccddee", "02aabbccddff"):
        f = build_frame(bytes.fromhex(dst), src, 0x88B5, b"not for this chip")
        await drive_line(b, manchester(f))
        await Timer(2, unit="us")
        st = await rx_status(b)
        assert st["own"] == 1 and st["done"] == 0, f"{dst} ended the receive: {st}"


def line_bits(bits, idle):
    """Line changes (time ps, level) for Manchester cells of these bits, starting from the
    line level idle; after the last cell the line is held positive for 300 ns (start of
    TP_IDL), then returns to idle."""
    ev, level, t = [], idle, 0

    def put(time, lv):
        nonlocal level
        if lv != level:
            ev.append((time, lv))
            level = lv
    for bit in bits:
        put(t, 1 - bit)
        put(t + BIT_PS // 2, bit)
        t += BIT_PS
    put(t, 1)
    put(t + 300000, idle)
    return ev


def byte_bits(data):
    return [(byte >> k) & 1 for byte in data for k in range(8)]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_rx_preamble_threshold_exact(dut):
    """Exactly 16 alternating bits before the closing 1 of the SFD start a frame, 14 and
    15 do not, 17 do: the squelch threshold of docs/architecture.md (Receiver: "16 or
    more alternating preamble bits"). Counted from a rising middle edge the count at the
    SFD is odd, so a normal preamble never sits on 16; a line that idles high, or a
    preamble that has lost its first bit, starts the count on a falling middle edge, and
    then it can."""
    b = Bench(dut)
    await b.start()
    frame = frame_of(64, seed=11)
    data = byte_bits(frame)
    run, longest = 1, 1  # no false preamble inside the data
    for x, y in zip(data, data[1:]):
        run = run + 1 if x != y else 1
        longest = max(longest, run)
    assert longest < 14, longest
    cases = [  # (idle level, alternating bits ending in 1, received?)
        (1, [0, 1] * 8, True),
        (1, [0, 1] * 7, False),
        (0, [1, 0] * 7 + [1], False),
        (0, [1, 0] * 8 + [1], True),
    ]
    for idle, alt, ok in cases:
        b.ui = (b.ui & 0x7F) | (0x80 if idle else 0)
        dut.ui_in.value = b.ui
        await ClockCycles(dut.clk, 50)
        await b.xfer([RXC, 1])
        st = await rx_status(b)
        assert st["own"] == 1 and st["done"] == 0, f"not armed: {st}"
        await ClockCycles(dut.clk, 1)  # the same phase to the clock every time
        await drive_line(b, line_bits(alt + [1] + data, idle), t0_offset_ps=5000)
        await Timer(2, unit="us")
        st = await rx_status(b)
        what = f"idle {idle}, {len(alt)} alternating bits"
        dut._log.info(f"{what}: {st}")
        if ok:
            assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": 64}, f"{what}: {st}"
            assert await read_buffer(b, 64) == frame, what
        else:
            assert st == {"own": 1, "done": 0, "fcs_ok": 0, "len": 0}, f"{what}: {st}"
            await b.xfer([RXC, 0])


def stretch(ev, t_from, extra):
    """Every change at or after t_from comes extra ps later."""
    return [(t + extra if t >= t_from else t, lv) for t, lv in ev]


def with_pulse(ev, t_mid, start, width):
    """A short pulse of the opposite level, start ps after the middle edge at t_mid."""
    lv = [v for t, v in ev if t <= t_mid][-1]
    return sorted(ev + [(t_mid + start, 1 - lv), (t_mid + start + width, lv)])


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_rx_squelch_corners(dut):
    """Corners of the receiver's rules (src/pe_eth_rx.v header, docs/architecture.md
    Receiver), each against a preamble of exactly 16 alternating bits: middle edges 140 ns
    apart still count, 150 ns start the count again; an edge one sample (10 ns) after a
    middle edge is no Manchester transition and starts the count again, one 20 ns after
    it is skipped like a cell boundary. Then a cancel clears the length of the last frame,
    and a frame that ends before its first whole byte reports no good FCS even right after
    a good frame."""
    b = Bench(dut)
    await b.start()
    frame = frame_of(64, seed=11)
    data = byte_bits(frame)
    base = line_bits([0, 1] * 8 + [1] + data, 1)        # idle high, 16 alternations
    t_mid = [(k + 0.5) * BIT_PS for k in range(16)]      # middle edges of the preamble
    cases = [
        ("140 ns between middle edges 9 and 10", stretch(base, 10 * BIT_PS, 40000), True),
        ("150 ns between middle edges 9 and 10", stretch(base, 10 * BIT_PS, 50000), False),
        ("pulse 10 ns after middle edge 7", with_pulse(base, t_mid[7], 10000, 10000), False),
        ("pulse 20 ns after middle edge 7", with_pulse(base, t_mid[7], 20000, 10000), True),
    ]
    b.ui |= 0x80
    dut.ui_in.value = b.ui
    for what, ev, ok in cases:
        await ClockCycles(dut.clk, 50)
        await b.xfer([RXC, 1])
        await ClockCycles(dut.clk, 1)
        # edges 15 ns after a rising clock edge: the falling-edge sample sees a middle edge
        # first, so a pulse 10 ns later reaches the rising-edge sample
        await drive_line(b, ev, t0_offset_ps=15000)
        await Timer(2, unit="us")
        st = await rx_status(b)
        dut._log.info(f"{what}: {st}")
        if ok:
            assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": 64}, f"{what}: {st}"
            assert await read_buffer(b, 64) == frame, what
        else:
            assert st == {"own": 1, "done": 0, "fcs_ok": 0, "len": 0}, f"{what}: {st}"
            await b.xfer([RXC, 0])
    # a cancel after a received frame clears done, fcs ok and the length
    st = await receive(b, frame)
    assert st == {"own": 0, "done": 1, "fcs_ok": 1, "len": 64}, st
    await b.xfer([RXC, 0])
    st = await rx_status(b)
    assert st == {"own": 0, "done": 0, "fcs_ok": 0, "len": 0}, f"after cancel: {st}"
    # a good frame, then one that ends four bits after its SFD: no byte, no good FCS
    st = await receive(b, frame)
    assert st["fcs_ok"] == 1, st
    await b.xfer([RXC, 1])
    runt = [(t, lv) for t, lv in manchester(bytes(1)) if t < (64 + 4) * BIT_PS]
    await drive_line(b, runt + [(runt[-1][0] + BIT_PS, 1), (runt[-1][0] + BIT_PS + 300000, 0)])
    await Timer(2, unit="us")
    st = await rx_status(b)
    assert st == {"own": 0, "done": 1, "fcs_ok": 0, "len": 0}, f"frame without a whole byte: {st}"

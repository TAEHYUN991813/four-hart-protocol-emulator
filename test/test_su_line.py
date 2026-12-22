# shift 장치(pe_pblock) line mode(흡수 1 단계)의 frame buffer 송신 공급, 프리앰블, 수신 쓰기, CRC 를 tb_su 로 확인하는 시험
"""Line mode of the shift unit (branch int9_line, PE_SU_ABSORB_PLAN step 1), on tb_su.

The unit runs in clocked mode with lane 0 on pin 0 for both directions, so with TXD entries
it receives what it sends (the bus of tb_su loops the pin back). Checked:
- the TX FIFO entries the feeder pushes: prefix, the buffer bytes from word txbase, then the
  CRC (CRC-32 of IEEE 802.3, CRC-16 of USB after one skipped byte), against zlib and a
  bitwise model;
- the received bytes written to the buffer from word 0 and rx_len;
- crc_ok after a received frame with its CRC (the residue of the reflected CRC-32);
- with every line setting at 0 nothing is pushed by the feeder (fb_go is ignored).
"""

import zlib

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Edge, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time

CTRL, PINS, DIVI, LEN, SMP = 0, 1, 4, 13, 15
L_CFG, L_W, L_POLY, L_RES, L_TXB, L_PRE, L_PREB, L_PREL = 0, 1, 2, 6, 10, 11, 12, 13


def crc16_usb(data):
    c = 0xFFFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ (0xA001 if c & 1 else 0)
    return c ^ 0xFFFF


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.rst_n.value = 0
    dut.clear.value = 0
    dut.wr.value = 0
    dut.rd.value = 0
    dut.sel.value = 0
    dut.wdata.value = 0
    dut.ext_out.value = 0
    dut.ext_oe.value = 0
    await Timer(100, unit="ns")
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)


async def su_w(dut, sel, val):
    dut.sel.value = sel
    dut.wdata.value = val
    dut.wr.value = 1
    await RisingEdge(dut.clk)
    dut.wr.value = 0


async def cfg_w(dut, sel, val):
    dut.cfg_sel.value = sel
    dut.cfg_d.value = val
    dut.cfg_we.value = 1
    await RisingEdge(dut.clk)
    dut.cfg_we.value = 0


async def cfg_w32(dut, base, val):
    for i in range(4):
        await cfg_w(dut, base + i, (val >> (8 * i)) & 0xFF)


async def mem_fill(dut, base_word, data):
    data = list(data) + ([0] if len(data) % 2 else [])
    for i in range(0, len(data), 2):
        dut.mem_addr.value = base_word + i // 2
        dut.mem_wdata.value = (data[i] << 8) | data[i + 1]
        dut.mem_we.value = 1
        await RisingEdge(dut.clk)
    dut.mem_we.value = 0


async def mem_read(dut, n):
    out = []
    for w in range((n + 1) // 2):
        dut.mem_addr.value = w
        await Timer(1, unit="ns")
        v = int(dut.mem_rdata.value)
        out += [v >> 8, v & 0xFF]
    return out[:n]


async def unit_on(dut):
    # clocked mode, one lane, LSB first, pin 0 out and in, unit 2 clocks, sample at once
    await su_w(dut, PINS, 0x00)
    await su_w(dut, DIVI, 2)
    await su_w(dut, LEN, 0x00)
    await su_w(dut, SMP, 0x00)
    await su_w(dut, CTRL, (1 << 7) | (1 << 2))


async def run_frame(dut, n, limit=40000):
    """Pulse fb_go with length n; collect the feeder's entries until the unit is idle."""
    ents = []
    dut.fb_len.value = n
    dut.fb_go.value = 1
    await RisingEdge(dut.clk)
    dut.fb_go.value = 0
    idle = 0
    for _ in range(limit):
        await ReadOnly()
        if int(dut.dut.fpush.value):
            e = int(dut.dut.fentry.value)
            ents.append(((e >> 8) & 7, e & 0xFF))
        busy = int(dut.fb_busy.value) or int(dut.dut.act.value) or int(dut.dut.tcnt.value)
        idle = 0 if busy else idle + 1
        await RisingEdge(dut.clk)
        if idle > 40:
            return ents
    raise AssertionError("frame did not end")


@cocotb.test()
async def test_line_off_ignores_go(dut):
    """With every line setting at 0 the feeder never pushes."""
    await setup(dut)
    await unit_on(dut)
    ents = await run_frame(dut, 10, limit=400)
    assert ents == [], ents


@cocotb.test()
async def test_line_eth_crc32_tx_entries(dut):
    """Prefix 7 x 0x55 + 0xD5, 46 buffer bytes from word 8, then the FCS of zlib.crc32."""
    await setup(dut)
    data = [(i * 37 + 11) & 0xFF for i in range(46)]
    await mem_fill(dut, 8, data)
    await cfg_w(dut, L_W, 31)
    await cfg_w32(dut, L_POLY, 0xEDB88320)
    await cfg_w32(dut, L_RES, 0xDEBB20E3)
    await cfg_w(dut, L_TXB, 8)
    await cfg_w(dut, L_PRE, 7 << 4)
    await cfg_w(dut, L_PREB, 0x55)
    await cfg_w(dut, L_PREL, 0xD5)
    await cfg_w(dut, L_CFG, 0x80 | 0x20 | 0x08 | 0x04 | 0x02)  # fb_tx, crc_tx, init1, xout, pre_on
    await unit_on(dut)
    ents = await run_frame(dut, len(data))
    fcs = zlib.crc32(bytes(data)).to_bytes(4, "little")
    want = [(0, 0x55)] * 7 + [(0, 0xD5)] + [(0, b) for b in data] + [(0, b) for b in fcs]
    assert ents == want, (ents[:10], ents[-6:], [hex(b) for b in fcs])


@cocotb.test()
async def test_line_usb_crc16_skip1(dut):
    """USB DATA0: the PID (first buffer byte) is not in the CRC-16; 2 CRC entries of 8 bits."""
    await setup(dut)
    data = [0xC3, 0x12, 0x01, 0x00, 0x02, 0x00, 0x00, 0x00, 0x40]
    await mem_fill(dut, 0, data)
    await cfg_w(dut, L_W, 15)
    await cfg_w32(dut, L_POLY, 0xA001)
    await cfg_w(dut, L_PRE, 1)          # pre_n 0, crc_skip 1
    await cfg_w(dut, L_CFG, 0x80 | 0x20 | 0x08 | 0x04)
    await unit_on(dut)
    ents = await run_frame(dut, len(data))
    c = crc16_usb(data[1:])
    want = [(0, b) for b in data] + [(0, c & 0xFF), (0, c >> 8)]
    assert ents == want, (ents, hex(c))


@cocotb.test()
async def test_line_loopback_rx_buffer_and_residue(dut):
    """Frame + FCS from the buffer sent on pin 0 and received on pin 0 with the RX CRC on:
    buffer from word 0, rx_len, crc_ok; then one data bit wrong gives crc_ok 0.
    (One LFSR serves both directions, so a frame uses crc_tx or crc_rx, not both.)"""
    await setup(dut)
    data = [(i * 53 + 7) & 0xFF for i in range(20)]
    fcs = list(zlib.crc32(bytes(data)).to_bytes(4, "little"))
    await cfg_w(dut, L_W, 31)
    await cfg_w32(dut, L_POLY, 0xEDB88320)
    await cfg_w32(dut, L_RES, 0xDEBB20E3)
    await cfg_w(dut, L_TXB, 32)
    await cfg_w(dut, L_CFG, 0x80 | 0x40 | 0x10 | 0x08)  # fb_tx, fb_rx, crc_rx, init1
    await unit_on(dut)
    for frame, good in ((data + fcs, 1), ([data[0] ^ 0x10] + data[1:] + fcs, 0)):
        await mem_fill(dut, 32, frame)
        dut.rx_start.value = 1
        await RisingEdge(dut.clk)
        dut.rx_start.value = 0
        await run_frame(dut, len(frame))
        n = int(dut.rx_len.value)
        assert n == len(frame), n
        got = await mem_read(dut, n)
        assert got == frame, ("got " + " ".join("%02x" % b for b in got),
                              "want " + " ".join("%02x" % b for b in frame))
        assert int(dut.crc_ok.value) == good, (good, hex(int(dut.dut.crc.value)))


async def try_go(dut, n, cycles=6):
    """Pulse fb_go with length n; return whether the feeder started (fb_busy rose)."""
    dut.fb_len.value = n
    dut.fb_go.value = 1
    await RisingEdge(dut.clk)
    dut.fb_go.value = 0
    seen = False
    for _ in range(cycles):
        await ReadOnly()
        seen = seen or bool(int(dut.fb_busy.value))
        await RisingEdge(dut.clk)
    return seen


@cocotb.test()
async def test_line_start_conditions(dut):
    """The old units' start rules (mapping X3, X4): length 128 is a buffer frame (above it is
    an immediate-byte frame, test_line_immediate_byte), length 0 ignored with len0_off (taken
    without it), a start during a frame ignored, a start while a received byte waits for its
    buffer write ignored."""
    await setup(dut)
    await mem_fill(dut, 0, list(range(64)))
    await cfg_w(dut, L_CFG, 0x80)            # fb_tx only
    await unit_on(dut)
    assert await try_go(dut, 128), "length 128 did not start"
    assert int(dut.dut.fst.value) == 3, "length 128 is not a buffer frame"
    # wait for that frame to end
    for _ in range(40000):
        await RisingEdge(dut.clk)
        if not int(dut.fb_busy.value):
            break
    assert not int(dut.fb_busy.value)
    await cfg_w(dut, L_CFG, 0x80 | 0x02)      # prefix on, pre_n 0: a frame of one byte
    await cfg_w(dut, L_PREL, 0xD5)
    assert await try_go(dut, 0), "length 0 with a prefix did not start (len0_off clear)"
    for _ in range(4000):
        await RisingEdge(dut.clk)
        if not int(dut.fb_busy.value):
            break
    await cfg_w(dut, L_CFG, 0x80 | 0x02 | 0x01)   # len0_off
    assert not await try_go(dut, 0), "length 0 started with len0_off"
    # a start during a frame
    await cfg_w(dut, L_CFG, 0x80)
    assert await try_go(dut, 20, cycles=2)
    ents_before = int(dut.dut.fleft.value)
    dut.fb_len.value = 3
    dut.fb_go.value = 1
    await RisingEdge(dut.clk)
    dut.fb_go.value = 0
    await ReadOnly()
    assert int(dut.dut.fleft.value) <= ents_before and int(dut.dut.fleft.value) > 3, "start during a frame restarted it"
    for _ in range(40000):
        await RisingEdge(dut.clk)
        if not int(dut.fb_busy.value):
            break
    # a start while a buffer write waits (fb_we held by fb_wbusy)
    dut.dut.fb_we.value = 1
    dut.fb_wbusy.value = 1
    started = await try_go(dut, 4, cycles=2)
    dut.fb_wbusy.value = 0
    assert not started, "started while a buffer write was waiting"


async def su_r(dut, sel):
    dut.sel.value = sel
    dut.rd.value = 1
    await ReadOnly()
    v = int(dut.rdata.value)
    await RisingEdge(dut.clk)
    dut.rd.value = 0
    return v


@cocotb.test()
async def test_line_immediate_byte(dut):
    """Immediate-byte frames (plan 17.1): the hart writes the table (sel 24..27) and lcfg
    (sel 28) and reads them back; fb_len 0x81..0x84 sends the prefix and table byte
    fb_len[1:0], with crc_tx set but no CRC and no buffer read; a hart write during a frame
    is not taken and sets cfg_late."""
    await setup(dut)
    tab = [0x5A, 0x1E, 0xD2, 0x3C]
    for i, b in enumerate(tab):
        await su_w(dut, 24 + i, b)
    await su_w(dut, 28, 0x80 | 0x20 | 0x08 | 0x04 | 0x02)   # fb_tx, crc_tx, init1, xout, pre_on
    assert [await su_r(dut, 24 + i) for i in range(4)] == tab
    assert await su_r(dut, 28) == 0xAE
    await cfg_w(dut, L_W, 15)
    await cfg_w32(dut, L_POLY, 0xA001)
    await cfg_w(dut, L_PREL, 0x80)          # pre_n 0: only pre_last
    await unit_on(dut)
    for n in (0x81, 0x82, 0x83, 0x84):
        ents = await run_frame(dut, n)
        assert ents == [(0, 0x80), (0, tab[n & 3])], (hex(n), ents)
    # without a prefix: the byte alone
    await su_w(dut, 28, 0x80 | 0x20)
    ents = await run_frame(dut, 0x83)
    assert ents == [(0, tab[3])], ents
    # a hart write during a frame is refused
    await mem_fill(dut, 0, list(range(40)))
    dut.fb_len.value = 40
    dut.fb_go.value = 1
    await RisingEdge(dut.clk)
    dut.fb_go.value = 0
    await su_w(dut, 24, 0x00)
    await ReadOnly()
    assert int(dut.dut.cfg_late.value) == 1
    assert int(dut.dut.itab.value) & 0xFF == tab[0], "table written during a frame"


PIN2, DIVK, DIVM, DIVH, CLK, TXD = 2, 5, 6, 7, 3, 16


async def wave_cfg(dut, hm, divi, k=0, m=0, finit=0):
    """Clocked mode, one lane on pin 0, clock driven on pin 1, CLK.hm, DIVI, k, M, finit."""
    await su_w(dut, PINS, 0x00)
    await su_w(dut, PIN2, 0x08 | 1)
    await su_w(dut, DIVI, divi)
    await su_w(dut, DIVK, k)
    await su_w(dut, DIVM, m)
    await su_w(dut, 29, finit & 0xFF)
    await su_w(dut, 30, finit >> 8)
    await su_w(dut, LEN, 0x00)
    await su_w(dut, SMP, 0x00)
    await su_w(dut, CLK, 0x02 if hm else 0x00)
    await su_w(dut, CTRL, (1 << 7) | (1 << 2))


async def wave(dut, hm, divi, data, k=0, m=0, pin=0, finit=0):
    """Send data on pin 0 (clocked mode, one lane, LSB first, clock driven on pin 1) with
    CLK.hm and DIVI, k, M; return the times (ns) of the changes of pin 'pin', counted from a
    rising clock edge (so rising edges are at multiples of 20 ns, falling ones at 10 + 20 n).
    The test starts the clock (setup) before its first call; each call resets the unit."""
    dut.rst_n.value = 0
    await Timer(100, unit="ns")
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)
    await RisingEdge(dut.clk)
    t0 = get_sim_time(unit="ns")
    edges = []

    async def watch():
        sig = dut.p0 if pin == 0 else dut.p1
        last = int(sig.value)
        while True:
            await Edge(sig)
            v = int(sig.value)
            if v != last:
                edges.append(get_sim_time(unit="ns"))
                last = v
    w = cocotb.start_soon(watch())
    await su_w(dut, PINS, 0x00)
    await su_w(dut, PIN2, 0x08 | 1)
    await su_w(dut, DIVI, divi)
    await su_w(dut, DIVK, k)
    await su_w(dut, DIVM, m)
    await su_w(dut, 29, finit & 0xFF)
    await su_w(dut, 30, finit >> 8)
    await su_w(dut, LEN, 0x00)
    await su_w(dut, SMP, 0x00)
    await su_w(dut, CLK, 0x02 if hm else 0x00)
    await su_w(dut, CTRL, (1 << 7) | (1 << 2))
    for b in data:
        await su_w(dut, TXD, b)
    for _ in range(4000):
        await RisingEdge(dut.clk)
        if not int(dut.dut.act.value) and not int(dut.dut.tcnt.value):
            break
    await ClockCycles(dut.clk, 20)
    w.kill()
    return [round(t - t0, 3) for t in edges]


def rel(e):
    """Times from the second change (the first one is the output being enabled)."""
    return [t - e[1] for t in e[1:]]


@cocotb.test()
async def test_half_clock_units(dut):
    """CLK bit 1 (half-clock units, G4): DIVI counts half clocks. hm with DIVI 2d gives the
    waveform of DIVI d; hm with DIVI 5 halves the intervals of DIVI 5 and puts changes on
    falling edges (clock 20 ns: rising edges at multiples of 20 ns); DIVI 8, k 1, M 3 gives
    units of 25/3 half clocks (three units 250 ns)."""
    await setup(dut)
    data = [0x55, 0x0F, 0xA3]
    a = await wave(dut, 0, 5, data)
    b = await wave(dut, 1, 10, data)
    assert len(a) > 10 and rel(a) == rel(b), (rel(a)[:12], rel(b)[:12])
    c = await wave(dut, 1, 5, data)
    assert [2 * t for t in rel(c)] == rel(a), (rel(a)[:12], rel(c)[:12])
    # the clock pin changes every unit: with 2.5-clock units every other change is on a
    # falling edge (rising edges at multiples of 20 ns)
    ca = await wave(dut, 0, 5, data, pin=1)
    cc = await wave(dut, 1, 5, data, pin=1)
    assert [2 * t for t in rel(cc)] == rel(ca), (rel(ca)[:12], rel(cc)[:12])
    assert sum(t % 20 == 10 for t in cc) >= len(cc) // 2 - 1 and all(t % 10 == 0 for t in cc), cc[:12]
    assert all(t % 20 == 0 for t in ca), ca[:12]
    f = await wave(dut, 1, 8, data, k=1, m=3, pin=1)
    # units of 25/3 half clocks: 8 or 9 half clocks (80, 90 ns), three in a row 250 ns
    d = [y - x for x, y in zip(f[1:], f[2:])]
    assert set(d) <= {80, 90}, d
    assert all(sum(d[i:i + 3]) == 250 for i in range(0, len(d) - 2, 3)) or \
        all(sum(d[i:i + 3]) == 250 for i in range(1, len(d) - 2, 3)) or \
        all(sum(d[i:i + 3]) == 250 for i in range(2, len(d) - 2, 3)), d


@cocotb.test()
async def test_unit_start_accumulator(dut):
    """finit (sel 29, 30): the fraction accumulator at the start of a frame. Half-clock units
    of 25/3 (DIVI 8, k 1, M 3): finit 0 gives units of 8, 8, 9 half clocks from the start,
    finit 2 gives 9, 8, 8 (the old USB unit's bit lengths, docs/line_unit_record/
    usb_ref_trace_pe_usb_fs.json); finit reads back."""
    await setup(dut)
    data = [0x55, 0x0F]
    f0 = await wave(dut, 1, 8, data, k=1, m=3, pin=1)
    d0 = [round(y - x) for x, y in zip(f0[1:], f0[2:])]
    await su_w(dut, 29, 2)
    assert await su_r(dut, 29) == 2 and await su_r(dut, 30) == 0
    # wave() resets the unit and writes finit after the reset
    f2 = await wave(dut, 1, 8, data, k=1, m=3, pin=1, finit=2)
    d2 = [round(y - x) for x, y in zip(f2[1:], f2[2:])]
    # unit u lasts N + floor((f + u k) / M) - floor((f + (u - 1) k) / M) half clocks; the
    # intervals measured here start at unit 2 (the first change is the output being enabled)
    def units(f, n):
        return [10 * (8 + (f + u) // 3 - (f + u - 1) // 3) for u in range(1, n + 1)]
    assert units(0, 3) == [80, 80, 90] and units(2, 3) == [90, 80, 80]
    assert d0[:6] == units(0, 7)[1:], d0[:9]
    assert d2[:6] == units(2, 7)[1:], d2[:9]


@cocotb.test()
async def test_fine_tap_residue(dut):
    """fine_tsel (G4 tap address): for the transition at a unit boundary it is the fraction
    residue there, 2 minus the boundary's lateness in thirds of a half clock against the ideal
    25/3 grid (as tsel of the old USB unit, docs/line_unit_record/usb_ref_trace_pe_usb_fs.json),
    held from the transition for 1.5 clocks (a boundary on a falling edge changes it 1.5 clocks
    later, one on a rising edge 2 clocks later), and the next value before the next transition."""
    await setup(dut)
    seen = []

    async def watch():
        last = int(dut.p1.value)
        while True:
            await Edge(dut.p1)
            v = int(dut.p1.value)
            if v != last:
                t = get_sim_time(unit="ns")
                await Timer(1, unit="ns")
                a = int(dut.dut.fine_tsel.value)
                await Timer(28, unit="ns")          # just before 1.5 clocks after the change
                b = int(dut.dut.fine_tsel.value)
                seen.append((t, a, b))
                last = v
    w = cocotb.start_soon(watch())
    await wave_cfg(dut, 1, 8, k=1, m=3, finit=2)
    for b in (0x55, 0x55, 0x55):
        await su_w(dut, TXD, b)
    for _ in range(4000):
        await RisingEdge(dut.clk)
        if not int(dut.dut.act.value) and not int(dut.dut.tcnt.value):
            break
    w.kill()
    # the first change is the pin being enabled; the next one is the end of unit 1, which is 2
    # thirds late against the grid of the frame start (finit 2: 9 half clocks for 25/3)
    ch = seen[1:]
    t0 = ch[0][0]
    lat = [(round(3 * (t - t0) / 10) + 2) % 25 for t, _, _ in ch]
    want = [(2 - x) % 3 for x in lat]
    got = [a for _, a, _ in ch]
    held = [a == b for _, a, b in ch]
    assert len(ch) >= 12 and set(lat) <= {0, 1, 2}, lat[:12]
    assert got == want, (lat[:12], got[:12], want[:12])
    assert all(held), held[:12]


@cocotb.test()
async def test_line_frame_and_symbol_bits(dut):
    """SLNK sym_tx with a symbol source that always has a bit (sl_v), and a line-mode frame of
    six buffer bytes started in the middle (review of 5cf765ee, Hermes (2)): the TX FIFO takes
    the symbol bits in the source's order, each once (one push per st_req, none lost or doubled),
    none while the frame is fed (fb_busy), and the frame's bytes as one unbroken run."""
    await setup(dut)
    data = [0x3C, 0xA5, 0x0F, 0x81, 0x00, 0xFF]
    await mem_fill(dut, 8, data)
    await cfg_w(dut, L_TXB, 8)
    await cfg_w(dut, L_CFG, 0x80)                 # fb_tx only
    await unit_on(dut)
    await su_w(dut, LEN, 0x08)                    # page 2
    await su_w(dut, 27, 0x01)                     # SLNK sym_tx
    await su_w(dut, LEN, 0x00)
    src = [(i * 7 + 3) % 5 & 1 for i in range(2000)]
    pos, log, busy_push = 0, [], 0
    dut.sl_v.value = 1
    dut.sl_b.value = src[0]
    started = False
    for c in range(3000):
        await ReadOnly()
        if int(dut.dut.fpush.value):
            e = int(dut.dut.fentry.value)
            kind = "sym" if (e >> 8) & 7 == 1 else "frame"
            log.append((kind, e & 0xFF))
            if kind == "sym" and int(dut.fb_busy.value):
                busy_push += 1
        took = int(dut.st_req.value)
        await RisingEdge(dut.clk)
        if took:
            pos += 1
            dut.sl_b.value = src[pos]
        if c == 300 and not started:
            started = True
            dut.fb_len.value = len(data)
            dut.fb_go.value = 1
        elif started:
            dut.fb_go.value = 0
    dut.sl_v.value = 0
    syms = [b for k, b in log if k == "sym"]
    frame = [b for k, b in log if k == "frame"]
    kinds = "".join("s" if k == "sym" else "f" for k, _ in log)
    runs = [r for r in kinds.split("s") if r]
    dut._log.info(f"SU LINE race: symbol bits pushed {len(syms)} (st_req {pos}), frame entries {len(frame)}, "
                  f"frame runs {len(runs)}, symbol pushes while fb_busy {busy_push}")
    assert syms == src[:pos] and len(syms) == pos, "symbol bits lost, doubled or reordered"
    assert frame == data and len(runs) == 1 and busy_push == 0, (frame, runs, busy_push)
    assert 0 < kinds.index("f") and kinds.rindex("f") < len(kinds) - 1, "symbol bits before and after the frame"


async def push_txd(dut, data):
    """The bench as the owner hart: one TXD push per byte, repeated while the unit stalls."""
    for b in data:
        dut.sel.value = 16
        dut.wdata.value = b
        dut.wr.value = 1
        await RisingEdge(dut.clk)
        await ReadOnly()
        while int(dut.stall.value):
            await RisingEdge(dut.clk)
            await ReadOnly()
        await Timer(1, unit="ns")
    dut.wr.value = 0


@cocotb.test()
async def test_line_rx_crc_byte_every_4_clocks(dut):
    """31.5 B2 (CRC four bits a clock): bytes pushed by the bench on four lanes with one-clock
    units (CTRL lanes 2, DIVI 1: a byte every 4 clocks) loop back into the line-mode receive with
    the RX CRC on (fb_rx, crc_rx; fb_tx off, the feeder idle): rx_len, the buffer and crc_ok must
    be right, and one wrong bit gives crc_ok 0. With two bits a clock the absorber needs 5 clocks
    a byte and misses bytes, so the good frame fails its CRC."""
    await setup(dut)
    data = [(i * 53 + 7) & 0xFF for i in range(20)]
    fcs = list(zlib.crc32(bytes(data)).to_bytes(4, "little"))
    await cfg_w(dut, L_W, 31)
    await cfg_w32(dut, L_POLY, 0xEDB88320)
    await cfg_w32(dut, L_RES, 0xDEBB20E3)
    await cfg_w(dut, L_CFG, 0x40 | 0x10 | 0x08)  # fb_rx, crc_rx, init1
    await su_w(dut, PINS, 0x00)
    await su_w(dut, DIVI, 1)
    await su_w(dut, LEN, 0x00)
    await su_w(dut, SMP, 0x01)    # sample one unit into segment 1 (one-clock units)
    await su_w(dut, CTRL, (1 << 7) | (2 << 3) | (1 << 2))   # on, clocked, four lanes, LSB first
    res = []
    for frame, good in ((data + fcs, 1), ([data[0] ^ 0x10] + data[1:] + fcs, 0)):
        dut.rx_start.value = 1
        await RisingEdge(dut.clk)
        dut.rx_start.value = 0
        gaps, last, c = [], None, 0

        async def watch():
            nonlocal last, c
            while True:
                await RisingEdge(dut.clk)
                await ReadOnly()
                if int(dut.dut.rp_v.value):
                    if last is not None:
                        gaps.append(c - last)
                    last = c
                c += 1

        w = cocotb.start_soon(watch())
        await push_txd(dut, frame)
        await ClockCycles(dut.clk, 200)
        w.cancel()
        n = int(dut.rx_len.value)
        got = await mem_read(dut, min(n, 64))
        dut._log.info("SU LINE rx4 sent " + " ".join("%02x" % x for x in frame[:8]) + " got " + " ".join("%02x" % x for x in got[:8]))
        res.append((n, got == frame[:64], int(dut.crc_ok.value), good, sorted(set(gaps))))
    dut._log.info(f"SU LINE rx crc at a byte every 4 clocks: (rx_len, buffer ok, crc_ok, expected, byte gaps) {res}")
    for n, buf_ok, ok, good, gaps in res:
        assert gaps and min(gaps) <= 4, f"the bytes did not come every 4 clocks: {gaps}"
        assert n == len(data) + 4 and buf_ok and ok == good, res

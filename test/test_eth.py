# TD+/TD- 핀 edge 시각만 보고 10BASE-T 프레임, TP_IDL, 링크 펄스를 독립 복호해 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
import bisect
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from eth_frame import build_frame, spi_sequence  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

HALF_PS = 50000  # 10BASE-T half bit, 50 ns
# Gate level with SDF delays (test/run_sdf_gl.sh sets SDF_CORNER): each TD edge comes a few ns
# after the clock edge (rising or falling) that made it, TD+ and TD- by different delays.
# LineRecorder.segments then dates every edge by that clock edge, so the timing checks below
# stay exact on the clock grid, and reports the delays, which must stay below half a clock
# period for the clock edge to be the one that made the change.
SDF = os.environ.get("SDF_CORNER", "none") != "none"
MS_PS = 10**9


def crc32_bitwise(data):
    """Reflected CRC-32 written out bit by bit, independent of zlib."""
    crc = 0xFFFFFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xEDB88320 if crc & 1 else 0)
    return crc ^ 0xFFFFFFFF


class LineRecorder:
    """Stores every edge of TD+ and TD- with its ps time stamp."""

    def __init__(self, dut):
        self.dut = dut
        self.events = []  # (time ps, pin name, new value)
        self.clk_edges = []  # SDF: every clock edge, ps
        for name in ("td_p", "td_n"):
            cocotb.start_soon(self._watch(name))
        if SDF:
            cocotb.start_soon(self._watch_clk())

    async def _watch_clk(self):
        while True:
            await Edge(self.dut.clk)
            self.clk_edges.append(cocotb.utils.get_sim_time("ps"))

    def _by_clock_edge(self, events):
        """SDF: each event dated by the last clock edge before it; the delays per pin and
        level are logged, and each must be below half a clock period."""
        out, delays = [], {}
        for t, name, v in events:
            i = bisect.bisect_left(self.clk_edges, t) - 1
            assert i >= 0, f"{name} edge at {t} ps before any clock edge"
            d = t - self.clk_edges[i]
            assert d < CLK_PS // 2, f"{name} edge {d} ps after the last clock edge"
            delays.setdefault(f"{name} {'rise' if v else 'fall'}", []).append(d)
            out.append((self.clk_edges[i], name, v))
        cocotb.log.info("TD delays after the clock edge, ps: " + ", ".join(
            f"{k} {min(v)}..{max(v)}" for k, v in sorted(delays.items())))
        return out

    async def _watch(self, name):
        sig = getattr(self.dut, name)
        while True:
            await Edge(sig)
            self.events.append((cocotb.utils.get_sim_time("ps"), name, int(sig.value)))

    def segments(self, t_from=0):
        """List of (start ps, level) where level is +1, -1, 0, or 'both' for p=n=1."""
        state = {"td_p": 0, "td_n": 0}
        times = {}
        if SDF:
            # t_from may be a pin time; the change at that pin time is dated by a clock
            # edge less than half a clock period earlier (asserted in _by_clock_edge).
            t_from -= CLK_PS // 2
        for t, name, v in (self._by_clock_edge(self.events) if SDF else self.events):
            times.setdefault(t, []).append((name, v))
        segs = []
        for t in sorted(times):
            changes = times[t]
            names = [n for n, _ in changes]
            assert len(names) == len(set(names)), f"glitch at {t} ps: {changes}"
            for n, v in changes:
                state[n] = v
            p, n = state["td_p"], state["td_n"]
            level = "both" if p and n else (1 if p else (-1 if n else 0))
            if t >= t_from and (not segs or segs[-1][1] != level):
                segs.append((t, level))
        return segs


def decode_frame(segs):
    """Manchester decode the first burst. Returns a result dict; asserts on bad timing."""
    assert all(lv != "both" for _, lv in segs), "TD+ and TD- high together"
    start = next(i for i, (_, lv) in enumerate(segs) if lv != 0)
    t0 = segs[start][0]
    end = next(i for i in range(start, len(segs)) if segs[i][1] == 0)
    burst = segs[start:end + 1]  # last entry is the return to 0

    def level_at(t):
        lv = 0
        for ts, l in burst:
            if ts > t:
                break
            lv = l
        return lv

    # Every transition inside the burst except the last must sit on the 50 ns grid.
    edges = [t for t, _ in burst[1:-1]]
    dev = [((t - t0 + HALF_PS // 2) % HALF_PS) - HALF_PS // 2 for t in edges]
    gaps = [b - a for a, b in zip([t0] + edges, edges)]

    bits = []
    k = 0
    while True:
        a = level_at(t0 + (2 * k + 0.5) * HALF_PS)
        b = level_at(t0 + (2 * k + 1.5) * HALF_PS)
        if a == -b and a != 0:
            bits.append(1 if b == 1 else 0)
            k += 1
        else:
            break
    t_cells_end = t0 + 2 * k * HALF_PS
    t_idle = burst[-1][0]
    # Last low to high transition before idle.
    t_last_rise = max(t for t, lv in burst if lv == 1 and t <= t_idle)
    assert level_at(t_cells_end) == 1, "start of TP_IDL must be positive"
    nbytes = len(bits) // 8
    data = [sum(bits[8 * i + j] << j for j in range(8)) for i in range(nbytes)]
    return {
        "t0": t0, "bits": bits, "bytes": data, "dev": dev, "gaps": gaps,
        "soi_hold": t_idle - t_cells_end, "soi_high": t_idle - t_last_rise, "t_idle": t_idle,
        "t_soi": t_cells_end,
    }


def check_frame(dut, res, frame):
    data = res["bytes"]
    dut._log.info(f"decoded {len(res['bits'])} bits, {len(data)} bytes")
    dut._log.info(f"edge deviation from 50 ns grid: min {min(res['dev'])} ps, max {max(res['dev'])} ps")
    multiples = [g / HALF_PS for g in res["gaps"]]
    dut._log.info(f"edge gaps: min {min(res['gaps'])} ps, max {max(res['gaps'])} ps")
    assert min(res["dev"]) == 0 and max(res["dev"]) == 0, "edge off the 50 ns grid"
    assert set(multiples) <= {1.0, 2.0}, f"gap not 50/100 ns: {set(multiples)}"
    assert len(res["bits"]) % 8 == 0, f"{len(res['bits'])} bits is not whole bytes"
    assert data[:7] == [0x55] * 7, f"preamble {data[:7]}"
    assert data[7] == 0xD5, f"SFD {data[7]:#x}"
    body = bytes(data[8:])
    assert body == bytes(frame), f"payload\n got {body.hex()}\nwant {bytes(frame).hex()}"
    if len(body) >= 64:
        fcs = int.from_bytes(body[-4:], "little")
        assert crc32_bitwise(body[:-4]) == fcs, "FCS mismatch"
    dut._log.info(f"TP_IDL: {res['soi_hold']} ps after the last cell, "
                  f"{res['soi_high']} ps after the last rising edge")
    # 300 ns hold; positive for at least 250 ns after the last low to high transition.
    assert res["soi_hold"] == 300000, res["soi_hold"]
    assert res["soi_high"] >= 250000, res["soi_high"]


async def setup(dut):
    b = Bench(dut)
    await b.start()
    rec = LineRecorder(dut)
    return b, rec


async def wait_idle(b, timeout_us=200):
    for _ in range(timeout_us):
        if not ((await b.status())[0] & 0x08):
            return
        await Timer(1, unit="us")
    raise AssertionError("ETH busy never cleared")


def pulses(segs):
    """(start, width) of each isolated positive pulse."""
    out = []
    for (t, lv), (t2, lv2) in zip(segs, segs[1:]):
        if lv == 1:
            out.append((t, t2 - t))
    return out


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_eth_frame_and_link_pulses(dut):
    b, rec = await setup(dut)
    frame = build_frame(b"\xff" * 6, bytes.fromhex("020000000001"), 0x88B5, b"tiny tapeout 10BASE-T")
    assert len(frame) == 64
    assert crc32_bitwise(b"123456789") == 0xCBF43926, "CRC reference"
    cfg, wr, tx = spi_sequence(frame, link_pulses=True)
    await b.xfer(cfg)
    await b.xfer(wr)
    assert rec.events == [], "line active before transmit"
    await b.xfer(tx)
    assert (await b.status())[0] & 0x08, "busy while sending"
    await wait_idle(b)
    await Timer(1, unit="us")
    res = decode_frame(rec.segments())
    check_frame(dut, res, frame)

    # Silence, then link pulses every 16 ms (spec 16 +- 8 ms), 100 ns wide.
    await Timer(33, unit="ms")
    segs = rec.segments(t_from=res["t_idle"])
    assert segs[0][1] == 0
    lp = pulses(segs)
    dut._log.info(f"link pulses (start ms, width ns): "
                  f"{[(round((t - res['t_soi']) / MS_PS, 6), w / 1000) for t, w in lp]}")
    assert len(lp) == 2, lp
    assert all(w == 100000 for _, w in lp), lp
    assert all(lv in (0, 1) for _, lv in segs), "negative level outside a frame"
    first = lp[0][0] - res["t_soi"]
    period = lp[1][0] - lp[0][0]
    dut._log.info(f"TP_IDL start to first pulse {first / MS_PS} ms, pulse period {period / MS_PS} ms")
    assert 8 * MS_PS <= first <= 24 * MS_PS and 8 * MS_PS <= period <= 24 * MS_PS

    # A second, odd length frame after the link pulses still decodes.
    short = bytes(range(0xA0, 0xA0 + 13))
    n0 = len(rec.events)
    await b.xfer(spi_sequence(short)[1])
    await b.xfer(spi_sequence(short)[2])
    await wait_idle(b)
    await Timer(1, unit="us")
    t_from = rec.events[n0][0]
    res2 = decode_frame(rec.segments(t_from=t_from - 1))
    check_frame(dut, res2, short)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_eth_disabled_drives_nothing(dut):
    """LINE_CFG 0x02 writes reserved bits only (bits 1 and 0 are reserved since step 4; before it
    they were 'link pulses on, pins off' of the dedicated transmitter, which then sent the frame
    inside with its pins quiet). Judged (post-hoc change of the 4c judgement, director 2026-11-30):
    the pins stay quiet, and FRAME_TX reaches no unit, so STATUS shows no busy transmitter (docs/
    revisions.md, Host ABI changes of step 4). That writing them changes nothing at all is judged at
    the pins and STATUS by test_eth_pb2.test_eth4c_pb_reserved_cfg_bits_ignored. Then, with
    10BASE-T set up, a frame and no link pulse after it, and the capture of the uio pins."""
    b, rec = await setup(dut)
    frame = build_frame(b"\xff" * 6, bytes(6), 0x0800, b"x")
    cfg, wr, tx = spi_sequence(frame, link_pulses=True)
    await b.xfer([0x42, 0x02])  # reserved bits only
    await b.xfer(wr)
    await b.xfer(tx)
    assert not (await b.status())[0] & 0x08, "a unit took FRAME_TX with LINE_CFG 0x02"
    await wait_idle(b)
    await Timer(20, unit="ms")
    assert rec.events == [], f"pins moved while disabled: {rec.events[:4]}"
    # Pins on, link pulses off: nothing after the frame for 25 ms.
    await b.xfer([0x42, 0x01])
    await b.xfer(tx)
    await wait_idle(b)
    await Timer(1, unit="us")
    res = decode_frame(rec.segments())
    check_frame(dut, res, frame)
    n = len(rec.events)
    await Timer(25, unit="ms")
    assert len(rec.events) == n, "link pulse sent while disabled"
    # Capture still works afterwards (shares the memory) and CAP_R reads it again.
    await b.xfer([0x30, 0x01, 8])
    await b.xfer([0x31])
    b.drive(0, 0)
    await ClockCycles(dut.clk, 20)
    assert (await b.status())[4] == 1
    want = 0xFE
    if "eth_pb_mode" in sys.modules:
        # Expected value per implementation, set after the result (a post-hoc adjustment, director
        # decision 2026-11-30): the Protocol Block drives P4/P5 at 0 between frames and P6 is its
        # receive line (tb.v ETH_PB: ui_in[7]), so the capture of the uio pins sees them.
        want = (want & ~0x70) | (int(dut.ui_in.value) >> 7 & 1) << 6
    assert (await b.xfer([0x32, 0, 0, 0]))[2:] == [want, 0x00]


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_eth_busy_blocks_buffer_writes(dut):
    """Neither FRAME_W nor a capture entry may change the frame while it is being sent."""
    b, rec = await setup(dut)
    frame = build_frame(b"\xff" * 6, bytes.fromhex("020000000001"), 0x88B5, b"busy buffer")
    cfg, wr, tx = spi_sequence(frame, link_pulses=False)
    await b.xfer(cfg)
    await b.xfer(wr)
    await b.xfer([0x30, 0xFF, 0])
    await b.xfer([0x31])  # armed: the first pin change would write word 0
    await b.xfer(tx)
    b.drive(0, 0)  # pin change during the preamble
    await b.xfer([0x33])  # capture idle again, so only the transmitter can block FRAME_W
    # Words 16 to 23 (frame bytes 32 to 47) are overwritten long before they go out.
    await b.xfer([0x40, 16] + [0xDE, 0xAD] * 8)
    status = await b.status()
    assert status[0] & 0x08, f"still busy after the writes: {status}"
    await wait_idle(b)
    await Timer(1, unit="us")
    res = decode_frame(rec.segments())
    check_frame(dut, res, frame)
    status = await b.status()
    assert status[4] == 0 and status[0] & 3 == 0, f"capture recorded while busy: {status}"
    # The buffer accepts writes again once the transmitter is idle.
    short = bytes(range(0x30, 0x30 + 9))
    n0 = len(rec.events)
    await b.xfer(spi_sequence(short)[1])
    await b.xfer(spi_sequence(short)[2])
    await wait_idle(b)
    await Timer(1, unit="us")
    t_from = rec.events[n0][0]
    check_frame(dut, decode_frame(rec.segments(t_from=t_from - 1)), short)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_eth_tx_length_over_128_is_ignored(dut):
    """FRAME_TX with a length above the 128-byte buffer sends nothing."""
    b, rec = await setup(dut)
    frame = build_frame(b"\xff" * 6, bytes(6), 0x0800, b"len")
    cfg, wr, tx = spi_sequence(frame, link_pulses=False)
    await b.xfer(cfg)
    await b.xfer(wr)
    for n in (129, 130, 200, 255):
        await b.xfer([0x41, n])
        status = await b.status()
        assert not (status[0] & 0x08), f"FRAME_TX {n} started sending: {status}"
    await Timer(70, unit="us")
    assert rec.events == [], f"line moved after a rejected FRAME_TX: {rec.events[:4]}"
    await b.xfer(tx)
    await wait_idle(b)
    await Timer(1, unit="us")
    check_frame(dut, decode_frame(rec.segments()), frame)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_eth_tx_appends_fcs(dut):
    """LINE_CFG bit 2: the buffer holds the frame without its FCS, the chip computes the
    CRC-32 and appends it. A padded 60-byte frame and an odd 13-byte one both decode to
    the frame plus a correct FCS; with bit 2 cleared the buffer is sent unchanged."""
    b, rec = await setup(dut)
    full = build_frame(b"\xff" * 6, bytes.fromhex("020000000001"), 0x88B5, b"chip makes the FCS")
    body = full[:-4]
    for data, want in ((body, full), (bytes(range(0x40, 0x40 + 13)), None)):
        want = want or data + crc32_bitwise(data).to_bytes(4, "little")
        cfg, wr, tx = spi_sequence(data, link_pulses=False, auto_fcs=True)
        n0 = len(rec.events)
        await b.xfer(cfg)
        await b.xfer(wr)
        await b.xfer(tx)
        await wait_idle(b)
        await Timer(1, unit="us")
        t_from = rec.events[n0][0]
        check_frame(dut, decode_frame(rec.segments(t_from=t_from - 1)), want)
    # Bit 2 off again: the same 60 bytes go out as they are, with no FCS added.
    cfg, wr, tx = spi_sequence(body, link_pulses=False)
    n0 = len(rec.events)
    await b.xfer(cfg)
    await b.xfer(wr)
    await b.xfer(tx)
    await wait_idle(b)
    await Timer(1, unit="us")
    t_from = rec.events[n0][0]
    res = decode_frame(rec.segments(t_from=t_from - 1))
    assert bytes(res["bytes"][8:]) == body, "bit 2 cleared must not append an FCS"


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_eth_tx_full_128_byte_buffer(dut):
    """The whole 128-byte buffer goes out: a 128-byte frame with its own FCS, and a
    98-byte frame (a default Linux ping) with the chip's FCS."""
    b, rec = await setup(dut)
    big = build_frame(b"\xff" * 6, bytes.fromhex("020000000001"), 0x88B5, bytes(range(110)))
    assert len(big) == 128
    ping = build_frame(b"\xff" * 6, bytes.fromhex("020000000001"), 0x0800, bytes(range(84)))[:-4]
    assert len(ping) == 98
    for data, auto in ((big, False), (ping, True)):
        want = data + (crc32_bitwise(data).to_bytes(4, "little") if auto else b"")
        cfg, wr, tx = spi_sequence(data, link_pulses=False, auto_fcs=auto)
        n0 = len(rec.events)
        await b.xfer(cfg)
        await b.xfer(wr)
        await b.xfer(tx)
        await wait_idle(b, timeout_us=400)
        await Timer(1, unit="us")
        t_from = rec.events[n0][0]
        check_frame(dut, decode_frame(rec.segments(t_from=t_from - 1)), want)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_eth_soft_reset_stops_frame(dut):
    """A soft reset in the middle of a frame ends it at once: TD+ and TD- are both low
    when the CTRL byte has gone through and stay low for longer than the rest of the frame
    would take, the busy flag is clear, and the next frame goes out whole."""
    b, rec = await setup(dut)
    big = build_frame(b"\xff" * 6, bytes.fromhex("020000000001"), 0x88B5, bytes(range(110)))
    cfg, wr, tx = spi_sequence(big, link_pulses=False)
    await b.xfer(cfg)
    await b.xfer(wr)
    await b.xfer(tx)
    await Timer(30, unit="us")  # the frame takes 109 us: cut it in the data part
    assert (await b.status())[0] & 0x08, "busy while sending"
    n_before = len(rec.events)
    await b.xfer([0x01, 4])
    t_reset = cocotb.utils.get_sim_time("ps")
    idle_now = int(dut.td_p.value) == 0 and int(dut.td_n.value) == 0
    last_edge = rec.events[-1][0]
    await Timer(150, unit="us")
    later = [e for e in rec.events if e[0] > t_reset]
    dut._log.info(f"soft reset {(t_reset - last_edge) / 1000:.0f} ns after the last line edge, "
                  f"{len(rec.events) - n_before} edges during the CTRL transfer, {len(later)} after it")
    assert idle_now, "TD+/TD- not idle right after the soft reset"
    assert later == [], f"line still active after the soft reset: {later[:4]}"
    assert not (await b.status())[0] & 0x08, "busy after the soft reset"
    # The cut burst is shorter than the whole frame (136 bytes of 800 ns with the
    # preamble); a new frame afterwards decodes in full.
    burst = last_edge - rec.events[0][0]
    assert 10 * 10**6 < burst < 136 * 800 * 1000, f"burst {burst} ps"
    n0 = len(rec.events)
    await b.xfer(wr)
    await b.xfer(tx)
    await wait_idle(b)
    await Timer(1, unit="us")
    check_frame(dut, decode_frame(rec.segments(t_from=rec.events[n0][0] - 1)), big)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_eth_soft_reset_idle_at_any_phase(dut):
    """A soft reset leaves TD+ and TD- low from the next clock wherever it falls: in a
    frame at ten consecutive clocks (two bit cells, both halves of each), and in a link
    pulse (test_eth_soft_reset_stops_frame checks one point of one frame)."""
    b, rec = await setup(dut)
    frame = build_frame(b"\xff" * 6, bytes.fromhex("020000000001"), 0x88B5, bytes(range(40)))
    cfg, wr, tx = spi_sequence(frame, link_pulses=False)
    await b.xfer(cfg)
    for k in range(10):
        await b.xfer(wr)
        await b.xfer(tx)
        while not (int(dut.td_p.value) or int(dut.td_n.value)):
            await ClockCycles(dut.clk, 1)
        await ClockCycles(dut.clk, 400 + k)
        await b.xfer([0x01, 4])
        await ClockCycles(dut.clk, 1)
        n = len(rec.events)
        await ClockCycles(dut.clk, 300)
        assert int(dut.td_p.value) == 0 and int(dut.td_n.value) == 0, f"soft reset at +{k}: line not idle"
        assert len(rec.events) == n, f"soft reset at +{k}: line moved after it {rec.events[n:n + 4]}"
    # a link pulse cut by a soft reset: the pulse count then starts over
    await b.xfer([0x42, 0x03])
    while not int(dut.td_p.value):
        await ClockCycles(dut.clk, 1)
    await ClockCycles(dut.clk, 2)
    await b.xfer([0x01, 4])
    await ClockCycles(dut.clk, 1)
    assert int(dut.td_p.value) == 0 and int(dut.td_n.value) == 0, "link pulse not cut"

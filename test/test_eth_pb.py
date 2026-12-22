# Protocol Block 의 eth_pb.pe 를 test_eth, test_eth_rx 의 판정기로 판정하는 4c 시험(송신 프레임, 깨진 프리앰블)
# SPDX-License-Identifier: Apache-2.0
"""4c (PE_SU_ABSORB_PLAN 31.4): 10BASE-T on the Protocol Block (firmware/eth_pb.pe and the host's
line settings), judged by the judges of test_eth.py (an independent Manchester decoder on the
line's edge times) and test_eth_rx.py (an independent Manchester encoder), imported unchanged,
through the adapter PbEth (TD+ P4, TD- P5, receive P6).

The PB lines are read as uio_out & uio_oe: a pin the chip releases reads 0, the board's
pull-down (director decision D1, 2026-11-30: docs/bringup.md 42, the TT board's RP2 SDK sets
every pin pull-down; DP83848C SNLS266E p. 6, TX_EN "I, PD"). test/tb.v's bus is not changed.
Run: make -B COCOTB_TEST_MODULES=test_eth_pb"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, First, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from eth_frame import build_frame, spi_sequence  # noqa: E402
from test import Bench  # noqa: E402
from test_eth import LineRecorder, check_frame, decode_frame, wait_idle  # noqa: E402
from test_eth_rx import byte_bits, frame_of, line_bits, manchester, read_buffer, rx_status  # noqa: E402
from test_su_chip import start_fw, wait_halt  # noqa: E402

RXC, LINE_W, DATA_W = 0x43, 0x47, 0x12
RX_LOCK = 0x40  # line setting 10 (TXBASE) bit 6 rx_lock: an armed receive owns the frame buffer (4c M2); base word 0
PB_TX, PB_RX = 4, 6
GOOD = {"own": 0, "done": 1, "fcs_ok": 1, "len": 64}
ARMED = {"own": 1, "done": 0, "fcs_ok": 0, "len": 0}


def pb_fw():
    path = os.environ.get("ETH_PB_FW") or os.path.join(HERE, "..", "firmware", "eth_pb.pe")
    with open(path, encoding="utf8") as f:
        return f.read()


def line_settings(fcs=False):
    """The host's line settings for 10BASE-T (docs/ethernet_pb.md, host procedure): CRC-32
    (width 32, generator 0xEDB88320 reflected, the residue 0xDEBB20E3 of a good frame), the
    buffer from word 0 with rx_lock (FRAME_W and hart stores dropped while a receive is armed), the prefix 7 x 0x55 + 0xD5, TAIL TD+ = 1, TD- = 0 for 6 units (300 ns),
    then LCFG fb_tx, fb_rx, crc_rx, init 1, inverted output, prefix on (and crc_tx with fcs)."""
    poly, res = 0xEDB88320, 0xDEBB20E3
    seq = ([LINE_W, 1, 31] + list(poly.to_bytes(4, "little")) + list(res.to_bytes(4, "little"))
           + [RX_LOCK, 0x70, 0x55, 0xD5, 0x80 | (5 << 2) | 0x01])
    lcfg = 0x80 | 0x40 | 0x10 | 0x08 | 0x04 | 0x02 | (0x20 if fcs else 0)
    return [seq, [LINE_W, 0, lcfg]]


# ------------------------------------------------------------------ adapters (pins and boot only)

class LineRecorderPB(LineRecorder):
    """LineRecorder on P4 (as td_p) and P5 (as td_n), read as uio_out & uio_oe (a released pin
    reads 0, D1). The same events and segments, so decode_frame and check_frame read them
    unchanged. oe_log keeps every change of the two output enables (soft reset judgement (1))."""

    def __init__(self, dut):
        self.dut = dut
        self.events = []
        self.clk_edges = []
        self.oe_log = []
        cocotb.start_soon(self._watch_pb())

    async def _watch_pb(self):
        d = self.dut
        last = {"td_p": 0, "td_n": 0}
        last_oe = None
        while True:
            await First(Edge(d.uio_out), Edge(d.uio_oe))
            t = get_sim_time("ps")
            o, e = int(d.uio_out.value), int(d.uio_oe.value)
            oe = (e >> PB_TX) & 3
            if oe != last_oe:
                self.oe_log.append((t, oe))
                last_oe = oe
            for pin, name in ((PB_TX, "td_p"), (PB_TX + 1, "td_n")):
                v = (o & e) >> pin & 1
                if v != last[name]:
                    self.events.append((t, name, v))
                    last[name] = v


class PbEth:
    name = "pb"

    def __init__(self, b):
        self.b = b
        self.rec = LineRecorderPB(b.dut)
        self.cfg = None

    async def boot(self, link_pulses=False, fcs=False, mac=None):
        """Host procedure (docs/ethernet_pb.md): eth_pb.pe on hart 1 with SU_OWN 1, its settings
        by DATA_W, run it to its halt, then the line settings by LINE_W. Also after every soft
        reset, which clears the unit and the line settings (director decision 1, 2026-11-30)."""
        self.cfg = (link_pulses, fcs, mac)
        data = [link_pulses | (2 if mac else 0)] + list(mac or bytes(6))
        await start_fw(self.b, pb_fw(), data=[(0x18, data)], owner=1, harts=2)
        await wait_halt(self.b, mask=0x80)
        for t in line_settings(fcs):
            await self.b.xfer(t)

    async def set_fcs(self, fcs):
        self.cfg = (self.cfg[0], fcs, self.cfg[2])
        await self.b.xfer(line_settings(fcs)[1])

    def set_rx(self, level):
        self.b.drive(PB_RX, level)


IMPLS = {"pb": PbEth}


async def start(dut, impl_name, **kw):
    b = Bench(dut)
    await b.start()
    impl = IMPLS[impl_name](b)
    if impl_name == "pb":
        impl.set_rx(0)
    await impl.boot(**kw)
    return impl


async def drive_rx(impl, events, t0_offset_ps=0):
    """test_eth_rx.drive_line with the adapter's receive pin."""
    now = 0.0
    if t0_offset_ps:
        await Timer(int(t0_offset_ps), unit="ps")
    for t, lv in sorted(events):
        dt = int(round(t - now))
        if dt > 0:
            await Timer(dt, unit="ps")
        now = t
        impl.set_rx(lv)


async def receive(impl, frame, **kw):
    """test_eth_rx.receive with the adapter's receive pin."""
    b = impl.b
    await b.xfer([RXC, 1])
    st = await rx_status(b)
    assert st["own"] == 1 and st["done"] == 0, f"{impl.name}: not armed: {st}"
    rng = kw.get("rng", random.Random(3))
    await drive_rx(impl, manchester(frame, **kw), t0_offset_ps=rng.uniform(0, 20000))
    await Timer(2, unit="us")
    return await rx_status(b)


async def send(impl, frame):
    """FRAME_W, FRAME_TX, wait for the end; the decoded frame from the edges after the start."""
    b, rec = impl.b, impl.rec
    _, wr, tx = spi_sequence(frame, link_pulses=False)
    n0 = len(rec.events)
    await b.xfer(wr)
    await b.xfer(tx)
    await wait_idle(b)
    await Timer(1, unit="us")
    assert len(rec.events) > n0, f"{impl.name}: nothing on the line"
    return decode_frame(rec.segments(t_from=rec.events[n0][0] - 1))


# ------------------------------------------------------------------ judgements

async def judge_tx_frames(dut, impl_name):
    """T1, T2, T4, T8, T9: frames decoded by test_eth's decoder and judged by check_frame (50 ns
    grid, 50/100 ns gaps, preamble and SFD, payload, FCS, TP_IDL 300 ns and >= 250 ns), a 64-byte
    frame with its own FCS, an odd 13-byte frame, the chip's FCS on 60 and 13 bytes, 128 bytes."""
    impl = await start(dut, impl_name)
    full = build_frame(b"\xff" * 6, bytes.fromhex("020000000001"), 0x88B5, b"tiny tapeout 10BASE-T")
    big = build_frame(b"\xff" * 6, bytes.fromhex("020000000001"), 0x88B5, bytes(range(110)))
    for frame in (full, bytes(range(0xA0, 0xA0 + 13)), big):
        check_frame(dut, await send(impl, frame), frame)
    await impl.set_fcs(True)
    from test_eth import crc32_bitwise
    for data in (full[:-4], bytes(range(0x40, 0x40 + 13))):
        check_frame(dut, await send(impl, data), data + crc32_bitwise(data).to_bytes(4, "little"))


async def judge_rx_sfd_00(dut, impl_name):
    """R10 (new, pre-registered 2026-11-30, director decision 5): 16 alternating bits and then a
    repeated 0 (00, not the 11 that ends the SFD), followed by a whole good frame, must not start
    a frame: the receiver stays armed and not done (802.3 SFD: the frame starts after 11)."""
    impl = await start(dut, impl_name)
    b = impl.b
    frame = frame_of(64, seed=11)
    out = {}
    for name, alt in (("16 alternating then 00", [1, 0] * 8 + [0]), ("24 alternating then 00", [1, 0] * 12 + [0])):
        impl.set_rx(0)
        await ClockCycles(dut.clk, 50)
        await b.xfer([RXC, 1])
        st = await rx_status(b)
        assert st == ARMED, (impl_name, name, st)
        await drive_rx(impl, line_bits(alt + byte_bits(frame), 0), t0_offset_ps=5000)
        await Timer(2, unit="us")
        st = await rx_status(b)
        out[name] = st
        dut._log.info(f"ETH4C {impl_name} R10 {name}: {st}")
        await b.xfer([RXC, 0])
    return out


def _r10_check(dut, impl_name, out):
    bad = {k: v for k, v in out.items() if v != ARMED}
    dut._log.info(f"ETH4C {impl_name} R10 result: {'PASS' if not bad else 'FAIL'} {bad}")
    assert not bad, (impl_name, bad)


# ------------------------------------------------------------------ tests: one per judgement

def _both(judge, timeout_ms, check=None):
    for impl_name in ("pb",):
        async def run(dut, _n=impl_name):
            r = await judge(dut, _n)
            if check:
                check(dut, _n, r)
        run.__name__ = run.__qualname__ = f"test_eth4c_{judge.__name__[6:]}_{impl_name}"
        globals()[run.__name__] = cocotb.test(timeout_time=timeout_ms, timeout_unit="ms")(no_late_at_end(run))


_both(judge_tx_frames, 60)
_both(judge_rx_sfd_00, 40, _r10_check)

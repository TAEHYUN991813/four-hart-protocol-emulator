# clock duty 가 50 % 가 아닐 때 falling edge 논리(Protocol Block 의 10BASE-T, USB FS 송신)의 핀 edge 가 얼마나 움직이는지 재는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Clock duty and the falling-edge flip-flops (docs/reset_clock.md).

The RTL has logic on the falling clock edge: the pad flip-flops core_pin_x of the half-clock
line outputs of the Protocol Block (10BASE-T and USB full speed are such outputs: every second
kind of pin edge leaves at the falling edge), and the second input synchronizers of project.v. With a high time
H instead of half a period, an edge launched at the falling edge leaves H after the rising
edge, so it moves by H - 10 ns against the edges launched at the rising edge.

Each test runs the RTL with a hand-driven clock of 40, 45, 50, 55 and 60 % high time and
measures at the pins:

  - where in the clock every TD+/TD- or D+/D- edge leaves (must be 0 or H, both seen),
  - the frame or packet still decodes to the bytes sent,
  - the deviation that the duty adds, against the numbers of the cited documents:
    10BASE-T zero crossings at 8.0 and 8.5 bit times within +-11 ns with the twisted-pair
    model and +-20 ns without (UNH-IOL 10BASE-T Embedded MAU Test Suite v5.3, tests
    14.1.10 and 14.1.11, which cite IEEE 802.3 14.3.1.2.3); USB 2.0 Table 7-9 TDJ1
    +-3.5 ns, TDJ2 +-4 ns (source), TJR1 +-18.5 ns, TJR2 +-9 ns (receiver).

Controls inside the tests: the same check with the wrong high time (10 ns at a duty other
than 50 %) must raise; the hand-driven clock at 50 % must give the same pin edges, to the
picosecond, as cocotb's Clock.

RTL simulation has no gate or wire delay, so this shows the logic's dependence on the
duty, not the margins of the layout (the static timing of the half-cycle paths is in
docs/reset_clock.md).
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import First, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
import test as T  # noqa: E402
from eth_frame import build_frame, spi_sequence  # noqa: E402
import test_eth as E  # noqa: E402
import test_usb_fs as U  # noqa: E402

PERIOD = 20000  # ps
# 10BASE-T is the Protocol Block (firmware/eth_pb.pe) with the host procedure of test/eth_pb_mode.py,
# imported in front of this module in its 10BASE-T run (tools/ci_shards.py RUNS: ETH_PB=1). That
# procedure takes over every soft reset, so the USB test runs in the other run, without it.
PB_ETH = "eth_pb_mode" in sys.modules
DUTIES = [40, 45, 50, 55, 60]
BT = 100000  # 10BASE-T bit time, ps


class Duty:
    """Sets the bench clock's high time for one test and restores it."""

    def __init__(self, duty, hand=True):
        self.duty, self.hand = duty, hand

    def __enter__(self):
        self.old = (T.CLK_DUTY, T.CLK_HAND, T.CLK_PS)
        T.CLK_DUTY, T.CLK_HAND, T.CLK_PS = float(self.duty), self.hand, PERIOD
        return round(PERIOD * self.duty / 100)

    def __exit__(self, *a):
        T.CLK_DUTY, T.CLK_HAND, T.CLK_PS = self.old


def check_phases(times, t_ref, high_ps, what):
    """Every edge leaves at a rising clock edge (phase 0) or at a falling one (phase
    high_ps), and both kinds are present."""
    ph = sorted(set((t - t_ref) % PERIOD for t in times))
    assert set(ph) <= {0, high_ps}, f"{what}: edge phases {ph} ps, want 0 and {high_ps}"
    assert set(ph) == {0, high_ps}, f"{what}: only phases {ph} seen"
    return ph


def must_raise(fn, what):
    try:
        fn()
    except AssertionError:
        return
    raise AssertionError(f"control did not fail: {what}")


async def eth_frame_edges(dut, duty, hand=True):
    """Send one 64-byte frame; returns (edge events relative to a rising clock edge,
    decode result, frame, high time)."""
    with Duty(duty, hand) as high_ps:
        b, rec = await E.setup(dut)
        await RisingEdge(dut.clk)
        t_ref = get_sim_time("ps")
        rng = random.Random(7)
        frame = build_frame(b"\xff" * 6, bytes.fromhex("020000000001"), 0x88B5,
                            bytes(rng.randrange(256) for _ in range(46)))
        cfg, wr, tx = spi_sequence(frame, link_pulses=False)
        await b.xfer(cfg)
        await b.xfer(wr)
        assert rec.events == [], "line active before transmit"
        await b.xfer(tx)
        await E.wait_idle(b)
        await Timer(1, unit="us")
        res = E.decode_frame(rec.segments())
        ev = [(t - t_ref, n, v) for t, n, v in rec.events]
    return ev, res, frame, high_ps


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=not PB_ETH)
@no_late_at_end
async def test_duty_hand_clock_equals_cocotb_clock(dut):
    """Control of the method: the hand-driven clock at 50 % and cocotb's Clock give the
    same TD+/TD- edges at the same picoseconds after a rising clock edge."""
    a, ra, _, _ = await eth_frame_edges(dut, 50, hand=False)
    b, rb, _, _ = await eth_frame_edges(dut, 50, hand=True)
    assert len(a) > 600, len(a)
    assert a == b, "hand-driven 50 % clock differs from cocotb's Clock"
    c, _, _, _ = await eth_frame_edges(dut, 40, hand=True)
    assert c != a, "a 40 % clock left every edge where the 50 % clock has it"
    dut._log.info(f"DUTY CONTROL hand clock 50 % == cocotb Clock on {len(a)} edges; 40 % differs")


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=not PB_ETH)
@cocotb.parametrize(duty=DUTIES)
@no_late_at_end
async def test_duty_eth_tx(dut, duty):
    """10BASE-T transmitter: data decodes at every duty; mid-cell edges move by H - 10 ns."""
    ev, res, frame, high_ps = await eth_frame_edges(dut, duty)
    # the frame itself
    data = res["bytes"]
    assert data[:7] == [0x55] * 7 and data[7] == 0xD5, f"preamble/SFD {data[:8]}"
    assert bytes(data[8:]) == bytes(frame), "payload differs"
    assert E.crc32_bitwise(bytes(data[8:-4])) == int.from_bytes(bytes(data[-4:]), "little"), "FCS"
    # where in the clock the edges leave
    t0 = res["t0"]
    inside = sorted(set(t for t, _, _ in ev))
    check_phases(inside, 0, high_ps, "TD")
    if duty != 50:
        must_raise(lambda: check_phases(inside, 0, PERIOD // 2, "TD"), "phases checked with H = 10 ns")
    # deviation from the 50 ns grid of the first edge, and the 8.0 / 8.5 BT crossings
    d = high_ps - PERIOD // 2
    dev = res["dev"]
    assert set(dev) <= {0, d, -d}, f"deviation from the 50 ns grid {sorted(set(dev))} ps, want 0 or +-{abs(d)}"
    # zero crossings: every change of the differential level inside the burst, and the one
    # 8.0 and 8.5 bit times after each
    tset = [t0]
    for g in res["gaps"]:
        tset.append(tset[-1] + g)
    worst = 0
    n = 0
    for i, t in enumerate(tset):
        for k in (8 * BT, 8 * BT + BT // 2):
            # nearest crossing to t + k
            lo = min(tset, key=lambda x: abs(x - (t + k)))
            if abs(lo - (t + k)) < BT // 4:
                worst = max(worst, abs(lo - (t + k)))
                n += 1
    assert n > 100, n
    assert worst == abs(d), f"8.0/8.5 BT crossing deviation {worst} ps, want {abs(d)}"
    assert worst <= 11000, f"{worst} ps is outside +-11 ns (UNH-IOL 14.1.10)"
    if duty != 50:
        must_raise(lambda: E.check_frame(dut, res, frame), "test_eth's exact 50 ns grid check")
    else:
        E.check_frame(dut, res, frame)
    dut._log.info(f"DUTY FRAME_TX duty={duty} high={high_ps / 1000:.1f}ns edges={len(inside)} "
                  f"grid_dev={min(dev) / 1000:+.1f}..{max(dev) / 1000:+.1f}ns "
                  f"crossing_8.0_8.5BT_dev={worst / 1000:.1f}ns of {n} (limit 11 ns with TPM, 20 ns without) "
                  f"bytes_ok={len(data)}")


@cocotb.test(timeout_time=60, timeout_unit="ms", skip=PB_ETH)
@cocotb.parametrize(duty=DUTIES)
@no_late_at_end
async def test_duty_usb_fs_tx_pb(dut, duty):
    """USB full-speed transmitter of the Protocol Block (firmware/usb_fs_pb.pe): the chip's
    packets of a GET_DESCRIPTOR(device, 64) at address 0 decode at every duty; the jitter the
    duty adds. The delay-line taps are made one clock long, so the calibration is out of range
    and the fine edges stay bypassed: the pins move on the clock edges, as the check needs."""
    with Duty(duty) as high_ps:
        b, h = await U.bench(dut)
        dut.user_project.u_dly.tap_ps.value = PERIOD
        edges = []

        async def chip_edges():
            last = None
            while True:
                await First(dut.uio_out.value_change, dut.uio_oe.value_change)
                await ReadOnly()
                v = int(dut.uio_out.value) & 3
                if int(dut.uio_oe.value) & 1:
                    if last is not None and v != last:
                        edges.append(get_sim_time("ps"))
                    last = v
                else:
                    last = None
        mon = cocotb.start_soon(chip_edges())
        await RisingEdge(dut.clk)
        t_ref = get_sim_time("ps")
        await U.UsbPB().start(b)
        await h.wait_attach()
        await h.bus_reset(20)
        await Timer(10, unit="us")
        d = await h.control_read(0, U.setup_bytes(0x80, 6, 0x0100, 0, 64), 64, "dev64")
        assert d == U.DEVICE[:8], f"duty {duty}: {d.hex()}"
        mon.cancel()
        assert not int(dut.user_project.u_dly.cal_ok.value), "the calibration is in range"
        nx, pr = U.report_tx(h, prefix=f"DUTY{duty} PB")
        se0 = h.tx["se0"]
        eop = h.tx["eop"]
    d = abs(high_ps - PERIOD // 2) / 1000
    assert len(edges) > 50, len(edges)
    # every change of D+/D- that the chip drives: phase 0 or H
    ph = sorted(set((t - t_ref) % PERIOD for t in edges))
    assert set(ph) <= {0, high_ps}, f"D+/D- edge phases {ph}, want 0 and {high_ps}"
    assert set(ph) == {0, high_ps}, f"only phases {ph}"
    if duty != 50:
        must_raise(lambda: check_phases(edges, t_ref, PERIOD // 2, "D+/D-"), "phases checked with H = 10 ns")
    # the clock grid's bound at 50 % is QUANT (6.67 ns); the duty adds at most |H - 10 ns|
    assert nx <= U.QUANT + d + 0.01 and pr <= U.QUANT + d + 0.01, (nx, pr, d)
    if duty == 50:
        assert nx <= U.QUANT + 0.01 and pr <= U.QUANT + 0.01, (nx, pr)
    cocotb.log.info(f"DUTY USB_TX PB duty={duty} high={high_ps / 1000:.1f}ns chip edges={len(edges)} "
                    f"consecutive={nx:.3f}ns paired={pr:.3f}ns "
                    f"(source TDJ1 {U.TDJ1}, TDJ2 {U.TDJ2}; receiver TJR1 {U.TJR1}, TJR2 {U.TJR2}) "
                    f"SE0={min(se0):.1f}..{max(se0):.1f}ns (160..175) "
                    f"last_edge_to_SE0={min(eop):+.2f}..{max(eop):+.2f}ns (-2..+5) "
                    f"within_receiver_limits={nx <= U.TJR1 and pr <= U.TJR2}")

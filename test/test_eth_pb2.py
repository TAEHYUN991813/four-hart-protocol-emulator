# Protocol Block 10BASE-T 의 구현별 판정(링크 펄스의 정확한 clock, 끈 상태)을 사전 기록한 식으로 재는 4c 시험
# SPDX-License-Identifier: Apache-2.0
"""4c judgements with an expected value per implementation (director decision D3, 2026-11-30;
PREREG_4C4D_20261130/4c/PREREG_4c.md 2a and 10): the exact clocks of the link pulses of the
Protocol Block (firmware/eth_pb.pe with pe_pulse), from the rule of docs/pblock.md 'Pulse
sub-module': a clock with count 0 follows a restart (here every write to the module, RS_WR,
and the last clock of a sent frame, RS_TX), and the pulse starts P clocks after it.
Run: make -B COCOTB_TEST_MODULES=test_eth_pb2"""
import cocotb
import cocotb.utils
from cocotb.triggers import Edge, First, ReadOnly, RisingEdge, Timer
from late_check import no_late_at_end

from test_eth import pulses, wait_idle  # noqa: E402
from test_eth_pb import send, start  # noqa: E402

P, W, TAIL_CLOCKS, CLK_PS = 800000, 5, 15, 20000


class PulseWatch:
    """Clock numbers of the pulse module's writes (x_we), the frame ends (tx_end) and the
    clocks where it drives the pulse (p_drv), from u_pulse of the top level."""

    def __init__(self, dut):
        self.dut, self.n = dut, 0
        self.we, self.tx_end, self.drv = [], [], []
        cocotb.start_soon(self._run())

    async def _run(self):
        u = self.dut.user_project.u_pulse
        prev = 0
        while True:
            await RisingEdge(self.dut.clk)
            await ReadOnly()
            if int(u.x_we.value):
                self.we.append(self.n)
            if int(u.tx_end.value):
                self.tx_end.append(self.n)
            d = int(u.p_drv.value)
            if d and not prev:
                self.drv.append([self.n, 1])
            elif d:
                self.drv[-1][1] += 1
            prev = d
            self.n += 1


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_eth4c_pb_link_pulse_clocks(dut):
    """D3 for the Protocol Block (pre-registered, PREREG_4c.md 10): with no frame, the first
    pulse starts P + 1 clocks after the last write to the pulse module (the WID write of
    eth_pb.pe), the next P clocks after it, each W clocks; after a frame the first pulse starts
    P + 1 clocks after the frame's tx_end; on the pins TD+ is high 100 ns for each and the pin
    offset is the same for every pulse."""
    pw = PulseWatch(dut)
    impl = await start(dut, "pb", link_pulses=True)
    rec = impl.rec
    await Timer(33, unit="ms")
    assert pw.we and len(pw.drv) >= 2, (pw.we[-3:], pw.drv)
    a0 = pw.drv[0][0] - pw.we[-1]
    per = pw.drv[1][0] - pw.drv[0][0]
    lp = pulses(rec.segments())
    pin_off = [round(t / CLK_PS) - d for (t, _), (d, _) in zip(lp, pw.drv)]
    dut._log.info(f"ETH4C pb pulses, no frame: last write clock {pw.we[-1]}, starts {pw.drv[:3]}, "
                  f"first - last write {a0} clocks, period {per}, widths {[w for _, w in pw.drv]}, "
                  f"pin widths ns {[w / 1000 for _, w in lp]}, pin clock - p_drv clock {pin_off}")
    n_lp = len(pw.drv)
    frame = bytes(range(64))
    res = await send(impl, frame)
    await Timer(17, unit="ms")
    t_end = [c for c in pw.tx_end if c > pw.drv[n_lp - 1][0]]
    after = [d for d in pw.drv[n_lp:]]
    assert t_end and after, (pw.tx_end[-3:], pw.drv[-3:])
    b0 = after[0][0] - t_end[0]
    lp2 = [p for p in pulses(rec.segments()) if p[0] > res["t_idle"]]
    soi_to_pin = (lp2[0][0] - res["t_soi"]) / CLK_PS if lp2 else None
    dut._log.info(f"ETH4C pb pulses, after a frame: tx_end clock {t_end[0]}, first pulse {after[0]}, "
                  f"first - tx_end {b0} clocks; TP_IDL start to the pin pulse {soi_to_pin} clocks")
    assert a0 == P + 1, a0
    assert per == P, per
    assert all(w == W for _, w in pw.drv), pw.drv
    assert all(w == 100000 for _, w in lp + lp2), (lp, lp2)
    assert len(set(pin_off)) == 1, pin_off
    assert b0 == P + 1, b0
    assert soi_to_pin == TAIL_CLOCKS + P + 1, soi_to_pin


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_eth4c_pb_quiet_without_link_pulses(dut):
    """T5 for the Protocol Block (PREREG_4c.md 10): eth_pb.pe with link pulses off; after a frame
    the PB pins carry nothing for 25 ms, and before eth_pb.pe has run (unit off after reset)
    the PB pins are not driven at all (uio_oe of P4 and P5 0) while an FRAME_TX starts nothing
    (no unit takes it)."""
    impl = await start(dut, "pb", link_pulses=False)
    b, rec = impl.b, impl.rec
    check = await send(impl, bytes(range(64)))
    assert check["bytes"][8:] == list(range(64)), "frame"
    n = len(rec.events)
    await Timer(25, unit="ms")
    assert len(rec.events) == n, f"PB pins moved without link pulses: {rec.events[n:n + 4]}"
    # unit off: a soft reset clears the unit; FRAME_TX now starts nothing (fb_tx 0)
    await b.xfer([0x01, 4])
    oe0 = rec.oe_log[-1][1] if rec.oe_log else None
    n = len(rec.events)
    await b.xfer([0x42, 0x00])
    from eth_frame import spi_sequence
    _, wr, tx = spi_sequence(bytes(range(64)), link_pulses=False)
    await b.xfer(wr)
    await b.xfer(tx)
    await wait_idle(b)
    await Timer(5, unit="ms")
    dut._log.info(f"ETH4C pb quiet: after the soft reset OE of P4/P5 {oe0}, PB pin events {len(rec.events) - n}, "
                  f"uo_out[7:6] {int(dut.uo_out.value) >> 6 & 3}")
    assert oe0 == 0, rec.oe_log[-3:]
    assert len(rec.events) == n, rec.events[n:n + 4]


async def reserved_run(dut, impl, cfg):
    """10BASE-T set up again (eth_pb.pe loaded and run after a soft reset, line settings), then
    LINE_CFG = cfg, a 64-byte frame and 17 ms (past the first link pulse a unit would send, 16 ms):
    every change of uo_out, uio_out and uio_oe with its time from the write, and STATUS after the
    write, after the frame and at the end."""
    b = impl.b
    await b.xfer([0x42, 0x00])
    await impl.boot(link_pulses=False)
    await RisingEdge(dut.clk)
    t0 = cocotb.utils.get_sim_time("ps")
    ev = []

    async def watch():
        while True:
            await First(Edge(dut.uo_out), Edge(dut.uio_out), Edge(dut.uio_oe))
            ev.append((cocotb.utils.get_sim_time("ps") - t0, int(dut.uo_out.value),
                       int(dut.uio_out.value), int(dut.uio_oe.value)))
    task = cocotb.start_soon(watch())
    await b.xfer([0x42, cfg])
    st = [await b.status()]
    check = await send(impl, bytes(range(64)))
    st.append(await b.status())
    await Timer(17, unit="ms")
    st.append(await b.status())
    task.cancel()
    return ev, st, check


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_eth4c_pb_reserved_cfg_bits_ignored(dut):
    """LINE_CFG bits 1, 0 and 4 are reserved and ignored when written (docs/architecture.md, Host SPI;
    added with step 4 in place of a check of the RTL's internal names, director 2026-11-30): the
    same run with LINE_CFG 0x00 and with 0x13 gives the same pin changes at the same picoseconds and
    the same STATUS, for 17 ms after the write. Control (the tree before step 4): 0x13 turned the
    old 10BASE-T pins and link pulses on and the USB unit, so the two runs differ there."""
    impl = await start(dut, "pb", link_pulses=False)
    ev0, st0, c0 = await reserved_run(dut, impl, 0x00)
    ev1, st1, c1 = await reserved_run(dut, impl, 0x13)
    diff = next((i for i, (a, b) in enumerate(zip(ev0, ev1)) if a != b), None)
    dut._log.info(f"ETH4C reserved bits: {len(ev0)} and {len(ev1)} pin changes, first difference "
                  f"{diff if diff is not None else 'none'}; STATUS {st0} / {st1}")
    assert c0["bytes"][8:] == list(range(64)) and c1["bytes"][8:] == list(range(64)), "frame"
    assert ev0 == ev1, (len(ev0), len(ev1), diff, ev0[diff] if diff is not None else None,
                        ev1[diff] if diff is not None else None)
    assert st0 == st1, (st0, st1)

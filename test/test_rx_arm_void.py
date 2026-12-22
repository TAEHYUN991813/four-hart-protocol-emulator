# 무장 요청이 받아들여지지 않아도 앞 프레임의 done 을 지우고(수신이 없을 때), 진행 중 수신은 건드리지 않는지 line mode, 10BASE-T, RMII 경로에서 보는 시험
"""An arm request (RX_ARM 1 or rxarm) means the frame before has been read (4f commit 6,
director 11-30): taken, it arms as before; not taken (transmit busy, capture armed, line mode
without EDGE emode 2 or 3) with no receive in progress, it clears done, fcs ok and len, so
RX_STATUS reads receiving 0, done 0 and rxwait returns at once with Z = 1; with a receive in
progress it changes nothing. After either, the next frame's done, ok and len show again.

- test_rx_void_capture_line: line mode (EDGE emode 3), a frame received, then the capture armed:
  the host arm and the hart's rxarm are not taken; done is cleared and rxwait gives Z = 1 (the
  reproduction of 01d722a6, where rxwait gave Z = 0 for the frame before); then the next frame.
- test_rx_void_own_kept: line mode armed (hunting, su_rxarm 1), the hart sets EDGE 0, the host
  arms: refused, the armed receive is kept (01d722a6 disarmed it); EDGE 3 again, a frame: done,
  its length and its bytes.
- test_rx_void_eth_tx: 10BASE-T (firmware/eth_pb.pe on the Protocol Block, the host procedure of
  test/eth_pb_mode.py): a frame, then the host arms while the transmitter is busy: done, fcs ok,
  len cleared, nothing armed; then the next frame. It runs only in the module's 10BASE-T run
  (tools/ci_shards.py RUNS: ETH_PB=1, eth_pb_mode in front), the other tests only in the other run
  (that procedure takes over every soft reset and LINE_CFG write), as test_clock_duty does.
- test_rx_void_rmii_capture: RMII 100 Mbit/s on the Protocol Block (firmware/rmii_pb.pe with the
  host procedure and PHY model of test_su_lmod): a frame, then the host arms with the capture
  armed: done cleared; then the next frame.
- test_rx_void_not_owner: line mode, a frame received; the hart that does not own the unit runs
  rxarm: no request (pe_core: su_mine), done stays.
Run: make -B COCOTB_TEST_MODULES=test_rx_arm_void
     make -B ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_rx_arm_void"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from eth_frame import build_frame, spi_sequence  # noqa: E402
from test import Bench  # noqa: E402
from test_eth_rx import read_buffer, receive, rx_status  # noqa: E402
from test_rmii import MAC, PEER, RMII100, rx_one  # noqa: E402
from test_su_lmod import setup_pb as rmii_setup  # noqa: E402
from test_su_chip import GL, mem, start_fw, wait_halt  # noqa: E402
from test_su_linemode import LINE_W, RX_DATA, RX_FW, send_nrz  # noqa: E402
from test_usb_fs import CAP_R, RX_ARM, RX_STATUS  # noqa: E402

CAP_SET, CAP_ARM, CAP_STOP = 0x30, 0x31, 0x33
PB_ETH = "eth_pb_mode" in sys.modules   # the 10BASE-T run (see the module docstring)


async def rxs(b):
    hi, lo = (await b.xfer([RX_STATUS, 0, 0]))[1:3]
    return {"own": hi >> 7 & 1, "done": hi >> 6 & 1, "ok": hi >> 5 & 1, "len": (hi & 7) << 8 | lo}


ERXW_FW = """        rxb r3              ; wait for the host
        rxarm
        rxwait
        ldi r6, 0
        jnz zs
        ldi r6, 1
zs:     st r6, 0x08         ; 1: Z = 1 (no good frame)
        rxb r3              ; wait for the host: the next frame
        rxarm
        rxwait
        ldi r6, 0
        jnz zt
        ldi r6, 1
zt:     st r6, 0x09
        halt
"""


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL or PB_ETH)
@no_late_at_end
async def test_rx_void_capture_line(dut):
    b = Bench(dut)
    await b.start()
    u = dut.user_project
    b.drive(6, 1)
    await start_fw(b, RX_FW.replace("        halt\n", ERXW_FW))
    await b.xfer([LINE_W, 0, 0x40])          # lcfg: fb_rx
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 20)
    await send_nrz(b, RX_DATA)
    st0 = await rxs(b)
    await b.xfer([CAP_SET, 0xFF, 0])
    await b.xfer([CAP_ARM])                  # the receive is done: the capture arms
    cap = int(u.cap_state.value)
    await b.xfer([RX_ARM, 1])               # not taken (capture armed)
    st1 = await rxs(b)
    await b.send([1])                        # the hart: rxarm (not taken), rxwait
    await ClockCycles(dut.clk, 200)
    z1 = (await mem(b, 0x08, 1))[0]
    await b.xfer([CAP_STOP])
    await b.send([1])                        # the hart: rxarm (taken), rxwait waits for the frame
    await ClockCycles(dut.clk, 50)
    armed = int(u.su_rxarm.value)
    await send_nrz(b, RX_DATA)
    await wait_halt(b)
    z2 = (await mem(b, 0x09, 1))[0]
    st2 = await rxs(b)
    buf = list((await b.xfer([CAP_R, 0] + [0] * len(RX_DATA)))[2:2 + len(RX_DATA)])
    dut._log.info(f"RX VOID capture line: after the frame {st0}, cap_state {cap}, after the host arm {st1}, "
                  f"rxwait after rxarm Z {z1}; next arm taken {armed}, rxwait Z {z2}, RX_STATUS {st2}, buffer ok {buf == RX_DATA}")
    assert st0["done"] == 1 and st0["len"] == len(RX_DATA) and cap != 0, (st0, cap)
    assert st1 == {"own": 0, "done": 0, "ok": 0, "len": 0}, st1
    assert z1 == 1, "rxwait after a request not taken reports the frame before"
    assert armed == 1 and st2["done"] == 1 and st2["len"] == len(RX_DATA) and buf == RX_DATA, (armed, st2, buf)


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL or PB_ETH)
@no_late_at_end
async def test_rx_void_own_kept(dut):
    b = Bench(dut)
    await b.start()
    u = dut.user_project
    b.drive(6, 1)
    fw = RX_FW.replace("        halt\n", """        rxb r3
        ldi r0, 0x00
        pbwrite 24, r0          ; EDGE emode 0 (page 1 still selected)
        rxb r3
        ldi r0, 0xC0
        pbwrite 24, r0          ; EDGE emode 3 again
        halt
""")
    await start_fw(b, fw)
    await b.xfer([LINE_W, 0, 0x40])
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 20)
    a0 = (int(u.su_rxarm.value), await rxs(b))
    await b.send([1])                        # EDGE 0
    await ClockCycles(dut.clk, 100)
    a1 = (int(u.su_rxarm.value), int(u.u_pblock.rx_eok.value))
    await b.xfer([RX_ARM, 1])               # refused (EDGE 0), the armed receive is kept
    await ClockCycles(dut.clk, 5)
    a2 = (int(u.su_rxarm.value), await rxs(b))
    await b.send([1])                        # EDGE 3
    await wait_halt(b)
    await send_nrz(b, RX_DATA)
    st = await rxs(b)
    buf = list((await b.xfer([CAP_R, 0] + [0] * len(RX_DATA)))[2:2 + len(RX_DATA)])
    dut._log.info(f"RX VOID own kept: armed before (su_rxarm, RX_STATUS) {a0}; after EDGE 0 (su_rxarm, rx_eok) {a1}; "
                  f"after the refused arm {a2}; after EDGE 3 and a frame {st}, buffer {[hex(x) for x in buf]}")
    assert a0[0] == 1 and a0[1]["own"] == 1 and a1 == (1, 0), (a0, a1)
    assert a2[0] == 1 and a2[1]["own"] == 1, f"the refused arm dropped the armed receive: {a2}"
    assert st["done"] == 1 and st["len"] == len(RX_DATA) and buf == RX_DATA, (st, buf)


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=not PB_ETH)
@no_late_at_end
async def test_rx_void_eth_tx(dut):
    b = Bench(dut)
    await b.start()
    first = build_frame(b"\xff" * 6, bytes(6), 0x0800, b"first frame")
    second = build_frame(b"\xff" * 6, bytes(6), 0x0800, b"second frame, longer")
    cfg, wr, tx = spi_sequence(first, link_pulses=False)
    await b.xfer(cfg)
    st0 = await receive(b, first)
    await b.xfer(wr)
    await b.xfer(tx)                         # the transmitter starts
    busy = (await b.status())[0] & 0x08
    await b.xfer([RX_ARM, 1])               # not taken (transmitter busy)
    st1 = await rx_status(b)
    while (await b.status())[0] & 0x08:
        await Timer(5, unit="us")
    st2 = await receive(b, second)
    buf = await read_buffer(b, len(second))
    dut._log.info(f"RX VOID eth tx: first {st0}, transmitter busy {busy}, after the host arm {st1}, second {st2}")
    assert st0["done"] == 1 and st0["fcs_ok"] == 1 and st0["len"] == len(first), st0
    assert busy and st1 == {"own": 0, "done": 0, "fcs_ok": 0, "len": 0}, (busy, st1)
    assert st2["done"] == 1 and st2["fcs_ok"] == 1 and st2["len"] == len(second) and buf == second, (st2, buf)


@cocotb.test(timeout_time=200, timeout_unit="ms", skip=PB_ETH)
@no_late_at_end
async def test_rx_void_rmii_capture(dut):
    b, phy = await rmii_setup(dut, RMII100)
    first = build_frame(MAC, PEER, 0x88B5, b"rmii first")
    second = build_frame(MAC, PEER, 0x88B5, b"rmii second frame")
    st0 = await rx_one(b, phy, first)
    await b.xfer([CAP_SET, 0xFF, 0])
    await b.xfer([CAP_ARM])
    await b.xfer([RX_ARM, 1])               # not taken (capture armed)
    st1 = await rx_status(b)
    await b.xfer([CAP_STOP])
    st2 = await rx_one(b, phy, second)
    buf = await read_buffer(b, len(second))
    dut._log.info(f"RX VOID rmii capture: first {st0}, after the host arm {st1}, second {st2}")
    assert st0["done"] == 1 and st0["fcs_ok"] == 1 and st0["len"] == len(first), st0
    assert st1 == {"own": 0, "done": 0, "fcs_ok": 0, "len": 0}, st1
    assert st2["done"] == 1 and st2["fcs_ok"] == 1 and st2["len"] == len(second) and buf == second, (st2, buf)


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL or PB_ETH)
@no_late_at_end
async def test_rx_void_not_owner(dut):
    b = Bench(dut)
    await b.start()
    b.drive(6, 1)
    b.drive(7, 0)
    hart1 = """
hart1:  waitp 7, 1          ; the host: the frame has ended
        rxarm               ; not the owner: no request
        halt
"""
    await start_fw(b, RX_FW + hart1, owner=0, harts=3)
    await b.xfer([LINE_W, 0, 0x40])
    await b.xfer([RX_ARM, 1])
    await ClockCycles(dut.clk, 20)
    await send_nrz(b, RX_DATA)
    st0 = await rxs(b)
    b.drive(7, 1)
    await wait_halt(b, 0xC0)
    st1 = await rxs(b)
    dut._log.info(f"RX VOID not owner: after the frame {st0}, after the other hart's rxarm {st1}")
    assert st0["done"] == 1 and st1 == st0, (st0, st1)

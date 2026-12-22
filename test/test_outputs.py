# 다른 시험이 읽지 않던 출력(gpo 핀, 데이터 준비 핀, 포트 전체 읽기, 상태 쌍 반복)을 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Outputs no other test looked at, found by mutation testing (docs/mutation.md).

uo_out[7:2] are the general outputs (gpo), uo_out[1] says the core has data for the
host (out FIFO not empty), rdp reads all eight protocol pins at once, RX_STATUS and PEL_R
repeat their byte pairs, capon/capoff drive the capture from firmware. LINE_CFG values that
selected the RMII unit before step 4 drive nothing. The power-on test
reads every host register before anything is set up, so a wrong reset value that a
later soft reset or arm would hide still shows. A byte the core pushes while the host
reads an empty FIFO is not lost (second mutation campaign).
"""
from cocotb.triggers import ClockCycles, Timer

import cocotb
from late_check import no_late_at_end
from test import Bench


def gpo_pins(dut):
    return (int(dut.uo_out.value) >> 2) & 0x3F


def data_ready(dut):
    return (int(dut.uo_out.value) >> 1) & 1


async def wait_halted(b, mask=0x40):
    for _ in range(200):
        if (await b.status())[0] & mask == mask:
            return
        await ClockCycles(b.dut.clk, 50)
    raise AssertionError("hart did not halt")


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_gpo_pins_and_data_ready(dut):
    """gpo drives uo_out[7:2] (0 after reset and after a soft reset); uo_out[1] is high
    exactly while the core has bytes for the host."""
    b = Bench(dut)
    await b.start()
    assert gpo_pins(dut) == 0, f"gpo after reset {gpo_pins(dut):#x}"
    assert data_ready(dut) == 0, "data ready with an empty FIFO"
    await b.run_program(text="""
        ldi r0, 0x2A
        gpo r0
        ldi r1, 0x5C
        txb r1
        halt
    """)
    await wait_halted(b)
    assert gpo_pins(dut) == 0x2A, f"gpo pins {gpo_pins(dut):#x}"
    assert data_ready(dut) == 1, "one byte waiting but data ready low"
    assert await b.recv(1) == [0x5C]
    await ClockCycles(dut.clk, 10)
    assert data_ready(dut) == 0, "FIFO read empty but data ready high"
    await b.xfer([0x01, 4])
    await ClockCycles(dut.clk, 10)
    assert gpo_pins(dut) == 0, f"gpo after soft reset {gpo_pins(dut):#x}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_whole_port_read(dut):
    """woe/wrp drive P7..P4, the test drives P3..P0, rdp reads all eight."""
    b = Bench(dut)
    await b.start()
    for pin, level in enumerate([1, 0, 1, 0]):
        b.drive(pin, level)
    await b.run_program(text="""
        ldi r0, 0xF0
        woe r0
        ldi r1, 0xA0
        wrp r1
        nop
        nop
        nop
        nop
        rdp r2
        txb r2
        halt
    """)
    assert await b.recv(1) == [0xA5]
    assert int(dut.uio_oe.value) == 0xF0
    assert int(dut.uio_out.value) & 0xF0 == 0xA0


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_power_on_state(dut):
    """Every host-visible register reads its reset value before anything is set up."""
    b = Bench(dut)
    await b.start()
    assert int(dut.uo_out.value) == 0, f"uo_out {int(dut.uo_out.value):#x}"
    assert int(dut.uio_oe.value) == 0, "protocol pins released"
    status = (await b.xfer([0x03] + [0] * 7))[1:]
    assert status == [0, 0, 0, 0, 0, 0x50, 0], f"STATUS {status}"
    assert (await b.xfer([0x44] + [0] * 4))[1:] == [0] * 4, "RX_STATUS"
    assert (await b.xfer([0x34] + [0] * 4))[1:] == [0] * 4, "PEL_R"
    assert (await b.xfer([0x21, 0]))[1:] == [0], "FIFO_R of an empty FIFO"
    assert (await b.xfer([0x32, 0] + [0] * 128))[2:] == [0] * 128, "capture memory"
    assert (await b.xfer([0x13, 0x00] + [0] * 32))[2:] == [0] * 32, "data memory 0x00"
    assert (await b.xfer([0x13, 0xA0] + [0] * 96))[2:] == [0] * 96, "data memory 0xA0"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_status_pairs_repeat(dut):
    """RX_STATUS repeats its {flags, len hi}, len lo pair for as long as the host clocks. The
    receiver the arm reaches is RMII on the Protocol Block (firmware/rmii_pb.pe, test_su_lmod)."""
    from test_su_lmod import setup_pb
    b, _ = await setup_pb(dut, 0x20)
    await b.xfer([0x43, 1])  # arm the receiver: the own flag is set
    rx = (await b.xfer([0x44] + [0] * 6))[1:]
    assert rx == [0x80, 0, 0x80, 0, 0x80, 0], f"RX_STATUS {rx}"
    await b.xfer([0x43, 0])
    rx = (await b.xfer([0x44] + [0] * 6))[1:]
    assert rx == [0] * 6, f"RX_STATUS after cancel {rx}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_eth_cfg_old_rmii_values_select_nothing(dut):
    """Since step 4 (pe_rmii removed) LINE_CFG[7:5] = 1 and 2 (RMII 10 and 100 Mbit/s before) and
    bits 2 and 3 select nothing, and RX_MATCH takes its six bytes and keeps none (docs/rmii.md,
    docs/architecture.md): after each value with RX_MATCH, FRAME_TX and RX_ARM 1, no uio pin and none of
    uo[7:2] moves (uo[0] and uo[1] answer the host), STATUS never shows the transmitter busy, RX_STATUS stays 0, and STATUS and the data
    memory read as before the commands. Read at the pins and through the host link only."""
    b = Bench(dut)
    await b.start()
    data = [(i * 29 + 3) & 0xFF for i in range(60)]
    await b.xfer([0x40, 0] + data)
    st0 = await b.status()
    dm0 = (await b.xfer([0x13, 0x00] + [0] * 32))[2:]
    moves = {"n": 0}

    async def pins():
        last = None
        while True:
            await ClockCycles(dut.clk, 1)
            v = (str(dut.uo_out.value)[:6], str(dut.uio_out.value), str(dut.uio_oe.value))  # uo[7:2]: MISO and data ready answer the host
            moves["n"] += last is not None and v != last
            last = v

    res = {}
    for cfg in (0x20, 0x40, 0x2C, 0x4C):
        t = cocotb.start_soon(pins())
        await b.xfer([0x45, 0x02, 0x11, 0x22, 0x33, 0x44, 0x55])   # RX_MATCH
        await b.xfer([0x42, cfg])
        await b.xfer([0x41, 60])                                    # FRAME_TX
        busy = [((await b.status())[0] >> 3) & 1 for _ in range(4)]
        await b.xfer([0x43, 1])                                     # RX_ARM arm
        rxs = (await b.xfer([0x44] + [0] * 4))[1:]
        await ClockCycles(dut.clk, 3000)
        await b.xfer([0x43, 0])
        t.cancel()
        st = await b.status()
        dm = (await b.xfer([0x13, 0x00] + [0] * 32))[2:]
        res[cfg] = (moves["n"], sum(busy), rxs, st == st0, dm == dm0)
        moves["n"] = 0
    dut._log.info(f"LINE_CFG old RMII values (pin moves, busy reads, RX_STATUS, STATUS same, data memory same): {res}")
    assert all(v == (0, 0, [0] * 4, True, True) for v in res.values()), res


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_eth_cfg_old_spw_value_selects_nothing(dut):
    """Since step 4 (pe_spw removed) LINE_CFG[7:5] = 3 (SpaceWire before) selects nothing
    (docs/spacewire.md): a hart first sets gpo[5:4] = 1 (uo[7:6] high), then after LINE_CFG
    0x60 or 0x7F with FRAME_TX and RX_ARM 1 no uio pin and none of uo[7:2] moves (uo[7:6] stay
    1: before step 4, 0x60 took uo[7:6] from gpo for the unit's D and S, which are 0 until a
    hart enables the transmitter), STATUS never shows the transmitter busy, RX_STATUS stays 0,
    and STATUS and the data memory read as before the commands. Read at the pins and through
    the host link only."""
    b = Bench(dut)
    await b.start()
    await b.run_program(text="ldi r0, 0x30\ngpo r0\nhalt\n")
    await ClockCycles(dut.clk, 200)
    assert (int(dut.uo_out.value) >> 6) & 3 == 3, f"uo_out {int(dut.uo_out.value):#04x}"
    data = [(i * 29 + 3) & 0xFF for i in range(60)]
    await b.xfer([0x40, 0] + data)
    st0 = await b.status()
    dm0 = (await b.xfer([0x13, 0x00] + [0] * 32))[2:]
    moves = {"n": 0}

    async def pins():
        last = None
        while True:
            await ClockCycles(dut.clk, 1)
            v = (str(dut.uo_out.value)[:6], str(dut.uio_out.value), str(dut.uio_oe.value))  # uo[7:2]: MISO and data ready answer the host
            moves["n"] += last is not None and v != last
            last = v

    res = {}
    for cfg in (0x60, 0x7F):
        t = cocotb.start_soon(pins())
        await b.xfer([0x42, cfg])
        await b.xfer([0x41, 60])                                    # FRAME_TX
        busy = [((await b.status())[0] >> 3) & 1 for _ in range(4)]
        await b.xfer([0x43, 1])                                     # RX_ARM arm
        rxs = (await b.xfer([0x44] + [0] * 4))[1:]
        await ClockCycles(dut.clk, 3000)
        await b.xfer([0x43, 0])
        t.cancel()
        st = await b.status()
        dm = (await b.xfer([0x13, 0x00] + [0] * 32))[2:]
        res[cfg] = (moves["n"], (int(dut.uo_out.value) >> 6) & 3, sum(busy), rxs, st == st0, dm == dm0)
        moves["n"] = 0
    dut._log.info(f"LINE_CFG old SpaceWire value (pin moves, uo[7:6], busy reads, RX_STATUS, STATUS same, "
                  f"data memory same): {res}")
    assert all(v == (0, 3, 0, [0] * 4, True, True) for v in res.values()), res


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_soft_reset_stops_capture(dut):
    """A soft reset returns an armed capture to idle with no entries."""
    b = Bench(dut)
    await b.start()
    await b.xfer([0x30, 0xFF, 15])  # slowest tick: no filler entries while the host reads
    await b.xfer([0x31])
    b.drive(0, 0)
    await ClockCycles(dut.clk, 20)
    status = await b.status()
    assert status[0] & 3 == 2 and status[4] & 0x3F == 1, f"one entry, running: {status}"
    await b.xfer([0x01, 4])
    status = await b.status()
    assert status[0] & 3 == 0 and status[4] & 0x3F == 0, f"after soft reset: {status}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_pel_period_readout(dut):
    """PEL_R repeats its integer, fraction pair; the fraction byte carries the half clock
    of a 100.5-clock reference period."""
    b = Bench(dut)
    await b.start()
    await b.run_program(text="""
        pelsel 0, 1     ; reference: rising edges of P0
        halt
    """)
    for _ in range(60):
        b.drive(0, 1)
        await Timer(1005, unit="ns")
        b.drive(0, 0)
        await Timer(1005, unit="ns")
    rx = (await b.xfer([0x34] + [0] * 6))[1:]
    assert rx[0::2] == [rx[0]] * 3 and rx[1::2] == [rx[1]] * 3, f"PEL_R pairs {rx}"
    est = rx[0] + rx[1] / 256
    assert abs(est - 100.5) < 0.25, f"period estimate {est}"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_capture_from_firmware(dut):
    """capon arms the capture and capoff stops it, as the host commands do."""
    b = Bench(dut)
    await b.start()
    await b.xfer([0x30, 0xFF, 15])
    await b.run_program(text="""
        capon
        rxb r0          ; wait for the host
        capoff
        halt
    """)
    await ClockCycles(dut.clk, 20)
    assert (await b.status())[0] & 3 == 1, "capon armed the capture"
    await b.xfer([0x20, 1])
    await wait_halted(b)
    assert (await b.status())[0] & 3 == 0, "capoff stopped the capture"


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_fifo_r_keeps_a_byte_pushed_during_the_read(dut):
    """A byte the core pushes while the host is already clocking out a FIFO_R byte of an
    empty FIFO (that byte reads 0) stays in the FIFO for the next read: the host interface
    pops only after a byte has really been shifted out (src/pe_hostif.v, out_pop)."""
    from cocotb.utils import get_sim_time
    b = Bench(dut)
    await b.start()
    b.drive(0, 0)
    await b.run_program(text="""
        waitp 0, 1          ; the test raises P0 in the middle of a FIFO_R data byte
        ldi r1, 0x5A
        txb r1
        halt
    """)
    await ClockCycles(dut.clk, 50)
    clk_ps = 20000
    t0 = get_sim_time("ps")
    seen = {}

    async def push_mid_byte():
        # the command byte takes clocks 5 to 125 of the transfer, the data byte 125 to 245
        await ClockCycles(dut.clk, 180)
        b.drive(0, 1)
        while not data_ready(dut):
            await ClockCycles(dut.clk, 1)
        seen["ready"] = (get_sim_time("ps") - t0) // clk_ps

    cocotb.start_soon(push_mid_byte())
    first = (await b.xfer([0x21, 0]))[1]
    second = (await b.xfer([0x21, 0]))[1]
    dut._log.info(f"FIFO_R {first:#04x}, then {second:#04x}; the byte was pushed at clock {seen.get('ready')}")
    assert 140 <= seen.get("ready", 0) <= 230, f"the push did not fall inside the data byte: {seen}"
    assert (first, second) == (0x00, 0x5A), f"FIFO_R {first:#04x} then {second:#04x}"

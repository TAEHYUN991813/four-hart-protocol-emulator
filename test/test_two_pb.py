# 두 core 의 Protocol Block 이 각자의 owner hart 로 서로 다른 프로토콜(core 0 UART 송신, core 1 SPI master)을 동시에 도는지 보는 칩 시험
# SPDX-License-Identifier: Apache-2.0
"""Two Protocol Blocks at once, on the RTL in src/.

| hart | block | firmware (from) | pins | other side |
|---|---|---|---|---|
| core 0 hart 0 | `u_pblock` (core 0) | UART 8N1 at 921,600 bit/s (`UART_TX_FW` of test_su_chip.py, TX on P4) | P4 | `LineMonitor` of test_uart.py |
| core 1 hart 2, or hart 3 | `u_pblock1` (core 1, ADV 0) | SPI master mode 0 (`SPI_FW` of test_su_chip.py, SCK 625 kHz) | P0 MOSI, P1 MISO, P2 SCK, P3 CS | `SpiSlave` of test_su.py |

`SU_OWN` bit 0 = 0 gives core 0's block to hart 0; bit 1 names core 1's owner (0 hart 2,
1 hart 3). The SPI transfer (64 bits at 80 clocks a bit) is longer than the UART message and
ends after it, so the UART message is sent while SCK is running.

Judged, for each run:
1. the UART line carries the eight bytes (start and stop bits right), and the SPI slave gets
   the eight MOSI bytes while core 1 stores the eight MISO bytes;
2. SCK has 128 edges, and every UART edge after the first (the first start bit, which comes
   a few clocks before SCK starts) falls between the first and the last SCK edge;
3. with both blocks running, every edge of each protocol's pins comes at the same clock
   (counted from the run command) as when its block runs alone;
4. the pad rule at every edge and no zero-width pulse (PadWatch of test_su_chip.py).
Two more tests use core 1's block alone (ADV 0 refuses the settings of functions it does not
have and sets FLAG late, docs/pblock.md):
- test_two_pb_late_stops_setup: firmware asks for the fine bit (CLKC bit 0), reads FLAG and
  stops its setup when late is set; on core 1's block it stops (no SCK), the same firmware on
  core 0's block (which has fine edges) sees no late and runs the transfer;
- test_two_pb_lcfg_refused_rx_kept: an LCFG write with fb_rx is refused (LCFG stays 0, late 1)
  and the SPI transfer after it receives every MISO byte through the RX FIFO.
Results are printed as 'TWO PB ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, Timer
from cocotb.utils import get_sim_time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench, CLK_PS  # noqa: E402
from test_core1 import load0, load1, run, status, DATA_W1, DATA_R1  # noqa: E402
from test_su import SpiSlave, bits_to_bytes_msb  # noqa: E402
from test_su_chip import BAUD, SPI_FW, UART_TX_FW, PadWatch  # noqa: E402
from test_uart import LineMonitor  # noqa: E402

GL = os.environ.get("GATES") == "yes"
SU_OWN, DATA_W = 0x46, 0x12
MOSI, MISO, SCK, CS, UTX = 0, 1, 2, 3, 4
SPI_PINS, UART_PINS = (MOSI, SCK, CS), (UTX,)
SPI_OUT = [0x3C, 0xA5, 0x0F, 0xF0, 0x55, 0xAA, 0x81, 0x7E]
SPI_IN = [0x12, 0x34, 0x56, 0x78, 0x9A, 0xBC, 0xDE, 0xF1]
UART_MSG = [0x55, 0x00, 0xFF, 0xA3, 0x0F, 0x81, 0x7E, 0x3C]
SPI_CLKC, SPI_DIVI, SPI_SMP = 0x10, 40, 1      # mode 0, data idle 1; SCK half period 40 clocks
WAIT_US = 160


def uart_fw():
    old = "        ldi r0, 0x01\n        pbwrite PINS, r0        ; TX P0, RX P1"
    assert UART_TX_FW.count(old) == 1
    return UART_TX_FW.replace(old, "        ldi r0, 0x45\n        pbwrite PINS, r0        ; TX P4, RX P5")


async def one_run(dut, uart_on, spi_hart):
    """One run: core 0 hart 0 sends the UART message when uart_on; spi_hart (None, 2 or 3) runs
    the SPI master on core 1. Returns the edges per protocol and what the other sides got."""
    b = Bench(dut)
    await b.start()
    for p in (MOSI, MISO, CS, UTX):
        b.drive(p, None)
    b.drive(SCK, 0)       # SCK idle (mode 0) held by the bench until the block drives it
    w0, _ = assemble(uart_fw())
    t1 = SPI_FW if spi_hart != 3 else "        halt\nhart1:\n" + SPI_FW
    w1, l1 = assemble(t1)
    await b.xfer([0x01, 0])
    await load0(b, w0)
    await load1(b, w1, l1.get("hart1", 0))
    await b.xfer([DATA_W, 0x00, len(UART_MSG)])
    await b.xfer([DATA_W, 0xA0] + UART_MSG)
    await b.xfer([DATA_W1, 0x00, SPI_CLKC, SPI_DIVI, SPI_SMP, len(SPI_OUT)])
    await b.xfer([DATA_W1, 0xA0] + SPI_OUT)
    await b.xfer([SU_OWN, 0x02 if spi_hart == 3 else 0x00])
    slave = SpiSlave(b, 0, SCK, MOSI, MISO, SPI_IN)
    slave.start()
    mon = LineMonitor(b, UTX)
    pw = PadWatch(b)
    await run(b, 1 if uart_on else 0, {None: 0, 2: 1, 3: 2}[spi_hart])
    t0 = get_sim_time("ps")
    rec = []

    async def one(p):
        while True:
            await Edge(b.line(p))
            rec.append((p, round((get_sim_time("ps") - t0) / CLK_PS), b.level(p)))
    tasks = [cocotb.start_soon(one(p)) for p in SPI_PINS + UART_PINS]
    await Timer(WAIT_US, unit="us")
    for t in tasks:
        t.cancel()
    bit_ps = round(1e12 / BAUD)
    frames = mon.decode(bit_ps, 8, 0, 1)
    mon.stop()
    pw.check(dut._log.info, f"uart {uart_on}, spi hart {spi_hart}")
    slave.stop()
    st0, st1 = await status(b), await status(b, True)
    miso = (await b.xfer([DATA_R1, 0xC0] + [0] * len(SPI_IN)))[2:] if spi_hart else None
    by = {"uart": [e for e in rec if e[0] in UART_PINS], "spi": [e for e in rec if e[0] in SPI_PINS]}
    got = {"uart": frames, "spi": (bits_to_bytes_msb(slave.got)[:len(SPI_OUT)], miso)}
    return by, got, (st0, st1)


def uart_ok(frames):
    return [f["value"] for f in frames] == UART_MSG and all(f["start"] and f["stop"] for f in frames)


def spi_ok(got):
    mosi, miso = got
    return mosi == SPI_OUT and miso == SPI_IN


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
async def test_two_pb_uart_and_spi(dut):
    """Core 0's block sends UART, core 1's block (owned by hart 2, then by hart 3) runs an SPI
    transfer at the same time: both other sides get their bytes, SCK runs over the whole UART
    message, and each protocol's edges come at the same clocks as when its block runs alone."""
    solo_u, got_u, _ = await one_run(dut, True, None)
    assert uart_ok(got_u["uart"]), f"UART alone: {[hex(f['value']) for f in got_u['uart']]}"
    assert not got_u["spi"][0], f"SCK ran with core 1 stopped: MOSI {got_u['spi'][0]}"
    solo_s, got_s, _ = await one_run(dut, False, 2)
    assert spi_ok(got_s["spi"]), f"SPI alone: MOSI {got_s['spi'][0]}, MISO {got_s['spi'][1]}"
    assert not solo_s["uart"], f"P4 moved with core 0 stopped: {solo_s['uart'][:4]}"
    dut._log.info(f"TWO PB solo: UART {len(got_u['uart'])} frames, {len(solo_u['uart'])} edges; "
                  f"SPI MOSI and MISO right, {len(solo_s['spi'])} edges")
    for hart in (2, 3):
        by, got, (st0, st1) = await one_run(dut, True, hart)
        u, s = uart_ok(got["uart"]), spi_ok(got["spi"])
        sck = [c for p, c, _ in by["spi"] if p == SCK]
        ut = [c for _, c, _ in by["uart"]]
        inside = sum(1 for c in ut if sck and sck[0] < c < sck[-1])
        same_u = by["uart"] == solo_u["uart"]
        same_s = by["spi"] == solo_s["spi"] if hart == 2 else None
        dut._log.info(f"TWO PB joint (SPI on hart {hart}): UART {'right' if u else 'WRONG'} "
                      f"{[hex(f['value']) for f in got['uart']]}, SPI {'right' if s else 'WRONG'} "
                      f"MOSI {got['spi'][0]} MISO {got['spi'][1]}; SCK edges {len(sck)} (clocks "
                      f"{sck[:1]}..{sck[-1:]}), UART edges {len(ut)} (clocks {ut[:1]}..{ut[-1:]}), "
                      f"{inside} of them inside the SCK run (first UART edges {by['uart'][:3]}); UART edges same clocks as alone: {same_u}, "
                      f"SPI edges same clocks as alone: {same_s}; STATUS {st0[0]:#04x}, STATUS2 {st1[0]:#04x}")
        assert u, f"UART with SPI on hart {hart}: {got['uart']}"
        assert s, f"SPI on hart {hart} with UART: {got['spi']}"
        assert len(sck) == 16 * len(SPI_OUT), f"hart {hart}: {len(sck)} SCK edges"
        # the first start bit edge comes a few clocks before SCK starts (the SPI setup is longer)
        assert ut and inside >= len(ut) - 1, f"hart {hart}: {inside} of {len(ut)} UART edges inside the SCK run"
        assert same_u, "UART edges differ from the UART alone"
        if hart == 2:
            assert same_s, "SPI edges differ from the SPI alone"
        else:
            # the same program one hart later: the same edges, shifted by whole clocks
            d = sorted({c2 - c1 for (_, c1, _), (_, c2, _) in zip(solo_s["spi"], by["spi"])})
            assert [(p, v) for p, _, v in by["spi"]] == [(p, v) for p, _, v in solo_s["spi"]] and len(d) == 1, \
                f"hart 3: SPI edges are not the alone run shifted: {d}"


# ------------------------------------------------------------------ refused settings in the chip
# Firmware that asks for the fine bit (CLKC bit 0), reads FLAG and stops the setup when late is
# set (0xEE at data memory 0x10), otherwise runs the SPI transfer.
LATE_FW = """
        ldi r0, 0x13
        pbwrite CLKC, r0        ; data idle 1, half-clock units, fine edges
        pbread r1, FLAG
        ldi r2, 0x10
        and r1, r2          ; FLAG late
        jnz stop
""" + SPI_FW + """
stop:   ldi r1, 0xEE
        st r1, 0x10
        halt
"""
# Firmware that writes LCFG with fb_rx (received words to the frame buffer), then runs the SPI
# transfer.
LCFG_FW = """
        ldi r0, 0x40
        pbwrite 28, r0          ; LCFG fb_rx
""" + SPI_FW


async def spi_on(dut, core, text):
    """The SPI transfer with text on core 0 hart 0 (core 0) or core 1 hart 2 (core 1), the other
    core stopped. Returns MOSI, MISO, the SCK edge count and data memory byte 0x10."""
    b = Bench(dut)
    await b.start()
    for p in (MOSI, MISO, CS):
        b.drive(p, None)
    b.drive(SCK, 0)
    w, _ = assemble(text)
    dw, dr = (DATA_W, 0x13) if core == 0 else (DATA_W1, DATA_R1)
    await b.xfer([0x01, 0])
    await (load0 if core == 0 else load1)(b, w)
    await b.xfer([dw, 0x00, SPI_CLKC, SPI_DIVI, SPI_SMP, len(SPI_OUT)])
    await b.xfer([dw, 0xA0] + SPI_OUT)
    await b.xfer([dw, 0x10, 0])
    await b.xfer([SU_OWN, 0x00])
    slave = SpiSlave(b, 0, SCK, MOSI, MISO, SPI_IN)
    slave.start()
    sck = []

    async def edges():
        while True:
            await Edge(b.line(SCK))
            sck.append(get_sim_time("ps"))
    t = cocotb.start_soon(edges())
    await run(b, 1 if core == 0 else 0, 1 if core == 1 else 0)
    await Timer(WAIT_US, unit="us")
    t.cancel()
    slave.stop()
    miso = (await b.xfer([dr, 0xC0] + [0] * len(SPI_IN)))[2:]
    m10 = (await b.xfer([dr, 0x10, 0]))[2]
    return bits_to_bytes_msb(slave.got)[:len(SPI_OUT)], miso, len(sck), m10


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
async def test_two_pb_late_stops_setup(dut):
    """The fine bit is refused by core 1's unit (ADV 0) and sets FLAG late: firmware that checks
    late stops its setup there (0xEE, no SCK). Control: the same firmware on core 0's unit, which
    has fine edges, sees no late and runs the transfer."""
    mosi1, miso1, n1, m1 = await spi_on(dut, 1, LATE_FW)
    mosi0, miso0, n0, m0 = await spi_on(dut, 0, LATE_FW)
    dut._log.info(f"TWO PB late check: core 1 unit: marker {m1:#04x}, {n1} SCK edges; core 0 unit: marker "
                  f"{m0:#04x}, {n0} SCK edges, MOSI {mosi0}, MISO {miso0}")
    assert m1 == 0xEE and n1 == 0, f"core 1: marker {m1:#04x}, {n1} SCK edges"
    assert m0 == 0 and n0 == 16 * len(SPI_OUT) and mosi0 == SPI_OUT and miso0 == SPI_IN, \
        f"core 0: marker {m0:#04x}, {n0} SCK edges, MOSI {mosi0}, MISO {miso0}"


@cocotb.test(timeout_time=100, timeout_unit="ms", skip=GL)
async def test_two_pb_lcfg_refused_rx_kept(dut):
    """Core 1's unit refuses LCFG (line mode: fb_rx would send the received words to the frame
    buffer instead of the RX FIFO): LCFG stays 0, FLAG late is set, and the SPI transfer after it
    receives every MISO byte through the RX FIFO as usual."""
    mosi, miso, n, _ = await spi_on(dut, 1, LCFG_FW)
    u = dut.user_project.u_pblock1
    lcfg, late = int(u.lcfg.value), int(u.cfg_late.value)
    dut._log.info(f"TWO PB LCFG on core 1: LCFG {lcfg:#04x}, late {late}, {n} SCK edges, MOSI {mosi}, MISO {miso}")
    assert lcfg == 0 and late == 1, f"LCFG {lcfg:#04x}, late {late}"
    assert n == 16 * len(SPI_OUT) and mosi == SPI_OUT and miso == SPI_IN, f"{n} SCK edges, MOSI {mosi}, MISO {miso}"

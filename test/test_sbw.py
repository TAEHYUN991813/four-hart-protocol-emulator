# Spy-Bi-Wire 호스트 펌웨어를 SLAU320AJ 로 쓴 MSP430Xv2 대상 모형(sbw_model.py)으로 판정하는 cocotb 시험: 진입·TAP reset·JTAG ID, 그림 2-4·2-5 의 DR shift, TCLK, 7 us·100 us 규칙
# SPDX-License-Identifier: Apache-2.0
"""Tests of the Spy-Bi-Wire host of the sbw firmware (blind round 3, pick 5): the chip is
the debug host, the test is an MSP430Xv2 target. Run from a private run directory with
COCOTB_TEST_MODULES=test_sbw; SBW_FW selects another firmware file (controls).

The judge is sbw_model.py, written from Texas Instruments SLAU320AJ, "MSP430 Programming
With the JTAG Interface" (sections cited there), not from the firmware.

Pins: P0 = SBWTCK (the chip drives it; when the chip does not, the target's pull-down holds
it low), P1 = SBWTDIO (the chip drives it in the TMS and TDI slots and releases it from the
rising edge of the TDI slot until after the rising edge of the TDO slot; the target drives
it in the low time of the TDO slot, from 2 clocks after the falling edge).

Host contract (bytes through the host FIFO of Bench.send and Bench.recv; numbers MSB first):

  ENTRY  01           hold SBWTCK low for more than 100 us (any earlier SBW session ends),
                      then the SBW entry of 2.3.1.1 (SBWTDIO high, SBWTCK high, the first
                      clock with SBWTDIO high), then a TAP reset (at least six TCK with TMS
                      high, then TMS low, 2.3.1.2). Leaves the TAP in Run-Test/Idle with
                      TCLK = 1. Answer A0.
  IR     02 V         IR_SHIFT(V) from and back to Run-Test/Idle; answer A0 J, J the 8 TDO
                      bits, first bit as the MSB (the JTAG ID, 2.2.2.1.1).
  DR16   03 H L       DR_SHIFT16(H L) from and back to Run-Test/Idle; answer A0 H' L', the
                      16 TDO bits, first bit as the MSB.
  DR20   04 A2 A1 A0  DR_SHIFT20 of the 20-bit value (A2 holds bits 19..16), MSB first;
                      answer A0 B2 B1 B0, the TDO bits put back in order 19..0 (TDO gives
                      bits 15..0 and then 19..16, 2.2.2.1.3 and its Note).
  TCLK   05 V         SetTCLK (V = 1) or ClrTCLK (V = 0) in Run-Test/Idle (2.2.3.5.1);
                      answer A0.
  EXIT   06           hold SBWTCK low for more than 100 us (2.3.1.1); answer A0 after it.
  other first byte    answer E0.

IR, DR16 and DR20 keep TCLK: in every slot triplet that starts in Run-Test/Idle, the TDI
slot carries the current TCLK (2.2.2.1.1, 2.2.2.1.2: "TCLK should not change state while
this macro is executed").

Rules judged in every test: no SBWTCK low phase longer than 7 us while SBW is on
(2.2.3.4); SBWTDIO stable for at least one clock before each falling edge of a TMS or TDI
slot (the 1-clock setup is the tests' choice); the master does not drive SBWTDIO in the low
time of a TDO slot; when TCLK is 1 the SBWTDIO line is high again by the rising edge
that ends a TMS slot (TMSLDH, 2.2.3.5.1); no instruction outside Table 2-5; every IR update
after 8 bits and every DR update after the register's width.
"""
import os
import sys

import cocotb
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, load, now_clk  # noqa: E402
from test import Bench  # noqa: E402
import sbw_model as sm  # noqa: E402

FW = os.environ.get("SBW_FW", os.path.join(HERE, "..", "firmware", "sbw.pe"))
TCK, DIO = 0, 1
OK, E_CMD = 0xA0, 0xE0


def fw():
    with open(FW, encoding="utf8") as f:
        return f.read()


async def setup(dut):
    b = Bench(dut)
    await b.start()
    t = sm.SbwTarget(b, TCK, DIO)
    await load(b, fw(), 1)
    return b, t


async def cmd(b, data, n, timeout_ms=3):
    await b.send(data)
    r = await b.recv(n, timeout_ms=timeout_ms)
    assert r[0] == OK, (data, r)
    return r[1:]


async def entry(b, t):
    await cmd(b, [0x01], 1)
    assert t.active, "SBW not active after ENTRY"
    assert t.jtag.state == "RTI", f"TAP in {t.jtag.state} after ENTRY, not Run-Test/Idle"
    assert t.jtag.tclk == 1, "TCLK not 1 after ENTRY"


async def ir(b, v):
    return (await cmd(b, [0x02, v], 2))[0]


async def dr16(b, v):
    r = await cmd(b, [0x03, v >> 8, v & 0xFF], 3)
    return r[0] << 8 | r[1]


async def dr20(b, v):
    r = await cmd(b, [0x04, (v >> 16) & 0x0F, (v >> 8) & 0xFF, v & 0xFF], 4)
    return r[0] << 16 | r[1] << 8 | r[2]


def clean(t):
    errs = t.errors + t.jtag.errors
    bad = t.check_tmsldh()
    if bad:
        errs.append(f"TMS slots {bad[:4]} in Run-Test/Idle with TCLK 1 end with SBWTDIO low (TMSLDH, 2.2.3.5.1)")
    assert not errs, errs
    assert t.max_low_ps <= sm.LOW_MAX_PS or t.exits, f"SBWTCK low {t.max_low_ps / 1e6:.2f} us"


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_sbw_entry_id(dut):
    """ENTRY: the SBW entry with SBWTDIO high on the first clock, a TAP reset into
    Run-Test/Idle; IR_SHIFT(IR_CNTRL_SIG_CAPTURE) returns the JTAG ID 0x91, and so does
    IR_SHIFT(IR_ADDR_16BIT) (Figure 2-3: the ID whatever the instruction); the target's IR
    holds each instruction after its update."""
    b, t = await setup(dut)
    await entry(b, t)
    ids = []
    for v in (sm.IR_CNTRL_SIG_CAPTURE, sm.IR_ADDR_16BIT):
        ids.append(await ir(b, v))
        assert t.jtag.ir == v, (hex(v), hex(t.jtag.ir))
        assert t.jtag.state == "RTI"
    assert ids == [sm.JTAG_ID] * 2, ids
    assert t.entries == 1 and t.jtag.tclk == 1
    clean(t)
    dut._log.info(f"SBW entry: JTAG ID {ids}, {t.jtag.triplets} slot triplets, longest SBWTCK low {t.max_low_ps / 1e6:.2f} us")


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_sbw_dr_shift(dut):
    """Figure 2-4: with IR_DATA_16BIT and 0x55AA in the register, DR_SHIFT16(0x158B) returns
    0x55AA and leaves 0x158B, which the next shift returns. Figure 2-5: with IR_ADDR_16BIT and
    0xA55AA in the address register, DR_SHIFT20(0x12568) returns 0xA55AA (TDO bits 15..0, then
    19..16) and leaves 0x12568. TCLK does not change in any of them."""
    b, t = await setup(dut)
    await entry(b, t)
    n0 = len(t.jtag.tclk_log)
    assert await ir(b, sm.IR_DATA_16BIT) == sm.JTAG_ID
    t.jtag.regs["mdb"] = 0x55AA
    got = [await dr16(b, 0x158B)]
    assert t.jtag.regs["mdb"] == 0x158B
    got.append(await dr16(b, 0xFFFF))
    assert got == [0x55AA, 0x158B], [hex(x) for x in got]
    assert await ir(b, sm.IR_ADDR_16BIT) == sm.JTAG_ID
    t.jtag.regs["mab"] = 0xA55AA
    got20 = [await dr20(b, 0x12568)]
    assert t.jtag.regs["mab"] == 0x12568
    got20.append(await dr20(b, 0xFEDCB))
    assert got20 == [0xA55AA, 0x12568], [hex(x) for x in got20]
    assert t.jtag.regs["mab"] == 0xFEDCB
    assert len(t.jtag.tclk_log) == n0, f"TCLK changed during the shifts: {t.jtag.tclk_log[n0:]}"
    clean(t)
    dut._log.info(f"SBW DR shifts: {[hex(x) for x in got + got20]}")


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_sbw_tclk(dut):
    """2.2.3.5.1: ClrTCLK, SetTCLK, ClrTCLK, SetTCLK in Run-Test/Idle give TCLK 0, 1, 0, 1
    (two rising edges) and leave the TAP there; with TCLK 0 a DR_SHIFT16 keeps it 0 and with
    TCLK 1 an IR_SHIFT keeps it 1; every TMS slot with TCLK 1 ends with SBWTDIO high (TMSLDH)."""
    b, t = await setup(dut)
    await entry(b, t)
    assert await ir(b, sm.IR_CNTRL_SIG_16BIT) == sm.JTAG_ID
    n0, r0 = len(t.jtag.tclk_log), t.jtag.tclk_rises
    for v in (0, 1, 0, 1):
        await cmd(b, [0x05, v], 1)
        assert t.jtag.tclk == v and t.jtag.state == "RTI", (v, t.jtag.tclk, t.jtag.state)
    assert [v for _, v in t.jtag.tclk_log[n0:]] == [0, 1, 0, 1] and t.jtag.tclk_rises - r0 == 2
    await cmd(b, [0x05, 0], 1)
    await dr16(b, 0x0C01)
    assert t.jtag.tclk == 0 and t.jtag.regs["cntrl"] == 0x0C01
    await cmd(b, [0x05, 1], 1)
    await ir(b, sm.IR_DATA_16BIT)
    assert t.jtag.tclk == 1
    assert [v for _, v in t.jtag.tclk_log[n0:]] == [0, 1, 0, 1, 0, 1]
    clean(t)
    dut._log.info(f"SBW TCLK: {t.jtag.tclk_log[n0:]}")


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_sbw_exit_reentry(dut):
    """2.3.1.1: EXIT holds SBWTCK low for more than 100 us (answer A0 only after that), the
    target leaves SBW; a second ENTRY brings it back and IR_SHIFT returns the JTAG ID."""
    b, t = await setup(dut)
    await entry(b, t)
    assert await ir(b, sm.IR_BYPASS) == sm.JTAG_ID
    e = Edges(b, TCK)
    await cmd(b, [0x06], 1)
    t_ans = now_clk()
    falls = [c for c, v in e.ev if v == 0]
    low_us = (t_ans - (falls[-1] if falls else 0)) * 0.02
    assert e.init == 0 or falls, "SBWTCK never went low"
    assert int(b.line(TCK).value) == 0
    assert low_us > 100, f"A0 after {low_us:.1f} us of SBWTCK low"
    await entry(b, t)
    assert t.exits == 1 and t.entries == 2, (t.exits, t.entries)
    assert await ir(b, sm.IR_CNTRL_SIG_CAPTURE) == sm.JTAG_ID
    clean(t)
    dut._log.info(f"SBW exit after {low_us:.1f} us low, entered again")


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_sbw_timing(dut):
    """The 7 us rule of 2.2.3.4 over a session of 40 shifts: the longest SBWTCK low phase
    while SBW is on stays under 7 us, and the target never drops out (it stays active and
    every IR_SHIFT returns the ID). An unknown command answers E0."""
    b, t = await setup(dut)
    t0 = get_sim_time("us")
    await entry(b, t)
    await ir(b, sm.IR_DATA_16BIT)
    for i in range(20):
        await dr16(b, (0x1111 * i) & 0xFFFF)
        assert await ir(b, sm.IR_DATA_16BIT) == sm.JTAG_ID, i
    await b.send([0x7F])
    assert await b.recv(1, timeout_ms=2) == [E_CMD]
    assert t.active and t.entries == 1
    clean(t)
    assert t.max_low_ps <= sm.LOW_MAX_PS
    dut._log.info(f"SBW timing: {t.jtag.triplets} triplets in {get_sim_time('us') - t0:.0f} us, "
                  f"longest SBWTCK low {t.max_low_ps / 1e6:.3f} us")

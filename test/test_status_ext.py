# STATUS 의 RTL 판 번호 byte 와 "hart 실행 중이라 버린 PROG_W/DATA_W" sticky 표시를 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""STATUS byte 11 and byte 6 bit 4 (src/pe_hostif.v, branch int5b).

- Byte 11 of STATUS and STATUS2 is the RTL revision (0x0B on branch int9_line since the commit after 06f17f6b (in line mode RX_ARM clears done, fcs ok and len of RX_STATUS; 4c R-3); 0x0A since the commit after 8101a224 (G5-a edge timing, G8 pulse, G10 frame rules and G12 lane pair and symbol link in the chip); 0x09 since the G4 follow-up 2 and 3
  (raw entry line level), 0x08 since ba4a7119;
  0x07 since the shift unit on the submitted RTL, branch int8_su; 0x06 on int7; 0x05 since the int6 fixes of 2026-11-14,
  0x04 since branch int6, 0x03 since the fine USB edges of branch
  int5 part D2, 0x02 with the delay lines of part D1, 0x01 before); the bytes around it keep
  their meaning: ID 0x50 (0x51 in STATUS2) at byte 5, 0x50 in bytes 12 to 15, and the 16
  bytes repeat.
- PROG_W and DATA_W are written only while both harts of their core are stopped. A word
  or byte dropped because one was running sets a sticky flag, byte 6 bit 4 of STATUS and
  STATUS2, cleared by a soft reset. A write that is taken, a DATA_W to an address that is
  not data memory, and reads do not set it.

Pins only: nothing reads the RTL hierarchy.
"""
import cocotb
from cocotb.triggers import ClockCycles
from late_check import no_late_at_end

from test import Bench  # first: it puts tools/ on the path for fw_host
from fw_host import dropped, rtl_rev  # noqa: E402

RTL_REV = 0x10
SPIN = "loop: jmp loop\n"


async def status16(b, cmd=0x03, n=16):
    return (await b.xfer([cmd] + [0] * n))[1:]


async def prog_read(b, addr, n, cmd=0x11):
    r = (await b.xfer([cmd, addr] + [0] * (2 * n)))[2:]
    return [(r[2 * i] << 8) | r[2 * i + 1] for i in range(n)]


async def flags(b):
    """wdrop as STATUS and STATUS2 show it (the same flip-flop)."""
    f0 = (await status16(b, 0x03, 7))[6]
    f1 = (await status16(b, 0x05, 7))[6]
    assert (f0 >> 4) & 1 == (f1 >> 4) & 1, f"STATUS byte 6 {f0:#04x}, STATUS2 byte 6 {f1:#04x}"
    return (f0 >> 4) & 1


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_rtl_revision_byte(dut):
    """Byte 11 is the revision in STATUS and STATUS2, after power-on and while a hart
    runs; every other byte of the 16 is what it was before the byte existed."""
    b = Bench(dut)
    await b.start()
    st = await status16(b, 0x03, 32)
    assert st[:16] == [0, 0, 0, 0, 0, 0x50, 0, 0, 0, 0, 0, RTL_REV, 0x50, 0x50, 0x50, 0x50], st[:16]
    assert st[16:] == st[:16], f"STATUS does not repeat after 16 bytes: {st}"
    st2 = await status16(b, 0x05, 32)
    assert st2[:16] == [0, 0, 0, 0, 0, 0x51, 0, 0, 0, 0, 0, RTL_REV, 0x50, 0x50, 0x50, 0x50], st2[:16]
    assert st2[16:] == st2[:16]
    assert await rtl_rev(b) == RTL_REV
    await b.run_program(text=SPIN)
    await ClockCycles(dut.clk, 20)
    st = await status16(b)
    assert st[0] == 0x10 and st[5] == 0x50 and st[11:] == [RTL_REV, 0x50, 0x50, 0x50, 0x50], st


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_dropped_write_flag(dut):
    """PROG_W and DATA_W while a hart of the core runs: nothing is written and the flag
    is set and stays; a soft reset clears it; writes that are taken, DATA_W outside the
    data memory, PROG_R and DATA_R leave it 0."""
    b = Bench(dut)
    await b.start()
    assert await flags(b) == 0, "flag after power-on"
    # Stopped: both writes are taken, no flag.
    await b.xfer([0x10, 8, 0x12, 0x34, 0x56, 0x78])
    await b.xfer([0x12, 0xA0, 0x11, 0x22])
    assert await prog_read(b, 8, 2) == [0x1234, 0x5678]
    assert (await b.xfer([0x13, 0xA0, 0, 0]))[2:] == [0x11, 0x22]
    assert await flags(b) == 0, "flag after writes with the harts stopped"

    # Hart 0 runs. Reads and a DATA_W outside the data memory do not set the flag.
    await b.run_program(text=SPIN)
    await ClockCycles(dut.clk, 20)
    assert await flags(b) == 0, "flag after the load (the soft reset clears it)"
    await b.xfer([0x11, 8, 0, 0])
    await b.xfer([0x13, 0xA0, 0, 0])
    await b.xfer([0x12, 0x20, 0xEE])               # frame buffer address: never written
    assert await flags(b) == 0, "flag after reads and a DATA_W outside the data memory"
    # PROG_W of one word: dropped, flag set, and it stays over later reads.
    await b.xfer([0x10, 8, 0xDE, 0xAD])
    assert await flags(b) == 1, "PROG_W while hart 0 runs: no flag"
    assert await dropped(b) == 1
    await b.xfer([0x01, 0])                        # stop: the flag is sticky
    assert await flags(b) == 1, "flag gone with the run bits"
    assert await prog_read(b, 8, 2) == [0x1234, 0x5678], "the dropped PROG_W changed the memory"
    await b.xfer([0x01, 4])                        # soft reset
    assert await flags(b) == 0, "soft reset did not clear the flag"

    # DATA_W while hart 1 alone runs (the same core).
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 2])
    await ClockCycles(dut.clk, 20)
    await b.xfer([0x12, 0xA0, 0x99])
    assert await flags(b) == 1, "DATA_W while hart 1 runs: no flag"
    await b.xfer([0x01, 0])
    assert (await b.xfer([0x13, 0xA0, 0, 0]))[2:] == [0x11, 0x22], "the dropped DATA_W changed the memory"
    await b.xfer([0x01, 4])
    assert await flags(b) == 0

    # Core 1 (harts 2, 3; PROG_W 0x14, DATA_W 0x16): its own run bits decide.
    await b.xfer([0x14, 0] + [0x50, 0x00])         # core 1 word 0: jmp 0
    await b.xfer([0x14, 4, 0x00, 0x04])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 0x08])                     # hart 2 runs, core 0 stopped
    await ClockCycles(dut.clk, 20)
    await b.xfer([0x10, 8, 0xAB, 0xCD])            # core 0 is stopped: taken
    await b.xfer([0x12, 0xA1, 0x77])
    assert await flags(b) == 0, "writes to the stopped core 0 while core 1 runs set the flag"
    await b.xfer([0x14, 4, 0xBE, 0xEF])            # core 1 runs: dropped
    assert await flags(b) == 1, "PROG_W to the running core 1: no flag"
    await b.xfer([0x01, 4])
    assert await flags(b) == 0
    assert await prog_read(b, 8, 1) == [0xABCD]
    assert (await b.xfer([0x13, 0xA1, 0]))[2:] == [0x77]
    assert await prog_read(b, 4, 1, cmd=0x15) == [0x0004], "the dropped PROG_W changed core 1's memory"
    await b.xfer([0x01, 0x10])                     # hart 3 at word 0 (START3 0)
    await ClockCycles(dut.clk, 20)
    await b.xfer([0x16, 0xA0, 0x44])
    assert await flags(b) == 1, "DATA_W to the running core 1: no flag"
    await b.xfer([0x01, 4])
    assert await flags(b) == 0

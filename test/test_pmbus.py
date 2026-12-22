# PMBus Part II 1.3.1 의 명령, LINEAR11/ULINEAR16 형식, STATUS 와 통신 오류 규칙으로 쓴 독립 host 모델로 pmbus.pe 를 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/pmbus.md), COCOTB_TEST_MODULES=test_pmbus;
PMBUS_FW selects another firmware file (controls).

The host model is written from the PMBus Power System Management Protocol
Specification Part II - Command Language, Revision 1.3.1 (13 March 2015), not from the
firmware:
- 7.3, Figure 4: LINEAR11 = 5-bit two's complement exponent N (bits 15..11) and 11-bit
  two's complement mantissa Y (bits 10..0), X = Y x 2^N.
- 8.3, Figure 6, Table 2: VOUT_MODE bits 6..5 = 00b is ULINEAR16 with the 5-bit two's
  complement exponent in bits 4..0; 8.4.1.1: VOUT = mantissa x 2^exponent. A device whose
  mode is fixed rejects a VOUT_MODE write as invalid data (8.3.1).
- 11.10: PAGE 00h to 1Fh select an output, FFh all outputs. 12.1.1: OPERATION bit 7 = on.
- 17.1/17.2 Table 16: STATUS_WORD low byte = STATUS_BYTE, bit 6 OFF (the output is not
  providing power), bit 1 CML. 17.7 Table 21: STATUS_CML bit 7 invalid or unsupported
  command, bit 6 invalid or unsupported data, bit 5 PEC failed. 10.2.4: writing a status
  register clears the bits set in the data byte; 15.1 CLEAR_FAULTS clears them all.
- 10.8.1: a wrong PEC is NACKed and the command not acted upon; 10.9.2: an unsupported
  command code NACKed, CML bit 7; 10.9.3 invalid data, CML bit 6.
- Appendix I: command codes and transfer types (00h PAGE, 01h OPERATION, 03h
  CLEAR_FAULTS, 20h VOUT_MODE, 78h STATUS_BYTE, 79h STATUS_WORD, 7Eh STATUS_CML, 8Bh
  READ_VOUT, 8Ch READ_IOUT, 8Dh READ_TEMPERATURE_1).
The bus level (START, bytes, ACK, PEC, Table 2 timing) is the SMBus 3.2 controller model
of test_smbus.py. Only the host interface of the firmware (data memory addresses of the
values set by the host and their fixed point units) is taken from docs/pmbus.md.
Results are printed as 'PMBUS ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_smbus import Bus, Controller, Timing, pec, table2_check  # noqa: E402

FW = os.environ.get("PMBUS_FW", os.path.join(HERE, "..", "firmware", "pmbus.pe"))
A = 0x40
PAGE, OPERATION, CLEAR_FAULTS, VOUT_MODE = 0x00, 0x01, 0x03, 0x20
STATUS_BYTE, STATUS_WORD, STATUS_CML = 0x78, 0x79, 0x7E
READ_VOUT, READ_IOUT, READ_TEMP1 = 0x8B, 0x8C, 0x8D
H_VOUT0, H_IOUT0, H_TEMP = 0x0C, 0x10, 0x14


def s5(v):
    return v - 32 if v & 0x10 else v


def linear11(word):
    """7.3: (X, Y, N)."""
    n, y = s5(word >> 11), word & 0x7FF
    y = y - 2048 if y & 0x400 else y
    return y * 2.0 ** n, y, n


def ulinear16(word, mode):
    """8.3 Table 2 / 8.4.1.1: VOUT from the data word and VOUT_MODE."""
    assert mode >> 5 & 3 == 0, f"VOUT_MODE {mode:#x} is not ULINEAR16"
    return word * 2.0 ** s5(mode & 0x1F)


class Host:
    """PMBus host on the SMBus controller model (Part I: SMBus protocols with PEC)."""

    def __init__(self, c):
        self.c = c

    async def write(self, cmd, data=(), with_pec=True, pec_xor=0):
        msg = [A << 1, cmd] + list(data)
        if with_pec:
            msg.append(pec(msg) ^ pec_xor)
        await self.c.start()
        acks = []
        for v in msg:
            a = await self.c.write_byte(v)
            acks.append(a)
            if not a:
                break
        await self.c.stop()
        return acks

    async def read(self, cmd, n, with_pec=True):
        c = self.c
        await c.start()
        acks = [await c.write_byte(A << 1), await c.write_byte(cmd)]
        if not all(acks):
            await c.stop()
            return acks, None, None
        await c.restart()
        acks.append(await c.write_byte(A << 1 | 1))
        m = n + 1 if with_pec else n
        got = [await c.read_byte(i < m - 1) for i in range(m)]
        await c.stop()
        ok = pec([A << 1, cmd, A << 1 | 1] + got) == 0 if with_pec else None
        return acks, got[:n], ok

    async def word(self, cmd):
        acks, d, ok = await self.read(cmd, 2)
        assert all(acks) and ok, f"read {cmd:#x}: acks {acks} PEC {ok}"
        return d[0] | d[1] << 8

    async def byte(self, cmd, with_pec=True):
        acks, d, ok = await self.read(cmd, 1, with_pec)
        assert all(acks) and (ok or not with_pec), f"read {cmd:#x}: acks {acks} PEC {ok}"
        return d[0]


async def boot(dut, vals):
    b = Bench(dut)
    await b.start()
    with open(FW, encoding="utf8") as f:
        words, labels = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x12, 0x00] + [0] * 32)
    for addr, v in vals.items():
        await b.xfer([0x12, addr, v & 0xFF, v >> 8 & 0xFF])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await ClockCycles(dut.clk, 100)
    bus = Bus(b, 6, 7)
    return b, len(words), bus, Host(Controller(bus))


async def late(b):
    return (await b.status())[3] >> 3 & 1


def fx(v):
    return v & 0xFFFF


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pmbus_cmds(dut):
    """VOUT_MODE, READ_VOUT on both pages, READ_IOUT (one value that needs five shifts to
    fit LINEAR11, one negative), READ_TEMPERATURE_1 (negative), PAGE, OPERATION per page
    and with PAGE FFh, STATUS_WORD OFF bit; every read with PEC, one write and one read
    without; Table 2 bus timing."""
    vals = {H_VOUT0: 4915, H_VOUT0 + 2: 13517, H_IOUT0: fx(25677), H_IOUT0 + 2: fx(-576), H_TEMP: fx(-640)}
    b, words, bus, h = await boot(dut, vals)
    tm = Timing(bus)
    mode = await h.byte(VOUT_MODE)
    v0 = ulinear16(await h.word(READ_VOUT), mode)
    i0, y0, n0 = linear11(await h.word(READ_IOUT))
    t, yt, nt = linear11(await h.word(READ_TEMP1))
    assert await h.write(PAGE, [1]) == [True] * 4
    assert await h.byte(PAGE) == 1
    v1 = ulinear16(await h.word(READ_VOUT), mode)
    i1, y1, n1 = linear11(await h.word(READ_IOUT))
    assert abs(v0 - 1.2) < 2 ** -12 and abs(v1 - 3.3) < 2 ** -12, (v0, v1)
    assert -1024 <= y0 <= 1023 and abs(i0 - 25677 / 256) < 2.0 ** n0 and n0 == -3, (i0, y0, n0)
    assert (i1, n1) == (-2.25, -8), (i1, n1)
    assert (t, nt) == (-40.0, -4), (t, nt)
    # OPERATION per page: page 1 off, page 0 on
    assert await h.write(OPERATION, [0x00]) == [True] * 4
    assert await h.write(PAGE, [0]) == [True] * 4
    assert await h.write(OPERATION, [0x80], with_pec=False) == [True] * 3
    s0 = await h.word(STATUS_WORD)
    await h.write(PAGE, [1])
    s1 = await h.word(STATUS_WORD)
    op1 = await h.byte(OPERATION, with_pec=False)
    assert (s0 & 0x40, s1 & 0x40, op1) == (0, 0x40, 0), (hex(s0), hex(s1), op1)
    assert await h.write(PAGE, [0xFF]) == [True] * 4
    assert await h.write(OPERATION, [0x80]) == [True] * 4
    await h.write(PAGE, [1])
    s1b = await h.byte(STATUS_BYTE)
    await h.write(PAGE, [0])
    s0b = await h.byte(STATUS_BYTE)
    assert (s0b, s1b) == (0, 0), (s0b, s1b)
    assert await h.byte(STATUS_CML) == 0
    lo, hmin, hmax = table2_check(tm, "pmbus")
    assert await late(b) == 0
    dut._log.info(f"PMBUS commands: VOUT_MODE {mode:#04x}; READ_VOUT {v0:.5f} V, {v1:.5f} V; READ_IOUT "
                  f"{i0} A (Y {y0}, N {n0}), {i1} A (N {n1}); READ_TEMPERATURE_1 {t} C; STATUS_WORD OFF page 0 "
                  f"{s0 & 0x40:#x} page 1 {s1 & 0x40:#x}, after OPERATION 80h to PAGE FFh {s0b:#x}/{s1b:#x}; "
                  f"tLOW >= {lo} ns, tHIGH {hmin}..{hmax} ns; words {words}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pmbus_faults(dut):
    """An unsupported command, a VOUT_MODE write, a PAGE outside the device, a wrong PEC,
    clearing STATUS_CML bits by writing them, CLEAR_FAULTS; LINEAR11 of 12.5 A and
    85.25 C."""
    b, _, bus, h = await boot(dut, {H_IOUT0: 3200, H_TEMP: 1364, 0x09: 0x80})
    out = {}
    acks = await h.write(0x55, [])
    out["55h"] = acks
    assert acks == [True, False], f"unsupported command {acks}"
    sb = await h.byte(STATUS_BYTE)
    cml = await h.byte(STATUS_CML)
    assert (sb & 0x02, cml) == (0x02, 0x80), (sb, cml)
    acks = await h.write(VOUT_MODE, [0x15])
    out["VOUT_MODE write"] = acks
    assert acks == [True, True, False] and await h.byte(VOUT_MODE) == 0x14, acks
    assert await h.byte(STATUS_CML) == 0xC0
    acks = await h.write(OPERATION, [0x00], pec_xor=0x01)
    out["wrong PEC"] = acks
    assert acks == [True, True, True, False], acks
    assert await h.byte(OPERATION) == 0x80, "a write with a wrong PEC was carried out"
    assert await h.byte(STATUS_CML) == 0xE0
    assert await h.write(STATUS_CML, [0x80]) == [True] * 4
    assert await h.byte(STATUS_CML) == 0x60
    await h.write(PAGE, [5])
    assert await h.byte(PAGE) == 0, "PAGE 5 taken"
    assert await h.write(CLEAR_FAULTS, []) == [True] * 3
    cml = await h.byte(STATUS_CML)
    sb = await h.byte(STATUS_BYTE)
    assert (cml, sb) == (0, 0), (cml, sb)
    i, y, n = linear11(await h.word(READ_IOUT))
    t, yt, nt = linear11(await h.word(READ_TEMP1))
    assert (i, n, t, nt) == (12.5, -6, 85.25, -3), (i, n, t, nt)
    assert await late(b) == 0
    dut._log.info(f"PMBUS faults: unsupported 55h {out['55h']}, STATUS_CML 80h; VOUT_MODE write "
                  f"{out['VOUT_MODE write']}, 40h; wrong PEC {out['wrong PEC']}, OPERATION kept, 20h; write 80h to "
                  f"STATUS_CML clears bit 7; PAGE 5 refused; CLEAR_FAULTS clears STATUS_CML and the CML bit; "
                  f"READ_IOUT {i} A (Y {y}, N {n}), READ_TEMPERATURE_1 {t} C (Y {yt}, N {nt})")

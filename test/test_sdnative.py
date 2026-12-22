# SD Physical Layer Simplified Specification 9.10 의 SD bus 모드(4.2 식별, 4.3, 4.5 CRC, 4.7.2 명령, 4.9 응답)로 쓴 독립 host 모델로 sdnative.pe(카드)의 식별 순서, 응답과 CRC7, NID, DAT0 블록과 CRC16 을 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/sdnative.md), COCOTB_TEST_MODULES=test_sdnative;
SDN_FW selects another firmware file (controls).

The host model is written from the SD Specifications Part 1 Physical Layer Simplified
Specification Version 9.10 (December 2023), not from the firmware:
- 3.6, 4.7.2: a command is 48 bits: start bit 0, transmission bit 1, index (6),
  argument (32), CRC7, end bit 1; MSB first.
- 4.5: CRC7 x^7 + x^3 + 1 (CMD0 -> 4Ah); CRC16 x^16 + x^12 + x^5 + 1 over the data
  (512 bytes of FFh -> 7FA1h).
- 4.9: R1 (index, card status, CRC7), R2 (0 0 111111, CID or CSD bits 127..1, 136 bits),
  R3 (0 0 111111, OCR, 1111111 1), R6 (0 0 000011, RCA, status bits 23, 22, 19, 12..0,
  CRC7), R7 (0 0 001000, 20 reserved bits, voltage accepted, check pattern, CRC7).
- 4.10.1: status bit 23 COM_CRC_ERROR, 22 ILLEGAL_COMMAND, 12..9 CURRENT_STATE (0 idle,
  1 ready, 2 ident, 3 stby, 4 tran), 8 READY_FOR_DATA, 5 APP_CMD.
- 4.2.2, 4.2.3, Figure 4-2: CMD0, CMD8 (VHS 0001b), ACMD41 until busy clears (OCR bit 31;
  bit 30 CCS), CMD2 (CID), CMD3 (RCA); ACMD41 without CMD8 or with HCS 0 keeps an SDHC
  card busy. 4.3: CMD7 selects (tran), CMD17 reads a block on DAT0 (start bit 0, data,
  CRC16, end bit 1). 5.2: CID with its own CRC7 in bits 7..1, bit 0 = 1. 6.6.6: fOD at
  most 400 kHz in identification.
The response timing tables (4.12) are removed from the simplified edition. Secondary
sources: the SD Physical Layer Specification 1.10, Figure 25, as quoted in the
comp.arch.embedded thread "SD memory protocol timing issue" (2005): after CMD2 and ACMD41
two Z bits, then P bits, the response starts after NID = 5 clocks; the Microchip HSMCI
documentation (MAXLAT, NID cycles = 5). The model waits up to 64 clocks for any response
(an assumption) and checks NID = 5 for CMD2 and ACMD41.
The pins, the CID and window locations and the data memory addresses come from the
firmware header. Results are printed as 'SDN ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("SDN_FW", os.path.join(HERE, "..", "firmware", "sdnative.pe"))
CLK, CMD, DAT = 2, 3, 4
INIT, C_CMD, C_BAD, C_BLK = 0x05, 0x08, 0x09, 0x0A
CID_ADDR = 0xA1
CID = [0x03, 0x53, 0x44, 0x53, 0x44, 0x31, 0x36, 0x47, 0x80, 0x12, 0x34, 0x56, 0x78, 0x01, 0x6A]


def crc7(data):
    c = 0
    for byte in data:
        for i in range(7, -1, -1):
            fb = (c >> 6 ^ byte >> i) & 1
            c = (c << 1) & 0x7F
            if fb:
                c ^= 0x09
    return c


def crc16(data):
    c = 0
    for byte in data:
        for i in range(7, -1, -1):
            fb = (c >> 15 ^ byte >> i) & 1
            c = (c << 1) & 0xFFFF
            if fb:
                c ^= 0x1021
    return c


def command(index, arg, bad_crc=False):
    b = [0x40 | index] + list(arg.to_bytes(4, "big"))
    return b + [(crc7(b) ^ (1 if bad_crc else 0)) << 1 | 1]


class Host:
    """SD bus host, 1-bit mode: CMD and DAT0 taken at the CLK rise, CMD changed after the
    fall; khz the clock."""

    def __init__(self, b, khz=400):
        self.b, self.half = b, round(1e9 / khz / 2)
        b.drive(CLK, 0)
        b.drive(CMD, None)
        self.cmd_ev = Edges(b, CMD)
        self.clk_ev = Edges(b, CLK)
        self.zbits = []

    async def clock(self):
        """One clock; returns (CMD, DAT0, card drives CMD) at the rise."""
        await Timer(self.half, unit="ps")
        self.b.drive(CLK, 1)
        oe = int(self.b.dut.uio_oe.value) >> CMD & 1
        v = (self.b.level(CMD), self.b.level(DAT), oe)
        await Timer(self.half, unit="ps")
        self.b.drive(CLK, 0)
        return v

    async def clocks(self, n):
        for _ in range(n):
            await self.clock()

    async def send(self, bytes_):
        for v in bytes_:
            for i in range(7, -1, -1):
                self.b.drive(CMD, v >> i & 1)
                await self.clock()
        self.b.drive(CMD, None)

    async def cmd(self, index, arg=0, rlen=48, bad_crc=False, ncc=True):
        """Send a command, read the response; returns (bits, NCR, card drove CMD in the two
        clocks after the end bit) or (None, 64, ...). NCR (and NID) counts the clock periods
        between the command's end bit and the response's start bit (Z Z P P P = 5)."""
        await self.send(command(index, arg, bad_crc))
        z = []
        for ncr in range(1, 65):
            c, _, oe = await self.clock()
            if ncr <= 2:
                z.append(oe)
            if c == 0:
                break
        else:
            await self.clocks(8)
            return None, 64, z
        bits = [0]
        for _ in range(rlen - 1):
            bits.append((await self.clock())[0])
        if ncc:
            await self.clocks(8)                 # NCC
        return bits, ncr - 1, z

    async def read_block(self, wait=200):
        for nac in range(1, wait):
            _, d, _ = await self.clock()
            if d == 0:
                break
        else:
            return None, None, wait
        bits = []
        for _ in range(4096 + 16 + 1):
            bits.append((await self.clock())[1])
        data = [int("".join(map(str, bits[8 * k:8 * k + 8])), 2) for k in range(512)]
        crc = int("".join(map(str, bits[4096:4112])), 2)
        await self.clocks(8)
        return data, crc, nac, bits[-1]


def val(bits, a, n):
    return int("".join(map(str, bits[a:a + n])), 2)


def r1(bits):
    """Index, status, CRC ok, end bit."""
    by = [val(bits, 8 * k, 8) for k in range(6)]
    return by[0] & 0x3F, val(bits, 8, 32), crc7(by[:5]) == by[5] >> 1, bits[47]


async def boot(dut, data=None):
    b = Bench(dut)
    await b.start()
    d = {CID_ADDR + i: v for i, v in enumerate(CID)}
    d.update(data or {})
    words, _ = await load(b, open(FW, encoding="utf8").read(), 1, data=d)
    await ClockCycles(dut.clk, 400)
    return b, len(words)


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_sdn_identify_read(dut):
    """400 kHz: 74 clocks, CMD0, CMD8, ACMD41 until ready, CMD2, CMD3, CMD7, CMD13, CMD17
    of block 0 (the window) and block 5; NID, Z bits, CMD and DAT0 changed after falls."""
    win = [random.Random(4).randrange(256) for _ in range(64)]
    b, words = await boot(dut, {INIT: 3})
    for i in range(0, 64, 32):
        await b.xfer([0x40, i // 2] + win[i:i + 32])
    h = Host(b)
    await h.clocks(80)
    await h.send(command(0, 0))
    await h.clocks(8)
    r, ncr8, z8 = await h.cmd(8, 0x1AA)
    idx, st, ok, end = r1(r)
    assert (idx, val(r, 8, 32), ok, end) == (8, 0x1AA, True, 1), f"R7 {r}"
    nids, n41 = [], 0
    while True:
        r55, _, _ = await h.cmd(55)
        assert r1(r55)[0] == 55 and r1(r55)[1] & 0x20 and r1(r55)[2], "CMD55 R1"
        r, ncr, z = await h.cmd(41, 0x40FF8000)
        n41 += 1
        nids.append(ncr)
        assert r[:8] == [0, 0, 1, 1, 1, 1, 1, 1] and val(r, 40, 8) == 0xFF, f"R3 {r}"
        ocr = val(r, 8, 32)
        if ocr & 0x80000000:
            break
        assert n41 < 10
    assert ocr == 0xC0FF8000, f"OCR {ocr:#x}"
    r, ncr2, z2 = await h.cmd(2, rlen=136)
    nids.append(ncr2)
    cid = [val(r, 8 + 8 * k, 8) for k in range(16)]
    assert r[:8] == [0, 0, 1, 1, 1, 1, 1, 1] and cid[:15] == CID and cid[15] == crc7(CID) << 1 | 1, f"R2 {cid}"
    r, ncr3, _ = await h.cmd(3)
    assert r[:8] == [0, 0, 0, 0, 0, 0, 1, 1] and val(r, 8, 16) == 0x1234 and crc7([val(r, 8 * k, 8) for k in range(5)]) == val(r, 40, 7), f"R6 {r}"
    assert val(r, 24, 16) >> 9 & 0xF == 2, "state ident in R6"
    r, _, _ = await h.cmd(7, 0x12340000)
    assert r1(r)[0] == 7 and r1(r)[1] >> 9 & 0xF == 3 and r1(r)[2], f"CMD7 {r1(r)}"
    r, _, _ = await h.cmd(13, 0x12340000)
    assert r1(r)[1] >> 9 & 0xF == 4, "tran"
    rb, ncr17, _ = await h.cmd(17, 0, ncc=False)
    assert r1(rb)[0] == 17 and r1(rb)[2], "CMD17 R1"
    data, crc, nac, endb = await h.read_block()
    assert data == win + [0] * 448 and crc == crc16(data) and endb == 1, "block 0"
    r, _, _ = await h.cmd(17, 5, ncc=False)
    data5, crc5, nac5, _ = await h.read_block()
    assert data5 == [0] * 512 and crc5 == crc16(data5) == 0, "block 5"
    assert set(nids) == {5}, f"NID {nids}"
    assert not any(z8 + z2), "card drove CMD in the Z bits"
    # every card change of CMD falls between a CLK fall and the next rise
    bad = [t for t, _ in h.cmd_ev.ev if h.clk_ev.level_at(t) == 1]
    assert not bad, f"CMD changed while CLK high at {bad[:3]}"
    cnt = await mem(b, C_CMD, 3)
    assert await late(b) == (0, 0)
    dut._log.info(f"SDN identification and read at 400 kHz: R7 01AAh, {n41} ACMD41 (3 busy), OCR C0FF8000h, CID with "
                  f"CRC7 {crc7(CID):#04x}, RCA 1234h, CMD7 (stby -> tran), CMD13 tran; block 0 window and zeros, block "
                  f"5 zeros, CRC16 right, data start bit {nac} clocks after R1; response start bits {sorted(set(nids))} "
                  f"clocks after the end bit for ACMD41 and CMD2 (NID 5), CMD8 {ncr8}, CMD3 {ncr3}; card did not drive CMD "
                  f"in the two Z clocks, CMD changed only while CLK low; counters "
                  f"{cnt}; words {words}")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_sdn_errors(dut):
    """CMD8 with VHS 0010b, ACMD41 without CMD8, a bad CRC, an illegal command, CMD7 with
    another RCA, CMD0 back to idle."""
    b, words = await boot(dut, {INIT: 1})
    h = Host(b)
    await h.clocks(80)
    r, _, _ = await h.cmd(8, 0x2AA)
    assert r is None, "answered VHS 0010b"
    for _ in range(3):
        await h.cmd(55)
        r, _, _ = await h.cmd(41, 0x40FF8000)
        assert val(r, 8, 32) & 0x80000000 == 0, "ready without CMD8"
    r, _, _ = await h.cmd(8, 0x1AA)
    assert r is not None
    for _ in range(2):
        await h.cmd(55)
        r, _, _ = await h.cmd(41, 0x00FF8000)
        assert val(r, 8, 32) & 0x80000000 == 0, "ready with HCS 0"
    r, _, _ = await h.cmd(55, bad_crc=True)
    assert r is None, "answered a bad CRC"
    r, _, _ = await h.cmd(55)
    assert r1(r)[1] & 0x00800000, "COM_CRC_ERROR not reported"
    r, _, _ = await h.cmd(13)
    r, _, _ = await h.cmd(17, 0)
    assert r is None, "CMD17 in idle answered"
    r, _, _ = await h.cmd(55)
    assert r1(r)[1] & 0x00400000 and not r1(r)[1] & 0x00800000, f"ILLEGAL_COMMAND {r1(r)[1]:#x}"
    for _ in range(3):
        r, _, _ = await h.cmd(55)
        r, _, _ = await h.cmd(41, 0x40FF8000)
        if val(r, 8, 32) & 0x80000000:
            break
    await h.cmd(2, rlen=136)
    await h.cmd(3)
    r, _, _ = await h.cmd(7, 0x55550000)
    assert r is None, "selected with another RCA"
    r, _, _ = await h.cmd(13, 0x12340000)
    assert r1(r)[1] >> 9 & 0xF == 3, "not stby"
    await h.send(command(0, 0))
    await h.clocks(8)
    r, _, _ = await h.cmd(2, rlen=136)
    assert r is None, "CMD2 answered after CMD0"
    bad = (await mem(b, C_BAD))[0]
    assert bad == 1
    assert await late(b) == (0, 0)
    dut._log.info(f"SDN errors: VHS 0010b no response; ACMD41 busy without CMD8 and with HCS 0; bad CRC no response, "
                  f"then COM_CRC_ERROR in R1; CMD17 in idle no response, then ILLEGAL_COMMAND; CMD7 with another RCA "
                  f"no response, still stby; CMD0 back to idle; words {words}")

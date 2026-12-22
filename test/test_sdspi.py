# SD Physical Layer Simplified Specification 9.10 의 SPI 모드(7장), CRC7·CRC16(4.5), OCR(5.1)로 쓴 독립 host 모델로 sdspi.pe 의 초기화, 블록 읽기/쓰기, CRC, busy 를 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/sdspi.md), COCOTB_TEST_MODULES=test_sdspi;
SD_FW selects another firmware file (controls).

The host model is written from the SD Specifications Part 1 Physical Layer Simplified
Specification Version 9.10 (December 2023), not from the firmware:
- 4.5: CRC7, G(x) = x^7 + x^3 + 1, over the 40 bits of a command, MSB first; the
  examples CMD0 -> 1001010b and CMD17 (argument 0) -> 0101010b. CRC16, G(x) = x^16 + x^12
  + x^5 + 1 over the data block; 512 bytes of FFh -> 7FA1h.
- 7.2.1, Figures 7-1 and 7-2: SPI mode is entered by CMD0 with CS low; CMD8 before the
  first ACMD41; ACMD41 repeated until the in-idle-state bit of R1 is 0; ACMD41 without
  CMD8 or with HCS = 0 keeps a high capacity card busy; CMD58 gives the OCR with CCS.
- 7.2.2: CRC checking is off after CMD0 in SPI mode; CMD0 is sent with CRC 95h; CMD8's
  CRC is always checked; CMD59 turns checking on.
- 7.2.3, 7.2.4, Figures 7-3 and 7-6: read = R1, then a data token (start block FEh, the
  block, CRC16); write = R1, the host's data token, the data response token, busy (DO
  low) while programming. 7.2.4: a card reselected while busy drives DO low again; with
  CS high it releases DO.
- 7.3.1.1 Table 7-1: command = 0, 1, index, 32-bit argument, CRC7, 1. 7.3.2.1 Figure 7-9:
  R1 bits (idle 0, illegal command 2, com crc error 3). 7.3.2.4 R3 = R1 + OCR; 7.3.2.6 R7
  = R1 + version, VCA, check pattern; Table 7-5: CMD8 with a CRC error answers 09h.
  7.3.3.1: data response xxx0sss1, 010 accepted, 101 CRC error. 7.3.3.2: start block
  FEh. 5.1 Table 5-1: OCR bit 31 power up done, bit 30 CCS, bits 23..15 2.7 to 3.6 V.
- 6.4.1.1 and 6.6.6: 74 clocks before the first command (CS high in SPI mode) and the
  identification clock fOD of at most 400 kHz; the model runs at 400 kHz.
Secondary source (the SPI timing section 7.5 is removed from the simplified edition):
the command response time NCR of 0 to 8 bytes, from ChaN, "How to Use MMC/SDC"
(elm-chan.org). The host model polls up to 8 bytes for a response and up to 100 bytes
for a data token.
Only the host interface (settings, counters, the block 0 window of 64 bytes, pins) is
taken from docs/sdspi.md. Results are printed as 'SD ...' lines.
"""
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
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("SD_FW", os.path.join(HERE, "..", "firmware", "sdspi.pe"))
SCK, DI, DO, CS = 2, 3, 4, 5
S_INIT, S_BT = 0x04, 0x08
C_CRC, C_WR, C_REJ = 0x10, 0x11, 0x12
WIN = 64


def now():
    return get_sim_time("ps")


# ---------------------------------------------------------------- spec model
def crc7(data):
    """4.5: CRC7 of the bytes, MSB first."""
    c = 0
    for byte in data:
        for i in range(7, -1, -1):
            fb = (c >> 6 ^ byte >> i) & 1
            c = (c << 1) & 0x7F
            if fb:
                c ^= 0x09
    return c


def crc16(data):
    """4.5: CRC16 CCITT, MSB first, start 0."""
    c = 0
    for byte in data:
        for i in range(7, -1, -1):
            fb = (c >> 15 ^ byte >> i) & 1
            c = (c << 1) & 0xFFFF
            if fb:
                c ^= 0x1021
    return c


def command(index, arg, bad_crc=False):
    """Table 7-1."""
    b = [0x40 | index] + list(arg.to_bytes(4, "big"))
    return b + [(crc7(b) ^ (1 if bad_crc else 0)) << 1 | 1]


class Host:
    """SPI mode 0 host: DI set while SCK is low, DO sampled at the SCK rise."""

    def __init__(self, b, khz=400):
        self.b, self.half = b, round(1e9 / khz / 2)
        self.dut = b.dut
        b.drive(SCK, 0)
        b.drive(DI, 1)
        b.drive(CS, 1)
        self.violations = []       # DO changes while SCK is high and CS low
        self.setup = []            # time from the last DO change to the SCK rise
        self.last_do = 0
        self.released = []        # (time, DO driven by the card?) samples while CS high
        cocotb.start_soon(self._watch())

    async def _watch(self):
        line = self.b.line(DO)
        while True:
            await Edge(line)
            self.last_do = now()
            if self.b.level(SCK) and not self.b.level(CS):
                self.violations.append(now())

    async def byte(self, v):
        got = 0
        for i in range(7, -1, -1):
            self.b.drive(DI, v >> i & 1)
            await Timer(self.half, unit="ps")
            self.setup.append(now() - self.last_do)
            got = got << 1 | self.b.level(DO)
            self.b.drive(SCK, 1)
            await Timer(self.half, unit="ps")
            self.b.drive(SCK, 0)
        return got

    async def select(self, low):
        await Timer(self.half, unit="ps")
        self.b.drive(CS, 0 if low else 1)
        await Timer(self.half, unit="ps")

    async def cmd(self, index, arg=0, extra=0, bad_crc=False, keep=False):
        """Send a command, poll NCR up to 8 bytes for R1 (MSB 0), read `extra` more bytes.
        Returns (R1, extra bytes, NCR) or (None, [], 9) when nothing came."""
        await self.select(True)
        for v in command(index, arg, bad_crc):
            await self.byte(v)
        for ncr in range(1, 9):
            r1 = await self.byte(0xFF)
            if not r1 & 0x80:
                break
        else:
            if not keep:
                await self.select(False)
                await self.byte(0xFF)
            return None, [], 9
        ext = [await self.byte(0xFF) for _ in range(extra)]
        if not keep:
            await self.select(False)
            await self.byte(0xFF)
        return r1, ext, ncr

    async def acmd(self, index, arg=0):
        r1, _, _ = await self.cmd(55)
        r, ext, ncr = await self.cmd(index, arg)
        return r1, r

    async def read(self, block):
        r1, _, ncr = await self.cmd(17, block, keep=True)
        if r1 != 0:
            await self.select(False)
            return r1, None, None
        for nac in range(1, 101):
            tok = await self.byte(0xFF)
            if tok != 0xFF:
                break
        assert tok == 0xFE, f"data token {tok:#x}"
        data = [await self.byte(0xFF) for _ in range(512)]
        crc = (await self.byte(0xFF)) << 8 | await self.byte(0xFF)
        await self.select(False)
        await self.byte(0xFF)
        assert crc == crc16(data), f"CRC16 {crc:#06x} != {crc16(data):#06x}"
        return r1, data, nac

    async def write(self, block, data, crc_xor=0, deselect_busy=False):
        """CMD24, one FFh, FEh, data, CRC16; returns (R1, data response, busy time us,
        busy bytes)."""
        r1, _, _ = await self.cmd(24, block, keep=True)
        if r1 != 0:
            await self.select(False)
            return r1, None, None, None
        await self.byte(0xFF)
        await self.byte(0xFE)
        for v in data:
            await self.byte(v)
        c = crc16(data) ^ crc_xor
        await self.byte(c >> 8)
        await self.byte(c & 0xFF)
        resp = await self.byte(0xFF)
        t0 = now()
        n = 0
        if resp & 0x1F == 0x05:
            if deselect_busy:
                return r1, resp, t0, None
            while await self.byte(0xFF) == 0:
                n += 1
        busy_us = (now() - t0) / 1e6
        await self.select(False)
        await self.byte(0xFF)
        return r1, resp, busy_us, n


async def boot(dut, settings=None):
    b = Bench(dut)
    await b.start()
    with open(FW, encoding="utf8") as f:
        words, labels = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels.get("hart1", 0)
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x12, 0x00] + [0] * 32)
    for addr, data in (settings or {}).items():
        await b.xfer([0x12, addr] + list(data))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 3])
    await ClockCycles(dut.clk, 100)
    return b, len(words)


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late(b):
    st = (await b.status())[3]
    return st >> 3 & 1, st >> 7 & 1


async def power_up(h):
    for _ in range(10):                       # 80 clocks with CS and DI high
        await h.byte(0xFF)


async def init_card(h, log):
    r1, ext, ncr = await h.cmd(0)
    log.append(("CMD0", r1, ncr))
    assert r1 == 0x01, f"CMD0 R1 {r1}"
    r1, ext, ncr = await h.cmd(8, 0x1AA, extra=4)
    assert (r1, ext) == (0x01, [0x00, 0x00, 0x01, 0xAA]), f"CMD8 R7 {r1} {ext}"
    log.append(("CMD8", r1, ncr))
    r1, ext, _ = await h.cmd(58, extra=4)
    assert r1 == 0x01 and ext[0] & 0x80 == 0 and ext[1] == 0xFF and ext[2] & 0x80, f"CMD58 idle {r1} {ext}"
    r1, _, _ = await h.cmd(59, 1)                  # CRC on before ACMD41 (7.2.2)
    assert r1 == 0x01
    n = 0
    while True:
        r55, r = await h.acmd(41, 0x40000000)
        n += 1
        assert r55 in (0x00, 0x01) and r in (0x00, 0x01), (r55, r)
        if r == 0:
            break
        assert n < 20
    r1, ext, _ = await h.cmd(58, extra=4)
    assert r1 == 0 and ext == [0xC0, 0xFF, 0x80, 0x00], f"CMD58 ready {r1} {ext}"
    log.append(("ACMD41", n))
    return n


def timing(h):
    assert not h.violations, f"DO changed while SCK high at {h.violations[:3]}"
    return min(h.setup) / 1000


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_sd_model(dut):
    """The CRC models against the examples in 4.5."""
    assert crc7([0x40, 0, 0, 0, 0]) == 0b1001010
    assert crc7([0x51, 0, 0, 0, 0]) == 0b0101010
    assert crc7([0x11, 0, 0, 0x09, 0]) == 0b0110011
    assert command(0, 0)[-1] == 0x95             # 7.2.2: the valid CMD0
    assert crc16([0xFF] * 512) == 0x7FA1
    dut._log.info("SD model: CRC7 examples 4Ah 2Ah 33h, CMD0 CRC byte 95h, CRC16 of 512 x FFh 7FA1h")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_sd_init_rw(dut):
    """400 kHz: power up, CMD0, CMD8, CMD58, CMD59, ACMD41 until ready, CMD58 with CCS;
    read block 0 and block 5; write block 0 and read it back; write block 3 (not
    stored); programming busy timed; mode 0 DO timing on every bit."""
    win0 = [random.Random(1).randrange(256) for _ in range(WIN)]
    b, words = await boot(dut, {S_INIT: [3], S_BT: [50]})
    for i in range(0, WIN, 32):
        await b.xfer([0x40, i // 2] + win0[i:i + 32])        # FRAME_W: the window in the frame buffer
    h = Host(b)
    await power_up(h)
    log = []
    n41 = await init_card(h, log)
    assert n41 == 4, f"{n41} ACMD41 (3 busy, then ready)"
    r1, data, nac = await h.read(0)
    assert r1 == 0 and data == win0 + [0] * (512 - WIN), "block 0"
    r1, data5, _ = await h.read(5)
    assert data5 == [0] * 512
    new = [random.Random(2).randrange(256) for _ in range(512)]
    r1, resp, busy_us, nbusy = await h.write(0, new)
    assert r1 == 0 and resp & 0x1F == 0x05, f"write: R1 {r1} response {resp:#x}"
    assert 1900 <= busy_us <= 2200, f"busy {busy_us:.1f} us for 2.0 ms"
    r1, data, _ = await h.read(0)
    assert data == new[:WIN] + [0] * (512 - WIN), "block 0 after the write"
    r1, resp, _, _ = await h.write(3, new)
    assert resp & 0x1F == 0x05
    r1, data, _ = await h.read(3)
    assert data == [0] * 512
    cnt = await mem(b, C_CRC, 3)
    assert cnt == [0, 2, 0], f"counters {cnt}"
    setup = timing(h)
    ncrs = [x[2] - 1 for x in log if len(x) == 3]      # FFh bytes before R1
    assert await late(b) == (0, 0)
    dut._log.info(f"SD init and read/write at 400 kHz: NCR {ncrs} byte(s) of FFh before R1, {n41} ACMD41, data token after {nac} "
                  f"byte(s), CRC16 right on every block, busy {busy_us:.1f} us ({nbusy} bytes of 00h) for BT 2.0 ms; "
                  f"no DO change while SCK high, DO set {setup:.0f} ns or more before each SCK rise; "
                  f"counters {cnt}; words {words}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_sd_errors(dut):
    """Commands before CMD0 and before initialisation, ACMD41 without CMD8 and with HCS 0,
    CMD8 with a bad CRC while checking is off, a bad command CRC while checking is on, an
    unknown command, CMD41 without CMD55, a block with a bad CRC16 (rejected, nothing
    stored), CS raised during busy (DO released) and the card reselected while busy (DO
    low, commands not answered)."""
    b, _ = await boot(dut, {S_INIT: [1], S_BT: [100]})
    h = Host(b)
    await power_up(h)
    out = {}
    r1, _, ncr = await h.cmd(8, 0x1AA, extra=4)
    out["CMD8 before CMD0"] = r1
    assert r1 is None, "answered before SPI mode"
    r1, _, _ = await h.cmd(0, bad_crc=True)
    assert r1 is None, "CMD0 with a bad CRC entered SPI mode"
    r1, _, _ = await h.cmd(0)
    assert r1 == 0x01
    r1, _, _ = await h.cmd(17, 0)
    out["CMD17 idle"] = r1
    assert r1 == 0x05, f"read while idle {r1}"
    for _ in range(4):
        r55, r = await h.acmd(41, 0x40000000)
        assert r == 0x01, "ready without CMD8"
    r1, _, _ = await h.cmd(8, 0x1AA, extra=4, bad_crc=True)
    out["CMD8 bad CRC"] = r1
    assert r1 == 0x09, f"CMD8 with a bad CRC: {r1}"
    r1, ext, _ = await h.cmd(8, 0x2AA, extra=4)
    assert r1 == 0x01 and ext == [0, 0, 0x00, 0xAA], f"CMD8 with VHS 0010b: {ext}"
    for _ in range(3):
        r55, r = await h.acmd(41, 0)
        assert r == 0x01, "ready with HCS 0"
    r1, _, _ = await h.cmd(5)
    out["CMD5"] = r1
    assert r1 == 0x05, f"unknown command {r1}"
    r1, _, _ = await h.cmd(41, 0x40000000)
    out["CMD41"] = r1
    assert r1 == 0x05, f"CMD41 without CMD55 {r1}"
    r1, _, _ = await h.cmd(13, 0, bad_crc=True)
    assert r1 == 0x05, "bad CRC with checking off is not checked"
    r1, _, _ = await h.cmd(59, 1)
    r1, _, _ = await h.cmd(58, bad_crc=True, extra=0)
    out["CMD58 bad CRC"] = r1
    assert r1 == 0x09, f"bad CRC with checking on: {r1}"
    n = 0
    while True:
        r55, r = await h.acmd(41, 0x40000000)
        n += 1
        if r == 0:
            break
        assert n < 5
    data = list(range(256)) * 2
    r1, resp, _, _ = await h.write(0, data, crc_xor=0x0100)
    out["bad CRC16"] = resp
    assert resp & 0x1F == 0x0B, f"data response {resp:#x}"
    r1, rd, _ = await h.read(0)
    assert rd == [0] * 512, "a rejected block was stored"
    # CS high during busy: DO released; reselected: DO low, no answer
    r1, resp, t0, _ = await h.write(0, data, deselect_busy=True)
    assert resp & 0x1F == 0x05
    await h.select(False)
    await Timer(5, unit="us")
    oe = int(dut.uio_oe.value) >> DO & 1
    assert oe == 0, "DO driven while CS high"
    await h.select(True)
    v = await h.byte(0xFF)
    assert v == 0x00, f"reselected while busy: {v:#x}"
    for x in command(58, 0):
        await h.byte(x)
    got = [await h.byte(0xFF) for _ in range(8)]
    assert all(g == 0 for g in got), f"answered while busy {got}"
    while await h.byte(0xFF) == 0:
        pass
    busy_us = (now() - t0) / 1e6
    await h.select(False)
    await h.byte(0xFF)
    r1, rd, _ = await h.read(0)
    assert rd == data[:WIN] + [0] * (512 - WIN)
    cnt = await mem(b, C_CRC, 3)
    assert cnt == [2, 1, 1], f"counters {cnt}"
    timing(h)
    assert await late(b) == (0, 0)
    dut._log.info(f"SD errors: {', '.join(f'{k} {v:#04x}' if v is not None else f'{k} none' for k, v in out.items())}; "
                  f"busy {busy_us:.1f} us for BT 4.0 ms across a deselect; counters {cnt}")

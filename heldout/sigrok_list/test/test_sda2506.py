# SDA 2506 EEPROM 장치 쪽 펌웨어(fw/sda2506.pe)를 호스트 모델(지우기, 쓰기, 연속 읽기)로 판정하고 sigrok 기대값을 남기는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""sigrok row sda2506 (heldout/sigrok_list/PLAN_sigrok_list.md, row 44). The chip is the
EEPROM; the test is the controller. The full SDA 2506-5 datasheet could not be obtained, so
the frame is that of the sigrok decoder source (command bits LSB first at rising CLK while
CE is high; read = A0..A6, 0; erase = A0..A6, 1 with DATA high at the CE fall; write =
D0..D7, A0..A6, 1 with DATA low at the CE fall; read data one bit per clock, LSB first),
with what datasheet fragments say (CE active low, DATA level at the CE edge selects the
operation, reprogramming = erase then write). The model is a memory of 128 bytes: erase
gives 0x00, write stores the byte, a read goes on to the next address."""
import json
import os
import sys

import cocotb
from cocotb.triggers import Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import load, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("ROW_FW", os.path.join(HERE, "..", "heldout", "sigrok_list", "fw", "sda2506.pe"))
OUT = os.environ.get("ROW_OUT")
CLK, DAT, CE = 0, 1, 2
CLK_NS = 20
HALF_US = 5          # CLK 100 kHz
TPROG_US = 100       # CE low after an erase or a write (shortened programming time)


class Ctl:
    def __init__(self, b):
        self.b = b
        self.marks = []

    def data(self, v):
        self.b.drive(DAT, 0 if v == 0 else None)

    async def bits(self, bits):
        b = self.b
        for v in bits:
            self.data(v)
            await Timer(HALF_US / 2, unit="us")
            b.drive(CLK, 1)
            await Timer(HALF_US, unit="us")
            b.drive(CLK, 0)
            await Timer(HALF_US / 2, unit="us")

    async def program(self, bits, level):
        b = self.b
        b.drive(CE, 1)
        await Timer(HALF_US, unit="us")
        await self.bits(bits)
        self.data(level)
        await Timer(HALF_US, unit="us")
        b.drive(CE, 0)
        await Timer(TPROG_US, unit="us")
        b.drive(CE, 1)
        await Timer(HALF_US, unit="us")
        self.data(1)

    async def erase(self, a):
        await self.program([(a >> i) & 1 for i in range(7)] + [1], 1)

    async def write(self, a, d):
        await self.program([(d >> i) & 1 for i in range(8)] + [(a >> i) & 1 for i in range(7)] + [1], 0)

    async def read(self, a, n):
        b = self.b
        b.drive(CE, 1)
        await Timer(HALF_US, unit="us")
        await self.bits([(a >> i) & 1 for i in range(7)] + [0])
        self.data(1)
        await Timer(HALF_US, unit="us")
        b.drive(CE, 0)
        await Timer(HALF_US, unit="us")
        out = []
        for _ in range(n):
            v = 0
            for i in range(8):
                b.drive(CLK, 1)
                if not self.marks or len(self.marks) < 8:
                    self.marks.append(now_clk())
                await Timer(HALF_US, unit="us")
                v |= b.level(DAT) << i       # taken just before the falling edge
                b.drive(CLK, 0)
                await Timer(HALF_US, unit="us")
            out.append(v)
        b.drive(CE, 1)
        await Timer(HALF_US, unit="us")
        return out


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_sda2506(dut):
    """Erase and write 0x05 = 0xA6 and 0x06 = 0x31, erase 0x07, then one read of three
    bytes from 0x05: A6 31 00; then a read of 0x06 alone."""
    b = Bench(dut)
    await b.start()
    b.drive(CLK, 0)
    b.drive(CE, 1)
    b.drive(DAT, None)
    with open(FW, encoding="utf8") as f:
        await load(b, f.read(), 1)
    await Timer(20, unit="us")
    c = Ctl(b)
    await c.erase(0x05)
    await c.write(0x05, 0xA6)
    await c.erase(0x06)
    await c.write(0x06, 0x31)
    await c.erase(0x07)
    got = await c.read(0x05, 3)
    got2 = await c.read(0x06, 1)
    await Timer(20, unit="us")
    assert got == [0xA6, 0x31, 0x00], [hex(x) for x in got]
    assert got2 == [0x31], [hex(x) for x in got2]
    dut._log.info(f"SDA2506 read {[hex(x) for x in got]} {[hex(x) for x in got2]}")

    def erase_t(a):
        return ["addr: %02X" % a, "CB: 01", "Erase: %02X" % a]

    def write_t(a, d):
        return ["data: %02X" % d, "addr: %02X" % a, "CB: 01", "Write to %02X: %02X" % (a, d)]

    def read_t(a, data):
        return ["addr: %02X" % a, "read: %02X" % a, "read", "CB: 00"] + ["%02X" % x for x in data]
    expect = (erase_t(5) + write_t(5, 0xA6) + erase_t(6) + write_t(6, 0x31) + erase_t(7)
              + read_t(5, got) + read_t(6, got2))
    # flip: the first data bit of the first read (D0 of 0xA6 = 0), around its falling edge
    t = c.marks[0]
    if OUT:
        with open(os.path.join(OUT, "expect.json"), "w") as fo:
            json.dump({"pd": "sda2506:clk=p0:d=p1:ce=p2", "ann": "sda2506=cmd:data", "expect": expect,
                       "flip": {"ch": "p1", "t_ns": t * CLK_NS + 2000, "dur_ns": 6000},
                       "speed": "느리게 (CLK 100 kHz; 데이터시트 최대값을 확인하지 못함)"}, fo, ensure_ascii=False, indent=1)

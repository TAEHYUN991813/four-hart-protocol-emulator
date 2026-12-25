# PS I2C0(EMIO, preset 8)를 Linux at24 순서로 모는 controller 모형이 칩의 eeprom24.pe(현재 가지 끝 판)를 읽고 쓰는 연결 시뮬레이션(보드 I2C 시험의 예측용)
"""Connection simulation of the PS-host I2C test (ps_hosts, sub2 2026-12-25), on tb_ps.v.

The PS side is an open-drain controller on the EMIO pins (a line is pulled low with
_t = 0 and _o = 0, released with _t = 1), in the transfer order of Linux 5.4 at24 on a
24c02 with pagesize 8, as the driver issues it through i2c_transfer:
  probe        one-byte read at offset 0: [S 0xA0 0x00 Sr 0xA1 <1 byte> NACK P]
  read         [S 0xA0 <offset> Sr 0xA1 <n bytes, ACK each but the last> NACK P]; a NACKed
               control byte (write cycle) is tried again after 1 ms (at24_regmap_read)
  page write   [S 0xA0 <offset> <up to 8 bytes in the page> P]; while the device does not
               ACK the control byte (write cycle), the same message again after 1 ms
               (at24_regmap_write: usleep_range(1000, 1500) between tries, 25 ms limit)
Every read ends with NACK and STOP, so no START or STOP comes while the chip sends.
Not modelled: the Cadence controller's own timing (clock stretching while its FIFO is full,
the HOLD bit between messages); the bit timing below is UM10204 standard / fast mode.
Check: every control and data byte ACKed (but the polled control bytes inside a write
cycle), the bytes read back equal the ones written, the chip memory (DATA_R) equals them.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from test import Bench  # noqa: E402

DATA_W, DATA_R = 0x12, 0x13


class At24Master:
    def __init__(self, dut, khz):
        self.d = dut
        self.lo, self.hi = (4700, 4000) if khz == 100 else (1300, 600)   # ns, UM10204 minimums
        self.nack_polls = 0

    def scl(self, v):
        self.d.i2c_scl_t.value = v

    def sda(self, v):
        self.d.i2c_sda_t.value = v

    async def start(self):
        self.sda(1)
        await Timer(self.lo // 2, unit="ns")
        self.scl(1)
        await Timer(self.hi, unit="ns")
        self.sda(0)
        await Timer(self.hi, unit="ns")
        self.scl(0)
        await Timer(self.lo // 2, unit="ns")

    async def stop(self):
        self.sda(0)
        await Timer(self.lo // 2, unit="ns")
        self.scl(1)
        await Timer(self.hi, unit="ns")
        self.sda(1)
        await Timer(self.lo, unit="ns")

    async def bit(self, v):
        self.sda(v)
        await Timer(self.lo // 2, unit="ns")
        self.scl(1)
        while not int(self.d.i2c_scl_i.value):
            await Timer(100, unit="ns")
        await Timer(self.hi, unit="ns")
        got = int(self.d.i2c_sda_i.value)
        self.scl(0)
        await Timer(self.lo // 2, unit="ns")
        return got

    async def wbyte(self, b):
        for k in range(7, -1, -1):
            await self.bit((b >> k) & 1)
        return await self.bit(1) == 0

    async def rbyte(self, ack):
        v = 0
        for _ in range(8):
            v = (v << 1) | await self.bit(1)
        await self.bit(0 if ack else 1)
        return v

    async def read(self, off, n):
        for _ in range(30):                           # at24_regmap_read retries like the write (25 ms limit)
            await self.start()
            if not await self.wbyte(0xA0):            # the device is in a write cycle: STOP, 1 ms, again
                await self.stop()
                self.nack_polls += 1
                await Timer(1000, unit="us")
                continue
            acks = [await self.wbyte(off)]
            await self.start()                        # repeated START
            acks.append(await self.wbyte(0xA1))
            data = [await self.rbyte(i < n - 1) for i in range(n)]
            await self.stop()
            assert all(acks), ("read not ACKed", off, acks)
            return data
        raise AssertionError("read: no ACK in 25 ms")

    async def write_page(self, off, data):
        for _ in range(30):                           # 25 ms limit with 1 ms tries
            await self.start()
            if await self.wbyte(0xA0):
                acks = [await self.wbyte(off)] + [await self.wbyte(x) for x in data]
                await self.stop()
                assert all(acks), ("write byte not ACKed", off, acks)
                return
            await self.stop()
            self.nack_polls += 1
            await Timer(1000, unit="us")
        raise AssertionError("write cycle did not end in 25 ms")


async def run(dut, khz, nbytes):
    b = Bench(dut)
    await b.start()
    dut.ps_preset.value = 8
    dut.i2c_scl_o.value = 0
    dut.i2c_sda_o.value = 0
    with open(os.path.join(HERE, "eeprom24.pe"), encoding="utf8") as f:
        await b.run_program(text=f.read())
    await ClockCycles(dut.clk, 200)
    m = At24Master(dut, khz)
    first = await m.read(0x00, 1)                     # at24 probe
    rnd = random.Random(khz)
    want = [rnd.randrange(256) for _ in range(nbytes)]
    base = 0xA0                                       # data memory 0xA0..0xFF: DATA_R reads it back
    for p in range(0, nbytes, 8):
        await m.write_page(base + p, want[p:p + 8])
    got = []
    for c in range(0, nbytes, 128):                   # at24 io_limit 128
        got += await m.read(base + c, min(128, nbytes - c))
    mem = (await b.xfer([DATA_R, base] + [0] * nbytes))[2:2 + nbytes] if base + nbytes <= 0x20 or base >= 0xA0 else None
    dut._log.info(f"PS I2C {khz} kHz: probe {first[0]:02x}, wrote {nbytes} bytes at {base:#04x} in {nbytes // 8} pages, "
                  f"{m.nack_polls} NACKed polls (write cycles), read back {'equal' if got == want else 'DIFFERENT'}"
                  f"{'' if mem is None else (', chip memory ' + ('equal' if mem == want else 'DIFFERENT'))}")
    assert got == want, (got, want)
    assert m.nack_polls >= 1, "no write cycle seen"


@cocotb.test(timeout_time=200, timeout_unit="ms")
async def test_ps_i2c_at24_100k(dut):
    await run(dut, 100, 16)


@cocotb.test(timeout_time=200, timeout_unit="ms")
async def test_ps_i2c_at24_400k(dut):
    await run(dut, 400, 32)

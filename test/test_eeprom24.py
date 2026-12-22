# 24LC02B 흉내 펌웨어(eeprom24.pe)를 데이터시트(DS20001709M) 모델, UM10204 controller, Linux at24 드라이버의 쓰기 재시도(ACK polling) 순서로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/eeprom24.pe. Run from a private run directory (docs/eeprom24.md),
COCOTB_TEST_MODULES=test_eeprom24; EEPROM_FW selects another firmware file (controls).

Eeprom below is written from Microchip DS20001709M (24AA02/24LC02B/24FC02, 2021), not
from the firmware: 5.0 control byte 1010 xxx R/W with the block bits don't care;
6.1/6.2 the word address sets the pointer, data bytes go to the 8-byte page of the word
address and the low three pointer bits roll over inside it; 7.0 a write cycle starts at
the STOP and during it the device does not ACK; table 1-2 TWC 5 ms maximum; 8.1 to 8.3
reads from the pointer, which increments after each byte and covers the whole array.
The model accepts a NACK only within TWC max (5 ms) of the STOP that started a write
cycle, and requires the array contents and every byte read to match.

The Linux order is that of drivers/misc/eeprom/at24.c (the copy read: page size 1 unless
the "pagesize" property is given; write chunks never cross a page; at24_regmap_write and
at24_regmap_read retry a failed transfer after usleep_range(1000, 1500) until 25 ms have
passed; probe reads one byte at offset 0). With an I2C_FUNC_I2C adapter regmap-i2c
writes as S A0 off data P and reads as S A0 off Sr A1 data P.

The controller and the bus monitor are the UM10204 models of test_i2c.py. Results are
printed as 'EEPROM ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_i2c import SPEC, Bus, Controller, Monitor, fmt_mins, vd_dat_max  # noqa: E402

FW = os.environ.get("EEPROM_FW", os.path.join(HERE, "..", "firmware", "eeprom24.pe"))
SCL, SDA = 6, 7
TWC_MAX_NS = 5_000_000
PAGE = 8


def now_ns():
    return get_sim_time("ns")


class Eeprom:
    """24LC02B behaviour from DS20001709M (see the module docstring)."""

    def __init__(self, data):
        self.mem = list(data)
        self.ptr = 0
        self.stop_ns = None              # STOP that started the last write cycle
        self.busy_seen = []              # (ns after that STOP) of every NACKed control byte
        self.first_ack = []              # ns from a write STOP to the first ACK after it

    def control(self, ack, t):
        """A control byte 1010 xxx R/W at time t was ACKed or not."""
        dt = None if self.stop_ns is None else t - self.stop_ns
        if not ack:
            assert dt is not None and dt <= TWC_MAX_NS, f"NACK {dt} ns after the write STOP"
            self.busy_seen.append(dt)
        elif dt is not None:
            self.first_ack.append(dt)
            self.stop_ns = None

    def write(self, word, data, t_stop):
        self.ptr = word
        for v in data:
            self.mem[self.ptr] = v
            self.ptr = (self.ptr & ~7) | ((self.ptr + 1) & 7)
        if data:
            self.stop_ns = t_stop

    def read(self, n, word=None):
        if word is not None:
            self.ptr = word
        out = []
        for _ in range(n):
            out.append(self.mem[self.ptr])
            self.ptr = (self.ptr + 1) & 0xFF
        return out


async def preload(b, data):
    """Array contents before the run: data memory with DATA_W, frame buffer with FRAME_W."""
    await b.xfer([0x12, 0x00] + data[0x00:0x20])
    await b.xfer([0x12, 0xA0] + data[0xA0:0x100])
    await b.xfer([0x40, 0] + data[0x20:0xA0])


async def chip_array(b):
    lo = (await b.xfer([0x13, 0x00] + [0] * 0x20))[2:]
    hi = (await b.xfer([0x13, 0xA0] + [0] * 0x60))[2:]
    fb = (await b.xfer([0x32, 0] + [0] * 128))[2:]
    return lo + fb + hi


async def boot(dut, speed):
    b = Bench(dut)
    await b.start()
    bus = Bus(b, SCL, SDA)
    mon = Monitor(bus, chip_pins=True)
    with open(FW, encoding="utf8") as f:
        words, _ = assemble(f.read())
    rng = random.Random(2402)
    data = [rng.randrange(256) for _ in range(256)]
    await b.xfer([0x01, 0])
    await b.load(words)
    await preload(b, data)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    if speed == 400:
        c = Controller(bus, low_ns=1300, high_ns=1200, hold_ns=300)
    else:
        c = Controller(bus, low_ns=4700, high_ns=4000, hold_ns=300, su_sta=4700, hd_sta=4000,
                       su_sto=4000, buf=4700)
    await ClockCycles(dut.clk, 200)
    return b, bus, mon, c, Eeprom(data), len(words)


class Host:
    """Transfers on the controller, every outcome checked against the model."""

    def __init__(self, c, ee, addr=0x50):
        self.c, self.ee, self.addr = c, ee, addr

    async def write(self, word, data, addr=None):
        """S A0 word data... P. True if the whole transfer was ACKed."""
        a = self.addr if addr is None else addr
        t = now_ns()
        acks = await self.c.write(a, [word] + list(data))
        self.ee.control(bool(acks[0]), t)
        if not all(acks) or len(acks) != len(data) + 2:
            assert not acks[0], f"control ACKed but data NACKed: {acks}"
            return False
        self.ee.write(word, data, now_ns())
        return True

    async def read(self, n, word=None, addr=None):
        """[S A0 word Sr] A1 data... P; None if the control byte was not ACKed."""
        a = self.addr if addr is None else addr
        t = now_ns()
        acks, out = await self.c.read(a, n, ptr=word)
        self.ee.control(bool(acks[0]), t)
        if not acks[0]:
            return None
        assert all(acks), acks
        want = self.ee.read(n, word)
        assert out == want, f"read {[hex(x) for x in out]}, model {[hex(x) for x in want]}"
        return out

    async def poll(self, limit_ns=6_000_000):
        """ACK polling (7.0): control byte for a write until ACKed. Returns tries."""
        t0, n = now_ns(), 0
        while True:
            n += 1
            t = now_ns()
            acks = await self.c.write(self.addr, [])
            self.ee.control(bool(acks[0]), t)
            if acks[0]:
                return n
            assert now_ns() - t0 < limit_ns, "still busy"


async def check_array(b, ee):
    got = await chip_array(b)
    diff = [i for i in range(256) if got[i] != ee.mem[i]]
    assert not diff, f"array differs at {[hex(i) for i in diff[:8]]}"


@cocotb.test(timeout_time=150, timeout_unit="ms")
@no_late_at_end
async def test_eeprom_datasheet_400k(dut):
    """400 kHz: byte write and ACK polling, page write of 8, a page write of 11 bytes that
    wraps inside its page, current address read, random read, a sequential read across
    0xFF -> 0x00, block bits ignored (0x57 answers, 0x48 does not), a word-address-only
    write starts no write cycle, a write ended by a repeated START (assumption), a
    controller whose data hold time is 20 ns, then the whole array against the model."""
    b, bus, mon, c, ee, words = await boot(dut, 400)
    h = Host(c, ee)
    mon.clear()
    assert await h.write(0x05, [0xA5])
    tries = await h.poll()
    assert tries >= 2, tries
    assert await h.write(0x40, list(range(0x10, 0x18)))
    await h.poll()
    assert await h.write(0x1C, [0xC0 + i for i in range(11)])          # 1C..1F, 18..1E
    await h.poll()
    assert await h.read(4) is not None                                 # current address
    assert await h.read(3, 0x40) is not None                           # random read
    assert await h.read(6, 0xFC) is not None                           # FC..FF, 00, 01
    assert await h.read(1, 0x05, addr=0x57) is not None                # block bits ignored
    acks = await c.write(0x48, [0x00])
    assert acks == [False], acks
    assert await h.write(0x90, [])                                     # pointer only
    assert await h.read(2) is not None                                 # no busy time
    # data bytes then a repeated START: kept, no write cycle (assumption, docs/eeprom24.md)
    await c.start()
    for v in ((0x50 << 1), 0x60, 0x77, 0x78):
        assert await c.write_byte(v)
    await c.restart()
    assert await c.write_byte((0x50 << 1) | 1)
    v = await c.read_byte(False)
    await c.stop()
    ee.mem[0x60], ee.mem[0x61] = 0x77, 0x78
    assert v == ee.mem[0x62], (hex(v), hex(ee.mem[0x62]))
    ee.ptr = 0x63
    c0 = Controller(bus, low_ns=1300, high_ns=1200, hold_ns=20)   # data hold almost 0 (Table 10)
    h0 = Host(c0, ee)
    assert await h0.write(0xB0, [0x01, 0x02, 0x03])
    await h0.poll()
    assert await h0.read(3, 0xB0) is not None
    await check_array(b, ee)
    tokens, mins, errs = mon.check("Fm")
    assert not errs, errs
    dut._log.info(f"EEPROM 400k: {words} words, write cycle {min(ee.first_ack) / 1e3:.1f} to "
                  f"{max(ee.first_ack) / 1e3:.1f} us after STOP (first ACK seen), NACKs "
                  f"{len(ee.busy_seen)}; bus {fmt_mins(mins)}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_eeprom_linux_at24(dut):
    """100 kHz, the order of Linux at24 for a 24c02: probe's one-byte read; 16 bytes at
    0x10 with pagesize 8 (two page writes, the second retried every 1.25 ms while the
    first one's write cycle runs); the read-back, retried while the second write cycle
    runs; then 3 bytes at 0x2E with the default pagesize 1 (three single-byte writes,
    each retried). Every NACK must fall inside 5 ms of the last write STOP."""
    b, bus, mon, c, ee, words = await boot(dut, 100)
    h = Host(c, ee)
    log = []

    async def retry(op, what):
        t0, n = now_ns(), 0
        while True:
            n += 1
            ok = await op()
            if ok not in (None, False):
                log.append(f"{what}: {n} tries")
                return n
            await Timer(1250, unit="us")               # usleep_range(1000, 1500)
            assert now_ns() - t0 < 25_000_000, f"{what}: -ETIMEDOUT"

    assert await retry(lambda: h.read(1, 0x00), "probe read") == 1
    payload = [0x30 + i for i in range(16)]
    for off in (0x10, 0x18):                            # at24_adjust_write_count, pagesize 8
        await retry(lambda o=off: h.write(o, payload[o - 0x10:o - 0x08]), f"write 8@{off:#x}")
    n = await retry(lambda: h.read(16, 0x10), "read 16@0x10")
    assert n >= 2, "the read-back should meet the second write cycle"
    for i, v in enumerate((0xDE, 0xAD, 0xBE)):          # pagesize 1
        await retry(lambda i=i, v=v: h.write(0x2E + i, [v]), f"write 1@{0x2E + i:#x}")
    await check_array(b, ee)
    assert sum(1 for x in log if not x.endswith(": 1 tries")) >= 4, log
    # UM10204 Table 11, Standard-mode: the minimums on the bus and the chip's data valid time
    # (the controller model runs tLOW 4.7 us + tHIGH 4.0 us, so its period is not judged)
    tokens, mins, errs = mon.check("Sm", skip=("period",))
    assert not errs, errs
    tvd = vd_dat_max(mon.ev)
    assert tvd <= SPEC["Sm"]["vd_dat"], f"tVD;DAT {tvd} ns"
    dut._log.info(f"EEPROM at24: {log}; NACKs at {[round(x / 1e3) for x in ee.busy_seen]} us "
                  f"after the write STOP; write cycle ended by "
                  f"{max(ee.first_ack) / 1e3:.0f} us; tVD;DAT max {tvd:.0f} ns (Sm limit "
                  f"{SPEC['Sm']['vd_dat']} ns); bus {fmt_mins(mins)}")

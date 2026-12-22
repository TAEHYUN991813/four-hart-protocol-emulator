# 1-Wire master 펌웨어(onewire.pe)를 DS18B20 데이터시트와 Maxim AN126/AN187 로 쓴 장치 모델 여러 개(wired-AND)로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/onewire.md), COCOTB_TEST_MODULES=test_onewire.

The device model is written from the DS18B20 datasheet and Maxim application notes, not
from the firmware:
- reset: the master holds DQ low for at least 480 us; a device waits tPDHIGH (15 to
  60 us) after the release, then pulls DQ low for tPDLOW (60 to 240 us)
- write slot: the device samples DQ between 15 and 60 us after the falling edge. The
  model samples at both ends and fails the test if they differ, so a 1 must be released
  before 15 us and a 0 held past 60 us
- read slot: a device sending 0 holds DQ low from the falling edge for 15 us only (the
  shortest tRDV window), so the master must sample before 15 us
- ROM commands: 0x33 Read ROM, 0x55 Match ROM, 0xCC Skip ROM, 0xF0 Search ROM (each ROM
  bit sent, then its complement, then the master's bit; a device whose bit differs
  leaves the search); function commands 0xBE Read Scratchpad (9 bytes with CRC) and
  0x4E Write Scratchpad (TH, TL, configuration)
- ROM and scratchpad CRC: CRC-8/MAXIM (x^8 + x^5 + x^4 + 1), LSB first
A pin monitor checks the master's own low times against the datasheet slot table:
reset low >= 480 us, write 0 low 60 to 120 us, write 1 or read low 1 to 15 us, a slot
60 to 120 us, recovery >= 1 us. The search side (AN187) is host code that uses the
firmware's search step. Only the host command set is taken from the firmware's document.
Results are printed as 'OW ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import Edge, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("OW_FW", os.path.join(HERE, "..", "firmware", "onewire.pe"))
DQ = 0
US = 1_000_000  # ps


def crc8(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8C if crc & 1 else crc >> 1
    return crc


def with_crc(data):
    return list(data) + [crc8(data)]


class Reset(Exception):
    pass


class Bus:
    """Wired-AND of the device models: DQ is low while any of them pulls it."""

    def __init__(self, b):
        self.b = b
        self.pullers = set()
        self.line = b.line(DQ)

    def pull(self, who, low):
        if low:
            self.pullers.add(who)
        else:
            self.pullers.discard(who)
        self.b.drive(DQ, 0 if self.pullers else None)

    def level(self):
        return int(self.line.value)


class Device:
    """One 1-Wire slave on the bus (DS18B20-like)."""

    def __init__(self, bus, rom, temp, pd=(30, 120), name="dev"):
        self.bus, self.rom, self.name = bus, with_crc(rom), name
        self.scratch = [temp & 0xFF, temp >> 8, 0x4B, 0x46, 0x7F, 0xFF, 0x00, 0x10]
        self.pd = pd  # (tPDHIGH, tPDLOW) in us
        self.errors = []
        self.corrupt = None  # index of a sent byte whose bit 0 is flipped
        self.task = cocotb.start_soon(self._run())

    def stop(self):
        self.task.cancel()
        self.bus.pull(self, False)

    # -- slot primitives; each raises Reset when the slot turns out to be a reset pulse
    async def _slot(self, send=None, check=True):
        await FallingEdge(self.bus.line)
        t0 = get_sim_time("ps")
        bit = None
        if send is not None:
            if send == 0:
                self.bus.pull(self, True)
                await Timer(15 * US, unit="ps")
                self.bus.pull(self, False)
        else:
            await Timer(15 * US, unit="ps")
            early = self.bus.level()
            await Timer(45 * US, unit="ps")
            late = self.bus.level()
            if check and early != late:
                self.errors.append(f"write slot at {t0 / US:.1f} us: DQ {early} at 15 us, {late} at 60 us")
            bit = early
        if self.bus.level() == 0:
            await RisingEdge(self.bus.line)
        if get_sim_time("ps") - t0 >= 480 * US:
            await self._presence()
            raise Reset()
        return bit

    async def _presence(self):
        await Timer(self.pd[0] * US, unit="ps")
        self.bus.pull(self, True)
        await Timer(self.pd[1] * US, unit="ps")
        self.bus.pull(self, False)
        if self.bus.level() == 0:
            await RisingEdge(self.bus.line)

    async def recv_byte(self):
        v = 0
        for i in range(8):
            v |= await self._slot() << i
        return v

    async def send_byte(self, v):
        for i in range(8):
            await self._slot((v >> i) & 1)

    def rom_bits(self):
        return [(self.rom[i // 8] >> (i % 8)) & 1 for i in range(64)]

    async def _run(self):
        selected = False
        while True:
            try:
                if not selected:
                    # idle until a reset pulse
                    while True:
                        await self._slot(check=False)
                cmd = await self.recv_byte()
                if cmd == 0x33:
                    for v in self.rom:
                        await self.send_byte(v)
                    selected = True
                elif cmd == 0xCC:
                    selected = True
                elif cmd == 0x55:
                    bits = [await self._slot() for _ in range(64)]
                    selected = bits == self.rom_bits()
                elif cmd == 0xF0:
                    selected = True
                    for bit in self.rom_bits():
                        await self._slot(bit)
                        await self._slot(bit ^ 1)
                        if await self._slot() != bit:
                            selected = False
                            break
                else:
                    selected = False
                if not selected:
                    continue
                func = await self.recv_byte()
                if func == 0xBE:
                    for i, v in enumerate(with_crc(self.scratch)):
                        await self.send_byte(v ^ (i == self.corrupt))
                elif func == 0x4E:
                    for i in (2, 3, 4):
                        self.scratch[i] = await self.recv_byte()
                selected = False
            except Reset:
                selected = True


class MasterMonitor:
    """Low times of the chip's own drive on DQ, against the datasheet slot table."""

    def __init__(self, dut):
        self.dut = dut
        self.errors, self.kinds, self.last_kind = [], {}, None
        self.task = cocotb.start_soon(self._run())

    def _low(self):
        return (int(self.dut.uio_oe.value) & 1) and not (int(self.dut.uio_out.value) & 1)

    async def _run(self):
        last_fall = last_rise = None
        was = self._low()
        while True:
            await First(Edge(self.dut.uio_oe), Edge(self.dut.uio_out))
            now, low = get_sim_time("ps"), self._low()
            if low == was:
                continue
            was = low
            if low:
                if last_rise is not None and now - last_rise < 1 * US:
                    self.errors.append(f"recovery {(now - last_rise) / US:.2f} us")
                if self.last_kind == "reset" and now - last_rise < 480 * US:
                    self.errors.append(f"tRSTH {(now - last_rise) / US:.1f} us at {now / US:.1f}")
                elif last_fall is not None and self.last_kind != "reset" and now - last_fall < 61 * US:
                    self.errors.append(f"slot {(now - last_fall) / US:.1f} us at {now / US:.1f}")
                last_fall = now
            else:
                w = (now - last_fall) / US
                if w >= 480:
                    kind = "reset"
                elif 60 <= w <= 120:
                    kind = "low60"
                elif 1 <= w <= 15:
                    kind = "low1"
                else:
                    kind = "bad"
                    self.errors.append(f"low {w:.2f} us at {now / US:.1f}")
                self.kinds.setdefault(kind, []).append(w)
                self.last_kind = kind
                last_rise = now

    def stop(self):
        self.task.cancel()

    def summary(self):
        return {k: (len(v), round(min(v), 2), round(max(v), 2)) for k, v in self.kinds.items()}


# ---------------------------------------------------------------- host side
async def start_fw(b):
    with open(FW, encoding="utf8") as f:
        words, _ = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])


async def ow_reset(b):
    await b.send([0x01])
    return (await b.recv(1, 5))[0]


async def ow_write(b, data):
    await b.send([0x02, len(data)] + list(data))


async def ow_read(b, n):
    await b.send([0x03, n])
    got = await b.recv(n + 1, 2 + n)
    return got[:n], got[n]


async def ow_triplet(b, d):
    await b.send([0x04, d])
    r = (await b.recv(1, 5))[0]
    return r & 1, (r >> 1) & 1, (r >> 2) & 1


async def search(b):
    """Maxim AN187 search over the chip's search step; returns the ROMs found."""
    roms, last_disc, prev = [], -1, [0] * 64
    while True:
        assert await ow_reset(b) == 0, "no presence"
        await ow_write(b, [0xF0])
        bits, last_zero = [], -1
        for i in range(64):
            d = prev[i] if i < last_disc else int(i == last_disc)
            idb, cmp, taken = await ow_triplet(b, d)
            assert not (idb and cmp), f"no device answered at bit {i}"
            if idb == 0 and cmp == 0 and taken == 0:
                last_zero = i
            bits.append(taken)
        rom = [sum(bits[8 * k + j] << j for j in range(8)) for k in range(8)]
        roms.append(rom)
        prev, last_disc = bits, last_zero
        if last_disc == -1:
            return roms


def check_models():
    assert crc8(b"123456789") == 0xA1  # CRC-8/MAXIM catalogue check value
    assert crc8([0x02, 0x1C, 0xB8, 0x01, 0x00, 0x00, 0x00]) == 0xA2  # Maxim AN27 example ROM


async def bench(dut):
    check_models()
    b = Bench(dut)
    await b.start()
    await start_fw(b)
    return b, Bus(b), MasterMonitor(dut)


def finish(dut, mon, devices):
    mon.stop()
    for d in devices:
        d.stop()
        assert not d.errors, (d.name, d.errors[:3])
    dut._log.info(f"OW master low times (count, min us, max us): {mon.summary()}")
    assert not mon.errors, mon.errors[:5]


@cocotb.test()
@no_late_at_end
async def test_ow_presence(dut):
    """No device, then one device at each corner of tPDHIGH and tPDLOW."""
    b, bus, mon = await bench(dut)
    assert await ow_reset(b) == 1
    rom = [0x28, 1, 2, 3, 4, 5, 6]
    devs = []
    for pd in ((15, 60), (60, 60), (15, 240), (60, 240)):
        dev = Device(bus, rom, 0x0191, pd, name=f"pd{pd}")
        r = await ow_reset(b)
        dut._log.info(f"OW presence tPDHIGH {pd[0]} us tPDLOW {pd[1]} us: answer {r}")
        assert r == 0
        dev.stop()
        devs.append(dev)
    assert await ow_reset(b) == 1
    await b.no_late("onewire.pe")
    finish(dut, mon, devs)


@cocotb.test()
@no_late_at_end
async def test_ow_rom_and_scratchpad(dut):
    """Read ROM, Skip ROM + Read Scratchpad, Write Scratchpad and read it back."""
    b, bus, mon = await bench(dut)
    rom = [0x02, 0x1C, 0xB8, 0x01, 0x00, 0x00, 0x00]
    dev = Device(bus, rom, 0x0550, name="ds18b20")
    assert await ow_reset(b) == 0
    await ow_write(b, [0x33])
    got, crc = await ow_read(b, 8)
    dut._log.info(f"OW Read ROM {bytes(got).hex()} chip CRC {crc:#04x}")
    assert got == rom + [0xA2] and crc == 0
    assert await ow_reset(b) == 0
    await ow_write(b, [0xCC, 0xBE])
    got, crc = await ow_read(b, 9)
    assert got == with_crc(dev.scratch) and crc == 0, (got, crc)
    assert got[0] | got[1] << 8 == 0x0550  # 85.0 C
    assert await ow_reset(b) == 0
    await ow_write(b, [0xCC, 0x4E, 0x5A, 0xA5, 0x3F])
    assert await ow_reset(b) == 0
    await ow_write(b, [0xCC, 0xBE])
    got, crc = await ow_read(b, 9)
    dut._log.info(f"OW scratchpad after write {bytes(got).hex()} chip CRC {crc:#04x}")
    assert got[2:5] == [0x5A, 0xA5, 0x3F] and crc == 0
    # one bit flipped on the wire: the chip CRC over the 9 bytes is no longer 0
    dev.corrupt = 3
    assert await ow_reset(b) == 0
    await ow_write(b, [0xCC, 0xBE])
    got, crc = await ow_read(b, 9)
    dut._log.info(f"OW scratchpad with byte 3 bit 0 flipped: chip CRC {crc:#04x}")
    assert got[3] == dev.scratch[3] ^ 1 and crc == crc8(got) and crc != 0
    dev.corrupt = None
    await b.no_late("onewire.pe")
    finish(dut, mon, [dev])


@cocotb.test()
@no_late_at_end
async def test_ow_search(dut):
    """Three devices whose ROMs share long prefixes: Search ROM finds all of them, then
    Match ROM addresses each one alone."""
    b, bus, mon = await bench(dut)
    rng = random.Random(1820)
    base = [0x28, 0xAA, 0x55, 0x10, 0x20, 0x30, 0x40]
    roms = [base[:], base[:6] + [0x41], [0x28, 0xAA, 0x54, 0x10, 0x20, 0x30, 0x40]]
    pds = [(15, 60), (60, 240), (30, 120)]
    devs = [Device(bus, r, rng.randrange(0x800), pd, name=f"d{i}") for i, (r, pd) in enumerate(zip(roms, pds))]
    found = await search(b)
    want = sorted(with_crc(r) for r in roms)
    dut._log.info("OW search found " + ", ".join(bytes(r).hex() for r in found))
    assert sorted(found) == want, found
    for r in found:
        assert crc8(r) == 0
    for dev in devs:
        assert await ow_reset(b) == 0
        await ow_write(b, [0x55] + dev.rom + [0xBE])
        got, crc = await ow_read(b, 9)
        assert got == with_crc(dev.scratch) and crc == 0, (dev.name, got)
    await b.no_late("onewire.pe")
    finish(dut, mon, devs)

# DS18B20 장치 흉내 펌웨어(ds18b20.pe)를 데이터시트 시간 표의 모서리로 움직이는 master 모델, 다른 장치 모델과의 Search ROM, onewire.pe 와의 한 칩 루프백으로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/ds18b20.pe. Run from a private run directory (docs/ds18b20.md),
COCOTB_TEST_MODULES=test_ds18b20; DS18B20_FW selects another firmware file (controls).

The master model is written from the DS18B20 datasheet (Dallas Semiconductor,
preliminary) and Maxim AN187, not from the firmware:
- reset: low tRSTL >= 480 us, then the line released for tRSTH >= 480 us; a device
  answers tPDHIGH 15 to 60 us after the release with a low of tPDLOW 60 to 240 us
  (the model measures both and fails outside)
- write slot: write 1 low tLOW1 1 to 15 us, write 0 low tLOW0 60 to 120 us, slot 60 to
  120 us, recovery >= 1 us
- read slot: low 1 us or more, the master samples before tRDV = 15 us (the model samples
  at 14 us); a device sending 0 must hold the line past the sample (the model also
  checks the line is released again before the slot ends, 60 us)
- ROM 28h family, CRC-8 x^8 + x^5 + x^4 + 1 over the first 7 ROM bytes and over the 8
  scratchpad bytes; power-on temperature 0550h (+85 C); Table 2 formats; Table 3
  conversion times (tCONV max 93.75 / 187.5 / 375 / 750 ms); configuration 0 R1 R0
  11111; alarm when the result is higher than TH or lower than TL; Convert T and the
  other busy commands answer read slots with 0 while busy, then 1.
Search ROM uses the AN187 algorithm; other devices on the bus are test_onewire.Device.
Conversion times are run with the firmware's time base divided by 100 (SCALE) except
in test_ds18b20_realtime_conversion. Results are printed as 'DS18B20 ...' lines.
"""
import os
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
from test_onewire import Bus, Device, crc8, ow_read, ow_reset, ow_triplet, ow_write  # noqa: E402
from test_onewire import search as host_search  # noqa: E402
from test_lin import hart_wired_and  # noqa: E402

FW = os.environ.get("DS18B20_FW", os.path.join(HERE, "..", "firmware", "ds18b20.pe"))
OW_FW = os.path.join(HERE, "..", "firmware", "onewire.pe")
US = 1_000_000
SCALE = 100
TCONV_MAX_MS = {9: 93.75, 10: 187.5, 11: 375.0, 12: 750.0}
CONFIG = {9: 0x1F, 10: 0x3F, 11: 0x5F, 12: 0x7F}
CHIP_ROM = [0x28, 1, 2, 3, 4, 5, 6]


def now():
    return get_sim_time("ps")


def defines(scale):
    if scale == 1:
        return None
    base = round(62500 / scale)
    return {"BASEH": base >> 8, "BASEL": base & 0xFF}


class Master:
    """1-Wire master on P0 (test side), timings in us (defaults: Maxim AN126 values)."""

    def __init__(self, bus, low1=6, low0=61, slot=70, rec=5, sample=14):
        self.bus, self.low1, self.low0, self.slot, self.rec, self.sample = bus, low1, low0, slot, rec, sample
        self.errors = []
        self.presence = []

    async def _wait(self, us):
        await Timer(round(us * US), unit="ps")

    async def reset(self):
        """Returns True when a presence pulse came; checks tPDHIGH and tPDLOW."""
        bus = self.bus
        bus.pull(self, True)
        await self._wait(480)
        bus.pull(self, False)
        t0 = now()
        fell = None
        rose = None
        while now() - t0 < 480 * US:
            trig = await First(Edge(bus.line), Timer(round(t0 + 480 * US - now()), unit="ps"))
            if isinstance(trig, Timer):
                break
            if bus.level() == 0 and fell is None:
                fell = now()
            elif bus.level() == 1 and fell is not None and rose is None:
                rose = now()
        if fell is None:
            return False
        hi, lo = (fell - t0) / US, ((rose or now()) - fell) / US
        self.presence.append((round(hi, 2), round(lo, 2)))
        if not 15 <= hi <= 60 or not 60 <= lo <= 240:
            self.errors.append(f"presence tPDHIGH {hi:.2f} us tPDLOW {lo:.2f} us")
        return True

    async def write_bit(self, bit):
        bus = self.bus
        t0 = now()
        bus.pull(self, True)
        await self._wait(self.low1 if bit else self.low0)
        bus.pull(self, False)
        await Timer(max(1, round(t0 + max(self.slot, self.low0) * US - now())), unit="ps")
        await self._wait(self.rec)

    async def read_bit(self):
        bus = self.bus
        t0 = now()
        bus.pull(self, True)
        await self._wait(1 if self.low1 <= 1 else 6)        # read slot: low 1 us or the usual 6
        bus.pull(self, False)
        await Timer(round(t0 + self.sample * US - now()), unit="ps")
        bit = bus.level()
        await Timer(round(t0 + 59.5 * US - now()), unit="ps")
        if bus.level() == 0:
            self.errors.append(f"line still low at 59.5 us in a read slot at {t0 / US:.1f}")
        await Timer(max(1, round(t0 + self.slot * US - now())), unit="ps")
        await self._wait(self.rec)
        return bit

    async def write(self, data):
        for v in data:
            for i in range(8):
                await self.write_bit((v >> i) & 1)

    async def read(self, n):
        out = []
        for _ in range(n):
            v = 0
            for i in range(8):
                v |= (await self.read_bit()) << i
            out.append(v)
        return out

    async def search(self, cmd=0xF0):
        """AN187: every ROM that answers the search (or alarm search)."""
        roms, last_disc, prev = [], -1, [0] * 64
        while True:
            assert await self.reset()
            await self.write([cmd])
            bits, last_zero = [], -1
            for i in range(64):
                a, c = await self.read_bit(), await self.read_bit()
                if a and c:
                    return roms                  # nobody (left) answers
                if a != c:
                    d = a
                else:
                    d = prev[i] if i < last_disc else int(i == last_disc)
                    if d == 0:
                        last_zero = i
                await self.write_bit(d)
                bits.append(d)
            rom = [sum(bits[8 * k + j] << j for j in range(8)) for k in range(8)]
            roms.append(rom)
            prev, last_disc = bits, last_zero
            if last_disc == -1:
                return roms

    async def busy_time(self, limit_ms):
        """Read slots after a busy command until one returns 1: ms until then."""
        t0 = now()
        self.busy_slots = 0
        while not await self.read_bit():
            self.busy_slots += 1
            assert now() - t0 < limit_ms * 1e9, "still busy"
        return (now() - t0) / 1e9


async def load(b, scale=SCALE, defines_extra=None, text=None, harts=3, sensor=None):
    if text is None:
        with open(FW, encoding="utf8") as f:
            text = f.read()
    d = dict(defines(scale) or {})
    d.update(defines_extra or {})
    words, labels = assemble(text, d or None)
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels.get("hart1", 0)                  # START1: bit 8 first when above 255
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    if sensor is not None:
        await b.send([sensor >> 8, sensor & 0xFF])
    return len(words)


def scratch_ok(sp):
    assert len(sp) == 9 and crc8(sp[:8]) == sp[8], f"scratchpad CRC {sp}"
    return sp


async def convert(m, b, t16, bits):
    """Write the sensor input, Convert T, poll; returns (busy ms on the real scale, sp)."""
    await b.send([(t16 >> 8) & 0xFF, t16 & 0xFF])
    await Timer(round(5000 / SCALE) + 50, unit="us")    # hart 1 takes it within a base period
    assert await m.reset()
    await m.write([0xCC, 0x44])
    ms = await m.busy_time(TCONV_MAX_MS[bits] / SCALE * 1.5) * SCALE
    assert ms <= TCONV_MAX_MS[bits], f"{bits} bits: conversion {ms:.2f} ms > tCONV max"
    # Convert T answers read slots with 0 while it converts: at least the first slot
    assert m.busy_slots >= 1, f"{bits} bits: no read slot answered 0 after Convert T"
    assert await m.reset()
    await m.write([0xCC, 0xBE])
    return ms, scratch_ok(await m.read(9))


def masked(t16, bits):
    return t16 & (0xFFFF ^ ((1 << (12 - bits)) - 1))


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_ds18b20_rom_scratchpad(dut):
    """Presence, Read ROM, power-on scratchpad, Write/Read Scratchpad, Copy, Recall,
    Read Power Supply, Match ROM (right and wrong), Convert T at 9 to 12 bits with
    Table 2 values (busy reads, conversion time against tCONV, insignificant bits),
    alarm flag and Alarm Search."""
    b = Bench(dut)
    await b.start()
    bus = Bus(b)
    words = await load(b)
    m = Master(bus)
    await Timer(50, unit="us")
    rom = CHIP_ROM + [crc8(CHIP_ROM)]
    assert await m.reset()
    await m.write([0x33])
    assert await m.read(8) == rom
    assert await m.reset()
    await m.write([0xCC, 0xBE])
    sp = scratch_ok(await m.read(9))
    assert sp[:5] == [0x50, 0x05, 0x4B, 0x46, 0x7F], sp
    assert await m.reset()
    await m.write([0xCC, 0x4E, 0x19, 0x0A, 0xFF])          # TH 25, TL 10, config: 12 bits
    assert await m.reset()
    await m.write([0x55] + rom + [0xBE])
    sp = scratch_ok(await m.read(9))
    assert sp[2:5] == [0x19, 0x0A, 0x7F], sp
    assert await m.reset()
    await m.write([0x55] + rom[:7] + [rom[7] ^ 1] + [0xBE])  # wrong ROM: nobody answers
    assert await m.read(2) == [0xFF, 0xFF]
    assert await m.reset()
    await m.write([0xCC, 0x48])                             # Copy Scratchpad
    assert await m.read_bit() == 1
    assert await m.reset()
    await m.write([0xCC, 0x4E, 0x7D, 0x7D, 0x1F])
    assert await m.reset()
    await m.write([0xCC, 0xB8])                             # Recall E2
    assert await m.read_bit() == 1
    assert await m.reset()
    await m.write([0xCC, 0xBE])
    assert scratch_ok(await m.read(9))[2:5] == [0x19, 0x0A, 0x7F]
    assert await m.reset()
    await m.write([0xCC, 0xB4])                             # Read Power Supply: external
    assert await m.read_bit() == 1
    times = {}
    for bits, t16 in ((12, 0xFE6F), (11, 0x0191), (10, 0xFF5E), (9, 0x0191)):
        assert await m.reset()
        await m.write([0xCC, 0x4E, 0x19, 0x0A, CONFIG[bits]])
        ms, sp = await convert(m, b, t16, bits)
        assert sp[0] | sp[1] << 8 == masked(t16, bits), (bits, hex(sp[0] | sp[1] << 8))
        assert sp[4] == CONFIG[bits]
        times[bits] = round(ms, 2)
    assert await m.search(0xEC) == []                       # 25.0625 C: no alarm (TH 25)
    ms, sp = await convert(m, b, 0x01A0, 9)                 # 26 C > TH
    assert await m.search(0xEC) == [rom]
    ms, sp = await convert(m, b, 0x0090, 9)                 # 9 C < TL
    assert await m.search(0xEC) == [rom]
    ms, sp = await convert(m, b, 0x0140, 9)                 # 20 C
    assert await m.search(0xEC) == []
    assert not m.errors, m.errors
    dut._log.info(f"DS18B20 rom/scratchpad: {words} words, presence (tPDHIGH, tPDLOW) "
                  f"{sorted(set(m.presence))[:3]} us, conversion ms by resolution {times} "
                  f"(time base / {SCALE}, scaled back)")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_ds18b20_search(dut):
    """The chip and two device models whose ROMs differ from it in late bits share the
    line; the AN187 search finds all three, then Match ROM reads each scratchpad."""
    b = Bench(dut)
    await b.start()
    bus = Bus(b)
    await load(b)
    m = Master(bus)
    chip = CHIP_ROM + [crc8(CHIP_ROM)]
    devs = [Device(bus, CHIP_ROM[:6] + [0x86], 0x0123, name="d1"),
            Device(bus, [0x28, 1, 2, 3, 4, 0x45, 6], 0x0234, name="d2")]
    await Timer(50, unit="us")
    roms = await m.search()
    want = sorted([chip] + [d.rom for d in devs])
    assert sorted(roms) == want, ([bytes(r).hex() for r in roms], [bytes(r).hex() for r in want])
    for r in want:
        assert await m.reset()
        await m.write([0x55] + r + [0xBE])
        scratch_ok(await m.read(9))
    for d in devs:
        d.stop()
    assert not m.errors, m.errors
    dut._log.info(f"DS18B20 search: found {[bytes(r).hex() for r in roms]}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_ds18b20_master_corners(dut):
    """Read ROM with the master at the datasheet corners: write-1 low 1 and 15 us,
    write-0 low 60 and 120 us, slots 60 and 120 us, recovery 1 us, sampling at 14 us."""
    b = Bench(dut)
    await b.start()
    bus = Bus(b)
    await load(b)
    rom = CHIP_ROM + [crc8(CHIP_ROM)]
    seen = []
    for low1, low0, slot, rec in ((1, 60, 60, 1), (15, 120, 120, 1), (1, 120, 61, 1), (15, 60, 120, 1)):
        m = Master(bus, low1=low1, low0=low0, slot=slot, rec=rec)
        assert await m.reset()
        await m.write([0x33])
        got = await m.read(8)
        assert got == rom, (low1, low0, slot, rec, got)
        assert not m.errors, m.errors
        seen.append((low1, low0, slot, rec))
    dut._log.info(f"DS18B20 corners: Read ROM right at (tLOW1, tLOW0, slot, tREC) {seen}")


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_ds18b20_realtime_conversion(dut):
    """Real time base: Convert T at 9 bits (75 ms, tCONV max 93.75 ms)."""
    b = Bench(dut)
    await b.start()
    bus = Bus(b)
    await load(b, scale=1)
    m = Master(bus)
    await Timer(50, unit="us")
    global SCALE
    out = {}
    try:
        SCALE = 1
        for bits in (9,):
            assert await m.reset()
            await m.write([0xCC, 0x4E, 0x19, 0x0A, CONFIG[bits]])
            ms, sp = await convert(m, b, 0x0191, bits)
            out[bits] = round(ms, 3)
            assert sp[0] | sp[1] << 8 == masked(0x0191, bits)
    finally:
        SCALE = 100
    assert not m.errors, m.errors
    dut._log.info(f"DS18B20 realtime: conversion {out} ms (busy read slots until the first 1), "
                  f"{m.busy_slots} busy slots, presence (tPDHIGH, tPDLOW) {sorted(set(m.presence))} us")


async def one_chip(b, owp):
    """onewire.pe on hart 0 (P0), ds18b20.pe with LOOP = 1 on hart 1 (pin owp)."""
    with open(OW_FW, encoding="utf8") as f:
        master = f.read()
    with open(FW, encoding="utf8") as f:
        slave = f.read().replace("hart1:", "dconv:")
    return await load(b, text=master + "\nhart1:\n" + slave, defines_extra={"OWP": owp, "LOOP": 1},
                      harts=3)


async def master_session(b):
    """Through onewire.pe's host commands: Read ROM, Convert T, Read Scratchpad, search."""
    rom = CHIP_ROM + [crc8(CHIP_ROM)]
    assert await ow_reset(b) == 0
    await ow_write(b, [0x33])
    got, crc = await ow_read(b, 8)
    assert got == rom and crc == 0, (got, crc)
    assert await ow_reset(b) == 0
    await ow_write(b, [0xCC, 0x44])
    busy, _ = await ow_read(b, 1)
    assert busy == [0xFF], busy
    assert await ow_reset(b) == 0
    await ow_write(b, [0xCC, 0xBE])
    sp, crc = await ow_read(b, 9)
    assert crc == 0 and sp[:2] == [0x50, 0x05], (sp, crc)
    roms = await host_search(b)
    assert roms == [rom], roms
    return rom, sp, roms


# Skipped on the RTL of this branch: pin_out and pin_oe are one register pair shared by the
# harts, so the master's release would undo the device's low on the same pin. It runs once
# each hart drives the pins through its own registers and a pin is the wired-AND of both
# (the adv branch, test_lin.hart_wired_and).
@cocotb.test(timeout_time=200, timeout_unit="ms", skip=not hart_wired_and())
@no_late_at_end
async def test_ds18b20_same_pin_onewire(dut):
    """One chip, one pin: onewire.pe on hart 0 and the DS18B20 on hart 1, both on P0."""
    b = Bench(dut)
    await b.start()
    words = await one_chip(b, 0)
    rom, sp, roms = await master_session(b)
    dut._log.info(f"DS18B20 same pin: {words} words, ROM {bytes(rom).hex()}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_ds18b20_loopback_onewire(dut):
    """One chip: firmware/onewire.pe (the 1-Wire master) on hart 0 drives P0, the
    DS18B20 firmware (LOOP = 1, conversion at once) runs on hart 1 on P1, and the test
    joins P0 and P1 as one open-drain wire. Through the master's host commands: reset
    and presence, Read ROM with the master's CRC check, Convert T and Read Scratchpad,
    and the AN187 search over the master's search step."""
    b = Bench(dut)
    await b.start()
    words = await one_chip(b, 1)
    dut = b.dut

    async def join():
        last = None
        while True:
            oe, out = int(dut.uio_oe.value), int(dut.uio_out.value)
            low0 = (oe & 1) and not (out & 1)
            low1 = (oe & 2) and not (out & 2)
            st = (low0, low1)
            if st != last:
                b.drive(1, 0 if low0 else None)
                b.drive(0, 0 if low1 else None)
                last = st
            await First(Edge(dut.uio_oe), Edge(dut.uio_out))
    cocotb.start_soon(join())
    rom, sp, roms = await master_session(b)
    dut._log.info(f"DS18B20 loopback: {words} words (onewire.pe + ds18b20.pe), ROM "
                  f"{bytes(rom).hex()}, scratchpad {bytes(sp).hex()}, search {[bytes(r).hex() for r in roms]}")

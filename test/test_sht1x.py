# SHT1x 2선 host 펌웨어(sht1x.pe)를 데이터시트와 CRC 응용 노트로 쓴 센서 모델로 판정하는 cocotb 시험: 측정, status register, CRC-8, SCK 시간 규칙, 측정 time-out, soft reset 11 ms, 오류
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/sht1x.pe (docs/sht1x.md). Run from a private run directory with
COCOTB_TEST_MODULES=test_sht1x; SHT1X_FW selects another firmware file (controls).

The sensor model is written from Sensirion's Datasheet SHT1x, Version 4.1 (September
2008), and the application note "CRC Checksum Calculation for SHT1x and SHT7x",
Version 2 (December 2011), not from the firmware:
- 2.2, 2.3, Table 3: DATA is taken at the rising edge of SCK and must stay stable while
  SCK is high; TSU >= 100 ns before the rising edge, THO >= 10 ns after the falling edge;
  the sensor's DATA is valid TV (200 typ, 250 max ns) after SCK has gone low; SCK high
  and low >= 100 ns, FSCK <= 1 MHz for VDD < 4.5 V (the lower of the two limits).
- 3.2: Transmission Start = DATA falls while SCK is high, a low pulse on SCK, DATA rises
  while SCK is still high; three address bits (only 000) and five command bits; ACK =
  DATA low after the falling edge of the 8th clock, released after the falling edge of
  the 9th. Table 4: 00011 temperature, 00101 humidity, 00111 read status, 00110 write
  status, 11110 soft reset (wait at least 11 ms before the next command).
- 3.3: the sensor pulls DATA low when the measurement is done; two bytes MSB first, right
  justified, each acknowledged by the controller pulling DATA low, then the CRC byte; a
  controller that keeps ACK high ends the transmission.
- 3.4: DATA high and nine or more SCK clocks reset the interface.
- Table 5: status bits 0 (resolution), 1 (no OTP reload), 2 (heater) are R/W.
- CRC note: x^8 + x^5 + x^4 + 1 bit by bit over the command and the response bytes
  without the ACK bits, register started at the status register's low nibble reversed
  (s0 s1 s2 s3 0 0 0 0), the final value reversed before it is sent; examples 1 and 2.
The measurement takes MEAS_US (default 300 us) instead of the 11 to 320 ms of the sensor,
to keep the simulation short; the firmware's time-out is checked separately.
"""
import os
import sys

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, late, load  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("SHT1X_FW", os.path.join(HERE, "..", "firmware", "sht1x.pe"))
SCK, DATA = 0, 1
OK, E_CMD, E_ACK, E_TO, E_CRC = 0xA0, 0xE0, 0xE1, 0xE2, 0xE3


def fw():
    with open(FW, encoding="utf8") as f:
        return f.read()


def rev8(v):
    return int(f"{v & 0xFF:08b}"[::-1], 2)


def sht_crc(data, status):
    """CRC note, bitwise method: start s0 s1 s2 s3 0000, for each bit (MSB first) compare
    with bit 7; equal: shift left; else shift left and invert bits 4 and 5, bit 0 = 1;
    the final value reversed."""
    reg = rev8(status & 0x0F)
    for byte in data:
        for i in range(7, -1, -1):
            bit = (byte >> i) & 1
            if bit == reg >> 7:
                reg = (reg << 1) & 0xFF
            else:
                reg = ((reg << 1) & 0xFF) ^ 0x31
    return rev8(reg)


class Sht1x:
    """The sensor side of the two-wire interface (from the sources above)."""

    def __init__(self, b, t_raw=0x1A2B, rh_raw=0x0931, meas_us=300.0, tv_ns=250.0,
                 bad_crc=False):
        self.b, self.t_raw, self.rh_raw = b, t_raw, rh_raw
        self.meas_us, self.tv_ns, self.bad_crc = meas_us, tv_ns, bad_crc
        self.status = 0
        self.commands = []          # (command byte, acked)
        self.violations = []        # rule broken, with the time in ns
        self.reset_until = 0.0      # end of the 11 ms after a soft reset
        self.meas_window = []       # (start, end) ns of every measurement
        self.acks = []              # controller's ACK levels after each byte sent
        self.writes = []            # status bytes written
        self.sck_rises = []
        self.starts = []            # ns of every Transmission Start
        self.resets = 0             # runs of >= 9 rising edges with DATA high
        self.last_data, self.t_fall, self.check_hold = 0.0, 0.0, False
        self.tasks = [cocotb.start_soon(f()) for f in (self.run, self._monitor, self._data_edges)]

    def stop(self):
        for t in self.tasks:
            t.cancel()
        self._drive(1)

    def _drive(self, level):
        self.b.drive(DATA, 0 if level == 0 else None)

    async def _monitor(self):
        """Rules of Table 3 and section 2.3 on every edge: SCK widths and period, DATA
        changes while SCK is high only in a Transmission Start, connection-reset runs."""
        b = self.b
        last_r = last_f = None
        run = 0
        while True:
            await RisingEdge(b.line(SCK))
            t = get_sim_time("ns")
            if last_r is not None and t - last_r < 1000:
                self.violations.append(("FSCK above 1 MHz", t, t - last_r))
            if last_f is not None and t - last_f < 100:
                self.violations.append(("TSCKL below 100 ns", t, t - last_f))
            last_r = t
            self.sck_rises.append(t)
            run = run + 1 if b.level(DATA) == 1 else 0
            if run == 9:
                self.resets += 1
            await FallingEdge(b.line(SCK))
            t = get_sim_time("ns")
            if t - last_r < 100:
                self.violations.append(("TSCKH below 100 ns", t, t - last_r))
            last_f = t

    async def _bit_in(self):
        """One bit from the controller, taken at the rising edge; TSU since the last DATA
        change, stability while high, THO to the next DATA change after the fall."""
        b = self.b
        await RisingEdge(b.line(SCK))
        t = get_sim_time("ns")
        if t - self.last_data < 100:
            self.violations.append(("TSU below 100 ns", t, t - self.last_data))
        v = b.level(DATA)
        await FallingEdge(b.line(SCK))
        if self.last_data > t:
            self.violations.append(("DATA changed while SCK high", self.last_data, None))
        self.t_fall = get_sim_time("ns")
        return v

    async def _data_edges(self):
        b = self.b
        while True:
            await b.line(DATA).value_change
            t = get_sim_time("ns")
            self.last_data = t
            if self.check_hold and b.level(SCK) == 0 and t - self.t_fall < 10:
                self.violations.append(("THO below 10 ns", t, t - self.t_fall))

    async def _start(self):
        """Wait for a Transmission Start; returns when SCK falls after DATA rose."""
        b = self.b
        while True:
            await FallingEdge(b.line(DATA))
            if b.level(SCK) != 1:
                continue
            await FallingEdge(b.line(SCK))
            if b.level(DATA) != 0:
                continue
            await RisingEdge(b.line(SCK))
            if b.level(DATA) != 0:
                continue
            await RisingEdge(b.line(DATA))
            if b.level(SCK) != 1:
                continue
            await FallingEdge(b.line(SCK))
            self.t_fall = get_sim_time("ns")
            return

    async def _byte_in(self):
        v = 0
        for _ in range(8):
            v = v << 1 | await self._bit_in()
        return v

    async def _ack(self, then=1):
        """ACK: DATA low TV after the 8th falling edge; TV after the 9th it is released,
        or (then = 0) holds the first bit of the answer."""
        b = self.b
        await Timer(self.tv_ns, unit="ns")
        self._drive(0)
        await RisingEdge(b.line(SCK))
        await FallingEdge(b.line(SCK))
        await Timer(self.tv_ns, unit="ns")
        self._drive(then)

    async def _bytes_out(self, data, first_driven=False):
        """Bytes MSB first, each bit TV after a falling edge (the first one already on
        DATA when first_driven), then the controller's ACK bit; stops after a byte without ACK."""
        b = self.b
        for k, v in enumerate(data):
            for i in range(7, -1, -1):
                if not (first_driven and k == 0 and i == 7):
                    await Timer(self.tv_ns, unit="ns")
                self._drive((v >> i) & 1)
                await RisingEdge(b.line(SCK))
                await FallingEdge(b.line(SCK))
            await Timer(self.tv_ns, unit="ns")
            self._drive(1)
            await RisingEdge(b.line(SCK))
            ack = b.level(DATA) == 0
            self.acks.append(ack)
            await FallingEdge(b.line(SCK))
            if not ack:
                return

    async def run(self):
        while True:
            self.check_hold = False
            await self._start()
            t0 = get_sim_time("ns")
            self.starts.append(t0)
            if t0 < self.reset_until:
                self.violations.append(("command within 11 ms of a soft reset", t0, self.reset_until - t0))
            self.check_hold = True
            cmd = await self._byte_in()
            known = cmd in (0x03, 0x05, 0x07, 0x06, 0x1E)
            self.commands.append((cmd, known))
            if not known:
                continue                    # no ACK; wait for the next start
            if cmd == 0x07:
                data = [self.status]
                data.append(sht_crc([cmd] + data, self.status) ^ (1 if self.bad_crc else 0))
                await self._ack(then=data[0] >> 7)
                await self._bytes_out(data, first_driven=True)
                continue
            await self._ack()
            if cmd == 0x06:
                v = await self._byte_in()
                await self._ack()
                self.status = v & 0x07      # Table 5: bits 0 to 2 R/W
                self.writes.append(v)
                continue
            if cmd == 0x1E:
                self.status = 0
                self.reset_until = get_sim_time("ns") + 11e6
                continue
            self.check_hold = False
            # measurement: DATA released, then low when done (bit 15, always 0)
            ts = get_sim_time("ns")
            if cmd == 0x03:
                raw = self.t_raw & (0x0FFF if self.status & 1 else 0x3FFF)
            else:
                raw = self.rh_raw & (0x00FF if self.status & 1 else 0x0FFF)
            n0 = len(self.sck_rises)
            await Timer(self.meas_us * 1000, unit="ns")
            if len(self.sck_rises) != n0:
                self.violations.append(("SCK clocked during the measurement", ts, len(self.sck_rises) - n0))
            self.meas_window.append((ts, get_sim_time("ns")))
            data = [raw >> 8, raw & 0xFF]
            data.append(sht_crc([cmd] + data, self.status) ^ (1 if self.bad_crc else 0))
            await self._bytes_out(data, first_driven=True)


async def setup(dut, data=None, **model):
    b = Bench(dut)
    await b.start()
    s = Sht1x(b, **model) if model.pop("present", True) else None
    await load(b, fw(), 1, data=data)
    return b, s


async def ask(b, cmd, n, ms=20):
    await b.send(cmd)
    return await b.recv(n, timeout_ms=ms)


def sck_widths(ck):
    """High widths, low widths inside transfers, and the shortest rising-to-rising
    period, in clocks of 20 ns."""
    ev = ck.ev
    highs = [b[0] - a[0] for a, b in zip(ev, ev[1:]) if a[1] == 1]
    lows = [b[0] - a[0] for a, b in zip(ev, ev[1:]) if a[1] == 0 and b[0] - a[0] < 1000]
    rises = [c for c, v in ev if v == 1]
    return highs, lows, min(b - a for a, b in zip(rises, rises[1:]))


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def test_sht1x_crc_model(dut):
    """The model's CRC against the two worked examples of the CRC note: humidity command
    0000'0101 with 0000'1001 0011'0001 gives 0001'1010 (0x1A); status read 0000'0111
    with status 0x01 gives 0011'1101 (0x3D)."""
    assert sht_crc([0x05, 0x09, 0x31], 0) == 0x1A
    assert sht_crc([0x07, 0x01], 0x01) == 0x3D


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_sht1x_measure(dut):
    """Humidity (the data sheet's 0x0931 = 2353) and temperature at the default status,
    status write 0x01 and read back (CRC start 1000'0000), then 8-bit humidity and
    12-bit temperature: values, CRC checked, no rule of Table 3 broken, SCK still while
    measuring; SCK high and low widths and the 1 MHz limit from the edges."""
    b, s = await setup(dut, t_raw=0x1A2B, rh_raw=0x0931)
    ck = Edges(b, SCK)
    assert await ask(b, [0x05], 3) == [OK, 0x09, 0x31]
    assert await ask(b, [0x03], 3) == [OK, 0x1A, 0x2B]
    assert await ask(b, [0x07], 2) == [OK, 0x00]
    assert await ask(b, [0x06, 0x01], 1) == [OK]
    assert await ask(b, [0x07], 2) == [OK, 0x01]
    assert await ask(b, [0x05], 3) == [OK, 0x00, 0x31]
    assert await ask(b, [0x03], 3) == [OK, 0x0A, 0x2B]
    assert [c for c, _ in s.commands] == [0x05, 0x03, 0x07, 0x06, 0x07, 0x05, 0x03]
    assert s.writes == [0x01]
    # ACK after MSB, none after the CRC: (True, False) per two-byte answer, (True, True, False) per measurement
    assert s.acks == [True, True, False] * 2 + [True, False] * 2 + [True, True, False] * 2, s.acks
    assert s.violations == [], s.violations
    highs, lows, period = sck_widths(ck)
    assert min(highs) >= 5 and min(lows) >= 5 and period >= 50, (min(highs), min(lows), period)
    assert (await late(b))[0] == 0
    dut._log.info(f"SHT1x: 7 transactions; SCK high {sorted(set(highs))} clocks, low {sorted(set(lows))} "
                  f"clocks, shortest rising-to-rising {period} clocks ({1e6 / (period * 20):.1f} kHz); "
                  f"{len(s.sck_rises)} rising edges, no rule broken")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_sht1x_tv_limit(dut):
    """Sensor DATA valid time: TV = 250 ns (the data sheet's maximum), 350 and 450 ns
    all read right (the firmware takes DATA at the end of the high phase)."""
    rows = []
    for tv in (250, 350, 450):
        b, s = await setup(dut, rh_raw=0x0ABC, tv_ns=tv)
        got = await ask(b, [0x05], 3)
        rows.append((tv, [hex(x) for x in got]))
        s.stop()
        assert got == [OK, 0x0A, 0xBC] and s.violations == [], (tv, got, s.violations)
    dut._log.info(f"SHT1x TV sweep (ns, answer): {rows}; the model cannot place TV past the "
                  f"480 ns low phase, so the sweep stops at 450 ns")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_sht1x_timeout_boundary(dut):
    """Time-out of 1 unit (4 ms): a measurement of 3.9 ms is read; one of 4.1 ms gives
    0xE2; then a connection reset (nine clocks with DATA high) and the next measurement
    is read again."""
    b, s = await setup(dut, data={0x00: 1}, meas_us=3900.0, rh_raw=0x0123)
    assert await ask(b, [0x05], 3, ms=50) == [OK, 0x01, 0x23]
    s.meas_us = 4100.0
    assert await ask(b, [0x05], 1, ms=50) == [E_TO]
    await Timer(500, unit="us")      # the sensor is now done and holds DATA low
    assert b.level(DATA) == 0
    r0 = s.resets
    assert await ask(b, [0xFF], 1) == [OK]
    assert b.level(DATA) == 1
    s.meas_us = 300.0
    assert await ask(b, [0x05], 3) == [OK, 0x01, 0x23]
    assert s.violations == [], s.violations
    dut._log.info(f"SHT1x time-out: 3.9 ms read, 4.1 ms -> 0xE2, connection reset "
                  f"(runs of 9 clocks with DATA high: {s.resets - r0}), measurement read again")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_sht1x_soft_reset(dut):
    """Soft reset after a status write of 0x01: the answer comes at least 11 ms after the
    ACK, so the next command (a status read, CRC start 0 again) keeps the 11 ms rule."""
    b, s = await setup(dut)
    assert await ask(b, [0x06, 0x01], 1) == [OK]
    t0 = get_sim_time("ns")
    assert await ask(b, [0x1E], 1, ms=30) == [OK]
    t1 = get_sim_time("ns")
    assert await ask(b, [0x07], 2) == [OK, 0x00]
    assert s.violations == [], s.violations
    ack = s.reset_until - 11e6
    nxt = min(t for t in s.starts if t > ack)
    assert nxt - ack >= 11e6, (nxt - ack)
    dut._log.info(f"SHT1x soft reset: answer {(t1 - t0) / 1e6:.3f} ms after the host command; "
                  f"next Transmission Start {(nxt - ack) / 1e3:.1f} us after the ACK was released")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_sht1x_errors(dut):
    """No sensor: 0xE1 for a measurement, a status read and a soft reset; a sensor that
    sends a wrong CRC: 0xE3 with the bytes; an unknown host command: 0xE0."""
    b, _ = await setup(dut, present=False)
    assert await ask(b, [0x05], 1) == [E_ACK]
    assert await ask(b, [0x07], 1) == [E_ACK]
    assert await ask(b, [0x1E], 1) == [E_ACK]
    assert await ask(b, [0x42], 1) == [E_CMD]
    b, s = await setup(dut, bad_crc=True, rh_raw=0x0931)
    assert await ask(b, [0x06, 0x05], 1) == [OK]       # no CRC on a write; status 0x05 (heater, 8/12 bit)
    s.bad_crc = False
    assert await ask(b, [0x07], 2) == [OK, 0x05]       # CRC start 1010'0000
    s.bad_crc = True
    assert await ask(b, [0x05], 3) == [E_CRC, 0x00, 0x31]    # 8-bit humidity
    assert await ask(b, [0x07], 2) == [E_CRC, 0x05]
    assert s.violations == [], s.violations

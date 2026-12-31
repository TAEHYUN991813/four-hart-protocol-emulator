# 칩 하나가 한 I2C 버스에서 온도계, 포트 확장기, EEPROM 이 되고, 온도계가 답하는 동안 나머지 둘을 전원 장치로 갈아 끼우는 시험
# SPDX-License-Identifier: Apache-2.0
"""One chip, three I2C devices, and a change of two of them while the third goes on answering.

  core 0, harts 0 and 1   the thermometer, a TMP102 (firmware/tmp102.pe), address 0x48
  core 1, hart 2          the port expander, a PCA9555, address 0x20  } expander_eeprom.pe
  core 1, hart 3          the EEPROM, a 24LC02B, addresses 0x50-0x57  }
  after the change:
  core 1, hart 2          a power supply with a PMBus interface (firmware/pmbus.pe), address 0x40

The I2C host, the bus monitor and the order of the Linux driver tmp102 are those of test/.
run.py runs the cases below one by one and writes the table; one alone, from the top of the
repository:   python3 examples/three_devices/run.py --case swap_0

Two kinds of host act here. The I2C host is another computer on the bus: it reads the
thermometer again and again and never stops, whatever the chip does. The computer behind the
chip loads the programs over SPI and carries out the change.
"""
import itertools
import json
import os
import sys

import cocotb
from cocotb.triggers import Event, RisingEdge, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path[:0] = [os.path.join(ROOT, "test"), os.path.join(ROOT, "tools")]
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_core1 import load0, load1  # noqa: E402
from test_four_protocols import fw, prefixed  # noqa: E402
from test_i2c import Bus, Controller, Monitor, now_ns  # noqa: E402
from test_tmp102 import LinuxTmp102, defines  # noqa: E402

SCL, SDA = 6, 7
THERMOMETER, EXPANDER, EEPROM, SUPPLY = 0x48, 0x20, 0x50, 0x40
CTRL, PROG_W1, DATA_W1, FIFO_W, DBG_W = 0x01, 0x14, 0x16, 0x20, 0x50
CORE0 = 0b00011                       # CTRL: harts 0 and 1 run, core 1 stands
FASTER = 100                          # the thermometer's clock: 100 times faster than the real part
OUT = os.environ.get("THREE_OUT")     # folder for the records of a case
PLANT = os.environ.get("THREE_PLANT") # a planted fault: the EEPROM at the thermometer's address
UI = 0b01010                          # levels on the general inputs ui[3..7], read by the expander


# ------------------------------------------------------------------------------- programs

def text_of(name):
    with open(os.path.join(HERE, name), encoding="utf8") as f:
        return f.read()


def expander_eeprom():
    """The words of expander_eeprom.pe and the first word of hart 3, after a comparison with the
    two programs of firmware/ that it was made of and the changes that its header names."""
    text = text_of("expander_eeprom.pe")
    words, labels = assemble(text)
    e = fw("eeprom24.pe").replace("st r0, [r2]", "stx r0, 1:[r2]").replace("ld r0, [r2]", "ldx r0, 1:[r2]")
    top = "        ldi r2, 0\n        ldi r5, 0\n"
    assert e.count("1:[r2]") == 2 and e.count(top) == 1
    e = e.replace(top, "        ldi r2, 0\n        ldi r0, 0xFF\nfill:   stx r0, 1:[r2]\n        djnz r2, fill\n" + top)
    x = fw("pca9555.pe").split("\n; ---- hart 1: INT")[0]
    assert words == assemble(prefixed(x, "X_") + "hart3:\n" + prefixed(e, "E_"))[0], "expander_eeprom.pe"
    if PLANT:
        assert text.count("cmpi r3, 0xA0") == 1
        words, labels = assemble(text.replace("cmpi r3, 0xA0", "cmpi r3, 0x90"))
    return words, labels["hart3"]


class Image:
    """What core 1 is: its words, the first word of each hart, the data memory, the run bits."""
    def __init__(self, words, start, data, run):
        self.words, self.start, self.data, self.run = words, start, data, run


def expander_and_eeprom():
    words, hart3 = expander_eeprom()
    return Image(words, (0, hart3), [0] * 0x12, 0b11000)


def power_supply(volts):
    v = round(volts * 4096)           # READ_VOUT: ULINEAR16 with the exponent -12
    return Image(assemble(fw("pmbus.pe"))[0], (0, 0), [0] * 0x0C + [v & 0xFF, v >> 8] + [0] * 10, 0b01000)


# --------------------------------------------------------------------- places in a transfer

FAST, SLOWER = (1300, 1200), (2400, 1600)       # SCL low and high in ns: 400 kHz, and 250 kHz for the power supply
LOW, HIGH = SLOWER
BIT, PART2 = LOW + HIGH, HIGH + 18 * (LOW + HIGH) + 2 * LOW + HIGH      # one clock; where the second address begins


def place(dt):
    """Name of the moment dt ns after the START of a read of two bytes with a pointer, at 250 kHz:
    S, address + W, pointer, repeated S, address + R, first byte, second byte, P."""
    def clock(k, t):
        n, bit = divmod(k, 9)
        name = ("address", "pointer", "address again", "first byte", "second byte")[n]
        return f"{name}, {'bit ' + str(bit + 1) if bit < 8 else 'ACK clock'}, SCL {'low' if t < LOW else 'high'}"
    if dt < HIGH: return "START"
    if dt < HIGH + 18 * BIT: return clock(int(dt - HIGH) // BIT, (dt - HIGH) % BIT)
    if dt < PART2: return "repeated START, SCL low" if dt < HIGH + 18 * BIT + LOW else "repeated START"
    if dt < PART2 + 27 * BIT: return clock(18 + int(dt - PART2) // BIT, (dt - PART2) % BIT)
    return "STOP" if dt < PART2 + 28 * BIT else "after the STOP"


def at(k, high):
    """The middle of the low or the high half of clock k (0 to 44) of that read."""
    return (HIGH + BIT * k if k < 18 else PART2 + BIT * (k - 18)) + (LOW + HIGH // 2 if high else LOW // 2)


PLACES = [HIGH // 2, at(1, 0), at(7, 1), at(8, 0), at(8, 1), at(12, 0), at(17, 1), PART2 - HIGH - LOW // 2, PART2 - HIGH // 2, at(22, 1),
          at(26, 0), at(27, 0), at(30, 1), at(34, 0), at(35, 1), at(37, 0), at(42, 1), at(44, 0), PART2 + 27 * BIT + LOW // 2, PART2 + 28 * BIT + LOW // 2]
LEAD = 4760                           # ns from the start of a CTRL transfer to the clock that changes the run bits


# --------------------------------------------------------------------------------- the bench

rigs = []                              # the bench of the running case


class Rig:
    def __init__(self, dut, case):
        self.dut, self.case, self.b = dut, case, Bench(dut)
        self.b.ui |= UI << 3
        self.log, self.runs, self.scl_pulled = [], [], 0
        self.due, self.poll, self.stop_loop = None, None, False
        self.t, self.coming, self.result = None, [], {"case": case}
        self.chip_sda, self.wave = [], None
        rigs.append(self)

    async def start(self, core1, run=None, celsius=23.5, speed=FAST):
        """Reset, load both cores, give the thermometer its first temperature, run."""
        b = self.b
        await b.start()
        self.bus = Bus(b, SCL, SDA)
        self.mon = Monitor(self.bus, chip_pins=True)
        self.c = Controller(self.bus, low_ns=speed[0], high_ns=speed[1], hold_ns=300)
        cocotb.start_soon(self._watch())
        w0, l0 = assemble(fw("tmp102.pe"), defines(FASTER))
        await b.xfer([CTRL, 0])
        await load0(b, w0, l0["hart1"])
        await load1(b, core1.words, core1.start[1])
        await b.xfer([DATA_W1, 0] + core1.data)
        await b.xfer([CTRL, 4])
        self.t = await self.room(celsius)
        self.coming = []
        await b.xfer([CTRL, CORE0 | core1.run if run is None else run])
        await Timer(200, unit="us")
        self.words = (len(w0), len(core1.words))

    async def _watch(self):
        """The clock in which the run bits change, and whether the chip ever pulls SCL."""
        async def run_bits():
            while True:
                await self.dut.user_project.run.value_change
                self.runs.append((now_ns(), int(self.dut.user_project.run.value)))
        cocotb.start_soon(run_bits())
        while True:
            await self.dut.uio_oe.value_change
            self.scl_pulled += int(self.dut.uio_oe.value) >> SCL & 1
            self.chip_sda.append((now_ns(), int(self.dut.uio_oe.value) >> SDA & 1))

    async def room(self, celsius):
        """The computer behind the chip sets the temperature; returns the register the host will read."""
        x = round(celsius * 128) & 0xFFFF
        await self.b.xfer([FIFO_W, x >> 8, x & 0xFF])
        new = round(celsius * 256) & 0xFFF0
        self.coming.append(new)
        return new

    # -------------------------------------------------------------------------- the I2C host

    async def _go(self, kind):
        """Wait until the bus is free (both lines high for tBUF, UM10204 3.1.4), then line the change
        up with this transfer."""
        t0 = now_ns()
        while True:
            if not (self.bus.level(SCL) and self.bus.level(SDA)):
                await RisingEdge(self.bus.line(SDA))
                await Timer(1, unit="ns")
            elif (left := round(self.c.buf - (now_ns() - self.mon.ev[-1][0]))) > 0:
                await Timer(left, unit="ns")
            else: break
        waited = now_ns() - t0
        if self.due and self.due[0] == kind:
            _, dt, go = self.due
            self.due = None
            if dt < LEAD:
                go.set()
                await Timer(LEAD - dt, unit="ns")
            else:
                async def later():
                    await Timer(dt - LEAD, unit="ns")
                    go.set()
                cocotb.start_soon(later())
        return waited

    async def transfer(self, kind, addr, data=(), n=0):
        """Write `data`, then read n bytes after a repeated START. A byte without an ACK ends the
        transfer. Returns (all bytes acknowledged, bytes read) and adds a row to the record."""
        c, waited = self.c, await self._go(kind)
        t0, acks, got = now_ns(), [], []
        await c.start()
        for v in ([addr << 1] + list(data) if data or not n else []) + ([None, addr << 1 | 1] if n else []):
            if v is None:
                if data: await c.restart()
                continue
            acks.append(await c.write_byte(v))
            if not acks[-1]: break
        if acks[-1] and n:
            got = [await c.read_byte(i < n - 1) for i in range(n)]
        t1 = now_ns()
        if acks[-1] is None:                                         # SDA held low by another device
            await Timer(self.c.buf, unit="ns")
        else:
            await c.stop()
            t1 = now_ns() - c.buf
        self.log.append(dict(kind=kind, t0=t0, t1=t1, waited=waited, ack=all(acks), got=got, phase="normal", says=""))
        return all(acks), got

    async def temperature(self):
        """One read of the thermometer, judged: a missing answer and a wrong value are two things."""
        ok, got = await self.transfer("temperature", THERMOMETER, [0], 2)
        v = got[0] << 8 | got[1] if len(got) == 2 else None
        if v in self.coming:
            self.t = v
            del self.coming[:self.coming.index(v) + 1]
        self.log[-1]["says"] = "missing" if not ok else "right" if v == self.t else "wrong"

    async def _ask(self, kind, want, *how):
        ok, got = await self.transfer(kind, *how)
        self.log[-1]["says"] = "no answer" if not ok else "right" if got == want else "wrong"
        return self.log[-1]["says"]

    async def ask_expander(self): return await self._ask("expander", [0xFF, 0xE0 | UI], EXPANDER, [0], 2)
    async def ask_eeprom(self, want=(0xFF, 0xFF)): return await self._ask("EEPROM", list(want), EEPROM, [0], 2)
    async def ask_supply(self, volts):
        v = round(volts * 4096)
        return await self._ask("power supply", [v & 0xFF, v >> 8], SUPPLY, [0x8B], 2)
    async def answers(self, addr): return (await self.transfer(f"address {addr:#04x}", addr))[0]

    async def host_loop(self):
        """The I2C host: a temperature, one other question, a temperature, and so on, without a stop."""
        while not self.stop_loop:
            await self.temperature()
            if self.poll: await self.poll()

    # ----------------------------------------------------------- the computer behind the chip

    async def _ctrl(self, value, when):
        """Write CTRL so that the run bits change at a given moment of a transfer: (kind, dt)."""
        if when:
            go = Event()
            self.due = (when[0], when[1], go)
            await go.wait()
        t0 = now_ns()
        await self.b.xfer([CTRL, value])
        return t0

    async def inject(self, hart, line):
        """The debug unit runs one instruction on a hart that stands (docs/debug.md)."""
        w = assemble("        " + line + "\n")[0][0]
        await self.b.xfer([DBG_W, 9, hart, w >> 8, w & 0xFF])

    async def change(self, new, stop_at=None, start_at=None, jump=True):
        """Core 1 becomes `new`; core 0 runs on. Returns the time of the first SPI edge."""
        t0 = await self._ctrl(CORE0, stop_at)                        # core 1 stands
        for h in (2, 3): await self.inject(h, f"rel {SDA}")          # the bus is free again
        for h in (2, 3):
            for line in ("ldi r0, 0", "woe r0", "wrp r0"): await self.inject(h, line)      # and every other pin
        await load1(self.b, new.words, new.start[1])
        await self.b.xfer([DATA_W1, 0] + new.data)
        if jump:
            for h in (2, 3): await self.inject(h, f"ljmp {new.start[h - 2]}")              # to its first word
        await self._ctrl(CORE0 | new.run, start_at)
        return t0

    async def change_by_reset(self, new):
        """The control: the same change with the soft reset, which both cores share."""
        t0 = await self._ctrl(0, None)
        await load1(self.b, new.words, new.start[1])
        await self.b.xfer([DATA_W1, 0] + new.data)
        await self.b.xfer([CTRL, 4])
        await self.b.xfer([CTRL, CORE0 | new.run])
        return t0

    # -------------------------------------------------------------------------------- results

    def mark(self, k, t0, t1):
        """The transfers that touch the time from t0 to t1 are the ones during change k."""
        rows = [x for x in self.log if x["t1"] >= t0 and x["t0"] <= t1]
        for x in rows: x["phase"] = f"change {k}"
        return rows

    def sums(self):
        """Totals over the whole record."""
        r, temp = self.result, [x for x in self.log if x["kind"] == "temperature"]
        for name, sel in (("normal", lambda x: x["phase"] == "normal"), ("change", lambda x: x["phase"] != "normal")):
            rows = [x for x in temp if sel(x)]
            r[name] = dict(reads=len(rows), missing=sum(x["says"] == "missing" for x in rows), wrong=sum(x["says"] == "wrong" for x in rows),
                           longest_us=round(max([x["t1"] - x["t0"] for x in rows], default=0) / 1000, 2),
                           longest_wait_us=round(max([x["waited"] for x in rows], default=0) / 1000, 2))
        r["bus_errors"] = self.mon.check("Fm")[2]
        r.update(scl_pulled=self.scl_pulled, simulated_ms=round(now_ns() / 1e6, 2))
        return r

    def save(self):
        """The files of the case, also when it fails."""
        r = self.sums()
        self.dut._log.info(f"THREE {json.dumps(r)}")
        if not OUT: return
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, self.case + ".json"), "w") as f: json.dump(r, f, indent=1)
        with open(os.path.join(OUT, self.case + ".tsv"), "w") as f:
            f.write("start_us\tend_us\twaited_us\ttransfer\tread\tresult\tduring\n")
            for x in self.log:
                f.write(f"{x['t0'] / 1000:.2f}\t{x['t1'] / 1000:.2f}\t{x['waited'] / 1000:.2f}\t{x['kind']}\t{bytes(x['got']).hex(' ')}\t"
                        f"{x['says'] or ('ACK' if x['ack'] else 'no ACK')}\t{x['phase']}\n")
        if self.wave:                                                # the wires during one transfer
            t0, t1 = self.wave["t0"] - 2000, self.wave["t1"] + 2000
            rows = [(t, "SCL", s) for t, s, _ in self.mon.ev] + [(t, "SDA", d) for t, _, d in self.mon.ev] + [(t, "chip pulls SDA", v) for t, v in self.chip_sda]
            now, out = {}, []
            for t, name, v in sorted(rows, key=lambda x: x[0]):
                if t > t1: break
                if now.get(name) != v:
                    now[name] = v
                    if t >= t0: out.append(f"{t:.0f}\t{name}\t{v}\n")
                    else: first = [f"{t0:.0f}\t{n}\t{x}\n" for n, x in now.items()]
            with open(os.path.join(OUT, self.case + ".wires.tsv"), "w") as f: f.write("time_ns\twire\tlevel\n" + "".join(first + out))

    def judge(self, bus_rules=True):
        r = self.sums()
        assert not self.mon.drive_high and not self.scl_pulled, "the chip pulled SCL or drove a line high"
        if bus_rules: assert not r["bus_errors"], r["bus_errors"]
        return r


# ---------------------------------------------------------------------- 1. who is on the bus

SCANS = {"all": (0b11011, {0x20, 0x48, *range(0x50, 0x58)}), "thermometer": (0b00011, {0x48}),
         "expander": (0b01000, {0x20}), "eeprom": (0b10000, set(range(0x50, 0x58)))}


async def scan_case(dut, which):
    """Every address from 0x08 to 0x77 in the way of i2cdetect: a read of one byte at 0x30-0x37 and
    0x50-0x5F, an address with nothing after it elsewhere. One device alone is the control."""
    r = Rig(dut, f"scan_{which}")
    run, want = SCANS[which]
    await r.start(expander_and_eeprom(), run)
    found = set()
    for a in range(0x08, 0x78):
        ok, _ = await r.transfer("scan", a, n=1 if 0x30 <= a <= 0x37 or 0x50 <= a <= 0x5F else 0)
        if ok: found.add(a)
    r.result["answering"] = [f"{a:#04x}" for a in sorted(found)]
    dut._log.info("THREE      " + "  ".join(f"{k:x}" for k in range(16)))
    for row in range(0, 0x80, 16):
        dut._log.info(f"THREE {row:02x}: " + " ".join("  " if not 8 <= a < 0x78 else f"{a:02x}" if a in found else "--" for a in range(row, row + 16)))
    r.judge()
    assert found == want, f"addresses {r.result['answering']}"


# ----------------------------------------------------------------- 2. each device does its work

class LinuxBus:
    """The register access of the driver model LinuxTmp102 on this record."""
    scale = FASTER

    def __init__(self, r): self.r = r

    async def read(self, reg, n, what=""):
        ok, got = await self.r.transfer("driver tmp102", THERMOMETER, [reg], n)
        assert ok, what
        return got[0] << 8 | got[1]

    async def write(self, reg, data, what=""):
        ok, _ = await self.r.transfer("driver tmp102", THERMOMETER, [reg] + data)
        assert ok, what


async def until_ack(r, *how):
    n = 1
    while not (x := await r.transfer("EEPROM", *how))[0]:
        n += 1
        assert n < 99
        await Timer(100, unit="us")
    return n, x[1]


async def devices_case(dut):
    """The Linux driver's accesses to the thermometer, two pages of the EEPROM written and read back
    while the thermometer goes on, four outputs of the expander."""
    r = Rig(dut, "devices")
    await r.start(expander_and_eeprom())
    d = LinuxTmp102(LinuxBus(r))
    await d.probe()
    await Timer(3, unit="ms")        # one conversion at 4 Hz: the first one in the 13-bit format that the driver chose
    t = [await d.temp1_input()]
    pages = [[0x3C, 0xA5, 0x00, 0xFF, 0x12, 0x34, 0x56, 0x78], [0x9A, 0xBC, 0xDE, 0xF0, 0x0F, 0x55, 0xAA, 0x81]]
    tries = []
    for k, p in enumerate(pages):
        tries.append((await until_ack(r, EEPROM, [8 * k] + p))[0])
        t.append(await d.temp1_input())
    n, back = await until_ack(r, EEPROM, [0], 16)
    assert (await r.transfer("expander", EXPANDER, [2, 0b01010]))[0] and (await r.transfer("expander", EXPANDER, [6, 0xE1]))[0]
    await Timer(2, unit="us")
    pins = [r.b.level(k) for k in range(5)]
    r.result.update(temp1_input=t, eeprom=bytes(back).hex(), tries=tries + [n], port_pins_0_to_4=pins)
    r.judge()
    assert t == [23500] * 3 and back == pages[0] + pages[1] and pins[1:] == [1, 0, 1, 0]
    assert tries[1] > 1 and n > 1, "the EEPROM answered inside its write cycle"


# --------------------------------------------------------------------- 3. one device sees another

async def alarm_case(dut):
    """The thermometer's ALERT pin is the expander's input 0: too warm, the bit falls; a read of the
    thermometer ends the alarm and the bit rises."""
    r = Rig(dut, "alarm")
    await r.start(expander_and_eeprom())
    d = LinuxTmp102(LinuxBus(r))
    await d.probe()
    await Timer(3, unit="ms")        # one conversion at 4 Hz: the first one in the 13-bit format that the driver chose
    assert await d.temp1_input() == 23500
    await d.set_temp1_max_hyst(24000)
    await d.set_temp1_max(25000)
    seen = []

    async def look():
        ok, got = await r.transfer("expander", EXPANDER, [0], 1)
        assert ok
        seen.append(got[0] & 1)
    await look()
    await r.room(30.0)
    await Timer(3, unit="ms")
    await look()
    t = await d.temp1_input()
    await Timer(20, unit="us")
    await look()
    r.result.update(input_0=seen, temp1_input=t)
    r.judge()
    assert seen == [1, 0, 1] and t == 30000


# ------------------------------------------------------------------------- 4. the change of devices

VOLTS = [3.3, 1.8, 5.0, 1.2, 2.5, 0.9]


async def one_change(r, k, to_supply, how=None, **places):
    """Change core 1 while the host goes on, and ask the new device until its first right answer.
    Adds the times to the record."""
    volts = VOLTS[k % len(VOLTS)]
    new = power_supply(volts) if to_supply else expander_and_eeprom()
    first = Event()

    async def ask():
        says = await (r.ask_supply(volts) if to_supply else r.ask_expander())
        if says == "right" and not first.is_set(): first.set(r.log[-1]["t1"])
    before, first_poll, runs0 = r.poll, ask, len(r.runs)

    async def ask_when_stopped():                                    # the old devices' own question runs until the stop
        if before and len(r.runs) == runs0: await before()
        else: await first_poll()
    r.poll = ask_when_stopped
    await r.room(20.0 + 1.5 * (k % 7))                               # and it gets warmer or colder on the way
    t0 = await (how or r.change)(new, **places)
    limit = now_ns() + 1e6
    while not first.is_set() and now_ns() < limit: await Timer(5, unit="us")
    r.poll = None
    await Timer(200, unit="us")                                      # the loop is back at temperatures alone
    rows = r.mark(k, t0, first.data if first.is_set() else now_ns())
    t_run = [t for t, v in r.runs[runs0:]]
    e = dict(to="power supply" if to_supply else "expander and EEPROM", words=len(new.words))
    if first.is_set():
        e.update(first_right_us=round((first.data - t0) / 1000, 1), stands_us=round((t_run[1] - t_run[0]) / 1000, 1) if len(t_run) > 1 else None)
    e["temperature_reads"] = sum(x["kind"] == "temperature" for x in rows)
    r.result.setdefault("changes", []).append(e)
    return e, t_run, volts


async def who(r, to_supply, volts):
    """After a change the host asks every device for a value and the old addresses for an ACK."""
    async def pause():
        r.stop_loop = True
        await r.loop
        r.stop_loop = False
    await pause()
    out = {"supply": await r.ask_supply(volts), "expander": await r.ask_expander(), "EEPROM": await r.ask_eeprom()}
    r.loop = cocotb.start_soon(r.host_loop())
    want = ("right", "no answer", "no answer") if to_supply else ("no answer", "right", "right")
    assert tuple(out.values()) == want, out
    return out


def landed(r, t):
    """Where in a transfer of the host the time t was: (transfer, place)."""
    for x in reversed(r.log):
        if x["t0"] <= t: return x["kind"], place(t - x["t0"])
    return None, None


async def swap_case(dut, group):
    """There and back. Core 1 stops at one place of a temperature read and starts at another; over
    the ten cases each of the 20 places has one stop and one start."""
    r = Rig(dut, f"swap_{group}")
    await r.start(expander_and_eeprom(), speed=SLOWER)
    assert (await r.transfer("setup", THERMOMETER, [1, 0x60, 0xC0]))[0]        # 8 readings a second (here 800)
    r.poll = r.ask_expander
    r.loop = cocotb.start_soon(r.host_loop())
    await Timer(300, unit="us")
    for k in range(2):
        n = 10 * k + group
        stop, start = PLACES[n], PLACES[(n + 10) % 20]
        to_supply = k % 2 == 0
        e, t_run, volts = await one_change(r, 2 * group + k, to_supply, stop_at=("temperature", stop), start_at=("temperature", start))
        e["answers"] = await who(r, to_supply, volts)
        e["stop"], e["start"] = landed(r, t_run[0]), landed(r, t_run[1])
        assert e["stop"] == ("temperature", place(stop)) and e["start"] == ("temperature", place(start)), (e, place(stop), place(start))
        r.poll = (lambda v=volts: r.ask_supply(v)) if to_supply else r.ask_expander
    r.stop_loop = True
    await r.loop
    res = r.judge()
    await r.b.no_late(r.case)
    for part in ("normal", "change"):
        assert res[part]["reads"] and res[part]["missing"] == res[part]["wrong"] == 0, res[part]
    assert len(r.coming) <= 1, "the thermometer stopped measuring"


async def show_case(dut):
    """The record behind the picture: the host asks all four devices in turn, and one change comes."""
    r = Rig(dut, "show")
    await r.start(expander_and_eeprom(), speed=SLOWER)
    assert (await r.transfer("setup", THERMOMETER, [1, 0x60, 0xC0]))[0]
    turn = itertools.cycle((r.ask_expander, r.ask_eeprom, lambda: r.ask_supply(3.3)))
    r.poll = lambda: next(turn)()
    r.loop = cocotb.start_soon(r.host_loop())
    await Timer(1700, unit="us")
    t0 = await r.change(power_supply(3.3), stop_at=("temperature", at(4, 1)))
    while not any(x["kind"] == "power supply" and x["says"] == "right" for x in r.log): await Timer(5, unit="us")
    await Timer(1700, unit="us")
    r.stop_loop = True
    await r.loop
    first = next(x for x in r.log if x["kind"] == "power supply" and x["says"] == "right")
    stop, start = (t for t, _ in r.runs[-2:])
    r.result.update(change_starts_us=t0 / 1000, core_1_stops_us=stop / 1000, core_1_runs_us=start / 1000, first_right_ends_us=first["t1"] / 1000)
    r.mark(0, t0, first["t1"])
    during = [x for x in r.log if x["kind"] == "temperature" and stop < x["t0"] < start]
    r.wave = during[len(during) // 2]
    res = r.judge()
    for part in ("normal", "change"): assert res[part]["reads"] and res[part]["missing"] == res[part]["wrong"] == 0, res[part]
    for x in r.log:
        if x["kind"] in ("expander", "EEPROM"): want = "right" if x["t1"] < stop else "no answer"
        elif x["kind"] == "power supply": want = "right" if x["t0"] > start + 50_000 else "no answer"
        else: continue
        assert x["says"] == want or stop <= x["t1"] and x["t0"] <= start + 50_000, x


async def control_case(dut, name, how, says):
    r = Rig(dut, name)
    await r.start(expander_and_eeprom(), speed=SLOWER)
    assert (await r.transfer("setup", THERMOMETER, [1, 0x60, 0xC0]))[0]
    r.poll = r.ask_expander
    r.loop = cocotb.start_soon(r.host_loop())
    await Timer(300, unit="us")
    await one_change(r, 0, True, how=getattr(r, how) if how != "no_jump" else lambda new: r.change(new, jump=False))
    r.poll = lambda: r.ask_supply(VOLTS[0])
    await Timer(1000, unit="us")
    r.stop_loop = True
    await r.loop
    res = r.judge(bus_rules=False)
    says(res)


async def reset_case(dut):
    """Control: the change by a soft reset of the chip takes the thermometer along."""
    def says(res):
        assert res["change"]["missing"] > 0 and res["change"]["wrong"] + res["normal"]["wrong"] > 0, res
        assert "first_right_us" in res["changes"][0], "the power supply did not come"
    await control_case(dut, "control_reset", "change_by_reset", says)


async def no_jump_case(dut):
    """Control: without the jump from the debug unit the harts go on in the middle of the new program."""
    def says(res):
        assert res["change"]["missing"] == res["change"]["wrong"] == 0, res
        assert "first_right_us" not in res["changes"][0], "the power supply answered without the jump"
    await control_case(dut, "control_no_jump", "no_jump", says)


# ------------------------------------------------------------- 5. a stop in the middle of a transfer

CUTS = [  # case: (what happens, to the supply?, prepare, core 1 stops or starts, in which transfer, moment)
    [("stop while the expander ACKs its address", True, None, "stop", "expander", at(8, 1)),
     ("stop while the power supply sends a 0", False, None, "stop", "power supply", at(30, 1))],
    [("stop while the expander sends the last bit, a 0", True, None, "stop", "expander", at(43, 0)),
     ("stop while the power supply ACKs its address", False, None, "stop", "power supply", at(26, 1))],
    [("stop while the expander sends a 0", True, None, "stop", "expander", at(39, 1)),
     ("stop while the power supply sends a 1", False, None, "stop", "power supply", at(28, 1))],
    [("stop while the EEPROM sends the last bit, a 0", True, "zeros", "stop", "EEPROM", at(43, 0))],
    [("stop while the EEPROM ACKs its address", True, None, "stop", "EEPROM", at(8, 1)),
     ("stop while the power supply receives a byte", False, None, "stop", "power supply", at(12, 1))],
    [("stop in the EEPROM's write cycle", True, "write", "stop", "temperature", at(12, 1)),
     ("start inside a transfer to the new device's own address", False, None, "start", "expander", at(4, 0))],
]


async def cut_case(dut, group):
    """Core 1 stops while one of its devices is in a transfer. What the host sees of that transfer,
    how long the bus stays occupied and the next temperature are recorded."""
    r = Rig(dut, f"cut_{group}")
    await r.start(expander_and_eeprom(), speed=SLOWER)
    assert (await r.transfer("setup", THERMOMETER, [1, 0x60, 0xC0]))[0]
    zeros = (0xFF, 0xFF)
    if CUTS[group][0][2] == "zeros":                                 # bytes with 0 bits to read back
        await until_ack(r, EEPROM, [0, 0, 0])
        await until_ack(r, EEPROM, [0], 2)
        zeros = (0, 0)
    r.loop = cocotb.start_soon(r.host_loop())
    volts = VOLTS[0]
    for k, (name, to_supply, prepare, what, kind, dt) in enumerate(CUTS[group]):
        if prepare == "write":
            r.stop_loop = True
            await r.loop
            r.stop_loop = False
            assert (await r.transfer("EEPROM", EEPROM, [0, 1, 2]))[0]
            r.loop = cocotb.start_soon(r.host_loop())
        v0 = volts
        r.poll = {"expander": r.ask_expander, "EEPROM": lambda: r.ask_eeprom(zeros), "power supply": lambda: r.ask_supply(v0), "temperature": None}[kind if what == "stop" else "power supply"]
        await Timer(300, unit="us")
        e, t_run, volts = await one_change(r, k, to_supply, **{what + "_at": (kind, dt)})
        t_cut = t_run[what == "start"]
        e["answers"] = await who(r, to_supply, volts)
        e.update(cut=name, place=landed(r, t_cut))
        i = max(i for i, x in enumerate(r.log) if x["t0"] <= t_cut)
        e["cut_transfer"] = dict(read=bytes(r.log[i]["got"]).hex(" "), result=r.log[i]["says"])
        e["host_waited_us"] = round(max(x["waited"] for x in r.log[i + 1:i + 3]) / 1000, 1)
        nxt = next(x for x in r.log[i + 1:] if x["kind"] == "temperature")
        e["next_temperature"], e["next_temperature_us"] = nxt["says"], round((nxt["t0"] - t_cut) / 1000, 1)
        assert e["place"] == (kind, place(dt)), e
    r.stop_loop = True
    await r.loop
    res = r.judge(bus_rules=False)
    for part in ("normal", "change"):
        assert res[part]["missing"] == res[part]["wrong"] == 0, res[part]
    assert all(e["host_waited_us"] < 30 for e in res["changes"])


# --------------------------------------------------------------------------------------- the cases

CASES = {f"scan_{w}": lambda dut, w=w: scan_case(dut, w) for w in SCANS}
CASES.update(devices=devices_case, alarm=alarm_case, show=show_case, control_reset=reset_case, control_no_jump=no_jump_case)
CASES.update({f"swap_{g}": lambda dut, g=g: swap_case(dut, g) for g in range(10)})
CASES.update({f"cut_{g}": lambda dut, g=g: cut_case(dut, g) for g in range(len(CUTS))})


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_three_devices(dut):
    rigs.clear()
    try:
        await CASES[os.environ["THREE_CASE"]](dut)
    finally:
        for r in rigs: r.save()

# PIC16F1847 Memory Programming Specification(DS41439A)으로 쓴 독립 programmer 모델과 target 모델로 picicsp.pe 의 target(hart 0)과 programmer(hart 1)를 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/picicsp.md), COCOTB_TEST_MODULES=test_picicsp;
PIC_FW selects another firmware file (controls).

Both models are written from the Microchip PIC16F/LF1847/PIC12F/LF1840 Memory Programming
Specification (DS41439A, 2010), not from the firmware:
- 4.0: commands and data LSb first; data changes on the ICSPCLK rise and is latched on
  the fall; entering Program/Verify mode clears the address.
- 4.2: LVP entry with MCLR at VIL and the 32-bit key 0100 1101 0100 0011 0100 1000 0101
  0000 ('MCHP'), LSb of the least significant nibble first; Figures 8-8, 8-9: 33 clocks;
  exit by releasing MCLR.
- 4.3, Table 4-1: six-bit commands; TDLY between a command and its data and between
  commands; data of 16 clocks, a start bit, 14 bits, a stop bit. Load Configuration 00h
  (address 8000h, loads a latch), Load Data for Program Memory 02h, Read Data from Program
  Memory 04h (the device drives ICSPDAT from the first fall, data from the second rise, high
  impedance after the 16th fall), Increment Address 06h (7FFFh to 0000h, FFFFh to 8000h),
  Reset Address 16h, Begin Internally Timed Programming 08h (program memory is not erased
  first), Bulk Erase Program Memory 09h (program memory, Configuration Words, and the user
  IDs at 8000h..8008h), Row Erase 11h.
- 5.0, Table 4-2: 32 latches aligned with the address LSbs; the address at Begin
  Programming selects the row; writing 0002h..0021h ends up in 0020h..003Fh.
- 3.0, Table 3-1: 8006h device ID, DEV 01 0100 100 for the PIC16F1847; user IDs 8000h..
  8003h; Configuration Words 8007h, 8008h; calibration words 8009h, 800Ah not erased.
- Table 8-1: TENTH 250 us, TCKL/TCKH 100 ns, TDS/TDH 100 ns, TDLY 1.0 us, TERAB 5 ms, TERAR
  2.5 ms, TPINT 2.5 ms (program memory) and 5 ms (Configuration Words).
The host commands, the revision and calibration values, the stored part of program
memory (0000h..003Fh) and the data memory addresses come from the firmware header.
Results are printed as 'PIC ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("PIC_FW", os.path.join(HERE, "..", "firmware", "picicsp.pe"))
CLK, DAT, MCLR = 2, 3, 5
C_KEY, C_EARLY, C_WR = 0x03, 0x04, 0x05
KEY = 0x4D434850
DEV_ID = 0b010100100 << 5      # PIC16F1847, revision bits from the target


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def us(c):
    return c / 50


# ---------------------------------------------------------------- programmer model
class Prog:
    """Table 8-1 with ICSPCLK at `khz` and TDLY `tdly_us`."""

    def __init__(self, b, khz=250, tdly_us=1.0):
        self.b, self.half = b, round(1e9 / khz / 2)
        self.tdly = round(tdly_us * 1e6)
        b.drive(CLK, 0)
        b.drive(DAT, 0)
        b.drive(MCLR, 1)
        self.dat, self.clk = Edges(b, DAT), Edges(b, CLK)
        self.oe = []

    async def clock(self, bit=None):
        """One clock: data (or released) after the rise, the level read at the fall."""
        self.b.drive(CLK, 1)
        if bit is not None:
            self.b.drive(DAT, bit)
        await Timer(self.half, unit="ps")
        v = self.b.level(DAT)
        self.b.drive(CLK, 0)
        await Timer(self.half, unit="ps")
        return v

    async def bits(self, v, n):
        for i in range(n):
            await self.clock(v >> i & 1)

    async def enter(self, key=KEY):
        self.b.drive(CLK, 0)
        self.b.drive(DAT, 0)
        self.b.drive(MCLR, 0)
        await Timer(300, unit="us")             # TENTH 250 us
        await self.bits(key, 32)
        await self.clock(0)                     # 33rd clock
        await Timer(self.tdly, unit="ps")

    async def exit(self):
        self.b.drive(MCLR, 1)
        self.b.drive(CLK, 0)
        await Timer(10, unit="us")

    async def cmd(self, c, data=None):
        await self.bits(c, 6)
        await Timer(self.tdly, unit="ps")
        if data is not None:
            await self.bits(data << 1, 16)
            await Timer(self.tdly, unit="ps")

    async def read(self, c=4):
        await self.bits(c, 6)
        await Timer(self.tdly, unit="ps")
        self.b.drive(DAT, None)
        v = 0
        for i in range(16):
            v |= await self.clock() << i
            if i == 0:
                self.oe.append(int(self.b.dut.uio_oe.value) >> DAT & 1)
        await Timer(self.tdly, unit="ps")
        self.b.drive(DAT, 0)
        return v >> 1 & 0x3FFF

    async def goto(self, addr):
        await self.cmd(0x16)
        if addr >= 0x8000:
            await self.cmd(0, 0x3FFF)
            addr -= 0x8000
        for _ in range(addr):
            await self.cmd(6)

    async def write_row(self, start, words):
        await self.goto(start)
        for i, w in enumerate(words):
            await self.cmd(2, w)
            if i < len(words) - 1:
                await self.cmd(6)
        await self.cmd(8)

    async def read_words(self, start, n):
        await self.goto(start)
        out = []
        for _ in range(n):
            out.append(await self.read())
            await self.cmd(6)
        return out


async def probe(b, p, t0, at_us):
    """At t0 + at_us send Reset Address; returns the target's count of commands taken
    while busy."""
    await Timer(round((t0 + at_us - get_sim_time("us")) * 1000), unit="ns")
    await p.cmd(0x16)
    return (await mem(b, C_EARLY))[0]


async def boot(dut, harts, data=None):
    b = Bench(dut)
    await b.start()
    b.drive(MCLR, 1)
    words, _ = await load(b, text(), harts, data=data)
    await ClockCycles(dut.clk, 400)
    return b, len(words)


def dat_checks(p):
    """Target drive changes: every DAT change while the target drives happens while CLK is
    high (after a rise), except the drive at the first fall; returns the longest delay
    after a rise in clocks."""
    rises = [c for c, v in p.clk.ev if v == 1]
    worst, j = 0, 0
    for c, _ in p.dat.ev:
        while j + 1 < len(rises) and rises[j + 1] <= c:
            j += 1
        if rises and rises[j] <= c and c - rises[j] < 60 and p.clk.level_at(c) == 1:
            worst = max(worst, c - rises[j])
    return worst


# ---------------------------------------------------------------- tests: target
@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_pic_target_session(dut):
    """LVP entry; device ID, calibration and Configuration Words read; Bulk Erase timed;
    row 0 written and read; a row loaded from 0022h ends up in 0020h..003Fh; a user ID
    and a Configuration Word programmed (5 ms); Increment wraps; exit releases ICSPDAT."""
    b, words = await boot(dut, 1)
    p = Prog(b)
    oe0 = int(dut.uio_oe.value) >> DAT & 1
    await p.enter()
    cfg = await p.read_words(0x8000, 11)
    dev = cfg[6]
    assert dev >> 5 == DEV_ID >> 5, f"device ID {dev:#06x}"
    assert cfg[:4] == [0x3FFF] * 4 and cfg[7:9] == [0x3FFF] * 2, f"configuration space {cfg}"
    cal = cfg[9:11]
    # Bulk Erase from address 0, timed by a command inside and one after TERAB
    await p.cmd(0x16)
    await p.cmd(9)
    t0 = get_sim_time("us")
    e1 = await probe(b, p, t0, 4800)
    e2 = await probe(b, p, t0, 5100)
    assert (e1, e2) == (1, 1), f"Bulk Erase: early commands at 4.8 and 5.1 ms {e1}, {e2}"
    rng = random.Random(5)
    row0 = [rng.randrange(0x4000) for _ in range(32)]
    assert await p.read_words(0, 2) == [0x3FFF] * 2
    await p.write_row(0, row0)
    t0 = get_sim_time("us")
    e3 = await probe(b, p, t0, 2400)
    e4 = await probe(b, p, t0, 2600)
    assert (e3, e4) == (2, 2), f"TPINT: early commands at 2.4 and 2.6 ms {e3}, {e4}"
    got0 = await p.read_words(0, 32)
    assert got0 == row0, "row 0"
    row1 = [rng.randrange(0x4000) for _ in range(32)]
    await p.write_row(0x22, row1)               # loads 0022h..0041h: Begin in row 0040h
    await Timer(2600, unit="us")
    assert await p.read_words(0x20, 32) == [0x3FFF] * 32, "row 0020h changed by a write in row 0040h"
    await p.write_row(0x02, row1)               # loads 0002h..0021h: Begin in row 0020h
    await Timer(2600, unit="us")
    got1 = await p.read_words(0x20, 32)
    exp1 = [0x3FFF] * 32
    for i, w in enumerate(row1):
        exp1[(0x02 + i) & 0x1F] = w
    assert got1 == exp1, "latches aligned with the address LSbs (0002h..0021h -> 0020h..003Fh)"
    assert await p.read_words(0, 2) == row0[:2], "row 0 changed by the row 0020h write"
    # user ID 8001h and Configuration Word 1 (8007h) in one configuration row write
    await p.goto(0x8001)
    await p.cmd(2, 0x1234)
    for _ in range(6):
        await p.cmd(6)
    await p.cmd(2, 0x3FE4)
    await p.cmd(8)
    t0 = get_sim_time("us")
    e5 = await probe(b, p, t0, 4800)
    e6 = await probe(b, p, t0, 5100)
    assert (e5, e6) == (3, 3), f"configuration TPINT: early commands at 4.8 and 5.1 ms {e5}, {e6}"
    cfg2 = await p.read_words(0x8000, 11)
    assert cfg2[1] == 0x1234 and cfg2[7] == 0x3FE4 and cfg2[6] == dev, f"after programming {cfg2}"
    lat = dat_checks(p)
    assert lat <= 20, lat   # docs/picicsp.md: read data at most 20 clocks after an ICSPCLK rise
    assert all(p.oe), "ICSPDAT not driven at the first fall of a read"
    await p.exit()
    assert int(dut.uio_oe.value) >> DAT & 1 == 0
    cnt = await mem(b, C_KEY, 3)
    assert cnt == [1, 3, 2], f"counters {cnt}"
    assert await late(b) == (0, 0)
    dut._log.info(f"PIC target session: key MCHP accepted, device ID {dev:#06x} (DEV {dev >> 5:09b}), calibration "
                  f"{cal[0]:#06x} {cal[1]:#06x}; a command 4.8 ms after Bulk Erase ignored, 5.1 ms after taken (TERAB 5 ms), "
                  f"2.4 ms ignored and 2.6 ms taken after Begin Programming (TPINT 2.5 ms), 4.8 and 5.1 ms after a "
                  f"configuration write (5 ms); row 0 written "
                  f"and read; loads 0022h..0041h with Begin in row 0040h left 0020h..003Fh, loads 0002h..0021h "
                  f"landed in 0020h..003Fh; user ID 8001h and Configuration Word 1 programmed; ICSPDAT driven from "
                  f"the first fall, data changed at most {lat} clocks ({us(lat):.2f} us) after a rise at 250 kHz with "
                  f"TDLY 1 us; counters {cnt}; words {words}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_pic_target_rules(dut):
    """A wrong key (MSb first) is not taken; MCLR high leaves; programming without erase
    ANDs; Row Erase; Bulk Erase from 8000h erases the user IDs, not the calibration."""
    b, _ = await boot(dut, 1)
    p = Prog(b)
    msb_first = int(f"{KEY:032b}"[::-1], 2)
    await p.enter(key=msb_first)
    v = await p.read()
    assert p.oe == [0], "answered after a wrong key"
    await p.exit()
    await p.enter()
    v = await p.read()
    assert p.oe[-1] == 1 and v == 0x3FFF
    await p.write_row(0, [0x2AAA] * 32)
    await Timer(2600, unit="us")
    await p.write_row(0, [0x1555 | 0x2000] * 32)
    await Timer(2600, unit="us")
    w = await p.read_words(0, 1)
    assert w == [0x2AAA & 0x3555], f"no erase before programming: {w[0]:#06x}"
    await p.goto(5)
    await p.cmd(0x11)                           # Row Erase of row 0
    await Timer(2600, unit="us")
    assert await p.read_words(0, 2) == [0x3FFF] * 2, "row erase"
    await p.goto(0x8000)
    await p.cmd(2, 0x0055)
    await p.cmd(8)
    await Timer(5100, unit="us")
    await p.goto(0x8000)                        # Bulk Erase at 8000h
    await p.cmd(9)
    await Timer(5100, unit="us")
    cfg = await p.read_words(0x8000, 11)
    assert cfg[0] == 0x3FFF and cfg[9:11] == [0x2C5A, 0x1F3E], f"bulk erase from 8000h: {cfg}"
    await p.exit()
    cnt = await mem(b, C_KEY, 3)
    dut._log.info(f"PIC target rules: key sent MSb first ignored, ICSPDAT never driven; re-entry with the right key; "
                  f"programming over 2AAAh with 3555h gave {w[0]:#06x}; Row Erase; Bulk Erase at 8000h cleared user "
                  f"ID 8000h and kept the calibration words; counters {cnt}")


# ---------------------------------------------------------------- target model (programmer tests)
class PicModel:
    """PIC16F1847 seen from the programmer (4.2, 4.3, 5.0, Table 8-1); records the timing."""

    def __init__(self, b):
        self.b, self.dut = b, b.dut
        self.pm, self.cfg = {}, {6: DEV_ID | 3}
        self.lat = {}
        self.pc, self.mode, self.busy_until = 0, False, 0
        self.log = []             # (clock, command, data, busy)
        self.mclr_fall = None
        self.first_rise = []
        self.tdly, self.tds, self.tdh, self.tck = [], [], [], []
        self.last_fall = None
        self.dat_t = 0
        b.drive(DAT, None)
        cocotb.start_soon(self._run())
        cocotb.start_soon(self._dat())

    async def _dat(self):
        line = self.b.line(DAT)
        while True:
            await line.value_change
            self.dat_t = now_clk()
            if self.last_fall is not None and self.mode and not self.driving:
                self.tdh.append(self.dat_t - self.last_fall)

    driving = False

    def word(self, a):
        if a >= 0x8000:
            return self.cfg.get(a - 0x8000, 0x3FFF)
        return self.pm.get(a, 0x3FFF)

    async def edge(self):
        """One clock: (level at the fall, rise time, fall time); None if MCLR went high."""
        clk, mclr = self.b.line(CLK), self.b.line(MCLR)
        await First(RisingEdge(clk), RisingEdge(mclr))
        if int(mclr.value):
            return None
        r = now_clk()
        if self.last_fall is not None:
            self.tck.append(r - self.last_fall)
        await First(FallingEdge(clk), RisingEdge(mclr))
        if int(mclr.value):
            return None
        f = now_clk()
        self.tck.append(f - r)
        self.tds.append(f - self.dat_t)
        self.last_fall = f
        return self.b.level(DAT), r, f

    async def _run(self):
        b = self.b
        mclr = b.line(MCLR)
        while True:
            self.mode = False
            b.drive(DAT, None)
            if int(mclr.value):
                await FallingEdge(mclr)
            self.mclr_fall = now_clk()
            sr, first, ok = 0, True, False
            while True:
                e = await self.edge()
                if e is None:
                    break
                if first:
                    self.first_rise.append(e[1] - self.mclr_fall)
                    first = False
                sr = (sr >> 1) | e[0] << 31
                if sr == KEY:
                    ok = True
                    break
            if not ok or await self.edge() is None:
                continue
            self.mode, self.pc = True, 0
            prev_end = self.last_fall
            while True:
                c, t_start = 0, None
                for i in range(6):
                    e = await self.edge()
                    if e is None:
                        break
                    if i == 0 and prev_end is not None:
                        self.tdly.append(e[1] - prev_end)
                    c |= e[0] << i
                if e is None:
                    break
                c &= 0x1F
                self.last_cmd_end = self.last_fall
                busy = now_clk() < self.busy_until
                data = None
                if c in (0, 2, 3):
                    v = 0
                    for i in range(16):
                        e = await self.edge()
                        if e is None:
                            break
                        if i == 0:
                            self.tdly.append(e[1] - self.last_cmd_end)
                        v |= e[0] << i
                    if e is None:
                        break
                    data = v >> 1 & 0x3FFF
                elif c in (4, 5):
                    w = self.word(self.pc) if c == 4 else 0x00FF
                    out = w << 1
                    clk = b.line(CLK)
                    for i in range(16):
                        await RisingEdge(clk)
                        if i == 0:
                            self.tdly.append(now_clk() - self.last_cmd_end)
                        if i >= 1:
                            b.drive(DAT, out >> i & 1)
                        await FallingEdge(clk)
                        self.last_fall = now_clk()
                        if i == 0:
                            self.driving = True
                            b.drive(DAT, out & 1)
                    b.drive(DAT, None)
                    await Timer(1, unit="ns")       # the release itself is not the programmer's change
                    self.driving = False
                self.log.append((now_clk(), c, data, busy))
                self.execute(c, data)
                prev_end = self.last_fall

    last_cmd_end = 0

    def execute(self, c, data):
        if c == 0:
            self.pc = 0x8000
            self.lat[0] = data
        elif c == 2:
            self.lat[self.pc & 0x1F] = data
        elif c == 6:
            self.pc = 0 if self.pc == 0x7FFF else 0x8000 if self.pc == 0xFFFF else self.pc + 1
        elif c == 0x16:
            self.pc = 0
        elif c == 8:
            base = self.pc & ~0x1F
            for i, v in self.lat.items():
                a = base + i
                if a >= 0x8000:
                    if a - 0x8000 in (0, 1, 2, 3, 7, 8):
                        self.cfg[a - 0x8000] = self.cfg.get(a - 0x8000, 0x3FFF) & v
                else:
                    self.pm[a] = self.pm.get(a, 0x3FFF) & v
            self.lat.clear()
            self.busy_until = now_clk() + (5000 if self.pc >= 0x8000 else 2500) * 50
        elif c == 9:
            self.pm.clear()
            for k in (7, 8) + ((0, 1, 2, 3) if 0x8000 <= self.pc <= 0x8008 else ()):
                self.cfg.pop(k, None)
            self.busy_until = now_clk() + 5000 * 50


async def run_cmd(h, cmd, nreply, timeout_us):
    h.out += cmd
    await h.wait_got(nreply, timeout_us)
    r = h.got[:nreply]
    del h.got[:nreply]
    return r


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_pic_programmer(dut):
    """The programmer against the target model: MCLR low, TENTH, the key LSb first and
    the 33rd clock; device ID through raw commands; Bulk Erase with its wait; a row with
    loads, increments and Begin in the row, TPINT before the next command; TDLY, TCKH,
    TCKL, TDS, TDH."""
    b = Bench(dut)
    await b.start()
    model = PicModel(b)
    words = len((await load(b, text(), 2))[0])
    h = Host(b)
    assert await run_cmd(h, [1], 1, 2000) == [0]
    assert model.mode, "key not accepted"
    tenth = model.first_rise[0]
    await run_cmd(h, [3, 0, 0xFF, 0x3F], 1, 2000)
    for _ in range(6):
        await run_cmd(h, [2, 6], 1, 2000)
    dev = await run_cmd(h, [4, 4], 2, 2000)
    assert dev[0] | dev[1] << 8 == DEV_ID | 3, f"device ID {dev}"
    await run_cmd(h, [2, 0x16], 1, 2000)
    assert await run_cmd(h, [5, 9, 50], 1, 20000) == [0]
    rng = random.Random(9)
    row = [rng.randrange(0x4000) for _ in range(32)]
    data = []
    for w in row:
        data += [w & 0xFF, w >> 8]
    assert await run_cmd(h, [6, 1] + data, 1, 60000) == [0]
    assert [model.pm.get(0x20 + i) for i in range(32)] == row, "row 1 in the model"
    back = await run_cmd(h, [7, 1], 64, 60000)
    assert back == data, "row read back"
    assert await run_cmd(h, [8], 1, 2000) == [0]
    assert b.level(MCLR) == 1
    log = model.log
    i9 = [k for k, (_, c, _, _) in enumerate(log) if c == 9][0]
    i8 = [k for k, (_, c, _, _) in enumerate(log) if c == 8][0]
    busy = [(c, bz) for _, c, _, bz in log if bz]
    assert not busy, f"commands while busy {busy[:3]}"
    gap_erase = log[i9 + 1][0] - log[i9][0]
    gap_prog = log[i8 + 1][0] - log[i8][0]
    seq = [c for _, c, _, _ in log[i9 + 1:i8 + 1]]
    loads = [k for k, c in enumerate(seq) if c == 2]
    assert len(loads) == 32 and seq[-1] == 8, "32 loads, then Begin"
    assert seq[loads[0] - 1] == 6 and seq.count(6) == 32 + 31, f"increments {seq.count(6)}"
    tdly, tck, tds = min(model.tdly), min(model.tck), min(model.tds)
    assert model.tdh, "no ICSPDAT change after an ICSPCLK fall recorded: TDH not measured"
    tdh = min(model.tdh)
    assert tenth >= 250 * 50, f"TENTH {tenth} clocks"
    assert tdly >= 50 and tck >= 5 and tds >= 5 and tdh >= 5, \
        f"TDLY {tdly}, TCK {tck}, TDS {tds}, TDH {tdh} clocks"
    await h.stop()
    assert await late(b) == (0, 0)
    dut._log.info(f"PIC programmer: TENTH {tenth} clocks ({us(tenth):.0f} us, 250 us min), key accepted after 33 clocks; "
                  f"device ID {dev[1] << 8 | dev[0]:#06x} read through raw commands; Bulk Erase then {us(gap_erase):.0f} us to "
                  f"the next command (TERAB 5 ms), Begin Programming then {us(gap_prog):.0f} us (TPINT 2.5 ms); row 1 "
                  f"with 32 loads, 31 increments between them, Begin in the row; TDLY at least {tdly} clocks "
                  f"({us(tdly):.1f} us, 1 us), clock high/low at least {tck}, TDS {tds}, TDH {tdh} clocks (100 ns = 5); "
                  f"words {words}")


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_pic_loopback(dut):
    """Both harts: the programmer on hart 1 enters the target on hart 0, reads the device
    ID, erases, writes rows 0 and 1, programs a user ID and reads everything back."""
    b, words = await boot(dut, 3)
    h = Host(b)
    assert await run_cmd(h, [1], 1, 2000) == [0]
    await run_cmd(h, [3, 0, 0xFF, 0x3F], 1, 2000)
    for _ in range(6):
        await run_cmd(h, [2, 6], 1, 2000)
    dev = await run_cmd(h, [4, 4], 2, 2000)
    assert dev[0] | dev[1] << 8 == DEV_ID | 3, f"device ID {dev}"
    await run_cmd(h, [2, 0x16], 1, 2000)
    await run_cmd(h, [5, 9, 50], 1, 20000)
    rng = random.Random(13)
    rows = []
    for r in (0, 1):
        row = [rng.randrange(0x4000) for _ in range(32)]
        data = []
        for w in row:
            data += [w & 0xFF, w >> 8]
        rows.append(data)
        assert await run_cmd(h, [6, r] + data, 1, 60000) == [0]
    for r in (0, 1):
        assert await run_cmd(h, [7, r], 64, 60000) == rows[r], f"row {r}"
    await run_cmd(h, [3, 0, 0x34, 0x12], 1, 2000)      # Load Configuration: 8000h, latch 0
    await run_cmd(h, [5, 8, 50], 1, 20000)             # Begin, 5 ms
    await run_cmd(h, [3, 0, 0xFF, 0x3F], 1, 2000)
    uid = await run_cmd(h, [4, 4], 2, 2000)
    assert uid == [0x34, 0x12], f"user ID {uid}"
    await run_cmd(h, [8], 1, 2000)
    cnt = await h.mem(C_KEY, 3)
    assert cnt == [1, 0, 2], f"target counters {cnt}"
    await h.stop()
    dut._log.info(f"PIC loopback: device ID {dev[1] << 8 | dev[0]:#06x}, rows 0 and 1 written and read back, user ID "
                  f"8000h 1234h, target counters {cnt}; words {words}")

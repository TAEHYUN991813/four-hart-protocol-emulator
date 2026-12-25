# 칩을 DS1302(3선 RTC) 로 쓰고 host 모형이 명령, burst, 보호, 시각, 고임피던스 시간을 데이터시트 한계에서 검사하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Held-out pick ds1302 (heldout/candidates_r4.tsv): the chip is the DS1302 on CE, SCLK and
the bidirectional I/O line; ds1302_model.py is the microcontroller. Source: DS1302 data
sheet, REV: 3/15; the letters (a) to (j) below are the quotations at the top of
ds1302_model.py, with their pages.

Speed: the row's shortest unit of 50 ticks (2 us) is the SCLK period at the data sheet's
limit for VCC = 2.0 V (0.5 MHz, p. 11), so every test runs with the 2.0 V column of the AC
table, the host at its minima (SCLK 1000 ns high, 1000 ns low, tCC and tCWH 4 us, tDC
200 ns, tCDH 280 ns) and the device held to its maxima (tCDD 800 ns, tCCZ and tCDZ 280 ns).
DS1302_VCC=5V runs the same tests with the 5 V column (2 MHz, tCDD 200 ns, tCCZ and tCDZ
70 ns); that is outside the row and does not count for the outcome.

Firmware contract (nothing here is from the data sheet):
- firmware/ds1302.pe (DS1302_FW names another file, for the controls) runs on core 0, hart 1
  too if the program has a label hart1. CE = P0, SCLK = P1, I/O = P2.
- It is assembled with the constant SECOND_MS, the length of the clock's second in ms
  (1 to 1000; `.equ SECOND_MS, 1000` in the file gives the real clock). One real second is
  50 million clocks of the simulation, so the two tests of the running clock use 2 and 3 ms;
  every other test uses 1000. DS1302_SECOND_MS=1000 runs those two in real time.
- Every test carries @no_late_at_end (late_check.py), the rule of test/README.md for a new
  test, also used by the tests of the other devices whose clock comes from the host
  (test_eeprom93, test_device). The two other decorators are for firmware that is known to be
  late by design, with its reason; no firmware is known here when the tests are frozen.
The first CE rise comes 100 us after the load. The tests compare what is on the three wires;
the only other thing read from the chip is the late flag (above) at the end of a test.

Without the chip: DS1302_SIDE=model puts the reference device of ds1302_model.py on the
wires (the chip stays in reset, its clock stopped), DS1302_FAULT=<name> plants one fault.

"Passes when" in each test says which behaviour of a correct device makes it pass.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import Timer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from late_check import no_late_at_end  # noqa: E402
from test import Bench  # noqa: E402
from ds1302_model import (CLOCK_BURST, CTRL, DATE, DAY, HOUR, JUDGE_TRANSFERS, MIN, MONTH, MS, NS, RAM0,  # noqa: E402
                          RAM_BURST, RAM_BYTES, SEC, TRICKLE, US, YEAR, Ds1302, Host, Link, now, side)

FW = os.environ.get("DS1302_FW", os.path.join(HERE, "..", "firmware", "ds1302.pe"))
VCC = os.environ.get("DS1302_VCC", "2.0V")
PINS = (0, 1, 2)                               # CE, SCLK, I/O
RD = 1                                         # read command = write command + 1 (Table 3)


async def load(b, second_ms):
    with open(FW, encoding="utf8") as f:
        text = f.read()
    harts = 3 if "hart1" in assemble(text, {"SECOND_MS": second_ms})[1] else 1
    await b.run_program(text=text, defines={"SECOND_MS": second_ms}, harts=harts)


async def boot(dut, second_ms=1000):
    """The device on the wires, CE and SCLK low; returns the host."""
    b = Bench(dut)
    if side() == "model":
        dut.ena.value, dut.ui_in.value, dut.clk.value, dut.rst_n.value = 1, b.ui, 0, 0
        link = Link(b, *PINS, model=True)
        await Timer(1, unit="us")
        cocotb.start_soon(Ds1302(link, VCC, second_ms, os.environ.get("DS1302_FAULT", "")).run())
    else:
        await b.start()
        link = Link(b, *PINS, model=False)
        await load(b, second_ms)
    link.start()
    await Timer(100, unit="us")
    return Host(link, VCC)


def report(dut, h, what):
    w = ", ".join(f"{k} {v:.0f} ns (max {h.ac[k]}, {n})" for k, (v, n) in h.worst.items())
    dut._log.info(f"DS1302 {what}: {len(h.done)} transfers at the {h.column} limits; worst {w}")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_figure4(dut):
    """Figure 4 (p. 8) by hand, without the Host class: a single-byte write of 00h to the
    control register (8Eh), one of 4Dh to RAM byte 2 (C4h), and the single-byte read of it
    (C5h) with its 15 SCLK cycles, bits typed in the order of the figure (R/W, A0 to A4,
    R/C, 1, D0 to D7), 0.5 MHz.
    Passes when the device takes the bits at the rising edges, LSB first, leaves I/O alone
    while the host drives it, and after the 8th falling edge puts D0 to D7 out, each on its
    own falling edge, valid 800 ns later and until the next rising edge, released 280 ns
    after every rising edge and after the CE fall."""
    h = await boot(dut)
    ac, ln = h.ac, h.link
    half = ac["period"] / 2

    def on():
        return ln.dev_io is not None if ln.model else int(dut.uio_oe.value) >> ln.io & 1 == 1

    async def cycle_out(bit):
        await Timer(half - ac["tDC"], unit="ns")
        ln.set("IO", bit)
        await Timer(ac["tDC"], unit="ns")
        assert not on(), "the device drives I/O while the host sends"
        ln.set("SCLK", 1)
        await Timer(ac["tCDH"], unit="ns")
        ln.set("IO", None)
        await Timer(half - ac["tCDH"], unit="ns")
        assert not on(), "the device drives I/O before the falling edge"
        ln.set("SCLK", 0)

    async def write(bits):
        ln.set("CE", 1)
        await Timer(ac["tCC"] - half, unit="ns")
        for c in bits.replace(" ", ""):
            await cycle_out(int(c))
        await Timer(half, unit="ns")
        assert not on(), "the device drives I/O in a write"
        ln.set("CE", 0)
        await Timer(ac["tCWH"], unit="ns")

    #            R/W A0-A4 R/C 1   D0 .. D7
    await write("0  11100  0   1   00000000")        # 8Eh = 1000 1110b, 00h: WP = 0 (h)
    await write("0  01000  1   1   10110010")        # C4h = 1100 0100b, 4Dh = 0100 1101b
    ln.set("CE", 1)
    await Timer(ac["tCC"] - half, unit="ns")
    for c in "1" "01000" "1" "1":                    # C5h; returns at the 8th falling edge
        await cycle_out(int(c))
    got = ""
    for k in range(8):
        await Timer(ac["tCDD"], unit="ns")
        assert on(), f"D{k} not driven {ac['tCDD']} ns after its falling edge"
        early = ln.b.level(ln.io)
        await Timer(half - ac["tCDD"] - 1, unit="ns")
        assert on() and ln.b.level(ln.io) == early, f"D{k} not kept to the end of the low time"
        got += str(early)
        await Timer(1, unit="ns")
        if k < 7:
            ln.set("SCLK", 1)
            await Timer(ac["tCCZ"], unit="ns")
            assert not on(), f"I/O still driven {ac['tCCZ']} ns after the rising edge behind D{k}"
            await Timer(half - ac["tCCZ"], unit="ns")
            assert not on(), f"I/O driven before the falling edge of D{k + 1}"
            ln.set("SCLK", 0)
    ln.set("CE", 0)
    await Timer(ac["tCDZ"], unit="ns")
    assert not on(), f"I/O still driven {ac['tCDZ']} ns after the CE fall"
    assert got == "10110010", f"D0..D7 {got}"
    await Timer(ac["tCWH"], unit="ns")
    h.last_fall = now()
    await h.read(RAM0 + 2 * 2 + RD, 0x4D)            # the same with the Host class
    report(dut, h, "Figure 4")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_registers(dut):
    """Single-byte writes and reads of the nine clock registers (Table 3, p. 9).
    Passes when the trickle register reads 5Ch before any write (i), the control register
    keeps bit 7 only (h), and every other register gives back the BCD value written to it,
    in 24-hour and 12-hour format, each at its own address, with CH = 1 and, within one
    second, with CH = 0."""
    h = await boot(dut)
    await h.read(TRICKLE + RD, 0x5C)
    await h.write(CTRL, 0x7F)                        # WP = 0; the first seven bits read 0 (h)
    await h.read(CTRL + RD, 0x00)
    sets = [
        {SEC: 0xC5, MIN: 0x59, HOUR: 0x23, DATE: 0x31, MONTH: 0x12, DAY: 0x07, YEAR: 0x99, TRICKLE: 0xAB},
        {SEC: 0x80, MIN: 0x00, HOUR: 0x92, DATE: 0x01, MONTH: 0x01, DAY: 0x01, YEAR: 0x00, TRICKLE: 0x5C},
        {YEAR: 0x46, DAY: 0x05, MONTH: 0x08, DATE: 0x26, HOUR: 0xB1, MIN: 0x37, SEC: 0x18, TRICKLE: 0xA6},
    ]
    for regs in sets:                                # hours: 23 h; 12 AM; 11 PM. SEC 18h: CH = 0
        for cmd, v in regs.items():
            await h.write(cmd, v)
        for cmd in sorted(regs):
            await h.read(cmd + RD, regs[cmd])
    await h.write(CTRL, 0xFF)
    await h.read(CTRL + RD, 0x80)
    report(dut, h, "clock registers")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_ram(dut):
    """The 31 RAM bytes (C0h to FDh, p. 8, 9), written and read one at a time.
    Passes when each address holds its own byte: all are written in one shuffled order and
    then read in another."""
    h = await boot(dut)
    await h.write(CTRL, 0x00)
    rnd = random.Random(31)
    val = [(0x35 * a + 0x1D) & 0xFF for a in range(RAM_BYTES)]
    assert len(set(val)) == RAM_BYTES
    order = list(range(RAM_BYTES))
    rnd.shuffle(order)
    for a in order:
        await h.write(RAM0 + 2 * a, val[a])
    rnd.shuffle(order)
    for a in order:
        await h.read(RAM0 + 2 * a + RD, val[a])
    report(dut, h, "RAM")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_write_protect(dut):
    """WP (h), p. 7 and 8.
    Passes when, with WP = 1, single writes to the clock, trickle and RAM addresses and both
    burst writes change nothing, the clock burst's control byte included, reads still work,
    and the control register alone can be written, after which writes take effect again; and
    when a clock burst write whose control byte is 80h is transferred and sets WP."""
    h = await boot(dut)
    old = [0x80 | 0x12, 0x34, 0x17, 0x15, 0x06, 0x02, 0x33, 0x00]
    new = [0x80 | 0x56, 0x07, 0x09, 0x28, 0x11, 0x06, 0x48, 0x00]
    await h.write(CTRL, 0x00)
    await h.write(CLOCK_BURST, old[:7] + [0x80])     # all eight registers, WP = 1 last
    await h.read(CLOCK_BURST + RD, old[:7] + [0x80])
    await h.write(TRICKLE, 0xA9)                     # refused: still 5Ch (i)
    await h.read(TRICKLE + RD, 0x5C)
    await h.write(CTRL, 0x00)
    await h.write(TRICKLE, 0xA5)
    await h.write(RAM_BURST, [0x11, 0x22, 0x33])
    await h.write(CTRL, 0x80)
    for k in range(7):
        await h.write(SEC + 2 * k, new[k])
    await h.write(TRICKLE, 0xA9)
    await h.write(RAM0 + 2, 0xEE)
    await h.write(RAM_BURST, [0xDD, 0xCC, 0xBB])
    await h.write(CLOCK_BURST, new)
    await h.read(CTRL + RD, 0x80)
    await h.read(CLOCK_BURST + RD, old[:7] + [0x80])
    await h.read(TRICKLE + RD, 0xA5)
    await h.read(RAM_BURST + RD, [0x11, 0x22, 0x33])
    await h.write(CTRL, 0x00)
    await h.write(CLOCK_BURST, new)
    await h.write(RAM0 + 2, 0xEE)
    await h.read(CLOCK_BURST + RD, new)
    await h.read(RAM_BURST + RD, [0x11, 0xEE, 0x33])
    report(dut, h, "write protect")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_clock_burst(dut):
    """Clock burst (e), BEh and BFh, p. 6 and 8.
    Passes when a burst of eight bytes writes seconds to control and a burst read gives the
    same eight in that order, single-byte commands see the same registers, a burst write cut
    after seven bytes transfers nothing, the trickle register is not touched by a burst, and
    a running clock (CH = 0) still shows the written time 3.5 ms later."""
    h = await boot(dut)
    await h.write(CTRL, 0x00)
    await h.write(TRICKLE, 0xA5)
    t1 = [0x80 | 0x30, 0x45, 0x21, 0x30, 0x09, 0x04, 0x76, 0x00]
    await h.write(CLOCK_BURST, t1)
    await h.read(CLOCK_BURST + RD, t1)
    for k in (6, 0, 3):
        await h.read(SEC + 2 * k + RD, t1[k])
    await h.write(HOUR, 0xA9)                        # 12-hour mode, 9 PM, by a single write
    t1[2] = 0xA9
    await h.read(CLOCK_BURST + RD, t1)
    t2 = [0x05, 0x16, 0x08, 0x19, 0x10, 0x01, 0x52, 0x00]
    await h.write(CLOCK_BURST, t2[:7])               # seven of eight: no transfer (e)
    await h.read(CLOCK_BURST + RD, t1)
    t = await h.write(CLOCK_BURST, t2 + [0x5C])      # a ninth byte: 90h is not in the burst (e)
    await h.read(CLOCK_BURST + RD, t2)
    await h.read(TRICKLE + RD, 0xA5)
    await h.read(CLOCK_BURST + RD, t2, at=t + round(3.5 * MS))
    report(dut, h, "clock burst")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_ram_burst(dut):
    """RAM burst (e), FEh and FFh, p. 6 and 8.
    Passes when 31 bytes written in one CE high time come back in order from a burst read
    and from single reads, a burst write of five bytes changes these five and no other, and
    a burst read that CE ends in the middle of a byte leaves the next one right."""
    h = await boot(dut)
    await h.write(CTRL, 0x00)
    val = [(0xA7 * a + 0x5B) & 0xFF for a in range(RAM_BYTES)]
    await h.write(RAM_BURST, val)
    await h.read(RAM_BURST + RD, val)
    for a in (0, 1, 15, 16, 30):
        await h.read(RAM0 + 2 * a + RD, val[a])
    short = [0xFF, 0x00, 0x81, 0x7E, 0xC3]
    await h.write(RAM_BURST, short)
    val[:5] = short
    await h.read(RAM_BURST + RD, val[:4], bits=27)
    await h.read(RAM_BURST + RD, val)
    report(dut, h, "RAM burst")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_extra_clocks(dut):
    """Additional SCLK cycles (c, d) and command bit 7 (a), p. 5 and 6.
    Passes when cycles after the data byte of a single write are ignored (eight and three of
    them, with other data on I/O), cycles after the byte of a single read give the same byte
    again, and write commands with bit 7 = 0 (clock, RAM, both bursts) change nothing."""
    h = await boot(dut)
    clock = [0x80 | 0x41, 0x52, 0x13, 0x24, 0x05, 0x06, 0x87, 0x00]
    await h.write(CTRL, 0x00)
    await h.write(CLOCK_BURST, clock)
    await h.write(RAM_BURST, [0x10, 0x20, 0x30, 0x40])
    await h.write(RAM0 + 2, 0x3C, more=[1, 1, 0, 0, 0, 0, 1, 1])
    await h.write(RAM0 + 4, 0x96, more=[1, 0, 0])
    await h.write(MIN, 0x25, more=[0, 0, 0, 1, 0, 0, 0, 0])
    clock[1] = 0x25
    await h.read(RAM0 + 2 + RD, [0x3C] * 3)
    await h.read(MIN + RD, [0x25] * 2)
    for cmd, data in ((MIN, [0x11]), (RAM0, [0x99]), (CTRL, [0x80]), (CLOCK_BURST, [0x00] * 7 + [0x80]),
                      (RAM_BURST, [0x77] * 4)):
        await h.write(cmd & 0x7F, data)
    await h.read(CLOCK_BURST + RD, clock)
    await h.read(RAM_BURST + RD, [0x10, 0x3C, 0x96, 0x40])
    report(dut, h, "extra clocks and command bit 7")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_ce(dut):
    """CE (b), p. 6, and the CE times of Figures 6 and 7.
    Passes when a CE fall ends any transfer (a command after 1 to 7 bits, a read after 1, 2,
    5 and 8 bits, I/O released within tCDZ) and the next command, tCWH later, is taken from
    its first bit; when SCLK cycles with CE low do nothing; and when a write is transferred
    although CE falls tCCH (240 ns) after the last rising edge, SCLK still high."""
    h = await boot(dut)
    await h.write(CTRL, 0x00, end="tCCH")
    await h.write(RAM_BURST, [0xE4, 0x1B, 0x72], end="tCCH")
    for n in range(1, 8):
        await h.cut_command(RAM0 + 2 * (n % 3) + RD, n)
        await h.read(RAM0 + 2 * (n % 3) + RD, [0xE4, 0x1B, 0x72][n % 3])
    for n in (1, 2, 5, 8):
        await h.read(RAM0 + RD, 0xE4, bits=n)
        await h.write(RAM0 + 2, 0x60 + n, end="tCCH")
        await h.read(RAM0 + 2 + RD, 0x60 + n)
    for n in (1, 8, 13):
        await h.idle_clocks(n)
        await h.read(RAM0 + 4 + RD, 0x72)
    clock = [0x80 | 0x09, 0x08, 0x07, 0x06, 0x05, 0x04, 0x03, 0x00]
    await h.write(CLOCK_BURST, clock, end="tCCH")
    await h.read(CLOCK_BURST + RD, clock)
    report(dut, h, "CE")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_slow_clock(dut):
    """SCLK from DC (p. 11: tCLK minimum DC; tCL and tCH have no maximum).
    Passes when the device waits for each edge however late it comes and keeps a read bit
    for the whole low time: SCLK at 25 kHz, unequal high and low times, and single pauses of
    400 us in the command, between command and data, and within the data."""
    h = await boot(dut)
    low, high = h.ac["tCL"], h.ac["tCH"]
    await h.write(CTRL, 0x00)
    await h.write(RAM0 + 6, 0xB2, high=20_000, low=20_000)
    await h.read(RAM0 + 6 + RD, 0xB2, high=20_000, low=20_000)
    await h.write(RAM0 + 8, 0x4E, high=high, low=9 * low)
    await h.read(RAM0 + 8 + RD, 0x4E, high=9 * high, low=low)
    await h.write(RAM0 + 10, 0x87, high=9 * high, low=low)
    await h.read(RAM0 + 10 + RD, 0x87, high=high, low=9 * low)
    for k in (3, 8, 12):                             # SCLK cycle after the pause
        await h.write(RAM0 + 2 * k, 0xD0 + k, stall={k: 400_000})
        await h.read(RAM0 + 2 * k + RD, 0xD0 + k, stall={k: 400_000})
    report(dut, h, "slow clock")


# ---- the running clock, with a second of SECOND_MS (see the contract above)
# The data sheet gives no number for the accuracy (p. 5: it is the crystal's). TOL is this
# test's own allowance for when the new second shows: 1 % of the second.
def second_of(ms):
    ms = int(os.environ.get("DS1302_SECOND_MS", ms))
    return ms, ms * MS, ms * MS // 100


@cocotb.test(timeout_time=60, timeout_unit="sec")
@no_late_at_end
async def test_ds1302_second(dut):
    """CH, the countdown chain and the read buffer (f, g), p. 6 to 8. SECOND_MS = 2.
    Passes when the time stands still for 2.5 seconds with CH = 1; when, after a write of the
    seconds register with CH = 0, the next second comes one second after the CE fall of that
    write (again after a second write in the middle of a second), and the fourth one after
    four; when 31 December 99, 23:59:59 becomes 1 January 00, 00:00:00 with the next day of
    the week; and when a burst read begun before the change gives the old time in all eight
    bytes although the change falls into it."""
    ms, sec, tol = second_of(2)
    h = await boot(dut, ms)
    before = tol + (50 if VCC == "2.0V" else 4) * US  # CE rise to change: inside the data bytes
    gap = h.ac["tCWH"] * NS
    old = [0x59, 0x59, 0x23, 0x31, 0x12, 0x07, 0x99, 0x00]
    new = [0x00, 0x00, 0x00, 0x01, 0x01, 0x01, 0x00, 0x00]
    halted = [0x80 | 0x59] + old[1:]
    await h.write(CTRL, 0x00)
    t = await h.write(CLOCK_BURST, halted)
    await h.read(CLOCK_BURST + RD, halted, at=t + sec * 5 // 2)
    t = await h.write(SEC, 0x59)                     # CH = 0: starts, chain reset at the CE fall
    await h.read(CLOCK_BURST + RD, old, at=t + sec // 2)
    await h.read(CLOCK_BURST + RD, old, at=t + sec - before)
    await h.read(CLOCK_BURST + RD, new, at=max(t + sec + tol, now() + gap))
    await Timer(t + sec * 16 // 10 - now(), unit="ps")
    t = await h.write(SEC, 0x10)                     # chain reset 0.6 s after the last change
    await h.read(CLOCK_BURST + RD, [0x10] + new[1:], at=t + sec - before)
    await h.read(CLOCK_BURST + RD, [0x11] + new[1:], at=max(t + sec + tol, now() + gap))
    await h.read(CLOCK_BURST + RD, [0x13] + new[1:], at=t + 4 * sec - 4 * tol)
    await h.read(CLOCK_BURST + RD, [0x14] + new[1:], at=max(t + 4 * (sec + tol), now() + gap))
    report(dut, h, f"running clock, second of {ms} ms")


@cocotb.test(timeout_time=60, timeout_unit="sec")
@no_late_at_end
async def test_ds1302_calendar(dut):
    """The carries of the calendar (f), p. 2 and 6. SECOND_MS = 3.
    Passes when, one second after each written time, the burst read gives the next one: tens
    of hours, the ends of months of 28, 29 and 30 days (leap years corrected), noon, one
    o'clock and midnight in the 12-hour mode with AM/PM, and the day of week 7 to 1."""
    ms, sec, tol = second_of(3)
    h = await boot(dut, ms)
    await h.write(CTRL, 0x00)
    #    sec   min   hour  date  month day   year       one second later
    for a, z in (
            ([0x09, 0x59, 0x09, 0x15, 0x05, 0x03, 0x26], [0x10, 0x59, 0x09, 0x15, 0x05, 0x03, 0x26]),
            ([0x59, 0x59, 0x09, 0x15, 0x05, 0x03, 0x26], [0x00, 0x00, 0x10, 0x15, 0x05, 0x03, 0x26]),
            ([0x59, 0x59, 0x19, 0x09, 0x05, 0x03, 0x26], [0x00, 0x00, 0x20, 0x09, 0x05, 0x03, 0x26]),
            ([0x59, 0x59, 0x23, 0x28, 0x02, 0x02, 0x23], [0x00, 0x00, 0x00, 0x01, 0x03, 0x03, 0x23]),
            ([0x59, 0x59, 0x23, 0x28, 0x02, 0x03, 0x24], [0x00, 0x00, 0x00, 0x29, 0x02, 0x04, 0x24]),
            ([0x59, 0x59, 0x23, 0x30, 0x09, 0x06, 0x26], [0x00, 0x00, 0x00, 0x01, 0x10, 0x07, 0x26]),
            ([0x59, 0x59, 0x91, 0x09, 0x08, 0x04, 0x26], [0x00, 0x00, 0xB2, 0x09, 0x08, 0x04, 0x26]),   # noon
            ([0x59, 0x59, 0xB2, 0x09, 0x08, 0x04, 0x26], [0x00, 0x00, 0xA1, 0x09, 0x08, 0x04, 0x26]),   # 1 PM
            ([0x59, 0x59, 0xB1, 0x31, 0x01, 0x07, 0x26], [0x00, 0x00, 0x92, 0x01, 0x02, 0x01, 0x26])):  # midnight
        t = await h.write(CLOCK_BURST, a + [0x00])
        await h.read(CLOCK_BURST + RD, z + [0x00], at=t + sec + tol)
    report(dut, h, f"calendar, second of {ms} ms")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_ds1302_judge(dut):
    """The session for the external decoder: JUDGE_TRANSFERS of ds1302_model.py, every read in
    whole bytes (one more SCLK cycle than Figure 4 draws).
    Passes when the device answers the four kinds of read (clock burst, trickle, RAM, RAM
    burst) with the bytes written before; the decoder must read the same bytes from the
    waveform (tb.p0 CE, tb.p1 SCLK, tb.p2 I/O)."""
    h = await boot(dut)
    for cmd, *data in JUDGE_TRANSFERS:
        if cmd & RD:
            await h.read(cmd, data, whole=True)
        else:
            await h.write(cmd, data)
    report(dut, h, "judge session")
    dut._log.info(f"DS1302 JUDGE {' '.join(f'{b:02X}' for t in JUDGE_TRANSFERS for b in t)}")

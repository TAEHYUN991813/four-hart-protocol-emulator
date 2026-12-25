# CD4021B 데이터시트, nesdev, J. Christy 문서, n64brew 와 raphnet 소스로 쓴 독립 모델로 snes.pe(NES/SNES 패드와 console)와 joybus.pe(N64 controller 와 console)를 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/gamepad.md), COCOTB_TEST_MODULES=test_gamepad;
SNES_FW and JOY_FW select other firmware files (controls).

NES/SNES models:
- TI CD4021B data sheet (SCHS024C, 2003), truth table and Fig. 2: PARALLEL/SERIAL high
  loads the parallel inputs asynchronously (Q8 shows P8); with it low a CLOCK rise shifts
  (Q1 takes the serial input) and a CLOCK fall changes nothing.
- nesdev.org "Standard controller" (secondary): report order A, B, Select, Start, Up,
  Down, Left, Right; an unpressed button is stored as 1; after 8 bits a standard
  controller reports 1 to the CPU, which inverts, so the wire is 0; CLK idles high and
  the 4021 shifts on its rise. nesdev.org "SNES controller" (secondary): order B, Y,
  Select, Start, Up, Down, Left, Right, A, X, L, R, then four 0s (as read), then 1s.
- J. Christy, "Super Nintendo Entertainment System: pinouts & protocol" FAQ, as quoted by
  RepairFAQ (secondary): a 12 us positive latch pulse, 6 us later 16 clock pulses of 12 us
  with 50 % duty; the controller shifts on each rise and the console samples on each fall.
Joybus models (n64brew.dev "Joybus Protocol" and raphnet gc_n64_usb-v3 gcn64txrx.S and
n64.c, both secondary; Nintendo published no specification):
- bits of 4 us, a 0 is 3 us low then 1 us high, a 1 is 1 us low then 3 us high, MSB first;
  console stop bit 3 us (1 us low), controller stop bit 4 us (2 us low); the line idles
  high and devices only pull it low (raphnet sends a 1 by making the pin an input).
- FFh and 00h: 3 bytes, 05h 00h and the accessory status (02h nothing inserted); 01h: 4
  bytes, buttons A B Z Start Up Down Left Right, RST, 0, L R C-Up C-Down C-Left C-Right,
  then X and Y in two's complement; FFh resets the stick to (0, 0); unsupported commands
  get no reply.
Only the pins, the host bytes and the data memory addresses come from the firmware
headers. Results are printed as 'PAD ...' and 'JOY ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
SNES_FW = os.environ.get("SNES_FW", os.path.join(FW_DIR, "snes.pe"))
JOY_FW = os.environ.get("JOY_FW", os.path.join(FW_DIR, "joybus.pe"))
LATCH, CLK, DATA, JD = 0, 1, 2, 3
MODE, BTN0, BTN1, C_RD = 0, 1, 2, 3
BT0, BT1, SX, SY, C_CMD, ST = 0, 1, 2, 3, 4, 7


def text(path):
    with open(path, encoding="utf8") as f:
        return f.read()


def us(c):
    return c / 50


# ---------------------------------------------------------------- NES / SNES
class Console:
    """Christy's timing: latch 12 us, 6 us, n clocks of 6 us low / 6 us high, the data
    taken at each fall. Returns the wire levels."""

    def __init__(self, b):
        self.b = b
        b.drive(LATCH, 0)
        b.drive(CLK, 1)

    async def read(self, n, latch_us=12, during_latch=None):
        b = self.b
        b.drive(LATCH, 1)
        if during_latch:
            await Timer(latch_us / 2, unit="us")
            await during_latch()
            await Timer(latch_us / 2, unit="us")
        else:
            await Timer(latch_us, unit="us")
        b.drive(LATCH, 0)
        await Timer(6, unit="us")
        bits = []
        for _ in range(n):
            b.drive(CLK, 0)
            bits.append(b.level(DATA))
            await Timer(6, unit="us")
            b.drive(CLK, 1)
            await Timer(6, unit="us")
        return bits


def expect(pressed, n_report, n_read):
    """Wire levels: unpressed 1, pressed 0, then 0 after the report."""
    return [0 if pressed[i] else 1 for i in range(n_report)] + [0] * (n_read - n_report)


async def boot(dut, fw, harts, data=None):
    b = Bench(dut)
    await b.start()
    words, _ = await load(b, text(fw), harts, data=data)
    await ClockCycles(dut.clk, 100)
    return b, len(words)


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_pad_nes_snes(dut):
    """The pad against the console model: NES (8 bits, then 0s) and SNES (16 bits with the
    ID 0000 as read, then 0s); buttons changed while LATCH is high are taken at the fall;
    DATA changes only after CLK rises, never at a fall."""
    b = Bench(dut)
    await b.start()
    c = Console(b)
    words = len((await load(b, text(SNES_FW), 1, data={MODE: 0, BTN0: 0b10100101}))[0])
    data = Edges(b, DATA)
    clk = Edges(b, CLK)
    await Timer(20, unit="us")
    got = await c.read(12)
    pressed = [1, 0, 1, 0, 0, 1, 0, 1]        # A, Select, Down, Right (bit 0 first)
    assert got == expect(pressed, 8, 12), f"NES {got}"
    rng = random.Random(3)
    for _ in range(3):
        v = rng.randrange(256)
        await b.xfer([0x01, 0])
        await b.xfer([0x12, BTN0, v])
        await b.xfer([0x01, 1])
        await Timer(10, unit="us")
        got = await c.read(10)
        assert got == expect([v >> i & 1 for i in range(8)], 8, 10), f"NES {v:#x}: {got}"
    # SNES, and a button change while LATCH is high
    await b.xfer([0x01, 0])
    await b.xfer([0x12, MODE, 1, 0x00, 0x0F])
    await b.xfer([0x01, 1])
    await Timer(10, unit="us")

    async def press():
        await b.xfer([0x01, 0])
        await b.xfer([0x12, BTN0, 0x81])
        await b.xfer([0x01, 1])

    got = await c.read(20, latch_us=40, during_latch=press)
    p16 = [1, 0, 0, 0, 0, 0, 0, 1] + [1, 1, 1, 1] + [0, 0, 0, 0]
    assert got == expect(p16, 16, 20), f"SNES {got}"
    rises = [t for t, v in clk.ev if v == 1]
    falls = [t for t, v in clk.ev if v == 0]
    lat, at_fall = [], 0
    for t, v in data.ev:
        r = [x for x in rises if x <= t]
        f = [x for x in falls if x <= t]
        if r and (not f or r[-1] >= f[-1]) and t - r[-1] < 300:
            lat.append(t - r[-1])
        elif f and f[-1] > (r[-1] if r else -1) and t - f[-1] < 300:
            at_fall += 1
    assert at_fall == 0, "DATA changed after a CLK fall"
    worst = max(lat)
    assert worst <= 30, worst  # measured 26 clocks (0.52 us); 4 clocks of room, 6 us to the next sample
    cnt = (await mem(b, C_RD))[0]
    assert cnt == 5, f"latch count {cnt}"
    assert await late(b) == (0, 0)
    dut._log.info(f"PAD pad: NES report and 0s after 8 bits, 3 random patterns; SNES report with ID 0000 and 0s after "
                  f"16 bits; a press during a 40 us latch taken at its fall; DATA changed only after CLK rises, at most "
                  f"{worst} clocks ({us(worst):.2f} us) after, against 6 us to the next sample; words {words}")


class Pad:
    """CD4021B pair seen from the console; records the console timing."""

    def __init__(self, b, pressed, n):
        self.b, self.n = b, n
        self.wire = [0 if p else 1 for p in pressed]
        self.reg = []
        self.latch_ev, self.clk_ev = Edges(b, LATCH), Edges(b, CLK)
        cocotb.start_soon(self._run())

    async def _run(self):
        b = self.b
        lat, clk = b.line(LATCH), b.line(CLK)
        b.drive(DATA, 1)
        while True:
            if int(lat.value):
                self.reg = list(self.wire)
                b.drive(DATA, self.reg[0])
                await FallingEdge(lat)
                continue
            await First(RisingEdge(clk), RisingEdge(lat))
            if int(lat.value):
                continue
            self.reg = self.reg[1:] + [0]
            b.drive(DATA, self.reg[0])


async def run_cmd(h, cmd, n, timeout_us):
    h.out += cmd
    await h.wait_got(n, timeout_us)
    r = h.got[:n]
    del h.got[:n]
    return r


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_pad_console(dut):
    """The console against the CD4021B model: NES and SNES reports; latch 12 us, 6 us to
    the first clock, clock 6 us low and 6 us high, 8 or 16 clocks."""
    b = Bench(dut)
    await b.start()
    pressed = [1, 1, 0, 0, 1, 0, 0, 0] + [0, 1, 0, 1] + [0, 0, 0, 0]
    pad = Pad(b, pressed, 16)
    words = len((await load(b, text(SNES_FW), 2, data={MODE: 0}))[0])
    h = Host(b)
    r = await run_cmd(h, [1], 1, 2000)
    assert r == [0b00010011], f"NES report {r[0]:#04x}"
    await h.stop()
    await b.xfer([0x01, 0])
    await b.xfer([0x12, MODE, 1])
    await b.xfer([0x01, 2])
    h = Host(b)
    r = await run_cmd(h, [1], 2, 2000)
    assert r == [0b00010011, 0b00001010], f"SNES report {r}"
    await h.stop()
    lev = pad.latch_ev.pulses(1)
    widths = [e - s for s, e in lev]
    clk_falls = [t for t, v in pad.clk_ev.ev if v == 0]
    clk_rises = [t for t, v in pad.clk_ev.ev if v == 1]
    last = lev[-1]
    cf = [t for t in clk_falls if t > last[1]]
    cr = [t for t in clk_rises if t > last[1]]
    gap = cf[0] - last[1]
    lows = [r - f for f, r in zip(cf, cr)]
    highs = [f - r for r, f in zip(cr, cf[1:])]
    assert all(w == 600 for w in widths), f"latch widths {widths}"
    assert gap == 300 and set(lows) == {300} and set(highs) == {300} and len(cf) == 16, \
        f"gap {gap}, lows {set(lows)}, highs {set(highs)}, clocks {len(cf)}"
    nes_clocks = len([t for t in clk_falls if lev[0][1] < t < lev[1][0]])
    assert nes_clocks == 8
    dut._log.info(f"PAD console: NES report 13h, SNES 13h 0Ah; latch {widths} clocks (12 us), first clock {gap} clocks "
                  f"after the latch fall (6 us), clock low {lows[0]} and high {highs[0]} clocks (6 us each), "
                  f"{nes_clocks} and {len(cf)} clocks; words {words}")


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_pad_loopback(dut):
    """Both harts: the console on hart 1 reads the pad on hart 0, NES then SNES."""
    b, words = await boot(dut, SNES_FW, 3, {MODE: 0, BTN0: 0x5A})
    h = Host(b)
    r1 = await run_cmd(h, [1], 1, 2000)
    await h.stop()
    await b.xfer([0x01, 0])
    await b.xfer([0x12, MODE, 1, 0xC3, 0x09])
    await b.xfer([0x01, 3])
    h = Host(b)
    r2 = await run_cmd(h, [1], 2, 2000)
    await h.stop()
    assert r1 == [0x5A] and r2 == [0xC3, 0x09], f"{r1} {r2}"
    dut._log.info(f"PAD loopback: NES {r1[0]:#04x}, SNES {r2[0]:#04x} {r2[1]:#04x}; words {words}")


# ---------------------------------------------------------------- joybus
class JoyLine:
    """Open-drain line access with clock-accurate low/high timing."""

    def __init__(self, b):
        self.b = b
        b.drive(JD, None)
        self.ev = Edges(b, JD)

    async def send(self, data, lo0=3.0, lo1=1.0, bit=4.0, stop_low=1.0, stop=3.0):
        for v in data:
            for i in range(7, -1, -1):
                lo = lo1 if v >> i & 1 else lo0
                self.b.drive(JD, 0)
                await Timer(round(lo * 1000), unit="ns")
                self.b.drive(JD, None)
                await Timer(round((bit - lo) * 1000), unit="ns")
        self.b.drive(JD, 0)
        await Timer(round(stop_low * 1000), unit="ns")
        self.b.drive(JD, None)
        self.t_stop = now_clk()

    def decode(self, t0):
        """Low pulses after t0 as (start, width) in clocks."""
        out, s = [], None
        for t, v in self.ev.ev:
            if t < t0:
                continue
            if v == 0:
                s = t
            elif s is not None:
                out.append((s, t - s))
                s = None
        return out


def bytes_from(pulses, n):
    """n bytes from 8n bit pulses (low < 2 us = 1), then the stop pulse."""
    v = []
    for k in range(n):
        x = 0
        for s, w in pulses[8 * k:8 * k + 8]:
            x = x << 1 | (1 if w < 100 else 0)
        v.append(x)
    return v


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_joy_controller(dut):
    """The controller against the console model: 00h, 01h, FFh, an unsupported 02h; every
    reply bit 1 or 3 us low in a 4 us cell, the stop bit 2 us low; the delay after the
    console stop bit; a console sending with raphnet's slower 4 us / 1.5 us cells."""
    b, words = await boot(dut, JOY_FW, 1, {BT0: 0x91, BT1: 0x34, SX: 0x7F, SY: 0x81})
    j = JoyLine(b)
    await Timer(10, unit="us")
    res = {}
    delays = []
    for cmd, n in ((0x00, 3), (0x01, 4), (0xFF, 3), (0x01, 4), (0x02, 0)):
        await j.send([cmd])
        await Timer(200, unit="us")
        p = j.decode(j.t_stop)
        if p:
            delays.append(p[0][0] - j.t_stop)
        if n == 0:
            assert p == [], f"reply to 02h: {p}"
            continue
        assert len(p) == 8 * n + 1, f"{cmd:#x}: {len(p)} pulses"
        res.setdefault(cmd, []).append((bytes_from(p, n), p))
    info, p_info = res[0x00][0]
    state, p_state = res[0x01][0]
    after_reset, _ = res[0x01][1]
    assert info == [0x05, 0x00, 0x02], f"info {info}"
    assert state == [0x91, 0x34, 0x7F, 0x81], f"state {state}"
    assert res[0xFF][0][0] == [0x05, 0x00, 0x02] and after_reset == [0x91, 0x34, 0, 0], f"after FFh {after_reset}"
    widths = {w for s, w in p_state[:-1]}
    cells = {b2[0] - a[0] for a, b2 in zip(p_state[:-1], p_state[1:-1])}
    stop_w = p_state[-1][1]
    assert all(95 <= d <= 115 for d in delays), f"reply delays {delays}"
    assert widths == {50, 150} and cells == {200} and stop_w == 100, f"widths {widths}, cells {cells}, stop {stop_w}"
    # a slower console: 4 us / 1.5 us cells as raphnet's MadCatz setting
    await j.send([0x01], lo0=4.0, lo1=1.5, bit=5.5, stop_low=1.5)
    await Timer(200, unit="us")
    p = j.decode(j.t_stop)
    assert bytes_from(p, 4) == [0x91, 0x34, 0, 0], "slow console"
    cnt = (await mem(b, C_CMD))[0]
    assert cnt == 5, f"answered {cnt}"
    assert await late(b) == (0, 0)
    dut._log.info(f"JOY controller: info 05 00 02, state 91 34 7F 81, FFh reset the stick, 02h no reply; reply bits "
                  f"{sorted(widths)} clocks low in {cells.pop()}-clock cells (1 and 3 us in 4 us), stop bit {stop_w} "
                  f"clocks (2 us); first reply fall {min(delays)} to {max(delays)} clocks after the console stop bit "
                  f"ends; also read by a console with 4 us / 1.5 us cells; words {words}")


class JoyController:
    """N64 controller model (n64brew, raphnet)."""

    def __init__(self, b, state, lo0=3.0, lo1=1.0, bit=4.0, delay_us=2.0):
        self.b, self.state = b, list(state)
        self.j = JoyLine(b)
        self.lo0, self.lo1, self.bit, self.delay = lo0, lo1, bit, delay_us
        self.cmds = []
        self.stop = True          # the controller stop bit (2 us low) after the reply
        cocotb.start_soon(self._run())

    async def _run(self):
        line = self.b.line(JD)
        while True:
            v = 0
            pulses = []
            for i in range(9):
                await FallingEdge(line)
                s = now_clk()
                await RisingEdge(line)
                pulses.append(now_clk() - s)
            for w in pulses[:8]:
                v = v << 1 | (1 if w < 100 else 0)
            self.cmds.append((v, pulses))
            await Timer(round(self.delay * 1000), unit="ns")
            if v in (0x00, 0xFF):
                reply = [0x05, 0x00, 0x02]
            elif v == 0x01:
                reply = self.state
            else:
                continue
            for x in reply:
                for k in range(7, -1, -1):
                    lo = self.lo1 if x >> k & 1 else self.lo0
                    self.b.drive(JD, 0)
                    await Timer(round(lo * 1000), unit="ns")
                    self.b.drive(JD, None)
                    await Timer(round((self.bit - lo) * 1000), unit="ns")
            if not self.stop:
                continue
            self.b.drive(JD, 0)
            await Timer(2, unit="us")
            self.b.drive(JD, None)


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_joy_console(dut):
    """The console against the controller model: command bits 1 or 3 us low in 4 us
    cells, the stop bit 1 us low; replies read, also from a controller with 0.75 / 3.25 us
    lows and a 4 us delay; no reply to 02h reported as status 1."""
    b = Bench(dut)
    await b.start()
    ctl = JoyController(b, [0xA5, 0x0F, 0x10, 0xF0])
    words = len((await load(b, text(JOY_FW), 2))[0])
    h = Host(b)
    r_info = await run_cmd(h, [0x00], 4, 2000)
    r_state = await run_cmd(h, [0x01], 5, 2000)
    r_none = await run_cmd(h, [0x02], 1, 2000)
    assert r_info == [0, 0x05, 0x00, 0x02] and r_state == [0, 0xA5, 0x0F, 0x10, 0xF0] and r_none == [1], \
        f"{r_info} {r_state} {r_none}"
    widths = {w for v, p in ctl.cmds for w in p[:8]}
    stops = {p[8] for v, p in ctl.cmds}
    assert widths == {50, 150} and stops == {50}, f"command lows {widths}, stop {stops}"
    ctl.lo0, ctl.lo1, ctl.delay = 3.25, 0.75, 4.0
    r2 = await run_cmd(h, [0x01], 5, 2000)
    assert r2 == [0, 0xA5, 0x0F, 0x10, 0xF0], f"skewed controller {r2}"
    # a reply without the controller stop bit: status 2 alone, and the next reply is read again
    ctl.stop = False
    r3 = await run_cmd(h, [0x01], 1, 2000)
    await Timer(200, unit="us")
    assert r3 == [2] and not h.got, f"no stop bit: {r3} {h.got}"
    ctl.stop = True
    r4 = await run_cmd(h, [0x01], 5, 2000)
    assert r4 == [0, 0xA5, 0x0F, 0x10, 0xF0], f"after the missing stop bit {r4}"
    await h.stop()
    assert await late(b) == (0, 0)
    dut._log.info(f"JOY console: info 05 00 02 and state A5 0F 10 F0 read, 02h -> status 1; command bits "
                  f"{sorted(widths)} clocks low (1 and 3 us), stop bit {stops.pop()} clocks (1 us); also read a "
                  f"controller with 0.75 / 3.25 us lows answering after 4 us; words {words}")


@cocotb.test(timeout_time=50, timeout_unit="ms")
@no_late_at_end
async def test_joy_loopback(dut):
    """Both harts on the one line: the console reads the controller."""
    b, words = await boot(dut, JOY_FW, 3, {BT0: 0x48, BT1: 0x02, SX: 0xF6, SY: 0x0A})
    h = Host(b)
    r = [await run_cmd(h, [c], n, 2000) for c, n in ((0x00, 4), (0x01, 5), (0xFF, 4), (0x01, 5))]
    await h.stop()
    assert r == [[0, 5, 0, 2], [0, 0x48, 0x02, 0xF6, 0x0A], [0, 5, 0, 2], [0, 0x48, 0x02, 0, 0]], f"{r}"
    dut._log.info(f"JOY loopback: {r}; words {words}")

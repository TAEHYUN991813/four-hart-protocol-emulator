# PS/2 host·keyboard·루프백 펌웨어를 Chapweske 의 PS/2 자료로 쓴 독립 키보드 모델과 host 모델로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/ps2.md), COCOTB_TEST_MODULES=test_ps2.

Spec: Adam Chapweske, "The PS/2 Mouse/Keyboard Protocol" and "The PS/2 Keyboard
Interface" (computer-engineering.org, mirrored at burtonsys.com/ps2_chapweske.htm);
secondary sources based on the IBM PS/2 Hardware Interface Technical Reference. The
keyboard model and the host model below are written from them, not from the firmware:
- frame: start 0, 8 data bits LSB first, odd parity, stop 1
- device to host: the device makes the clock, 10 to 16.7 kHz, high 30 to 50 us and low
  30 to 50 us; data changes while CLK is high, at least 5 us after the rise and 5 to
  25 us before the fall; the host reads it while CLK is low; CLK must have been high
  for at least 50 us before the device starts
- inhibit: the host holds CLK low for at least 100 us. A device inhibited before the
  11th clock aborts and sends the byte again when CLK is released; after the 11th clock
  it does not
- host to device: CLK low for at least 100 us, DAT low, CLK released (request to send).
  The device clocks within 15 ms of the first CLK low and the packet takes at most 2 ms.
  The host changes DAT only while CLK is low; the device reads it while CLK is high.
  After the stop bit the device pulls DAT low while CLK is high and gives one more clock
  (ack). A device that sees DAT still low at the stop bit clocks on until it is released
  and then reports an error
- keyboard: 0xFF reset -> 0xFA, 0xAA; 0xEE echo -> 0xEE; 0xFE resend -> the last byte
  sent again (a 0xFE it sent does not count); an invalid byte -> 0xFE; others -> 0xFA. It
  clears its output buffer when it receives a command. The 8042 host answers a parity
  error with 0xFE.
Only the host FIFO interfaces (command bytes, report bytes) are taken from the firmware
files. The monitors read the chip's own pin drivers (uio_oe/uio_out) only to time how
long the chip holds a line low. Results are printed as 'PS2 ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import Event, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from test import Bench  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
HOST_FW = os.environ.get("PS2_HOST_FW", os.path.join(FW_DIR, "ps2_host.pe"))
DEV_FW = os.environ.get("PS2_DEV_FW", os.path.join(FW_DIR, "ps2_device.pe"))
LOOP_FW = os.environ.get("PS2_LOOP_FW", os.path.join(FW_DIR, "ps2_loop.pe"))
US = 1_000_000  # ps
MS = 1000 * US


def now():
    return get_sim_time("ps")


def wait_us(us):
    return Timer(round(us * US), unit="ps")


def odd_parity(byte):
    return 1 ^ (bin(byte).count("1") & 1)


async def edge_within(trig, us):
    """Wait for trig (an edge trigger) at most `us`; True if it came."""
    tmo = wait_us(us)
    return (await First(trig, tmo)) is not tmo


class Net:
    """One PS/2 line: chip pins (several are wired together outside the chip) and the
    test's own open-drain pullers, with a pull-up."""

    def __init__(self, b, pins):
        self.b, self.pins = b, list(pins)
        self.pullers = set()
        self.line = b.line(self.pins[0])

    def pull(self, who, low):
        if low:
            self.pullers.add(who)
        else:
            self.pullers.discard(who)
        self.update()

    def update(self, oe=None, out=None):
        dut = self.b.dut
        oe = int(dut.uio_oe.value) if oe is None else oe
        out = int(dut.uio_out.value) if out is None else out
        chip_low = [p for p in self.pins if (oe >> p) & 1 and not (out >> p) & 1]
        for p in self.pins:
            low = bool(self.pullers) or any(q != p for q in chip_low)
            self.b.drive(p, 0 if low else None)

    def level(self):
        return int(self.line.value)


class Pins:
    """Follows the chip's pin drivers: joins the pins of each wired net and records when
    the chip itself holds each pin low (start, end)."""

    def __init__(self, b, nets):
        self.b, self.nets = b, nets
        self.since = {p: None for n in nets for p in n.pins}
        self.pulls = {p: [] for p in self.since}
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        dut = self.b.dut
        while True:
            oe, out = int(dut.uio_oe.value), int(dut.uio_out.value)
            t = now()
            for p in self.since:
                low = (oe >> p) & 1 and not (out >> p) & 1
                if low and self.since[p] is None:
                    self.since[p] = t
                elif not low and self.since[p] is not None:
                    self.pulls[p].append((self.since[p], t))
                    self.since[p] = None
            for n in self.nets:
                if len(n.pins) > 1:
                    n.update(oe, out)
            await First(dut.uio_oe.value_change, dut.uio_out.value_change)

    def stop(self):
        self.task.cancel()


class Log:
    """Every edge of CLK and DAT as (time, 'C' or 'D', level)."""

    def __init__(self, clk, dat):
        self.ev = []
        self.tasks = [cocotb.start_soon(self._watch(clk.line, "C")),
                      cocotb.start_soon(self._watch(dat.line, "D"))]

    async def _watch(self, line, name):
        while True:
            await line.value_change
            self.ev.append((now(), name, int(line.value)))

    def edges(self, name, level=None):
        return [t for t, n, v in self.ev if n == name and (level is None or v == level)]

    def stop(self):
        for t in self.tasks:
            t.cancel()


def check_device_frame(log, t_fall1, errors, stats):
    """A device-to-host frame whose first CLK fall is at t_fall1: 11 clocks, each half 30
    to 50 us, CLK high for 50 us before the start bit, DAT changes only while CLK is
    high, at least 5 us after the rise and 5 to 25 us before the next fall."""
    falls = [t for t in log.edges("C", 0) if t >= t_fall1][:11]
    rises = [t for t in log.edges("C", 1) if t > t_fall1][:11]
    if len(falls) < 11 or len(rises) < 11:
        errors.append(f"frame at {t_fall1 / US:.1f} us: fewer than 11 clocks")
        return
    for k in range(11):
        low = (rises[k] - falls[k]) / US
        stats.setdefault("low", []).append(low)
        if not 30 <= low <= 50:
            errors.append(f"frame at {t_fall1 / US:.1f} us: clock {k + 1} low {low:.2f} us")
    for k in range(10):
        high = (falls[k + 1] - rises[k]) / US
        stats.setdefault("high", []).append(high)
        if not 30 <= high <= 50:
            errors.append(f"frame at {t_fall1 / US:.1f} us: high after clock {k + 1} {high:.2f} us")
    dat = [(t, v) for t, n, v in log.ev if n == "D"]
    t_start = max((t for t, v in dat if v == 0 and t < falls[0]), default=None)
    if t_start is None:
        errors.append(f"frame at {t_fall1 / US:.1f} us: no start bit")
        return
    prev_rise = max((t for t in log.edges("C", 1) if t < t_start), default=0)
    stats.setdefault("idle", []).append((t_start - prev_rise) / US)
    if t_start - prev_rise < 50 * US:
        errors.append(f"frame at {t_fall1 / US:.1f} us: CLK high only {(t_start - prev_rise) / US:.1f} us "
                      "before the start bit")
    for t, v in dat:
        if t < t_start or t > rises[10]:
            continue
        if any(falls[k] <= t <= rises[k] for k in range(11)):
            errors.append(f"frame at {t_fall1 / US:.1f} us: DAT changed at {t / US:.2f} us while CLK low")
            continue
        nxt = next((f for f in falls if f > t), None)
        prv = max((r for r in rises if r < t), default=None)
        if nxt is None:
            errors.append(f"frame at {t_fall1 / US:.1f} us: DAT changed after the 11th fall")
            continue
        stats.setdefault("setup", []).append((nxt - t) / US)
        if not 5 * US <= nxt - t <= 25 * US:
            errors.append(f"frame at {t_fall1 / US:.1f} us: DAT {(nxt - t) / US:.2f} us before the fall")
        if prv is not None:
            stats.setdefault("hold", []).append((t - prv) / US)
            if t - prv < 5 * US:
                errors.append(f"frame at {t_fall1 / US:.1f} us: DAT {(t - prv) / US:.2f} us after the rise")


def span(values):
    return (round(min(values), 2), round(max(values), 2)) if values else None


class Host:
    """PS/2 host model (the 8042 side) for the chip's device firmware."""

    def __init__(self, clk, dat):
        self.clk, self.dat = clk, dat
        self.frames = []    # complete frames: dict(t, byte, start, parity, stop)
        self.cut = []       # frames that ended early: (t, bits)
        self.sends = []     # dict(byte, ack, t0, t_rel, t_first, t_end)
        self.holds = []     # (start, end) of each inhibit without a send
        self.errors = []
        self.busy = False   # the model drives CLK itself (inhibit or send)
        self.busy_ev = Event()
        self.falls = 0      # clock falls in the frame coming in
        self.fall_ev = Event()
        self.task = cocotb.start_soon(self._rx())

    def stop(self):
        self.task.cancel()

    async def _rx(self):
        while True:
            await FallingEdge(self.clk.line)
            if self.busy:
                continue
            t0 = now()
            self._fell(1)
            await wait_us(1)
            bits = [self.dat.level()]
            for k in range(10):
                fe, tmo, bw = FallingEdge(self.clk.line), wait_us(200), self.busy_ev.wait()
                r = await First(fe, tmo, bw)
                if r is not fe or self.busy:
                    self.cut.append((t0, bits))
                    break
                self._fell(k + 2)
                await wait_us(1)  # read while CLK is low
                bits.append(self.dat.level())
            else:
                byte = sum(bit << i for i, bit in enumerate(bits[1:9]))
                self.frames.append(dict(t=t0, byte=byte, start=bits[0] == 0,
                                        parity=(sum(bits[1:10]) & 1) == 1, stop=bits[10] == 1))
            self.falls = 0

    def _fell(self, n):
        self.falls = n
        self.fall_ev.set()

    async def wait_fall(self, n):
        """Wait until the frame coming in has had n clock falls."""
        while self.falls < n:
            self.fall_ev.clear()
            await self.fall_ev.wait()

    async def wait_frames(self, n, ms=20):
        deadline = now() + ms * MS
        while len(self.frames) < n:
            assert now() < deadline, f"{len(self.frames)} of {n} frames, cut {self.cut}"
            await wait_us(50)
        await wait_us(60)  # let the 11th clock rise before the caller drives the bus
        return [f["byte"] for f in self.frames]

    def _take(self):
        self.busy = True
        self.busy_ev.set()

    def _give(self):
        self.busy = False
        self.busy_ev.clear()

    async def inhibit(self, us=110):
        self._take()
        t0 = now()
        self.clk.pull(self, True)
        await wait_us(us)
        self.clk.pull(self, False)
        self.holds.append((t0, now()))
        self._give()

    async def send(self, byte, bad_parity=False, stop_hold=0, inhibit=110, change=5):
        """Request to send, then 8 data bits, parity and stop; returns True if acked."""
        self._take()
        rec = dict(byte=byte, ack=False, t0=now())
        self.sends.append(rec)
        self.clk.pull(self, True)
        await wait_us(inhibit)
        self.dat.pull(self, True)
        await wait_us(1)
        self.clk.pull(self, False)
        rec["t_rel"] = now()
        if not await edge_within(FallingEdge(self.clk.line), 15000 - inhibit - 1):
            self.errors.append(f"send {byte:#04x}: no clock within 15 ms")
            self.dat.pull(self, False)
            self._give()
            return False
        rec["t_first"] = now()
        bits = [(byte >> i) & 1 for i in range(8)] + [odd_parity(byte) ^ bad_parity]
        for bit in bits + [0] * stop_hold:
            await wait_us(change)  # DAT changes only while CLK is low
            self.dat.pull(self, bit == 0)
            if not (await edge_within(RisingEdge(self.clk.line), 100)
                    and await edge_within(FallingEdge(self.clk.line), 100)):
                self.errors.append(f"send {byte:#04x}: the device stopped clocking")
                self.dat.pull(self, False)
                self._give()
                return False
        await wait_us(change)
        self.dat.pull(self, False)  # stop bit
        await edge_within(RisingEdge(self.clk.line), 100)
        # ack: DAT pulled low while CLK is high (high is at most 50 us)
        rec["ack"] = await edge_within(FallingEdge(self.dat.line), 50)
        if rec["ack"]:
            ok = await edge_within(FallingEdge(self.clk.line), 100)
            ok = ok and await edge_within(RisingEdge(self.clk.line), 100)
            if ok and self.dat.level() == 0:
                ok = await edge_within(RisingEdge(self.dat.line), 100)
            if not ok:
                self.errors.append(f"send {byte:#04x}: ack clock or release missing")
        rec["t_end"] = now()
        if rec["t_end"] - rec["t_rel"] > 2 * MS:
            self.errors.append(f"send {byte:#04x}: packet took {(rec['t_end'] - rec['t_rel']) / US:.0f} us")
        self._give()
        return rec["ack"]


def check_device_clock(log, sends, errors, stats):
    """Clock made by the device during host-to-device packets: each half 30 to 50 us,
    first clock within 15 ms of the inhibit."""
    for s in sends:
        if "t_first" not in s:
            continue
        if s["t_first"] - s["t0"] > 15 * MS:
            errors.append(f"send {s['byte']:#04x}: first clock after {(s['t_first'] - s['t0']) / US:.0f} us")
        falls = [t for t in log.edges("C", 0) if s["t_first"] <= t <= s["t_end"]]
        rises = [t for t in log.edges("C", 1) if s["t_first"] < t <= s["t_end"]]
        for f, r in zip(falls, rises):
            stats.setdefault("dlow", []).append((r - f) / US)
            if not 30 * US <= r - f <= 50 * US:
                errors.append(f"send {s['byte']:#04x}: device clock low {(r - f) / US:.2f} us")
        for r, f in zip(rises, falls[1:]):
            stats.setdefault("dhigh", []).append((f - r) / US)
            if not 30 * US <= f - r <= 50 * US:
                errors.append(f"send {s['byte']:#04x}: device clock high {(f - r) / US:.2f} us")


class Keyboard:
    """PS/2 keyboard model (device) for the chip's host firmware. low/high: clock halves,
    setup: DAT change to falling edge, all in us."""

    def __init__(self, clk, dat, low=40, high=40, setup=20):
        assert 30 <= low <= 50 and 30 <= high <= 50 and 5 <= setup <= 25 and high - setup >= 5
        self.clk, self.dat = clk, dat
        self.low, self.high, self.setup = low, high, setup
        self.queue = []      # output buffer
        self.last = None     # last byte sent (not 0xFE)
        self.sent = []       # bytes whose 11th clock fell
        self.aborts = []     # (byte, clocks given) for each inhibited send
        self.cmds = []       # (byte, parity ok, stop ok) from the host
        self.rts = []        # time of each request to send (CLK released with DAT low)
        self.windows = []    # (t0, t1): CLK high during a host send, DAT must not change
        self.errors = []
        self.corrupt = 0     # the next sends get the wrong parity
        self.clocks = 0      # clocks given in the send going on
        self.clock_ev = Event()
        self.kick = Event()
        self.ext_fall = None  # last time the host pulled CLK low
        self.tasks = [cocotb.start_soon(self._watch()), cocotb.start_soon(self._run())]

    def stop(self):
        for t in self.tasks:
            t.cancel()
        self.clk.pull(self, False)
        self.dat.pull(self, False)

    def press(self, *codes):
        self.queue += codes
        self.kick.set()

    def _driving_clk(self):
        return self in self.clk.pullers

    async def _watch(self):
        while True:
            await FallingEdge(self.clk.line)
            if not self._driving_clk():
                self.ext_fall = now()
                self.kick.set()

    def _inhibited(self, since):
        return ((self.ext_fall is not None and self.ext_fall >= since)
                or (not self._driving_clk() and self.clk.level() == 0))

    async def _run(self):
        while True:
            await Timer(1, unit="ns")  # a line read in the step of our own write shows the old level
            if self.clk.level() == 0:
                await RisingEdge(self.clk.line)
                continue
            if self.dat.level() == 0:
                await self._receive()
                continue
            if not self.queue:
                self.kick.clear()
                await First(FallingEdge(self.clk.line), FallingEdge(self.dat.line), self.kick.wait())
                continue
            tmo = wait_us(50)  # CLK high for 50 us before sending
            if await First(FallingEdge(self.clk.line), FallingEdge(self.dat.line), tmo) is tmo:
                await self._send()

    async def _send(self):
        byte = self.queue[0]
        par = odd_parity(byte)
        if self.corrupt:
            par ^= 1
            self.corrupt -= 1
        bits = [0] + [(byte >> i) & 1 for i in range(8)] + [par, 1]
        t0 = now()
        self.clocks = 0
        for k, bit in enumerate(bits):
            if k:
                await wait_us(self.high - self.setup)
                if self._inhibited(t0):
                    return self._abort(byte, k)
            self.dat.pull(self, bit == 0)
            await wait_us(self.setup)
            if self._inhibited(t0):
                return self._abort(byte, k)
            self.clk.pull(self, True)
            self.clocks = k + 1
            self.clock_ev.set()
            await wait_us(self.low)
            self.clk.pull(self, False)
        self.queue.pop(0)
        self.sent.append(byte)
        if byte != 0xFE:
            self.last = byte

    def _abort(self, byte, k):
        self.dat.pull(self, False)
        self.aborts.append((byte, k))

    async def wait_clocks(self, n):
        while self.clocks < n:
            self.clock_ev.clear()
            await self.clock_ev.wait()

    async def _pulse(self):
        self.clk.pull(self, True)
        await wait_us(self.low)
        self.clk.pull(self, False)
        return now()

    async def _receive(self):
        t_hi = now()
        self.rts.append(t_hi)
        await wait_us(self.high)
        h1 = self.high // 2
        bits = []
        while len(bits) < 10 or (bits[-1] == 0 and len(bits) < 20):
            self.windows.append((t_hi, now()))
            t_hi = await self._pulse()
            await wait_us(h1)
            bits.append(self.dat.level())  # read while CLK is high
            if len(bits) < 10 or bits[-1] == 0:
                await wait_us(self.high - h1)
        self.windows.append((t_hi, now()))
        stop_ok = len(bits) == 10
        if stop_ok:
            self.dat.pull(self, True)  # ack
            await wait_us(self.high - h1)
            await self._pulse()
            await wait_us(h1)
            self.dat.pull(self, False)
        else:
            await wait_us(self.high - h1)
        byte = sum(bit << i for i, bit in enumerate(bits[:8]))
        parity_ok = (sum(bits[:9]) & 1) == 1
        self.cmds.append((byte, parity_ok, stop_ok))
        self.queue.clear()  # a command clears the output buffer
        if not (parity_ok and stop_ok):
            self.queue.append(0xFE)
        elif byte == 0xFE:
            self.queue.append(self.last if self.last is not None else 0xFE)
        elif byte == 0xEE:
            self.queue.append(0xEE)
        elif byte == 0xFF:
            self.queue += [0xFA, 0xAA]
        else:
            self.queue.append(0xFA)


def check_host_send(log, kb, pulls, errors, stats):
    """Chip host sending: CLK held low at least 100 us before each request to send, and
    DAT not changed while the keyboard holds CLK high."""
    for t in kb.rts:
        inh = [e - s for s, e in pulls if t - 2 * US <= e <= t]
        if not inh:
            errors.append(f"request to send at {t / US:.1f} us without a CLK low by the host")
            continue
        stats.setdefault("inhibit", []).append(inh[-1] / US)
        if inh[-1] < 100 * US:
            errors.append(f"inhibit {inh[-1] / US:.1f} us before the request to send at {t / US:.1f} us")
    dat = log.edges("D")
    for t0, t1 in kb.windows:
        for t in dat:
            if t0 < t < t1:
                errors.append(f"DAT changed at {t / US:.2f} us while CLK was high ({t0 / US:.2f} to {t1 / US:.2f})")


async def start(dut, fw, pins, harts=1):
    b = Bench(dut)
    await b.start()
    clk, dat = Net(b, pins[0]), Net(b, pins[1])
    mon = Pins(b, [clk, dat])
    log = Log(clk, dat)
    with open(fw, encoding="utf8") as f:
        await b.run_program(text=f.read(), harts=harts)
    return b, clk, dat, mon, log


async def reports(b, n, ms=20):
    data = await b.recv(2 * n, ms)
    return [(data[i], data[i + 1]) for i in range(0, len(data), 2)]


async def late(b):
    s = (await b.status())[3]
    return (s >> 3) & 1, (s >> 7) & 1


def hexs(seq):
    return " ".join(f"{v:02x}" if isinstance(v, int) else f"({v[0]:02x},{v[1]:02x})" for v in seq)


# ----------------------------------------------------------------- device firmware


@cocotb.test()
@no_late_at_end
async def test_ps2_device_keys(dut):
    """Device firmware: BAT 0xAA at start, then scan codes from the FIFO, every frame and
    its timing checked by the host model."""
    b, clk, dat, mon, log = await start(dut, DEV_FW, ([0], [1]))
    host = Host(clk, dat)
    assert await host.wait_frames(1, 5) == [0xAA], host.frames
    rng = random.Random(2)
    keys = [0x1C, 0xF0, 0x1C, 0x00, 0xFF, 0x80, 0x01, 0x7F] + [rng.randrange(256) for _ in range(6)]
    await b.send(keys)
    got = await host.wait_frames(1 + len(keys), 30)
    await wait_us(100)  # the last 11th clock rises after the frame is complete
    errors, stats = list(host.errors), {}
    for f in host.frames:
        if not (f["start"] and f["parity"] and f["stop"]):
            errors.append(f"frame {f}")
        check_device_frame(log, f["t"], errors, stats)
    dut._log.info(f"PS2 device keys {hexs(got)}; low {span(stats['low'])} high {span(stats['high'])} "
                  f"setup {span(stats['setup'])} hold {span(stats['hold'])} idle {span(stats['idle'])} us; "
                  f"errors {len(errors)}")
    assert got == [0xAA] + keys, hexs(got)
    assert not host.cut, host.cut
    assert not errors, errors[:5]
    assert await late(b) == (0, 0)


@cocotb.test()
@no_late_at_end
async def test_ps2_device_commands(dut):
    """Device firmware answers host commands like a keyboard and reports each byte."""
    b, clk, dat, mon, log = await start(dut, DEV_FW, ([0], [1]))
    host = Host(clk, dat)
    await host.wait_frames(1, 5)
    plan = [(0xED, [0xFA]), (0x02, [0xFA]), (0xEE, [0xEE]), (0xFE, [0xEE]), (0xFF, [0xFA, 0xAA]),
            (0xFE, [0xAA]), (0xF4, [0xFA])]
    for cmd, want in plan:
        n0 = len(host.frames)
        assert await host.send(cmd), f"no ack for {cmd:#04x}"
        got = (await host.wait_frames(n0 + len(want)))[n0:]
        rep = await reports(b, 1)
        dut._log.info(f"PS2 device command {cmd:02x}: answer {hexs(got)}, chip report {hexs(rep)}")
        assert got == want, (hex(cmd), hexs(got))
        assert rep == [(0x00, cmd)], rep
    await wait_us(2000)
    assert len(host.frames) == 1 + sum(len(w) for _, w in plan), "extra bytes"
    errors, stats = list(host.errors), {}
    check_device_clock(log, host.sends, errors, stats)
    for f in host.frames:
        check_device_frame(log, f["t"], errors, stats)
    firsts = [(s["t_first"] - s["t_rel"]) / US for s in host.sends]
    packets = [(s["t_end"] - s["t_rel"]) / US for s in host.sends]
    dut._log.info(f"PS2 device clock while receiving: low {span(stats['dlow'])} high {span(stats['dhigh'])} us; "
                  f"first clock {span(firsts)} us after the release, packet {span(packets)} us; "
                  f"errors {len(errors)}")
    assert not errors, errors[:5]
    assert await late(b) == (0, 0)


@cocotb.test()
@no_late_at_end
async def test_ps2_device_inhibit(dut):
    """Host inhibits in the middle of a byte: the device stops and sends the whole byte
    again; after the 11th clock it does not; inhibit plus a command clears the buffer."""
    b, clk, dat, mon, log = await start(dut, DEV_FW, ([0], [1]))
    host = Host(clk, dat)
    await host.wait_frames(1, 5)
    for n, key in ((1, 0x1C), (4, 0x5A), (9, 0x33), (10, 0x96), (11, 0x69)):
        n0, c0 = len(host.frames), len(host.cut)
        await b.send([key])
        await host.wait_fall(n)
        await host.inhibit(110)
        got = (await host.wait_frames(n0 + 1))[n0:]
        await wait_us(1500)
        cut = len(host.cut) - c0
        dut._log.info(f"PS2 device inhibit after fall {n}: frames cut {cut}, then received "
                      f"{hexs(f['byte'] for f in host.frames[n0:])}")
        assert [f["byte"] for f in host.frames[n0:]] == [key], hexs(f["byte"] for f in host.frames[n0:])
        assert cut == (1 if n < 11 else 0), (n, host.cut[c0:])
        assert got == [key]
    # inhibit and request to send in the middle of a byte: the byte and the one queued
    # behind it are dropped, the command is answered
    n0 = len(host.frames)
    await b.send([0x1C, 0x32])
    await host.wait_fall(5)
    assert await host.send(0xED)
    got = (await host.wait_frames(n0 + 1))[n0:]
    await wait_us(3000)
    rep = await reports(b, 1)
    dut._log.info(f"PS2 device inhibit + command 0xED after fall 5: received "
                  f"{hexs(f['byte'] for f in host.frames[n0:])}, "
                  f"report {hexs(rep)}")
    assert [f["byte"] for f in host.frames[n0:]] == [0xFA], hexs(f["byte"] for f in host.frames[n0:])
    assert rep == [(0x00, 0xED)]
    # timing of the frames the model did not stretch itself (it holds CLK low after fall 11)
    errors, stats = list(host.errors), {}
    for f in host.frames:
        if not any(f["t"] <= s <= f["t"] + MS for s, _ in host.holds):
            check_device_frame(log, f["t"], errors, stats)
    assert not errors, errors[:5]
    assert await late(b) == (0, 0)


@cocotb.test()
@no_late_at_end
async def test_ps2_device_errors(dut):
    """Parity error and a missing stop bit from the host: the device asks for the byte
    again (0xFE) and reports the error; a resend request skips its own 0xFE."""
    b, clk, dat, mon, log = await start(dut, DEV_FW, ([0], [1]))
    host = Host(clk, dat)
    await host.wait_frames(1, 5)
    steps = [("parity error", dict(byte=0xED, bad_parity=True), True, [0xFE], (0x01, 0xED)),
             ("again", dict(byte=0xED), True, [0xFA], (0x00, 0xED)),
             ("DAT low 2 clocks past the stop bit", dict(byte=0xF4, stop_hold=2), False, [0xFE], (0x02, 0xF4)),
             ("resend", dict(byte=0xFE), True, [0xFA], (0x00, 0xFE))]
    for what, kw, want_ack, want, want_rep in steps:
        n0 = len(host.frames)
        ack = await host.send(**kw)
        got = (await host.wait_frames(n0 + len(want)))[n0:]
        rep = await reports(b, 1)
        dut._log.info(f"PS2 device {what}: ack {ack}, answer {hexs(got)}, report {hexs(rep)}")
        assert ack == want_ack, what
        assert got == want, (what, hexs(got))
        assert rep == [want_rep], (what, rep)
    assert not host.errors, host.errors
    assert await late(b) == (0, 0)


# ----------------------------------------------------------------- host firmware


@cocotb.test()
@no_late_at_end
async def test_ps2_host_receive(dut):
    """Host firmware receives bytes from the keyboard model at three clock settings."""
    b, clk, dat, mon, log = await start(dut, HOST_FW, ([0], [1]))
    rng = random.Random(7)
    for low, high, setup in ((40, 40, 20), (30, 30, 25), (50, 50, 5), (30, 50, 5)):
        kb = Keyboard(clk, dat, low, high, setup)
        codes = [0x1C, 0xF0, 0x1C, 0x00, 0xFF] + [rng.randrange(256) for _ in range(3)]
        kb.press(*codes)
        rep = await reports(b, len(codes))
        await wait_us(100)  # the chip reports a byte at its 11th fall, the model counts it after that low
        dut._log.info(f"PS2 host receive, clock low {low} high {high} setup {setup} us: {hexs(rep)}")
        assert rep == [(0x00, c) for c in codes], hexs(rep)
        assert kb.sent == codes and not kb.aborts and not kb.cmds, (kb.sent, kb.aborts, kb.cmds)
        kb.stop()
    assert await late(b) == (0, 0)


@cocotb.test()
@no_late_at_end
async def test_ps2_host_send(dut):
    """Host firmware sends bytes from the FIFO: inhibit, request to send, ack; the
    keyboard model's answers come back."""
    b, clk, dat, mon, log = await start(dut, HOST_FW, ([0], [1]))
    kb = Keyboard(clk, dat)
    plan = [(0xED, [0xFA]), (0x02, [0xFA]), (0xEE, [0xEE]), (0xFF, [0xFA, 0xAA]), (0xFE, [0xAA]),
            (0xF4, [0xFA])]
    for cmd, want in plan:
        await b.send([cmd])
        rep = await reports(b, 1 + len(want))
        dut._log.info(f"PS2 host send {cmd:02x}: {hexs(rep)}")
        assert rep == [(0x80, cmd)] + [(0x00, w) for w in want], hexs(rep)
    assert kb.cmds == [(c, True, True) for c, _ in plan], kb.cmds
    errors, stats = list(kb.errors), {}
    check_host_send(log, kb, mon.pulls[0], errors, stats)
    dut._log.info(f"PS2 host inhibit before each request to send {span(stats['inhibit'])} us; errors {len(errors)}")
    assert not errors, errors[:5]
    assert await late(b) == (0, 0)


@cocotb.test()
@no_late_at_end
async def test_ps2_host_parity(dut):
    """A byte with the wrong parity: the host reports it and asks for it again (0xFE)."""
    b, clk, dat, mon, log = await start(dut, HOST_FW, ([0], [1]))
    kb = Keyboard(clk, dat)
    kb.press(0x12)
    assert await reports(b, 1) == [(0x00, 0x12)]
    kb.corrupt = 1
    kb.press(0x1C)
    rep = await reports(b, 3)
    dut._log.info(f"PS2 host parity error on 0x1c: {hexs(rep)}; keyboard got {kb.cmds}")
    assert rep == [(0x01, 0x1C), (0x80, 0xFE), (0x00, 0x1C)], hexs(rep)
    assert kb.cmds == [(0xFE, True, True)]
    errors, stats = [], {}
    check_host_send(log, kb, mon.pulls[0], errors, stats)
    assert not errors, errors[:5]


@cocotb.test()
@no_late_at_end
async def test_ps2_host_inhibit_mid_frame(dut):
    """A byte for the device arrives while the keyboard is sending: the host inhibits in
    the middle of the frame, sends, and the keyboard drops its buffer."""
    b, clk, dat, mon, log = await start(dut, HOST_FW, ([0], [1]))
    kb = Keyboard(clk, dat)
    kb.press(0x1C, 0x32)
    await kb.wait_clocks(3)
    await b.send([0xEE])
    rep = await reports(b, 2)
    await wait_us(3000)
    count = (await b.status())[3] & 7
    dut._log.info(f"PS2 host inhibit mid frame: keyboard aborts {kb.aborts}, keyboard got {kb.cmds}, "
                  f"reports {hexs(rep)}, bytes left {count}")
    assert kb.aborts and kb.aborts[0][0] == 0x1C and kb.aborts[0][1] < 11, kb.aborts
    assert kb.cmds == [(0xEE, True, True)]
    assert rep == [(0x80, 0xEE), (0x00, 0xEE)], hexs(rep)
    assert count == 0 and kb.sent == [0xEE], (count, kb.sent)
    errors, stats = [], {}
    check_host_send(log, kb, mon.pulls[0], errors, stats)
    assert not errors, errors[:5]


@cocotb.test()
@no_late_at_end
async def test_ps2_host_flow_control(dut):
    """The host FIFO is not read: the host holds CLK low when it is full, the keyboard
    keeps its bytes, and none is lost."""
    b, clk, dat, mon, log = await start(dut, HOST_FW, ([0], [1]))
    kb = Keyboard(clk, dat)
    codes = [0x15, 0x24, 0x2D, 0x2C, 0x35, 0x3C]
    kb.press(*codes)
    await wait_us(9000)
    held = [(s, e) for s, e in mon.pulls[0]] + ([(mon.since[0], now())] if mon.since[0] is not None else [])
    longest = max(((e - s) / US for s, e in held), default=0)
    sent_before = list(kb.sent)
    rep = await reports(b, len(codes))
    dut._log.info(f"PS2 host flow control: sent before reading {hexs(sent_before)}, CLK held low "
                  f"{longest:.0f} us, reports {hexs(rep)}")
    assert rep == [(0x00, c) for c in codes], hexs(rep)
    assert len(sent_before) == 3 and longest > 1000, (sent_before, longest)
    assert not kb.aborts, kb.aborts


@cocotb.test()
@no_late_at_end
async def test_ps2_host_no_device(dut):
    """Nothing on the bus: the host gives up after 15 ms and reports 0x82."""
    b, clk, dat, mon, log = await start(dut, HOST_FW, ([0], [1]))
    t0 = now()
    await b.send([0x55])
    rep = await reports(b, 1, 25)
    dut._log.info(f"PS2 host no device: {hexs(rep)} after {(now() - t0) / US:.0f} us")
    assert rep == [(0x82, 0x55)]
    assert clk.level() == 1 and dat.level() == 1


# ----------------------------------------------------------------- loopback


async def start_loop(dut):
    return await start(dut, LOOP_FW, ([0, 2], [1, 3]), harts=3)


@cocotb.test()
@no_late_at_end
async def test_ps2_loop(dut):
    """Two harts, host on P0/P1 and keyboard on P2/P3, wired together outside: keys,
    commands, echo, reset and resend, with the bus timing checked."""
    b, clk, dat, mon, log = await start_loop(dut)
    rep = await reports(b, 1, 5)
    keys = [0x1C, 0xF0, 0x1C, 0x29]
    for k in keys:
        await b.send([0x02, k])
        rep += await reports(b, 1)
    plan = [(0xED, [0xFA]), (0xEE, [0xEE]), (0xFF, [0xFA, 0xAA]), (0xFE, [0xAA]), (0x02, [0xFA])]
    want = [(0x00, 0xAA)] + [(0x00, k) for k in keys]
    for cmd, ans in plan:
        await b.send([0x01, cmd])
        rep += await reports(b, 1 + len(ans))
        want += [(0x80, cmd)] + [(0x00, a) for a in ans]
    dut._log.info(f"PS2 loop: {hexs(rep)}")
    assert rep == want, hexs(rep)
    await wait_us(200)  # the last frame's 11th clock
    # bus timing: device frames start with DAT falling while CLK has been high 50 us
    errors, stats = [], {}
    rises, falls = log.edges("C", 1), log.edges("C", 0)
    starts = []
    for t in log.edges("D", 0):
        pr = max((r for r in rises if r < t), default=0)
        pf = max((f for f in falls if f < t), default=-1)
        if pr > pf and t - pr >= 50 * US:  # not the host's request to send, not an ack
            starts.append(t)
    for t in starts:
        f1 = min(f for f in falls if f > t)
        check_device_frame(log, f1, errors, stats)
    dut._log.info(f"PS2 loop device frames {len(starts)}: low {span(stats['low'])} high {span(stats['high'])} "
                  f"setup {span(stats['setup'])} us; host inhibits "
                  f"{span([(e - s) / US for s, e in mon.pulls[0] if e - s > 60 * US])} us; errors {len(errors)}")
    assert len(starts) == sum(1 for s, _ in want if s == 0x00), len(starts)
    assert not errors, errors[:5]
    assert await late(b) == (0, 0)


@cocotb.test()
@no_late_at_end
async def test_ps2_loop_errors_and_inhibit(dut):
    """Loopback: a bit flipped on the wire (parity error, host asks for a resend), a host
    command in the middle of a device byte (inhibit, buffer cleared), and a key queued in
    the middle of a device byte (inhibit, the byte is sent again)."""
    b, clk, dat, mon, log = await start_loop(dut)
    assert await reports(b, 1, 5) == [(0x00, 0xAA)]

    async def after_start_bit(n):
        """Wait for a device start bit, then n clock falls."""
        while True:
            await FallingEdge(dat.line)
            if clk.level() == 1:
                break
        for _ in range(n):
            await FallingEdge(clk.line)

    # 1) 0x1C = 0b00011100: bit 2 is 1. Hold DAT low around the fall that carries it.
    task = cocotb.start_soon(after_start_bit(3))
    await b.send([0x02, 0x1C])
    await task
    await wait_us(65)
    dat.pull("noise", True)
    await wait_us(20)
    dat.pull("noise", False)
    rep = await reports(b, 3)
    dut._log.info(f"PS2 loop bit 2 of 0x1c forced low on the wire: {hexs(rep)}")
    assert rep == [(0x01, 0x18), (0x80, 0xFE), (0x00, 0x1C)], hexs(rep)

    # 2) a command while the device sends: inhibit, the device drops 0x1C and 0x32
    task = cocotb.start_soon(after_start_bit(3))
    await b.send([0x02, 0x1C, 0x02, 0x32])
    await task
    await b.send([0x01, 0xEE])
    rep = await reports(b, 2)
    await wait_us(3000)
    left = (await b.status())[3] & 7
    dut._log.info(f"PS2 loop command 0xee during 0x1c: {hexs(rep)}, bytes left {left}")
    assert rep == [(0x80, 0xEE), (0x00, 0xEE)] and left == 0, (hexs(rep), left)

    # 3) a key queued while the device sends: inhibit only, the device sends 0x1C again
    task = cocotb.start_soon(after_start_bit(3))
    await b.send([0x02, 0x1C])
    await task
    t = now()
    await b.send([0x02, 0x32])
    rep = await reports(b, 2)
    held = [(e - s) / US for s, e in mon.pulls[0] if s >= t]
    dut._log.info(f"PS2 loop key 0x32 queued during 0x1c: {hexs(rep)}, host CLK low {span(held)} us")
    assert rep == [(0x00, 0x1C), (0x00, 0x32)], hexs(rep)
    assert held and min(held) >= 100, held
    assert await late(b) == (0, 0)

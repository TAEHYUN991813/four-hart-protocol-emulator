# HDMI-CEC 펌웨어(cec.pe)를 Linux cec-pin.c 의 규격 시간으로 쓴 initiator/follower 모델(wired-AND 한 선), 중재, 재전송, clock 단위 폭으로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/cec.pe. Run from a private run directory (docs/cec.md),
COCOTB_TEST_MODULES=test_cec; CEC_FW selects another firmware file (controls).

The HDMI CEC specification was not read. The models are written from the times and
rules that the Linux kernel's bit-banging adapter states for it
(drivers/media/cec/core/cec-pin.c, include/media/cec.h):
- start bit: low 3.7 ms (3.5 to 3.9), total 4.5 ms (4.3 to 4.7)
- data bit: a 0 is low 1.5 ms (1.3 to 1.7), a 1 low 0.6 ms (0.4 to 0.8), total 2.4 ms
  (2.05 to 2.75); a follower samples between 0.85 and 1.25 ms (the model samples at both
  ends and requires the same level, so a sender must hold its levels across the window)
- a block is 8 data bits MSB first, EOM, ACK; the header is initiator << 4 | destination
- the initiator sends the ACK bit as a 1; a follower addressed directly makes it a 0 by
  holding the line low to 1.5 ms; for a broadcast a follower that rejects makes it 0
- arbitration: an initiator that sends a 1 in the initiator address and samples 0 has
  lost and stops driving
- signal free time: 3 bit periods before a retransmission, 5 for a new initiator, 7 for
  the same initiator's next frame
Several models share P0 as a wired-AND. Only the host interface (n + bytes to send; two
bytes per event) is taken from the firmware header.

Time scales: real time in test_cec_realtime; elsewhere the firmware's step B divided by
SCALE (10), and the models' times likewise. Results are printed as 'CEC ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, FallingEdge, First, Lock, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

FW = os.environ.get("CEC_FW", os.path.join(HERE, "..", "firmware", "cec.pe"))
DP = 0
LA = 4                       # the chip's logical address (cec.pe default)
B_TICKS = 1250
SCALE = 10


def now():
    return get_sim_time("ps")


class Bus:
    """Wired-AND on P0; records every edge and the chip's own low drive with clocks."""

    def __init__(self, b, scale):
        self.b, self.scale = b, scale
        self.pull = set()
        self.line = b.line(DP)
        self.ev = []
        self.chip = []              # (clock, 1 = chip pulls low / 0 = chip lets go)
        cocotb.start_soon(self._rec())
        cocotb.start_soon(self._chip())

    def ms(self, t):
        return round(t * 1e9 / self.scale)          # ms -> ps on this time scale

    def set(self, who, low):
        (self.pull.add if low else self.pull.discard)(who)
        self.b.drive(DP, 0 if self.pull else None)

    def level(self):
        return int(self.line.value)

    async def _rec(self):
        while True:
            await Edge(self.line)
            self.ev.append((now(), self.level()))

    async def _chip(self):
        dut = self.b.dut
        last = 0
        while True:
            await First(Edge(dut.uio_oe), Edge(dut.uio_out))
            low = (int(dut.uio_oe.value) & 1) and not (int(dut.uio_out.value) & 1)
            if low != last:
                self.chip.append((round(now() / CLK_PS), int(low)))
                last = low


class Follower:
    """A CEC follower with logical address la: checks every start bit and data bit it
    sees against the windows above, ACKs blocks addressed to it (and, if reject, rejects
    broadcasts), and records the frames."""

    def __init__(self, bus, la, reject=False):
        self.bus, self.la, self.reject = bus, la, reject
        self.frames, self.errors = [], []
        self.on = True
        cocotb.start_soon(self._run())

    async def _fall(self, timeout_ms):
        if self.bus.level() == 0:
            return True
        t = Timer(self.bus.ms(timeout_ms), unit="ps")
        r = await First(FallingEdge(self.bus.line), t)
        return r is not t

    async def _run(self):
        bus = self.bus
        while True:
            await FallingEdge(bus.line)
            t0 = now()
            await RisingEdge(bus.line)
            low = (now() - t0) / bus.ms(1)
            if not 3.5 <= low <= 3.9:
                continue                         # not a start bit
            if not await self._fall(4.7 - low + 0.3):
                self.errors.append("no first data bit")
                continue
            total = (now() - t0) / bus.ms(1)
            if not 4.3 <= total <= 4.7:
                self.errors.append(f"start bit {total:.3f} ms")
            blocks, cur, k, dest = [], 0, 0, None
            while True:
                tf = now()
                ack_me = k == 9 and self.on and (dest == self.la or (self.reject and dest == 15))
                if ack_me:
                    bus.set(self, True)
                await Timer(bus.ms(0.85), unit="ps")
                early = bus.level()
                await Timer(bus.ms(0.40), unit="ps")
                late = bus.level()
                if early != late:
                    self.errors.append(f"bit {k} changes inside the sample window")
                if ack_me:
                    await Timer(bus.ms(1.5) - (now() - tf), unit="ps")
                    bus.set(self, False)
                if k < 8:
                    cur = (cur << 1) | early
                    if k == 7 and not blocks:
                        dest = cur & 15
                elif k == 8:
                    eom = early
                else:
                    blocks.append((cur, eom, early))
                if bus.level() == 0:
                    await RisingEdge(bus.line)
                rise = next((t for t, lv in bus.ev if t > tf and lv == 1), now())
                lowt = (rise - tf) / bus.ms(1)
                if k < 9 and not (0.4 <= lowt <= 0.8 or 1.3 <= lowt <= 1.7):
                    self.errors.append(f"bit {k} low {lowt:.3f} ms")
                if k == 9 and eom:
                    await Timer(max(1, round(tf + bus.ms(2.75) - now())), unit="ps")
                    break
                if not await self._fall(2.75 - (now() - tf) / bus.ms(1)):
                    if k != 9:                   # after an ACK bit: the initiator stopped
                        self.errors.append(f"frame cut after bit {k} of block {len(blocks)}")
                    break
                per = (now() - tf) / bus.ms(1)
                if not 2.05 <= per <= 2.75:
                    self.errors.append(f"bit {k} period {per:.3f} ms")
                k = 0 if k == 9 else k + 1
                if k == 0:
                    cur = 0
            self.frames.append(blocks)


class Initiator:
    """A CEC initiator on the wired-AND bus (times in ms on the bus's scale)."""

    def __init__(self, bus, name="ini"):
        self.bus, self.name = bus, name

    async def send(self, data, low1=0.6, low0=1.5, period=2.4, st_low=3.7, st_total=4.5,
                   sample=1.05, joined=False):
        """Returns ('ok' | 'nack' | 'lost', blocks sent, bit lost at)."""
        bus = self.bus
        t0 = now()
        if not joined:
            bus.set(self.name, True)
        await Timer(bus.ms(st_low) - (now() - t0), unit="ps")
        bus.set(self.name, False)
        await Timer(bus.ms(st_total) - (now() - t0), unit="ps")
        bcast = (data[0] & 15) == 15
        for i, v in enumerate(data):
            bits = [(v >> (7 - j)) & 1 for j in range(8)] + [int(i == len(data) - 1), 1]
            for k, bit in enumerate(bits):
                tf = now()
                bus.set(self.name, True)
                await Timer(bus.ms(low1 if bit else low0), unit="ps")
                if bit:
                    bus.set(self.name, False)
                    await Timer(bus.ms(sample - low1), unit="ps")
                    got = bus.level()
                    if i == 0 and k < 4 and got == 0:
                        return "lost", i, k
                    if k == 9 and got != (1 if bcast else 0):
                        await Timer(bus.ms(period) - (now() - tf), unit="ps")
                        return "nack", i, None
                else:
                    await Timer(bus.ms(low0 + 0.01) - (now() - tf), unit="ps")
                    bus.set(self.name, False)
                await Timer(max(1, round(tf + bus.ms(period) - now())), unit="ps")
        return "ok", len(data), None


async def load(b, scale):
    with open(FW, encoding="utf8") as f:
        text = f.read()
    bt = round(B_TICKS / scale)
    d = None if scale == 1 else {"BH": bt >> 8, "BL": bt & 0xFF, "BMH": (bt - 4) >> 8, "BML": (bt - 4) & 0xFF}
    words, _ = assemble(text, d)
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    return len(words)


def chip_widths(bus, t_from):
    """The chip's low pulses after clock t_from: list of (start clock, length in clocks)."""
    out, start = [], None
    for c, low in bus.chip:
        if c < t_from:
            continue
        if low:
            start = c
        elif start is not None:
            out.append((start, c - start))
            start = None
    return out


def check_tx_widths(pulses, scale, nbits):
    """Start bit low 74 steps then 90 in all; each bit 48 steps, low 12 or 30 (the ACK
    bit's 12 may be extended by a follower, so only the chip's own drive is checked)."""
    step = 2 * round(B_TICKS / scale)
    assert pulses[0][1] == 74 * step, f"start bit low {pulses[0][1]} clocks"
    starts = [p[0] for p in pulses]
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    assert gaps[0] == 90 * step, f"start bit {gaps[0]} clocks"
    assert all(g == 48 * step for g in gaps[1:nbits]), f"bit periods {gaps[1:nbits]}"
    assert all(p[1] in (12 * step, 30 * step) for p in pulses[1:nbits + 1]), \
        f"bit lows {[p[1] for p in pulses[1:nbits + 1]]}"


class Host:
    """The host SPI under one lock; a coroutine drains the chip's FIFO all the time
    (the firmware needs a host that reads at least every second event)."""

    def __init__(self, b):
        self.b, self.got, self.lock = b, [], Lock()
        cocotb.start_soon(self._run())

    async def xfer(self, data):
        async with self.lock:
            return await self.b.xfer(data)

    async def send(self, data):
        async with self.lock:
            await self.b.send(data)

    async def late(self):
        async with self.lock:
            return ((await self.b.status())[3] >> 3) & 1

    async def _run(self):
        while True:
            async with self.lock:
                n = (await self.b.status())[3] & 7
                if n:
                    self.got += (await self.b.xfer([0x21] + [0] * n))[1:]
            await Timer(20, unit="us")

    async def events(self, n, timeout_ms=60):
        t0 = now()
        while len(self.got) < 2 * n:
            assert now() - t0 < timeout_ms * 1e9, f"timeout, got {self.got}"
            await Timer(50, unit="us")
        ev = [(self.got[i], self.got[i + 1]) for i in range(0, 2 * n, 2)]
        del self.got[:2 * n]
        return ev


def free_before(bus, t_start):
    """Bit periods (2.4 ms) from the end of the last bit before t_start (its fall + 2.4 ms)."""
    last = max((t for t, lv in bus.ev if lv == 0 and t < t_start), default=0)
    return (t_start - last - bus.ms(2.4)) / bus.ms(2.4)


# ---------------------------------------------------------------- tests

@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_cec_transmit(dut):
    """Times / 10. The chip sends: Give Physical Address to the TV (0) which ACKs; a
    two-byte message to an absent device 8 (three attempts, NACK, 3 bit periods free
    before each retransmission); a broadcast (accepted); a broadcast that device 0
    rejects (NACK); a polling message (header only) to the TV. Exact widths of every
    bit the chip drives, the followers' window checks, and the signal free times."""
    b = Bench(dut)
    await b.start()
    bus = Bus(b, SCALE)
    tv = Follower(bus, 0)
    await load(b, SCALE)
    h = Host(b)
    await Timer(bus.ms(15), unit="ps")
    results = []

    async def tx(data, nev=1):
        c0 = round(now() / CLK_PS)
        n0 = len(tv.frames)
        await h.send([len(data)] + data)
        ev = await h.events(nev, timeout_ms=200)
        await Timer(bus.ms(3), unit="ps")
        return ev, c0, n0

    ev, c0, n0 = await tx([0x40, 0x83])
    assert ev == [(0x10, 1)], ev
    assert tv.frames[n0:] == [[(0x40, 0, 0), (0x83, 1, 0)]], tv.frames[n0:]
    check_tx_widths(chip_widths(bus, c0), SCALE, 20)
    results.append("direct ok")
    ev, c0, n0 = await tx([0x48, 0x36])
    assert ev == [(0x11, 3)], ev
    step = 2 * round(B_TICKS / SCALE)
    pulses = chip_widths(bus, c0)
    # the same initiator's next frame after its own ACKed frame: 7 free bit periods
    next_free = [free_before(bus, pulses[0][0] * CLK_PS)]
    dut._log.info(f"CEC nack attempts (start clock, low) in steps from the first: "
                  f"{[((p[0] - pulses[0][0]) / step, p[1] / step) for p in pulses]}")
    starts = [p for p in chip_widths(bus, c0) if p[1] == 74 * 2 * round(B_TICKS / SCALE)]
    assert len(starts) == 3, starts
    for s in starts[1:]:
        fb = free_before(bus, s[0] * CLK_PS)
        assert 3.0 <= fb <= 3.05, f"retransmission after {fb:.3f} bit periods"
    results.append(f"absent: 3 attempts, gaps {[round(free_before(bus, s[0] * CLK_PS), 3) for s in starts[1:]]}")
    ev, c0, n0 = await tx([0x4F, 0x84, 0x10, 0x00, 0x04])
    assert ev == [(0x10, 1)], ev
    assert [x[0] for x in tv.frames[n0][:]] == [0x4F, 0x84, 0x10, 0x00, 0x04]
    tv.reject = True
    ev, c0, n0 = await tx([0x4F, 0x36])
    assert ev == [(0x11, 3)], ev
    next_free.append(free_before(bus, chip_widths(bus, c0)[0][0] * CLK_PS))  # after the accepted broadcast
    assert all(f >= 7.0 for f in next_free), \
        f"the chip's next frame {[round(f, 3) for f in next_free]} bit periods after its own ACKed frame, want 7"
    results.append(f"next frame after its own ACKed one: {[round(f, 3) for f in next_free]} bit periods free")
    tv.reject = False
    ev, c0, n0 = await tx([0x40])
    assert ev == [(0x10, 1)], ev
    assert tv.frames[n0:] == [[(0x40, 1, 0)]]
    assert not tv.errors, tv.errors
    dut._log.info(f"CEC transmit: {results}; {len(tv.frames)} frames seen by the TV model")
    assert await h.late() == 0, "late flag"


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_cec_transmit_longest(dut):
    """Times / 10. The longest message (16 blocks) with data bytes of all ones and all
    zeros, ACKed by the TV. tools/petime.py reports a late `twait` in the bit engine on a
    path where the shift loop at `tb0` runs 255 times (docs/petime.md); the loop count is
    the bit number BITK. BITK is read from the data memory all through the frame and
    never exceeds 9, bit 7 of every byte (the longest real loop) is sent, and the late
    flag stays 0."""
    BITK = 6
    b = Bench(dut)
    await b.start()
    bus = Bus(b, SCALE)
    tv = Follower(bus, 0)
    await load(b, SCALE)
    h = Host(b)
    await Timer(bus.ms(15), unit="ps")
    data = [0x40] + [0xFF, 0x00, 0x01, 0x80, 0xAA, 0x55, 0xFE, 0x7F] + [0xFF] * 7
    seen = set()

    async def watch():
        while True:
            seen.add((await h.xfer([0x13, BITK, 0]))[2])
            await Timer(bus.ms(0.2), unit="ps")

    w = cocotb.start_soon(watch())
    c0 = round(now() / CLK_PS)
    await h.send([len(data)] + data)
    ev = await h.events(1, timeout_ms=300)
    await Timer(bus.ms(3), unit="ps")
    w.cancel()
    assert ev == [(0x10, 1)], ev
    assert [x[0] for x in tv.frames[-1]] == data and not tv.errors, (tv.frames[-1], tv.errors)
    check_tx_widths(chip_widths(bus, c0), SCALE, 10 * len(data))
    assert seen == set(range(10)), f"BITK values seen {sorted(seen)}"
    assert await h.late() == 0, "late flag"
    dut._log.info(f"CEC longest: 16 blocks sent and ACKed, every bit width exact, BITK values seen "
                  f"{sorted(seen)}, late flag 0")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_cec_receive(dut):
    """Times / 10. An initiator model (TV, 0) sends to the chip (4): at nominal times,
    at the window edges (start low 3.5 and 3.9 ms, totals 4.3 and 4.7, ones low 0.4 and
    0.8, zeros 1.3 and 1.7, periods 2.05 and 2.75); a broadcast; a message to another
    device (5, not ACKed, not reported); a start bit 3.2 ms low (ignored, counted in
    SERR, no ACK); a bit held low past 2.05 ms (event 0x08 3)."""
    b = Bench(dut)
    await b.start()
    bus = Bus(b, SCALE)
    await load(b, SCALE)
    h = Host(b)
    tv = Initiator(bus, "tv")
    await Timer(bus.ms(15), unit="ps")
    log = []

    async def send(data, **kw):
        r = await tv.send(data, **kw)
        await Timer(bus.ms(2.4 * 7), unit="ps")
        return r

    r = await send([0x04, 0x8F])                                   # Give Device Power Status
    assert r == ("ok", 2, None), r
    assert await h.events(2) == [(0x05, 0x04), (0x03, 0x8F)]
    for kw in (dict(st_low=3.5, st_total=4.3, low1=0.4, low0=1.3, period=2.05),
               dict(st_low=3.9, st_total=4.7, low1=0.8, low0=1.7, period=2.75)):
        t0 = now()
        r = await send([0x04, 0x44, 0x41], **kw)
        if r != ("ok", 3, None):
            evs = [(round((t - t0) / bus.ms(1), 4), lv) for t, lv in bus.ev if t >= t0][:60]
            dut._log.info(f"CEC debug edges (ms, level): {evs}")
            dut._log.info(f"CEC debug chip drive: {[(c, l) for c, l in bus.chip if c * CLK_PS >= t0][:20]}")
        assert r == ("ok", 3, None), (kw, r)
        assert await h.events(3) == [(0x05, 0x04), (0x01, 0x44), (0x03, 0x41)], kw
        log.append(f"edges {kw['period']} ms ok")
    r = await send([0x0F, 0x36])                                   # broadcast Standby
    assert r == ("ok", 2, None), r
    assert await h.events(2) == [(0x05, 0x0F), (0x03, 0x36)]
    r = await send([0x05, 0x8F])                                   # to device 5: nobody
    assert r == ("nack", 0, None), r
    serr = (await h.xfer([0x13, 10, 0]))[2]
    r = await send([0x04], st_low=3.2)
    assert r[0] == "nack", r                                       # no start bit: no ACK
    assert (await h.xfer([0x13, 10, 0]))[2] > serr
    # a bit held low past 2.05 ms: the TV pulls the line for 2.2 ms in bit 3
    t0 = now()
    bus.set("tv", True)
    await Timer(bus.ms(3.7), unit="ps")
    bus.set("tv", False)
    await Timer(bus.ms(0.8), unit="ps")
    for k in range(4):
        tf = now()
        bus.set("tv", True)
        await Timer(bus.ms(2.2 if k == 3 else 0.6), unit="ps")
        bus.set("tv", False)
        await Timer(max(1, round(tf + bus.ms(2.4) - now())), unit="ps")
    await Timer(bus.ms(10), unit="ps")
    assert await h.events(1) == [(0x08, 3)]
    # the chip's ACK pulses: the line low from the TV's fall to 1.5 ms (a 0 bit: 1.3 to
    # 1.7 ms), one for each of the 8 blocks sent directly to the chip
    acks = []
    for c, n in chip_widths(bus, 0):
        fall = max(t for t, lv in bus.ev if lv == 0 and t <= c * CLK_PS)
        acks.append(round(((c + n) * CLK_PS - fall) / bus.ms(1), 4))
    assert len(acks) == 8 and all(1.3 <= a <= 1.7 for a in acks), f"ACK lows of the chip {acks} ms (x 10)"
    log.append(f"8 ACKs low {min(acks)} to {max(acks)} ms after the bit's fall")
    dut._log.info(f"CEC receive: {log}; all events as expected")
    assert await h.late() == 0, "late flag"


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_cec_arbitration(dut):
    """Times / 10. The chip (initiator 4) and a model start in the same moment. Against
    a TV (0) sending to 4 the chip loses at the second header bit, reports status 2,
    then receives the TV's message and ACKs it. Against device 8 the model loses at the
    first bit and the chip's message to the TV goes through."""
    b = Bench(dut)
    await b.start()
    bus = Bus(b, SCALE)
    await load(b, SCALE)
    h = Host(b)
    tvf = Follower(bus, 0)
    await Timer(bus.ms(15), unit="ps")
    other = Initiator(bus, "tv")
    tvf.on = False                          # the TV is the other initiator here
    await h.send([2, 0x40, 0x83])
    await FallingEdge(bus.line)
    r = await other.send([0x04, 0x8F], joined=False)
    assert r == ("ok", 2, None), r
    assert await h.events(3) == [(0x12, 1), (0x05, 0x04), (0x03, 0x8F)]
    await Timer(bus.ms(2.4 * 7), unit="ps")
    tvf.on = True
    pb = Initiator(bus, "pb8")
    n0 = len(tvf.frames)
    await h.send([2, 0x40, 0x83])
    await FallingEdge(bus.line)
    r = await pb.send([0x80, 0x36])
    assert r[0] == "lost" and r[2] == 0, r
    assert await h.events(1, timeout_ms=200) == [(0x10, 1)]
    assert tvf.frames[n0:] == [[(0x40, 0, 0), (0x83, 1, 0)]], tvf.frames[n0:]
    assert not tvf.errors, tvf.errors
    dut._log.info("CEC arbitration: lost to 0 at header bit 1, won against 8 at bit 0")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_cec_realtime(dut):
    """Real time (B = 50 us): the chip sends Give Physical Address to the TV model, and
    the TV sends a polling message to the chip. Widths exact to the clock."""
    b = Bench(dut)
    await b.start()
    bus = Bus(b, 1)
    tv = Follower(bus, 0)
    await load(b, 1)
    h = Host(b)
    await Timer(13, unit="ms")
    c0 = round(now() / CLK_PS)
    await h.send([2, 0x40, 0x83])
    assert await h.events(1, timeout_ms=150) == [(0x10, 1)]
    await Timer(3, unit="ms")                   # the follower model closes the frame at 2.75 ms
    check_tx_widths(chip_widths(bus, c0), 1, 20)
    assert tv.frames == [[(0x40, 0, 0), (0x83, 1, 0)]], tv.frames
    await Timer(20, unit="ms")
    ini = Initiator(bus, "tv")
    r = await ini.send([0x04])
    assert r == ("ok", 1, None), r
    assert await h.events(1, timeout_ms=30) == [(0x07, 0x04)]
    assert not tv.errors, tv.errors
    dut._log.info("CEC realtime: Give Physical Address ACKed, polling message ACKed")

# TI SLUA408A 원문으로 쓴 HDQ 한 선 버스의 host 모형과 device 모형(시간 표 1 의 모든 값을 재고 판정)
# SPDX-License-Identifier: Apache-2.0
"""The two sides of the HDQ single-wire interface, written from one source:

  TI application report SLUA408A, "HDQ Communication Basics", December 2006, revised
  September 2008 (docs/sources.tsv, pick hdq). Page, figure and table numbers are its.

What the source says and the model does
- One open-drain wire with a passive pull-up; it is high when neither side pulls it low (p. 1).
- The host sends a command byte. It tells the device to store the next eight bits in the
  register it names (write), or to output the eight bits of that register (read) (p. 1).
- Command and data go least-significant bit first; the first 7 bits of the command are the
  register address, the last one is the R/W bit (p. 1).
- R/W is 0 for a read. The text does not say it; Figure 1 (p. 1), "Typical HDQ Read Cycle",
  draws it: after the break come a narrow low, four wide ones and two narrow ones (address
  bits 1 0 0 0 0 1 1, register 0x61), the R/W bit is a wide low (0), and the data are eight
  wide lows (0x00). So a write has R/W = 1. TI's data sheet of a part of Table 1 says it in
  words: "A 1 indicates a write command" (bq2019, SLUS465E, p. 14; nothing else is taken from
  it, and its timing table, p. 5, has the same limits as those below).
- Every bit starts with a fall and returns to high in its bit time: a short low is a 1, a
  long low a 0 (Figures 3 and 4, p. 3).
- A low of t(B) or more is a break and resets the device's engine, also in the middle of a
  communication; the next communication can begin t(BR) after it (Break, p. 2).
- The line may stay high for any time between two bits that the host sends (p. 1 and p. 5).
- t(RSPS) runs from the fall of the R/W bit to the fall of the first data bit (p. 1).
"""
import random

import cocotb
from cocotb.triggers import FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time

US = 1_000_000  # ps
PIN = 0         # the HDQ line is P0

# Table 1, "Timing Comparison" (p. 4), in us; (min, max), or the minimum alone where the table
# has no maximum.
T_B = 190           # t(B), All
T_BR = 40           # t(BR), All
T_HW1 = (32, 50)    # t(HW1): min bq2019 and bq262x0, the width note (1) recommends; max All (tDSU)
T_HW0 = (100, 145)  # t(HW0): min tDH "All" and bq2019, bq262x0, bq26500; max All (tSSU). Note (3):
                    # a host that keeps 100 us also suits the parts with 86 us
T_CYCH = 190        # t(CYCH), All
T_DW1 = (32, 50)    # t(DW1), All (tSTRB, tDSUB)
T_DW0 = (80, 145)   # t(DW0), All (tDV, tSSUB)
T_CYCD = (190, 250)  # t(CYCD), All but bq2650x
T_CYCD_BQ2650X = 260  # t(CYCD) max of the bq2650x, note (4): a host must wait this long for them
T_RSPS = (190, 320)  # t(RSPS), All

# "Using UART Interface to HDQ" (p. 5 and 6): 57,600 baud, 11 bits a word. 0xFE is low for the
# start bit and one data bit (34.6 us in the text) and is a 1, 0xC0 for the start bit and six
# (121.5 us) and is a 0; the word takes 190.9 us.
UART_BIT = 1e6 / 57600
UART_LOW1, UART_LOW0, UART_CYCLE = 2 * UART_BIT, 7 * UART_BIT, 11 * UART_BIT


def now():
    return round(get_sim_time("ps"))


def ps(us):
    return round(us * US)


async def until(t):
    if t > now():
        await Timer(t - now(), unit="ps")


def lsb_first(value, n=8):
    return [(value >> i) & 1 for i in range(n)]


def from_lsb_first(bits):
    return sum(b << i for i, b in enumerate(bits))


def uart_rule(low_us):
    """The bit a UART host reads from a low of this width (p. 6): it samples in the middle of
    its bits, and a byte above 0xF8 is a 1, any other a 0."""
    byte = from_lsb_first([int((1.5 + i) * UART_BIT >= low_us) for i in range(8)])
    return int(byte > 0xF8)


class Bus:
    """The test side of the wire: low while one of the models pulls it, released otherwise
    (never driven high). The pull-up is the one of tb.v."""

    def __init__(self, b):
        self.b = b
        self.pullers = set()
        self.line = b.line(PIN)
        self.tasks = []

    def stop(self):
        """End the models on this wire and release it."""
        for t in self.tasks:
            t.cancel()
        self.b.drive(PIN, None)

    def pull(self, who, low):
        if low:
            self.pullers.add(who)
        else:
            self.pullers.discard(who)
        self.b.drive(PIN, 0 if self.pullers else None)

    def level(self):
        return int(self.line.value)


class Side:
    """What the two models share: the error list and the measured times."""
    WRITE = 1                                  # R/W bit of a write command
    order = staticmethod(lsb_first)
    value = staticmethod(from_lsb_first)

    def __init__(self, bus, names):
        self.bus = bus
        self.errors = []
        self.times = {n: [] for n in names}    # us, every value measured on the line

    def measure(self, name, t, lo, hi=None):
        """Record a time in ps and compare it with the limits in us (both ends allowed)."""
        self.times[name].append(t / US)
        if t < ps(lo) or (hi is not None and t > ps(hi)):
            limits = f"{lo} to {hi} us" if hi is not None else f"{lo} us or more"
            self.errors.append(f"t({name}) = {t / US:.3f} us at {now() / US:.1f} us, not {limits}")

    def bit(self, low, one, zero, names):
        """The bit of a low of this many ps; a width outside both windows is an error."""
        for v, (lo, hi), name in ((1, one, names[0]), (0, zero, names[1])):
            if ps(lo) <= low <= ps(hi):
                self.times[name].append(low / US)
                return v
        self.errors.append(f"low of {low / US:.3f} us at {now() / US:.1f} us is neither {names[0]} "
                           f"{one} nor {names[1]} {zero}")
        return int(low < ps((one[1] + zero[0]) / 2))

    def ranges(self):
        return {n: (round(min(v), 2), round(max(v), 2)) for n, v in self.times.items() if v}


class HdqHost(Side):
    """The host: break, command, data; reads the device's bits and measures them. Times in us.
    The default bit times are those of the source's UART host (p. 5)."""

    def __init__(self, bus, hw1=UART_LOW1, hw0=UART_LOW0, cych=UART_CYCLE, b=250, br=80,
                 cycd_max=T_CYCD[1], patience=100):
        super().__init__(bus, ("RSPS", "DW1", "DW0", "CYCD"))
        self.hw1, self.hw0, self.cych, self.b, self.br = hw1, hw0, cych, b, br
        self.cycd_max = cycd_max
        self.patience = patience  # how long after the latest legal time it still waits, to measure a late bit
        self.low = False
        self.t_next = 0           # earliest start of the host's next low
        self.t_fall = 0           # start of the last bit on the line
        self.foreign = 0          # falls while the host does not pull: the device's
        self.accepted = 0         # those that were bits of a response
        bus.tasks.append(cocotb.start_soon(self._watch()))

    async def _watch(self):
        while True:
            await FallingEdge(self.bus.line)
            if not self.low:
                self.foreign += 1

    async def _pulse(self, us, interrupt=False):
        """Pull the line for `us`, not before t_next. Returns its start and end."""
        await until(self.t_next)
        if self.bus.level() == 0 and not interrupt:
            self.errors.append(f"line held low by the device at {now() / US:.1f} us, before the host's low")
        t0 = now()
        self.low = True
        self.bus.pull(self, True)
        await until(t0 + ps(us))
        self.low = False
        self.bus.pull(self, False)
        t1 = now()
        await Timer(1, unit="ns")
        if self.bus.level() == 0:
            self.errors.append(f"line still low at {now() / US:.1f} us, after the host's release")
        return t0, t1

    async def brk(self, us=None, interrupt=False):
        _, t1 = await self._pulse(self.b if us is None else us, interrupt)
        self.t_next = t1 + ps(self.br)

    async def send(self, bits, gaps=None, first=0):
        """Host bits. gaps: {bit number of the communication: extra high time after it}."""
        for i, v in enumerate(bits, first):
            self.t_fall, _ = await self._pulse(self.hw1 if v else self.hw0)
            self.t_next = self.t_fall + ps(self.cych + (gaps or {}).get(i, 0))

    def command(self, addr, write):
        return self.order(addr, 7) + [self.WRITE if write else 1 - self.WRITE]

    async def write(self, addr, value, gaps=None):
        await self.brk()
        await self.send(self.command(addr, True), gaps)
        await self.send(self.order(value), gaps, first=8)

    async def read(self, addr, gaps=None, brk=True):
        """(0, data), or (1, None) when the device does not send its eight bits."""
        if brk:
            await self.brk()
        await self.send(self.command(addr, False), gaps)
        bits = await self._response()
        return (0, self.value(bits)) if len(bits) == 8 else (1, None)

    async def read_break(self, addr, bit, after, brk=True):
        """A read that the host restarts with a break of t(B) min, `after` us from the fall of
        data bit `bit` (1 to 8), or of the R/W bit for 0. The break is the one of the next
        communication, which is called with brk=False."""
        if brk:
            await self.brk()
        await self.send(self.command(addr, False))
        seen = self.accepted
        if bit:
            await self._response(stop=bit)
        if self.accepted - seen != bit:
            self.errors.append(f"{self.accepted - seen} data bits, not {bit}, up to {now() / US:.1f} us")
        self.t_next = self.t_fall + ps(after)
        await self.brk(T_B, interrupt=True)

    async def _edge(self, trigger, deadline):
        fired = await First(trigger, Timer(max(1, deadline - now()), unit="ps"))
        return None if isinstance(fired, Timer) else now()

    async def _response(self, stop=None):
        bits = []
        for i in range(8):
            name, lo, hi = ("RSPS", *T_RSPS) if i == 0 else ("CYCD", T_CYCD[0], self.cycd_max)
            fall = await self._edge(FallingEdge(self.bus.line), self.t_fall + ps(hi + self.patience))
            if fall is None:
                self.t_next = now()
                return bits
            self.accepted += 1
            self.measure(name, fall - self.t_fall, lo, hi)
            self.t_fall = fall
            if stop == i + 1:
                return bits
            rise = await self._edge(RisingEdge(self.bus.line), fall + ps(1000))
            if rise is None:
                self.errors.append(f"data bit {i} held low for more than 1 ms")
                return bits
            bits.append(self.bit(rise - fall, T_DW1, T_DW0, ("DW1", "DW0")))
            if uart_rule((rise - fall) / US) != bits[-1]:
                self.errors.append(f"a UART host (p. 6) reads data bit {i} as {1 - bits[-1]}")
        self.t_next = self.t_fall + ps(self.cycd_max)  # the end of the last bit at the latest
        return bits

    def quiet(self):
        """The device pulled the line for the bits of its responses only."""
        if self.foreign != self.accepted:
            self.errors.append(f"{self.foreign} lows of the device, {self.accepted} of them bits of a response")


class HdqDevice(Side):
    """The device (battery gauge): 128 registers of 8 bits. Measures every low of the host.
    A time in us is a number or a (low, high) pair, drawn anew for every bit."""

    def __init__(self, bus, regs, rsps=250, dw1=40, dw0=110, cycd=220, b_min=T_B, seed=408):
        super().__init__(bus, ("B", "BR", "HW1", "HW0", "CYCH"))
        self.regs = list(regs)
        self.t = {"rsps": rsps, "dw1": dw1, "dw0": dw0, "cycd": cycd}
        self.b_min = b_min
        self.rng = random.Random(seed)
        self.answer = 8        # data bits it sends to a read; 0: no device on the line
        self.reads, self.writes = [], []
        self.bits = []
        self.t_break = None    # end of the break before this communication
        self.t_host = None     # start of the host's last bit
        bus.tasks.append(cocotb.start_soon(self._run()))

    def _draw(self, name):
        v = self.t[name]
        return ps(self.rng.uniform(*v) if isinstance(v, tuple) else v)

    async def _run(self):
        t0 = None
        while True:
            if t0 is None:
                await FallingEdge(self.bus.line)
                t0 = now()
            if self.bus.level() == 0:
                await RisingEdge(self.bus.line)
            t0 = await self._low(t0, now())

    async def _low(self, t0, t1):
        """One low of the host. Returns the start of the low that ended a response early."""
        if self.t_host is not None:
            self.measure("CYCH", t0 - self.t_host, T_CYCH)
        if t1 - t0 >= ps(self.b_min):
            self.times["B"].append((t1 - t0) / US)
            self.reset(t1)
            return None
        if self.t_break is None:
            self.errors.append(f"host bit at {t0 / US:.1f} us with no break before the communication")
        elif not self.bits:
            self.measure("BR", t0 - self.t_break, T_BR)
        self.t_host = t0
        self.bits.append(self.bit(t1 - t0, T_HW1, T_HW0, ("HW1", "HW0")))
        addr = self.value(self.bits[:7])
        if len(self.bits) == 8 and self.bits[7] != self.WRITE:
            self.reads.append(addr)
            self.done()
            self.t_host = None
            return await self._respond(addr, t0)
        if len(self.bits) == 16:
            self.regs[addr] = self.value(self.bits[8:])
            self.writes.append((addr, self.regs[addr]))
            self.done()
        return None

    def reset(self, t):
        self.bits, self.t_break, self.t_host = [], t, None

    def done(self):
        """Communication complete: the next one starts with a break (Break, p. 2)."""
        self.bits, self.t_break = [], None

    async def _respond(self, addr, t_rw):
        fall = t_rw + self._draw("rsps")
        for v in self.order(self.regs[addr])[:self.answer]:
            fired = await First(FallingEdge(self.bus.line), Timer(max(1, fall - now()), unit="ps"))
            if not isinstance(fired, Timer):
                return now()                       # the host pulls the line: a break
            self.bus.pull(self, True)
            await until(fall + self._draw("dw1" if v else "dw0"))
            self.bus.pull(self, False)
            await Timer(1, unit="ns")
            if self.bus.level() == 0:
                return fall                        # the host has pulled it meanwhile
            fall += self._draw("cycd")
        return None

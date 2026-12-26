# inv_dp 노드 모형: 칩 자리에서 글(spec.md)대로 프레임을 받고 답하고 컴퓨터에 보고, 일부러 틀리는 동작도 고를 수 있음
"""class Node(side, pc): a simple model of the node, on the four functions drive, line, level and other of its side.

It shares no code with the partner model, so that a slip in one of the two shows up against the other. What the text leaves
to the node is a value of the class that every argument of the same name replaces: a number, or a pair (lowest, highest)
from which each use draws. `mistake` names something that the node does wrong on purpose, for the tests of the partner."""
import random
from collections import deque

import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

WRITE, ASK, ACK, DATA, NONE = 1, 2, 3, 4, 5
A_B = {"1": (1, 0), "0": (0, 1), "-": (0, 0), None: (None, None)}


def now():
    return round(get_sim_time("ns"))


async def until(t):
    if t > now():
        await Timer(t - now(), "ns")


class LowGap(Exception):
    """Both wires have been low for about 35 us in the middle of a frame."""


class Wrong(Exception):
    """The frame is wrong; the argument is the error code."""


def crc_step(crc, value, bits):
    for i in range(bits):
        top = crc >> 11 & 1
        crc = crc << 1 & 0xFFF
        if top != value >> i & 1:
            crc ^= 0xE09
    return crc


def number(bits):
    """The value of bits that came least significant first."""
    return sum(b << i for i, b in enumerate(bits))


class Node:
    # what the node sends, us
    gap, mark, bit, space = 52.0, 26.0, 26.0, 365.0
    wobble = 0.0                    # by which a change misses the grid
    skew = 0                        # ns by which B follows A
    # turning round, us after E
    answer, release = 230.0, 40.0
    # receiving, in bit times of the partner
    look, end = 0.5, 18.5           # the look at a bit; no start edge until then: error 02
    # receiving, us
    short = 0.0                     # by which its bit time comes out shorter than M / 7
    low_gap = 35.0                  # both wires low for so long are a low gap (30 to 42 are allowed)
    first = 100.0                   # until then edge 0 has to come (100 to 130)
    closest, farthest = 20.0, 33.0  # distances of the edges (from 18 to 20 on, up to 33 to 35)
    shortest, longest = 150.0, 217.0        # M (from 145 to 150 on, up to 217 to 224)
    doubt = 0.0                     # so long after a look at both wires low it still waits for a low gap before error 03
    late = False                    # it says what is wrong only at the latest moment that the text allows
    # the computer, us
    report, take = 15.0, 5.0        # from a cause to its report; from a complete command to its effect
    choose = 20.0                   # so long before a character ends the node chooses the next one
    decide = -200.0                 # so long before E it chooses its answer (below 0: after E)
    # readings that the text leaves open
    eager = False                   # W, D and U are reported when the stop bit starts, before the look at it
    patient = False                 # a low gap inside the mark or the preamble is error 02, not 05
    mistake = ""

    def __init__(self, side, pc, pins=(0, 1), seed=1, **change):
        for name, value in change.items():
            assert hasattr(Node, name), name
            setattr(self, name, value)
        self.side, self.pc, (self.a, self.b), self.rng = side, pc, pins, random.Random(seed)
        self.store = self.urgent = None
        self.filled = self.since = 0    # when the store was filled, when the urgent byte came
        self.enough = self.us("low_gap")        # both wires low for so many ns are a low gap
        self.low = None             # since when both wires are low
        self.edges = deque()        # the times at which A changed
        self.moved, self.said = Event(), Event()
        self.reports = deque()      # [the time to give it to the computer, its bytes or None as long as they are open]
        self.sending = False
        if self.mistake == "drives at rest":
            self.drive("1")
        self.tasks = [cocotb.start_soon(t) for t in (
            self.watch(self.a), self.watch(self.b), self.wires(), self.commands(), self.reporter())]

    def stop(self):
        for t in self.tasks:
            t.cancel()
        self.drive(None)

    def pick(self, name):
        """One of the values above."""
        v = getattr(self, name)
        return self.rng.uniform(*v) if isinstance(v, tuple) else v

    def us(self, name):
        """One of the values above that are in us, as ns."""
        return round(self.pick(name) * 1000)

    # ---- the wires
    def drive(self, level):
        for pin, value in zip((self.a, self.b), A_B[level]):
            self.side.drive(pin, value)

    def levels(self):
        try:
            return self.side.level(self.a), self.side.level(self.b)
        except ValueError:          # both sides drive (tb_wires.v)
            return 1, 1

    async def watch(self, pin):
        while True:
            await self.side.line(pin).value_change
            if self.levels() == (0, 0):
                self.low = now() if self.low is None else self.low
            else:
                self.low = None
            if pin == self.a:
                self.edges.append(now())
            self.moved.set()

    def is_gap(self):
        return self.low is not None and now() - self.low >= self.enough

    async def change(self, limit):
        """Waits for a change of a wire, at most until the time limit; also wakes up when a low gap becomes real."""
        if self.low is not None and not self.is_gap():
            limit = min(limit, self.low + self.enough) if limit is not None else self.low + self.enough
        self.moved.clear()
        if limit is None:
            await self.moved.wait()
        elif limit > now():
            await First(self.moved.wait(), Timer(limit - now(), "ns"))

    async def wait(self, t):
        """Waits for the time t. A low gap ends the frame."""
        while True:
            if self.is_gap():
                raise LowGap
            if now() >= t:
                return
            await self.change(t)

    async def edge(self, t):
        """The time of the next change of A, None if there is none until the time t. A low gap ends the frame."""
        while not self.edges:
            if self.is_gap():
                raise LowGap
            if now() >= t:
                return None
            await self.change(t)
        return self.edges.popleft()

    # ---- receiving
    async def wires(self):
        real = False                # a low gap has already been seen, in the middle of the frame before
        while True:
            try:
                while not real and not self.is_gap():
                    await self.change(None)
                real = False
                kind, e = await self.frame()
            except LowGap:
                self.say([0x45, 2], now())
                real = True
            except Wrong as fault:
                self.say([0x45, fault.args[0]], now())
                if self.mistake == "answers wrong frames":
                    await self.reply(WRITE, now())
            else:
                await self.reply(kind, e)
                if self.mistake == "sends twice":
                    await Timer(400, "us")
                    if self.low is None:
                        await self.reply(kind, now())

    async def refuse(self, code, latest):
        """The frame is wrong. latest: the last moment at which the text allows the node to see it."""
        if self.late:
            await self.wait(latest)
        raise Wrong(code)

    async def preamble(self):
        """Edge 0 to the header's start edge. Returns the bit time and that start edge."""
        while self.low is not None:
            await self.change(None)
        self.edges.clear()
        limit = now() + self.us("first")
        last = first = await self.edge(limit if self.mistake != "waits for edge 0" else 10**12)
        if first is None or first > limit:
            raise Wrong(5)
        for k in range(1, 9):
            t = await self.edge(last + self.us("farthest"))
            if t is None and self.patient:
                while self.low is not None:
                    await self.wait(self.low + self.enough)
            if t is None or t - last < self.us("closest"):
                await self.refuse(5, first + 270000)
            last = t
            if k == 7:
                m = t - first
                if not self.us("shortest") <= m <= self.us("longest"):
                    await self.refuse(5, first + 270000)
        return m / 7 - self.short * 1000, last

    async def bits(self, s, t, which):
        """The levels of the bits `which` of the character that starts at s: 1 or 0 each."""
        got = []
        for k in which:
            await self.wait(s + round((k + self.pick("look")) * t))
            a, b = self.levels()
            if a == b:
                decided = now() + (self.us("doubt") if self.low is not None else 0)
                while self.low is not None:
                    await self.wait(self.low + self.enough)
                await self.wait(decided)
                raise Wrong(3)
            got.append(a)
        return got

    async def character(self, s, t):
        """The 12 data bits in the order in which they come. The stop bit is still to be looked at."""
        if await self.bits(s, t, [0]) != [0]:
            raise Wrong(3)
        return await self.bits(s, t, range(1, 13))

    async def stop_bit(self, s, t, report=None, eager=False):
        """Looks at the stop bit. Its start is the cause of the report of this character: from then on the report has its place
        among the others, although the node may know only after the look whether it comes. eager: it does not wait for the look."""
        cause = s + round(13 * t)
        await self.wait(cause)
        place = self.say(report if eager else None, cause) if self.mistake != "reports after the look" else None
        try:
            if await self.bits(s, t, [13]) != [1]:
                raise Wrong(3)
        except (LowGap, Wrong):
            self.fill(place, [])
            raise
        self.edges.clear()
        if place:
            self.fill(place, report or [])
        elif report:
            self.say(report, cause)

    async def next_start(self, s, t):
        s = await self.edge(s + round(self.pick("end") * t))
        if s is None:
            raise Wrong(2)
        return s

    async def frame(self):
        """Receives one frame, from its low gap on. Returns its type and E."""
        t, s = await self.preamble()
        data = await self.character(s, t)
        head = number(data[::-1])                               # the header comes most significant bit first
        kind, n = head >> 7, head & 0x7F
        if kind not in (WRITE, ASK) or n > 64 or (kind == ASK and n):
            await self.refuse(4, s + round(13.7 * t))
        await self.stop_bit(s, t, [0x57, n] if kind == WRITE else None, self.eager)
        crc, urgent = crc_step(0, head, 12), False
        while n:
            s = await self.next_start(s, t)
            value = number(await self.character(s, t))
            if value >> 8 not in (0, 15) or (value >> 8 and urgent):
                await self.refuse(3, s + round(13.7 * t))
            urgent = value >> 8 == 15
            await self.stop_bit(s, t, [0x55 if urgent else 0x44, value & 0xFF], self.eager)
            if not urgent:
                crc, n = crc_step(crc, value, 8), n - 1
        s = await self.next_start(s, t)
        check = number(await self.character(s, t))
        await self.stop_bit(s, t, [0x47 if kind == WRITE else 0x41] if check == crc else None)
        if check != crc:
            await self.refuse(1, s + round(14 * t))
        return kind, s + round(14 * t)

    # ---- sending
    async def level(self, t, level):
        """One change of the two wires at the time t."""
        await until(t)
        a, b = A_B[level]
        first, then = ((self.a, a), (self.b, b)) if self.skew >= 0 else ((self.b, b), (self.a, a))
        self.side.drive(*first)
        if self.skew:
            await Timer(abs(self.skew), "ns")
        self.side.drive(*then)

    async def send(self, s, value, high_first=False):
        """One character with its start edge at s. Returns when its stop bit starts."""
        word = [value >> i & 1 for i in range(12)]
        last, bit = None, self.us("bit")
        for k, b in enumerate([0] + (word[::-1] if high_first else word) + [1]):
            if b != last:
                await self.level(s + k * bit + (self.us("wobble") if k else 0), str(b))
            last = b
        await until(s + 13 * bit)

    async def reply(self, kind, e):
        """ACK, DATA or NONE after a frame that ended at e."""
        await until(e + self.us("answer"))
        self.sending = True
        data = list(self.store) if kind == ASK and self.store and self.filled <= e - self.us("decide") else []
        head = {WRITE: ACK, ASK: DATA if data else NONE}[kind] << 7 | len(data)
        bit = self.us("bit")
        t = now()
        await self.level(t, "-")
        await self.level(t + self.us("gap"), "1")
        first = now() - abs(self.skew) + self.us("mark")
        for k in range(8):
            await self.level(first + k * bit + (self.us("wobble") if k else 0), "01"[k % 2])
        s = first + 8 * bit + self.us("wobble")
        await self.send(s, head, high_first=self.mistake != "header turned round")
        crc, first = crc_step(0, head, 12), True
        for byte in data + [None]:                              # None: the check
            chosen = s + 14 * bit - self.us("choose")
            await until(chosen)
            if byte is not None and self.urgent is not None and self.since <= chosen and not (first and self.mistake == "urgent byte late"):
                s += self.us("space")
                await self.send(s, 0xF00 | self.urgent)
                self.urgent = None
                self.say([0x56], s + 13 * bit)
            s += self.us("space")
            first = False
            if byte is None:
                await self.send(s, crc ^ (self.mistake == "wrong check"))
            else:
                await self.send(s, byte)
                crc = crc_step(crc, byte, 8)
        if data:
            self.say([0x53], s + 13 * bit)
            if self.mistake != "answer kept":
                self.store = None
        await until(s + 14 * bit + self.us("release"))
        if self.mistake != "never releases":
            await self.level(now(), None)
        self.edges.clear()
        self.sending = False

    # ---- the computer
    def say(self, data, cause):
        """A report behind those that are there already. data None: its bytes are still open, and those behind it wait."""
        place = [cause + self.us("report"), data]
        self.reports.append(place)
        self.said.set()
        return place

    def fill(self, place, data):
        """The bytes of a report that was open; none at all: it does not come."""
        if place and place[1] is None:
            place[1] = data
            self.said.set()

    async def reporter(self):
        while True:
            while not self.reports or self.reports[0][1] is None:
                self.said.clear()
                await self.said.wait()
            due, data = self.reports.popleft()
            if data:
                await until(due)
                await self.pc.give(data)

    async def commands(self):
        while True:
            first = await self.pc.take()
            while self.sending and self.mistake == "deaf while it sends":
                await Timer(1, "us")
            if first not in (0x4C, 0x55):
                self.say([0x45, 6], now())
                continue
            n = await self.pc.take()
            if first == 0x55:
                while self.urgent is not None:
                    await Timer(1, "us")
                await until(now() + self.us("take"))
                self.urgent, self.since = n, now()
            elif not 1 <= n <= 64:
                self.say([0x45, 6], now())
            else:
                data = [await self.pc.take() for _ in range(n)]
                while self.store is not None:
                    await Timer(1, "us")
                self.say([0x4B], now())
                await until(now() + self.us("take"))
                self.store, self.filled = data, now()

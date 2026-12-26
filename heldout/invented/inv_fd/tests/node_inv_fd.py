# inv_fd 노드의 단순 모형: 칩 자리에서 SEL, CK, PD 를 보고 ND 의 표시·응답과 컴퓨터 보고를 내놓음
"""A simple model of the node of the protocol inv_fd, from spec.md alone, on drive(pin, level or None), line(pin) and
level(pin) of a side, and on take() and give() of the computer.

  Node(side, pc)                times in the middle of what the text allows
  Node(side, pc, **FASTEST)     every time at its lower end
  Node(side, pc, **SLOWEST)     every time at its upper end, and PD taken as late as the text allows

One task follows SEL, two follow CK, one takes the commands and one hands over the reports, so that a slow computer never
holds up the wires. The small methods at the top are the rules of the text one by one; selftalk_inv_fd.py replaces them
to get nodes that break the text."""
import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

NS, US = 1_000, 1_000_000                 # every time inside is a whole number of ps
FASTEST = dict(bit=200, look=0, mark=6, release=3, lost=300, drop=1000, late=0)
SLOWEST = dict(bit=500, look=800, mark=40, release=4.5, lost=400, drop=1100, late=1)


def now():
    return round(get_sim_time("ps"))


class Node:
    def __init__(self, side, pc, pins=(0, 1, 2, 3), bit=300, look=0, mark=20, release=3.7, lost=350, drop=1050, late=0):
        """bit: ns from a CK rise to the bit on ND; look: ns from a CK fall to the look at PD; in us after a SEL edge: the
        mark, the release of ND, the end of a transfer without end (lost) and of a mark that nobody answers (drop). late:
        0 hands every report over at once, 1 as late as the text allows."""
        self.side, self.pc = side, pc
        self.SEL, self.CK, self.PD, self.ND = pins
        self.t_bit, self.t_look, self.late = round(bit * NS), round(look * NS), late
        self.t_mark, self.t_release, self.t_lost, self.t_drop = (round(t * US) for t in (mark, release, lost, drop))
        self.values, self.answer = (0, 0, 0), [0] * 6      # A, G, M and the answer bytes
        self.ready = self.sending = None                   # the answer behind the mark; the answer on the wire
        self.open = False                                  # a transfer runs and its clocks count
        self.bits, self.rises, self.rise = [], 0, now()
        self.queue, self.news = [], Event()                # reports: (time to hand over, bytes)
        self.set_nd(1)
        self.tasks = [cocotb.start_soon(run()) for run in (self.bus, self.ck_rises, self.ck_falls, self.commands, self.reports)]

    def stop(self):
        for task in self.tasks:
            task.cancel()

    # ---- the rules of the text
    def set_nd(self, bit):
        self.side.drive(self.ND, None if bit else 0)       # low or released, never high

    def check(self, seven):
        return sum(seven) % 255

    def bit_of(self, data, i):
        return data[i // 8] >> i % 8 & 1

    def whole(self, bits):
        return [sum(b << i for i, b in enumerate(bits[k:k + 8])) for k in range(0, 64, 8)]

    def kind(self, x, own, group, mask):
        if x == 0x00:
            return 0
        if x == 0xFF:
            return 3
        if x == own:
            return 1
        return 2 if mask and x & mask == group & mask else 0

    def note(self):
        return self.values, self.answer

    def frame(self, noted):
        body = [noted[0][0], *noted[1]]
        return body + [self.check(body)]

    def judge(self, count, bits, answered, noted):
        """The reports of a transfer that has ended, and whether a mark follows."""
        if count != 64:
            return [0xE2, count], False
        data, first = self.whole(bits), [0xA0] if answered else []
        if self.check(data[:7]) != data[7]:
            return first + [0xE1], False
        kind = self.kind(data[0], *noted[0])
        return first + ([0x90, kind, *data[:7]] if kind else []), kind == 1

    def do(self, c, rest):
        """One command: its effect and its report."""
        if c == 0x01 and rest[0] in (0x00, 0xFF):
            return [0xE5, 0x01]
        if c == 0x01:
            self.values = tuple(rest)
            return [0x81]
        if c == 0x02:
            self.answer = rest
            return [0x82]
        return [0xE5, c]

    # ---- waiting
    async def until(self, t):
        if t > now():
            await Timer(t - now(), "ps")

    async def level(self, pin, level, end=None):
        """True as soon as the wire has the level, False if the time `end` comes first."""
        while self.side.level(pin) != level:
            change = self.side.line(pin).value_change
            if end is None:
                await change
            elif end <= now():
                return False
            else:
                await First(change, Timer(end - now(), "ps"))
        return True

    # ---- the bus
    async def bus(self):
        await self.level(self.SEL, 1)                      # SEL low at power-up: wait, without any report
        while True:
            if not await self.level(self.SEL, 0, self.rise + self.t_drop if self.ready else None):
                self.set_nd(1)
                self.ready = None
                self.tell([0xE4], self.rise, 1600)
                continue
            fall, noted = now(), self.note()
            self.sending, self.ready = self.ready, None
            self.bits, self.rises, self.open = [], 0, True
            ended = await self.level(self.SEL, 1, fall + self.t_lost)
            self.open = False
            self.rise = now()
            if ended:
                await self.end(noted)
            else:
                await self.missing_end(fall)

    async def end(self, noted):
        report, own = self.judge(len(self.bits), self.bits, self.sending is not None, noted)
        self.tell(report, self.rise, 500)
        if self.sending:
            await self.until(self.rise + self.t_release)
            self.set_nd(1)
        if own:
            await self.until(self.rise + self.t_mark)
            self.set_nd(0)
            self.ready = self.frame(noted)

    async def missing_end(self, fall):
        self.set_nd(1)
        self.tell([0xE3], fall, 900)
        await self.level(self.SEL, 1)

    async def ck_rises(self):
        while True:
            await self.level(self.CK, 0)
            await self.level(self.CK, 1)
            if self.open:
                i, self.rises = self.rises, self.rises + 1
                await Timer(self.t_bit, "ps")
                if self.open and self.sending:
                    self.set_nd(self.bit_of(self.sending, i) if i < 64 else 1)

    async def ck_falls(self):
        while True:
            await self.level(self.CK, 1)
            await self.level(self.CK, 0)
            if self.open:
                if self.t_look:
                    await Timer(self.t_look, "ps")
                self.bits.append(self.side.level(self.PD))

    # ---- the computer
    async def commands(self):
        while True:
            c = await self.pc.take()
            rest = [await self.pc.take() for _ in range({0x01: 3, 0x02: 6}.get(c, 0))]
            await self.level(self.SEL, 1)
            self.tell(self.do(c, rest), now(), 500)

    def tell(self, report, cause, limit):
        """A report, complete at the latest `limit` us after its cause; the computer takes four bytes in about 25 us."""
        if report:
            self.queue.append((cause + round(self.late * (limit - 10 * (len(report) - 1)) * US), report))
            self.news.set()

    async def reports(self):
        while True:
            while not self.queue:
                self.news.clear()
                await self.news.wait()
            start, report = self.queue.pop(0)
            await self.until(start)
            await self.pc.give(report)

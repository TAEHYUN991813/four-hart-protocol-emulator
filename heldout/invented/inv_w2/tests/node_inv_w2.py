# Slowtail 노드 모형: P2N 의 요청을 읽어 N2P 로 한 번 답하고, 컴퓨터의 명령을 받아 보고를 넘김
"""A simple node of Slowtail (spec.md) on drive, line, level and other. It shares no code with the partner's model.

  Node(side, pc)      works from now on; the further arguments move it to the ends of what the text allows:
      reply           ns from the last change of a good request to the start change of the answer (8000 to 20000)
      shift           ns by which its border changes and its middle changes come late (-60 to 60 each)
      lag             ns from the cause of a report to its first byte and to its last byte; the way to the computer, up to
                      60 us, comes on top, and the text allows 300 us and 5 ms for both together
      off             steps by which its count is wrong (-1 to 1)"""
import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time


def now():
    return round(get_sim_time("ns"))


def check(data):
    out = 0
    for i, b in enumerate(data):
        out ^= (b * 0x101 << i % 8) >> 8 & 0xFF             # two copies side by side: the upper one is rotated left
    return out


def octets(bits):
    return [int("".join(map(str, reversed(bits[i:i + 8]))), 2) for i in range(0, len(bits), 8)]


class Node:
    EDGES = 600, 800, 1_200                 # ns: from here on a change is a middle change: header, first bit after it, later
    MOST = 24                               # bytes of a load

    def __init__(self, side, pc, p2n=0, n2p=1, reply=12_000, shift=(0, 0), lag=(0, 0), off=0):
        self.side, self.pc, self.p2n, self.n2p = side, pc, p2n, n2p
        self.reply, self.shift, self.lag, self.off = reply, shift, lag, off
        self.zero = None                    # start change of the last good request of kind 0x01
        self.data = None                    # the data held
        self.command = []                   # the bytes of a command that is not complete yet
        self.reports = []                   # (time of the cause, bytes)
        self.busy, self.byte = False, None  # is an exchange running? the task that waits for a command byte
        side.drive(n2p, 1)
        for work in (self.wires(), self.computer(), self.tell()):
            cocotb.start_soon(work)

    # ---- the wires
    async def wires(self):
        line = self.side.line(self.p2n)
        while True:
            await self.settled()
            await line.value_change                         # P2N falls: the start change of a request
            self.pause()
            await self.exchange(now())
            self.busy = False

    async def settled(self):
        """Until P2N has been high and unchanged for 4 us."""
        while True:
            calm = Timer(4_000, "ns")
            if await First(self.side.line(self.p2n).value_change, calm) is calm and self.side.level(self.p2n):
                return

    async def exchange(self, start):
        bits, last = await self.receive(start)
        if len(bits) > 224:
            return                                          # reported at the 225th data bit
        code = self.judge(bits, self.side.level(self.p2n))
        if code:
            return self.bad(code, bits, start)
        data = octets(bits)
        count = self.count(start, data)
        if data[0] == 1:
            self.zero = start
        held, self.data = self.data, None
        await self.answer(self.contents(held, count), last + self.reply)
        self.report([0x90, *data[:3], count & 0xFF, count >> 8, int(held is not None), len(data) - 4, *data[3:-1]])
        await Timer(4_000, "ns")                            # until then the node does not look at P2N

    async def receive(self, start):
        """The data bits of a frame, and the time of its last change."""
        line, bits, middle, last = self.side.line(self.p2n), [], start, start
        while True:
            quiet = Timer(last + 4_000 - now(), "ns")
            if await First(line.value_change, quiet) is quiet:
                return bits, last
            last = now()
            if last - middle >= self.EDGES[(len(bits) > 23) + (len(bits) > 24)]:
                middle = last
                bits.append(self.side.level(self.p2n))
                if len(bits) == 225:
                    self.report([0xE2, 0x02])

    def judge(self, bits, high):
        """The code of a frame that has ended (section 6), 0 if it is good."""
        if not high:
            return 0x05
        if len(bits) < 32 or len(bits) % 8:
            return 0x01
        *data, last = octets(bits)
        return 0x03 if check(data) != last else 0x04 if data[0] > 1 else 0

    def bad(self, code, bits, start):
        self.report([0xE2, code])

    def count(self, start, data):
        """The count for the request `data` (section 4)."""
        return 0xFFFF if self.zero is None else min(max((start - self.zero) // 100_000 + self.off, 0), 0xFFFF)

    def contents(self, held, count):
        data = [0x80 if held is None else 0x81, count & 0xFF, count >> 8, *(held or [])]
        return data + [check(data)]

    async def answer(self, data, start):
        for t, level in self.wave([b >> i & 1 for b in data for i in range(8)]):
            if start + t > now():
                await Timer(start + t - now(), "ns")
            self.side.drive(self.n2p, level)

    def halves(self, bits):
        """The frame as half cells (ns, level) from the start change on, and the rest after it."""
        out = [(400, 0)]
        for i, bit in enumerate(bits):
            out += [(400 if i < 24 else 800, 1 - bit), (400 if i < 24 else 800, bit)]
        return out + [(0, 1)]

    def wave(self, bits):
        """The changes (ns after the start change, level) between those half cells."""
        out, t, old = [], 0, 1
        for i, (width, level) in enumerate(self.halves(bits)):
            if level != old:                                # i is odd at a border, and i // 2 middle changes came before it
                out.append((t + i // 2 * self.shift[1] + i % 2 * self.shift[0], level))
            t, old = t + width, level
        return out

    # ---- the computer
    def pause(self):
        """No command byte is taken from now on."""
        self.busy = True
        self.byte.cancel()

    async def computer(self):
        while True:
            self.byte = cocotb.start_soon(self.pc.take())
            await self.byte.complete
            if not self.byte.cancelled():
                self.take(self.byte.result())
            while self.busy:
                await Timer(100, "ns")

    def take(self, byte):
        self.command.append(byte)
        first, *rest = self.command
        if first != 0x01:
            self.report([0xE0, first])
        elif not rest:
            return
        elif rest[0] > self.MOST:
            self.report([0xE1, rest[0]])
        else:
            if len(rest) == 1:
                self.data = None                            # with N the old data is gone
            if len(rest) <= rest[0]:
                return
            self.data = rest[1:]
            self.report([0x81, rest[0]])
        self.command = []

    def report(self, data):
        self.reports.append((now(), data))

    async def tell(self):
        """Hands the reports over, one after the other."""
        free = 0
        while True:
            while not self.reports:
                await Timer(1, "us")
            cause, data = self.reports.pop(0)
            for i, b in enumerate(data):
                due = max(cause, free) + self.lag[0] + (self.lag[1] - self.lag[0]) * i // (len(data) - 1)
                if due > now():
                    await Timer(due - now(), "ns")
                await self.pc.give([b])
            free = now()

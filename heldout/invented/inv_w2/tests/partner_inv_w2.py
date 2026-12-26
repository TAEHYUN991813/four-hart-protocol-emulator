# Slowtail 상대 장치 모형: P2N 으로 프레임을 보내고, N2P 의 답과 컴퓨터가 받은 보고를 시간 한계까지 판정
"""The partner of Slowtail (spec.md) and the judge of the node.

  p = Partner(side, pc)                      side: drive, line, level, other; pc: the computer behind the node
  await p.desk.load(data)                    the computer loads data and gets its 0x81
  await p.request(kind, payload, held)       a good request; held: the data that the node holds at its start change
  await p.wrong(bits, code, what)            a bad frame: no answer and one report 0xE2
  await p.held_back(report, what)            the report of a command that had to wait for the end of that exchange
  await p.finish()                           the last look, at the end of a test

A broken rule raises an AssertionError. Its text begins with the statement of section 8 (R1, R2, ...), or with the section
if the rule has no number. Times on the wires are in ns, times at the computer in us."""
import random

import cocotb
from cocotb.triggers import ReadOnly, Timer
from cocotb.utils import get_sim_time

TOLERANCE = 60                              # ns to either side of the table in section 2
STEP = 100_000                              # ns: one step of the count
END = 4_000                                 # ns without a change: the end of a frame
FIRST, GAP = 10_000_000, 5_000_000          # ns from the node's start, and from the last change, to the next request
LONGEST = 400_000                           # ns: more than any answer lasts (24 bytes, all changes late: 353,100)
# shift of the border changes and of the middle changes, each against the middle change before it
SHAPES = {"exact": (0, 0), "early": (-60, -60), "late": (60, 60), "wide": (-60, 60), "narrow": (60, -60)}


def now():
    return round(get_sim_time("ns"))


def us():
    return get_sim_time("us")


def fail(message):
    raise AssertionError(message)


def text(data):
    return " ".join(f"{b:02X}" for b in data) or "nothing"


def check(data):
    """The check of section 3: exclusive or of the bytes, byte i rotated left by i mod 8."""
    out = 0
    for i, b in enumerate(data):
        r = i % 8
        out ^= (b << r | b >> (8 - r)) & 0xFF
    return out


def framed(data):
    return bytes(data) + bytes([check(data)])


def bits_of(data):
    return [b >> i & 1 for b in data for i in range(8)]


def table(i):
    """Section 2: ns from the middle change before data bit i (0, 1, ...) to the border change (or the return, if the frame
    ends there) and to the middle change of that bit."""
    return (400, 800) if i < 24 else (400, 1200) if i == 24 else (800, 1600)


def changes(bits, shape="exact", back=True):
    """A frame as [(ns after its start change, level, number of the data bit whose middle change it is, or 0)].
    shape: a name in SHAPES, or a function that gives the two shifts anew for every bit. back=False: without the return."""
    shift = shape if callable(shape) else lambda: SHAPES[shape]
    out, middle, level = [(0, 0, 0)], 0, 0
    for i, bit in enumerate(bits):
        (to_border, to_middle), (b, m) = table(i), shift()
        if bit == level:
            out.append((middle + to_border + b, 1 - bit, 0))
        middle, level = middle + to_middle + m, bit
        out.append((middle, bit, i + 1))
    if back and not level:
        out.append((middle + table(len(bits))[0] + shift()[0], 1, 0))
    return out


class Sent(list):
    """The bytes that the computer still has to send; .at has the time (us) at which each one left."""

    def __init__(self):
        super().__init__()
        self.at = []

    def pop(self, index=-1):
        self.at.append(us())
        return super().pop(index)


class Desk:
    """The computer's side: sends commands and judges the reports, their order and their times (section 7). The limits hold
    for the arrival in pc.got: the way there (up to 60 us, BENCH.md) is part of them."""

    def __init__(self, pc):
        self.pc, pc.out = pc, Sent()
        self.seen = 0                       # so many bytes of pc.got are judged
        self.free = 0                       # us: the last byte of the last report

    def send(self, data):
        """Hands bytes to the computer. The number of the last one, for gone()."""
        self.pc.out += list(data)
        return len(self.pc.out.at) + len(self.pc.out)

    async def gone(self, number=None, every=5):
        """Waits until that command byte (or every one) has left, looks every so many us; the time (us) at which it was in the
        node's queue."""
        out, begin = self.pc.out, us()
        number = number or len(out.at) + len(out)
        while len(out.at) < number:
            # The node takes a waiting byte within 5 ms, if need be after a report. The computer sees the room up to 60 us later.
            if us() > max([begin] + out.at[-1:] + self.pc.got.at[-1:]) + 5060:
                fail(f"section 7: the node took no command byte for 5 ms, {len(out)} are waiting")
            await Timer(every, "us")
        return out.at[number - 1] + 6

    async def expect(self, want, since, what, after=0):
        """The next report is `want`. Its limits count from `since`, or from the last byte of the report before it if that
        came later; it must not come before `after`."""
        want, got, at = list(want), self.pc.got, self.pc.got.at
        begin = max(since, self.free)
        while True:
            have = got[self.seen:self.seen + len(want)]
            if have != want[:len(have)]:
                fail(f"{what}: the computer got {text(got[self.seen:])}, wanted {text(want)}")
            if len(have) == len(want):
                break
            if us() > begin + (5000 if have else 300) + 10:
                fail(f"{what}: the computer got {text(have)} in {us() - begin:.0f} us, wanted {text(want)}")
            await Timer(5, "us")
        first, last = at[self.seen], at[self.seen + len(want) - 1]
        if first < after:
            fail(f"{what}: report {text(want)} came {after - first:.1f} us before it may start")
        if first > begin + 300:
            fail(f"{what}: report {text(want)} began {first - begin:.0f} us after its cause, the limit is 300")
        if last > begin + 5000:
            fail(f"{what}: report {text(want)} ended {last - begin:.0f} us after its cause, the limit is 5000")
        self.seen, self.free = self.seen + len(want), last

    async def next(self, since, what):
        """The first byte of the next report, as soon as it is there."""
        while len(self.pc.got) == self.seen:
            if us() > max(since, self.free) + 310:
                fail(f"{what}: the computer got no report for {us() - max(since, self.free):.0f} us, the limit is 300")
            await Timer(5, "us")
        return self.pc.got[self.seen]

    async def slowly(self, xfer, n):
        """Until n more bytes have come the computer looks every 95 us only and moves one byte each way: 10,500 per second, the
        text allows 10,000. xfer: the link to the node (BENCH.md), free of pc.lock."""
        pc = self.pc
        n += len(pc.got)
        async with pc.lock:
            while len(pc.got) < n:
                begin = now()
                queues = (await xfer([0x03] + [0] * 6))[4]
                if queues & 7:
                    pc.got += (await xfer([0x21, 0]))[1:]
                if pc.out and (queues >> 4 & 7) < 4:
                    await xfer([0x20, pc.out.pop(0)])
                await Timer(begin + 95_000 - now(), "ns")

    def nothing(self, what):
        if len(self.pc.got) > self.seen:
            fail(f"{what}: the computer got {text(self.pc.got[self.seen:])} more than it should")

    async def commands(self, triples):
        """Sends (command, its report, statement) one after the other without a pause, and judges the reports."""
        for number, command, report, rule in [(self.send(c), c, r, s) for c, r, s in triples]:
            since = await self.gone(number)
            await self.expect(report, since, f"{rule}: command {text(command)}", after=since - 6)

    async def load(self, data):
        await self.commands([([0x01, len(data), *data], [0x81, len(data)], "R8")])


class Partner:
    def __init__(self, side, pc, p2n=0, n2p=1, enable=None):
        """enable: the handle of the node's output enables. With it a wire that is let go is noticed at once, and not only at the
        next change of its level."""
        self.side, self.p2n, self.n2p, self.desk = side, p2n, n2p, Desk(pc)
        self.born = self.last = now()       # the node runs since then or longer; the partner's last change
        self.over = 0                       # us: the end of the last exchange
        self.zero = None                    # the partner's zero point
        self.true = None                    # the zero point that the node must have
        self.heard, self.open = [], False   # (ns, level) of every change of N2P; may the node change it now?
        self.rest = "R1: before the first request"      # why N2P has to rest now
        self.fault = None                   # what _watch found
        self.spoiled = False                # has a bad frame come since the last good request?
        self.before = 0                     # so many of the reports in `early` came before the last 0x90
        self.number, self.rng = 0, random.Random(5)
        side.drive(p2n, 1)
        cocotb.start_soon(self._watch())
        if enable is not None:
            cocotb.start_soon(self._hold(enable))

    # ---- N2P
    async def _watch(self):
        """Keeps every change of N2P; outside an answer there must be none."""
        await Timer(1, "ns")
        line, level = self.side.line(self.n2p), 1
        if self.side.level(self.n2p) != 1:
            self.fault, level = f"{self.rest}: N2P is low", 0
        while True:
            await line.value_change
            await ReadOnly()
            if self.side.level(self.n2p) == level:
                continue
            level = 1 - level
            self.heard.append((now(), level))
            if not self.open:
                self.fault = self.fault or f"{self.rest}: N2P goes {'high' if level else 'low'} at {us():.2f} us, it has to rest"
            elif self.side.other(self.n2p) != level:
                self._let_go()

    async def _hold(self, enable):
        """The node drives N2P always, also between two answers."""
        await Timer(1, "ns")
        while True:
            if self.side.other(self.n2p) is None:
                self._let_go()
            await enable.value_change
            await ReadOnly()

    def _let_go(self):
        self.fault = self.fault or f"R1, section 1: the node lets N2P go at {us():.2f} us, it has to drive it always"

    def _ok(self):
        if self.fault:
            fail(self.fault)

    async def _answer(self, last, name, rule):
        """Waits for the answer to the request that ended at `last`; its bytes and the time of its last change."""
        self._ok()
        n, self.open = len(self.heard), True
        while len(self.heard) == n:
            if now() > last + 30_000:
                fail(f"{rule}: no answer to {name} within 30 us after its last change")
            await Timer(100, "ns")
        begin = self.heard[n][0]
        if not 8_000 <= begin - last <= 20_000:
            fail(f"R6: the answer to {name} starts {begin - last} ns after its last change, 8000 to 20000 are allowed")
        while now() < self.heard[-1][0] + END:
            if now() > begin + LONGEST:
                fail(f"section 3: the answer to {name} is longer than 24 payload bytes")
            await self._until(self.heard[-1][0] + END)
        self.open = False
        self._ok()
        return self._read(self.heard[n:], name), self.heard[-1][0]

    def _read(self, heard, name):
        """The bytes of an answer. Every change is held against the table of section 2."""
        bits, middle, border = [], heard[0][0], False
        for t, level in heard[1:]:
            to_border, to_middle = table(len(bits))
            d = t - middle
            if not border and abs(d - to_border) <= TOLERANCE:
                border = True
            elif abs(d - to_middle) <= TOLERANCE:
                bits.append(level)
                middle, border = t, False
            else:
                other = (800, 1600) if len(bits) < 25 else (400, 800)       # the speed of the other part
                rule = "R4" if min(abs(d - x) for x in other) <= TOLERANCE else "R2"
                if t == heard[-1][0] and level and len(bits) >= 32 and len(bits) % 8 == 0:
                    rule = "R5"
                fail(f"{rule}: in the answer to {name} a change comes {d} ns after the middle change of data bit {len(bits)}; "
                     f"allowed are {to_border} and {to_middle}, each within {TOLERANCE}")
        if not heard[-1][1]:
            fail(f"R5: the answer to {name} ends in bit {bits[-1] if bits else 0} and leaves N2P low")
        if len(bits) % 8 or not 32 <= len(bits) <= 224:
            fail(f"section 3: the answer to {name} has {len(bits)} data bits, not 32 and 8 more for each of 0 to 24 bytes")
        return [sum(b << k for k, b in enumerate(bits[i:i + 8])) for i in range(0, len(bits), 8)]

    # ---- P2N
    async def _until(self, t):
        if t > now():
            await Timer(t - now(), "ns")

    def earliest(self):
        """The first moment at which the partner may start a request (section 5)."""
        return max([now(), self.born + FIRST, self.last + GAP] + [t + GAP for t, _ in self.heard[-1:]])

    async def ready(self, before=0):
        """Waits for the moment `before` ns ahead of the first one at which the partner may start a request."""
        await self._until(self.earliest() - before)

    def count(self, start):
        """The partner's own count for a request that starts then (section 4)."""
        return 0xFFFF if self.zero is None else min((start - self.zero) // STEP, 0xFFFF)

    async def _begin(self, start, early=()):
        """Waits for `start` or, without one, for the first moment allowed, at any phase of the node's clock."""
        start = start or self.earliest() + self.rng.randrange(20)
        assert start >= self.earliest(), "the test itself starts a request too early"
        await self._until(start)
        self._ok()
        if not early:
            self.desk.nothing(self.rest)
        self.number += 1
        return start

    async def _frame(self, wave, start, during):
        """Drives the frame. during: (ns after the start change, bytes that the computer sends then)."""
        if during:
            async def later():
                await self._until(start + during[0])
                self.desk.send(during[1])
            cocotb.start_soon(later())
        for t, level, _ in wave:
            await self._until(start + t)
            if self.side.other(self.p2n) is not None:
                fail("section 1: the node drives P2N, the wire of the partner")
            self.side.drive(self.p2n, level)
        self.last = now()

    async def request(self, kind=0, payload=b"", held=None, count=None, shape="exact", start=None, lose=False, during=None,
                      data_rule=None, early=()):
        """A good request, its answer and its report. held: the data that the node holds at the start change, None for none,
        or a tuple of all that the text allows. lose: the partner behaves as if the answer were lost. early: the reports of
        commands that the node may take before the start change or after the exchange. Gives the answer."""
        start = await self._begin(start, early)
        count = self.count(start) if count is None else count
        sent = [kind, count & 0xFF, count >> 8, *payload]
        moved = "random" if callable(shape) else shape
        name = f"request {self.number} (kind {kind:02X}, {len(payload)} payload bytes, changes {moved})"
        self.rest = f"R1: during {name}"
        await self._frame(changes(bits_of(framed(sent)), shape), start, during)
        last = self.last
        answer, over = await self._answer(last, name, "R6" if shape == "exact" else "R3 or R6")
        self.rest, self.over = f"R6: after the answer to {name}", over / 1000

        if answer[-1] != check(answer[:-1]):
            fail(f"R7: the answer to {name} is {text(answer)}, its check should be {check(answer[:-1]):02X}")
        allowed = [[0x80] if h is None else [0x81, *h] for h in (held if isinstance(held, tuple) else (held,))]
        if [answer[0], *answer[3:-1]] not in allowed:
            rule = data_rule or ("R9" if held is None else "R15 or R8" if self.spoiled else "R8")
            fail(f"{rule}: the answer to {name} has kind and payload "
                 f"{text([answer[0], *answer[3:-1]])}, wanted {' or '.join(dict.fromkeys(map(text, allowed)))}")
        got = answer[1] | answer[2] << 8
        rule = "R14 or " if self.spoiled else ""
        if self.true is None:
            if got != 0xFFFF:
                fail(f"{rule}R10: the answer to {name} has count {got}, wanted FFFF: there is no zero point yet")
        else:
            passed = start - self.true
            steps = min(passed // STEP, 0xFFFF)
            if min(abs(got - steps), abs(got - passed / STEP)) > 1 + passed / STEP / 1000:
                fail(f"{rule}{'R12' if kind else 'R11'}: the answer to {name} has count {got}, wanted {steps} or one step beside it")
        self.spoiled = False
        if kind == 1:
            self.true = start
            self.zero = self.zero if lose else start
        # A command that the node has taken before the start change is reported before 0x90, any other after the exchange.
        rest = list(early)
        while rest and await self.desk.next(self.over, f"R20: report of {name}") == rest[0][0]:
            await self.desk.expect(rest.pop(0), self.over, f"section 7: a command shortly before {name}")
        self.before = len(early) - len(rest)
        # The answer and the report have the same count of the node (section 4).
        await self.desk.expect([0x90, *sent[:3], answer[1], answer[2], answer[0] & 1, len(payload), *payload], self.over,
                               f"R20{', R22' if during else ''}: report of {name}", after=(last + END) / 1000)
        for report in rest:
            await self.desk.expect(report, self.over, f"R22: a command that waited for the end of {name}", after=self.over)
        return bytes(answer)

    async def held_back(self, report, what):
        """The report of a command whose last byte the node may not take before the end of the last exchange."""
        await self.desk.expect(report, max(await self.desk.gone(), self.over), what, after=self.over)

    async def wrong(self, bits, code, what, shape="exact", back=True, low=400_000, during=None):
        """A bad frame with these data bits: no answer, and one report with that code. back=False: the wire stays low, and
        goes high `low` ns after the last change. what: the statement and the name of the fault, for the messages."""
        start = await self._begin(None)
        self.rest, self.spoiled = what, True
        wave = changes(bits, shape, back)
        await self._frame(wave, start, during)
        last = self.last
        cause = next((start + t for t, _, n in wave if n == 225), last)
        self.over = (last + END) / 1000
        if not back:
            await self._until(last + low)
            self.side.drive(self.p2n, 1)
            self.last = now()
        await self._until(last + 30_000)    # so long the partner waits for an answer; _watch goes on after that
        self._ok()
        await self.desk.expect([0xE2, code], cause / 1000, what, after=(cause if code == 2 else last + END) / 1000)

    async def finish(self):
        """The end of a test: nothing more comes, and the node still drives its wire."""
        await Timer(400, "us")
        self._ok()
        self.desk.nothing(self.rest)
        if self.side.other(self.n2p) != 1:
            fail("R1, section 1: the node does not drive N2P high at rest")

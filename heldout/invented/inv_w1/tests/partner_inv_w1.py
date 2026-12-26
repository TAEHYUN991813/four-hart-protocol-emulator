# inv_w1 버스의 상대 장치(partner) 모형: 노드의 파형·시각·보고를 본문 규칙(R1~R24)에 비추어 검사하고, 답·합류·틀린 프레임을 보냄
"""The partner of the bus inv_w1 (spec.md), written against drive(pin, level or None), line(pin), level(pin) and
other(pin), so that it runs unchanged on the chip's bench and on tb_wires.v.

  Partner  watches W and what the node drives on it, reads node frames with every limit of the text, joins a start,
           answers, sends wrong frames, pulls W low
  Desk     the computer's side of a test: gives the commands, knows the moments A and B of Section 8, checks when the
           node starts, and checks every report and its time

What the node does against the text raises Broken; its message begins with the statement: "R2 broken: ...".
All times are in us, "bit k" counts from the start bit (k = 0) to the stop bit (k = 10)."""
import dataclasses
import re

import cocotb
from cocotb.triggers import First, ReadOnly, Timer
from cocotb.utils import get_sim_time

BIT, CHAR = 26.0, 286.0
END, RUN = 0x0F, 0xF0
NODE_EDGE = 0.1                 # Section 5: how far a change or a start edge of the node may lie from its place
EPS = 0.0015                    # rounding of the times in here
TRANSFER = 8.0                  # a byte has left pc.out this long before the chip has it, at most
TO_COMPUTER = 60.0              # BENCH.md: from the program to pc.got
NEXT_LOOK, PER_BYTE = 30.0, 9.0 # the chip holds four bytes: the others wait until the computer has looked again


class Broken(AssertionError):
    """The node did something against the text."""


def now():
    return get_sim_time("ns") / 1000.0


async def until(t):
    """Waits for the moment t; does nothing if it has passed."""
    ns = round((t - now()) * 1000)
    if ns > 0:
        await Timer(ns, "ns")


def hexs(data):
    return " ".join(f"{b:02X}" for b in data) or "nothing"


# ---------------------------------------------------------------- frames (Sections 3 and 4)
@dataclasses.dataclass(frozen=True)
class Char:
    name: str                   # header, payload, RUN, count, value, check or END
    byte: int
    k: int = 0                  # the mark flag
    stop: int = 1               # wrong frames: 0 = the stop bit is low
    gap: float = None           # start edge this long after the one before; None: as the pace says
    spike: float = None         # wrong frames: W is low only so long, and high for the rest of the character

    def bits(self):
        order = range(7, -1, -1) if self.name == "header" else range(8)
        return [0, self.k] + [self.byte >> n & 1 for n in order] + [self.stop]


but = dataclasses.replace       # but(char, stop=0): the same character with one thing changed
RUN_MARK, END_MARK = Char("RUN", RUN, 1), Char("END", END, 1)


def turn(byte, places):
    places %= 8
    return (byte << places | byte >> 8 - places) & 0xFF


def check_of(header, payload):
    x = header
    for n, byte in enumerate(payload, 1):
        x ^= turn(byte, n)
    return x


def groups(payload):
    """The longest groups of equal neighbours: [value, length], ..."""
    out = []
    for byte in payload:
        if out and out[-1][0] == byte:
            out[-1][1] += 1
        else:
            out.append([byte, 1])
    return out


def run_of(value, length):
    return [RUN_MARK, Char("count", length), Char("value", value)]


def singles(data):
    return [Char("payload", byte) for byte in data]


def closing(header, payload):
    return [Char("check", check_of(header, payload)), END_MARK]


def chars_of(header, payload):
    """The only frame that the text allows a sender for this header and payload."""
    body = []
    for value, length in groups(payload):
        body += run_of(value, length) if length >= 3 else singles([value] * length)
    return [Char("header", header)] + body + closing(header, payload)


def from_text(table):
    """The characters of a table of Section 12; their bits must be the bits that the table shows."""
    out = []
    for name, byte, start, k, bits, stop in re.findall(r"\d+ +(\w+)(?: mark)? +0x(\w\w) +(\d) (\d) (\d{8}) (\d)", table):
        out.append(Char(name, int(byte, 16), int(k)))
        assert "".join(map(str, out[-1].bits())) == start + k + bits + stop, (name, byte)
    assert len(out) == len(table.strip().splitlines()), "a line of the table was not understood"
    return out


def look(start, k=10):
    """When the node looks at bit k of the character that began at `start`: (earliest, latest)."""
    return start + BIT * k + 12, start + BIT * k + 14


class Pace:
    """What Section 5 leaves to the partner. edge: how far its changes lie from 26 x k; gap: from start edge to start
    edge; join: its first start edge after the node's. edge may be a function of k, gap a function without arguments."""

    def __init__(self, edge=0.0, gap=286.2, join=0.5):
        self._edge, self._gap, self.join = edge, gap, join

    def edge(self, k):
        return self._edge(k) if callable(self._edge) else self._edge

    def gap(self):
        return self._gap() if callable(self._gap) else self._gap


# ---------------------------------------------------------------- the partner
class Partner:
    def __init__(self, side, pin=0):
        self.side, self.pin, self.line = side, pin, side.line(pin)
        side.drive(pin, None)
        self.what = ""                          # what the test is doing, for the messages
        self.ready, self.power_on = now(), now() - 51.0     # the program has run for 50 us, as long as it may take to set up
        self.node = [(now(), 1)]                # changes of the node's side: (time, 0 = drives W low, 1 = released)
        self.wire = [(self.power_on, 1)]        # changes of W: (time, level)
        self.known = 1                          # so many entries of self.node belong to frames that were checked
        self.fault = None
        self.joint = None                       # start edge of a header that both sides send at this moment
        self.see()
        self.tasks = [cocotb.start_soon(self._edges()), cocotb.start_soon(self._poll())]

    def stop(self):
        self.side.drive(self.pin, None)
        for task in self.tasks:
            task.cancel()

    def need(self, ok, rule, text):
        if not ok:
            raise Broken(f"{rule} broken: {text}" + (f" [{self.what}]" if self.what else ""))

    def check(self):
        self.need(self.fault is None, "R1", self.fault)

    # ---- the record of the wire
    def see(self):
        t, drives = now(), self.side.other(self.pin)
        if drives == 1 and self.fault is None:
            self.fault = f"the node drives W high, seen at {t:.2f} us of the simulation"
        try:
            level = self.side.level(self.pin)
        except ValueError:                      # x: the two sides drive different levels, so the node drives a 1
            level = self.wire[-1][1]
        for log, value in ((self.node, 0 if drives == 0 else 1), (self.wire, level)):
            if value != log[-1][1]:
                log.append((t, value))

    async def _edges(self):
        while True:
            await self.line.value_change
            await ReadOnly()
            self.see()

    async def _poll(self):
        """Sees what the wire does not show: a node that drives a 1, or that drives low while the partner does. Where
        both send a header, the borders of the node's bits are watched every 20 ns."""
        while True:
            step = 1.0
            if self.joint is not None:
                x = (now() - self.joint) % BIT
                step = 0.02 if x > BIT - 0.3 or x < 0.8 else min(1.0, max(0.02, BIT - 0.3 - x))
            await Timer(round(step * 1000), "ns")
            self.see()

    @staticmethod
    def at(log, t):
        return next((value for when, value in reversed(log) if when <= t), log[0][1])

    def last_rise(self, t):
        """Since when W was high at the moment t."""
        return next((when for when, value in reversed(self.wire) if value == 1 and when < t), self.wire[0][0])

    def account(self, t):
        """Everything that the node did up to t has been checked."""
        self.known = sum(1 for when, _ in self.node if when <= t)

    # ---- reading a node frame
    async def read(self, t0, want, again=False, joint=False, upto=None):
        """Reads the node frame that began at t0 and compares it, bit by bit and change by change, with the characters
        `want`. Returns E, or, with upto=n, the start edge of character n as soon as it is there."""
        s = t0
        for n, c in enumerate(want):
            if n == upto:
                return s
            await until(s + CHAR - 0.5)
            self._compare(s, c, n, again, joint and n == 0)
            if n + 1 < len(want):
                s = await self._next(s, n, want)
        self.account(s + CHAR - 0.5)
        return s + CHAR

    def _compare(self, s, c, n, again, joint):
        self.check()
        seen = [self.at(self.node, s + BIT * k + 13) for k in range(11)]
        name = f"character {n + 1} ({c.name} 0x{c.byte:02X})"
        changes = [(t - s, v) for t, v in self.node if s + EPS < t < s + CHAR - 0.5]
        late = NODE_EDGE + EPS + (0.03 if joint else 0)         # a change under the partner's low is seen by the poll
        for x, v in changes:
            if v == 0 and x > BIT * 10 + 13:
                self.need(False, "R3", f"the start edge after {name} comes {x:.2f} after the one before, not 286")
            off = x - BIT * round(x / BIT)
            self.need(-NODE_EDGE - EPS <= off <= late, "R2", f"{name}: W changes {x:.2f} after the start edge, {off:+.2f} "
                      f"from the place of bit {round(x / BIT)}")
        if seen != c.bits():
            self.need(False, *self._differs(c, seen, name, again))
        places = [round(x / BIT) for x, _ in changes]
        self.need(len(set(places)) == len(places), "R2", f"{name}: more than one change at the border of a bit")

    @staticmethod
    def _differs(c, seen, name, again):
        low_first = sum(bit << n for n, bit in enumerate(seen[2:10]))
        high_first = sum(bit << 7 - n for n, bit in enumerate(seen[2:10]))
        byte, other = (high_first, low_first) if c.name == "header" else (low_first, high_first)
        k = seen[1]
        text = f"{name} was sent as K = {k}, byte 0x{byte:02X}, bits {''.join(map(str, seen))}"
        if seen[0] == 1 or seen[10] == 0:
            return "R5", text + ": no start bit or no stop bit"
        if k == c.k and other == c.byte:
            return "R4", text + ": the byte is there in the wrong order of bits"
        if c.name in ("RUN", "count", "value"):
            return "R6", text
        if c.name == "payload" and k == 1 and byte == RUN:
            return "R7", text + ": a group of one or two bytes goes byte by byte"
        if c.name == "check":
            return "R8", text
        return "R13" if again else "R5", text

    async def _next(self, s, n, want):
        """The start edge of the character after the one that began at s."""
        await until(s + CHAR + 0.3)
        falls = [t for t, v in self.node if v == 0 and t > s + CHAR - 0.5]
        if not falls:
            await until(s + CHAR + 100)
            falls = [t for t, v in self.node if v == 0 and t > s + CHAR - 0.5]
            self.need(falls, "R5", f"the node frame stops after character {n + 1} ({want[n].name}), {want[n + 1].name} is missing")
        self.need(abs(falls[0] - s - CHAR) <= NODE_EDGE + EPS, "R3",
                  f"the start edge of character {n + 2} ({want[n + 1].name}) comes {falls[0] - s:.2f} after the one before, not 286")
        return falls[0]

    # ---- sending
    async def send(self, chars, at=None, prev=None, pace=None):
        """Sends characters, the first one at the moment `at` or a gap after the start edge `prev`. Returns their start edges."""
        pace, starts = pace or Pace(), []
        for c in chars:
            s = at if at is not None and not starts else prev + (c.gap or pace.gap())
            await until(s)
            self.side.drive(self.pin, 0)
            bits = c.bits()
            if c.spike:
                await until(s + c.spike)
                self.side.drive(self.pin, None)
                bits = [1] * 11
            for k in range(1, 11):
                if bits[k] != bits[k - 1]:
                    await until(s + BIT * k + pace.edge(k))
                    self.side.drive(self.pin, None if bits[k] else 0)
            if not bits[10]:
                await until(s + CHAR)
                self.side.drive(self.pin, None)
            starts.append(s)
            prev = s
        return starts

    async def pull(self, t1, t2):
        """Pulls W low from t1 to t2. Returns t2."""
        await until(t1)
        self.side.drive(self.pin, 0)
        await until(t2)
        self.side.drive(self.pin, None)
        return t2

    def quiet(self, rule, text):
        """The node must not have touched W since the last frame that was checked."""
        self.check()
        self.need(len(self.node) == self.known, rule, text)

    # ---- two senders together (Section 6)
    async def _header(self, t0, c, pace):
        """Sends the header c together with the node, whose start edge was t0, and looks at every bit. Returns the bit
        in which the partner lost, or None."""
        s, self.joint = t0 + pace.join, t0
        lost = None
        for k, bit in enumerate(c.bits()):
            await until(s + BIT * k + (pace.edge(k) if k else 0))
            self.side.drive(self.pin, None if bit else 0)
            await until(s + BIT * k + 13)
            if bit and self.side.level(self.pin) == 0:
                lost = k
                break
        if not c.stop:
            await until(s + CHAR)
            self.side.drive(self.pin, None)
        self.joint = None
        return lost

    async def lose(self, t0, header, own, pace=None):
        """Joins with the header `own`, which loses against the node's; the frame at t0 is then read as usual."""
        mine, theirs = Char("header", own).bits(), Char("header", header).bits()
        k = next(n for n in range(11) if mine[n] != theirs[n])
        assert theirs[k] == 0, "this header would win"
        lost = await self._header(t0, Char("header", own), pace or Pace())
        self.need(lost == k, "R5", f"the node wins the start in bit {k} of the header, where it sends a 0, but W is high there")

    async def win(self, t0, header, chars, pace=None):
        """Joins with a whole frame, which wins against the node's header. Returns the start edges of its characters."""
        mine, theirs = chars[0].bits(), Char("header", header).bits()
        k = next(n for n in range(11) if mine[n] != theirs[n])
        assert theirs[k] == 1, "this header would lose"
        pace = pace or Pace()
        lost = await self._header(t0, chars[0], pace)
        self.need(lost is None, "R11", f"the node read a 0 against its 1 in bit {k} of the header and drives W low in bit {lost}")
        await until(t0 + CHAR - 0.5)
        silent = theirs[:k] + [1] * (11 - k)
        seen = [self.at(self.node, t0 + BIT * n + 13) for n in range(11)]
        self.need(seen[:k] == silent[:k], "R5", f"header 0x{header:02X}: the node sends {seen[:k]} in the bits before it loses")
        self.need(seen == silent, "R11", f"the node lost in bit {k} of the header and still drives W low in bit "
                  f"{next((n for n in range(k, 11) if not seen[n]), 0)}")
        for t, _ in self.node:
            if t0 + EPS < t < t0 + CHAR - 0.5:
                off = (t - t0) - BIT * round((t - t0) / BIT)
                self.need(-NODE_EDGE - EPS <= off <= NODE_EDGE + 0.03 + EPS, "R2" if t - t0 < BIT * k + 1 else "R11",
                          f"header 0x{header:02X}: the node changes W {t - t0:.2f} after its start edge")
        self.account(t0 + CHAR - 0.5)
        starts = [t0] + await self.send(chars[1:], prev=t0, pace=pace)
        self.quiet("R11", "the node lost the start and drives W low later in the partner's frame")
        return starts

    async def clash(self, t0, want, n, k, a=0.5, b=25.5):
        """Pulls W low from a to b in bit k, a 1, of character n of the node's frame (n = 0: a lost start). The node must
        stop there. Returns when it looked at that bit."""
        s = await self.read(t0, want, upto=n)
        bits = want[n].bits()
        assert bits[k] == 1, "the node must send a 1 there"
        await self.pull(s + BIT * k + a, s + BIT * k + b)
        await until(s + CHAR + 40)
        self.check()
        seen = [self.at(self.node, s + BIT * m + 13) for m in range(k)]
        self.need(seen == bits[:k], "R5", f"character {n + 1} ({want[n].name}) has the bits {seen} before the conflict")
        later = [t - s for t, _ in self.node if t > s + BIT * k + NODE_EDGE + 0.03]
        self.need(not later, "R15" if n else "R11", f"the node read a 0 against its 1 in bit {k} of character {n + 1} ({want[n].name}) and drives W "
                  f"again {later[0] if later else 0:.2f} after the start edge of that character")
        self.account(s + CHAR + 40)
        return look(s, k)


# ---------------------------------------------------------------- the computer's side of a test
class Desk:
    def __init__(self, partner, pc):
        self.p, self.pc = partner, pc
        self.sent = 0                           # bytes given to the computer so far
        self.left = []                          # when each of them left the computer
        self.told = 0                           # bytes of pc.got that were checked
        self.reported = (float("-inf"),) * 2    # the last byte of the last report was handed over between these moments
        self.asked = now()
        self.task = cocotb.start_soon(self._follow())

    def stop(self):
        self.task.cancel()

    async def _follow(self):
        while True:
            while len(self.left) < self.sent - len(self.pc.out):
                self.left.append(now())
            await Timer(1, "us")

    # ---- commands
    def give(self, data):
        """Hands bytes to the computer. Returns how many it has got until now: the number that start() asks for."""
        self.pc.out.extend(data)
        self.sent += len(data)
        self.asked = now()
        return self.sent

    def command(self, header, payload):
        return self.give([0x01, header, len(payload)] + list(payload))

    async def taken(self, count, rule):
        """Waits until the chip has the first `count` bytes. Returns the times between which it got the last of them."""
        while len(self.left) < count:
            since = max(self.asked, self.p.wire[-1][0], *self.left[-1:], *self.pc.got.at[-1:])
            self.p.need(now() < since + 2500, rule, f"the node leaves {count - len(self.left)} bytes of the command with the computer")
            self.p.quiet(rule, "the node drives W low although it has nothing to send")
            await Timer(1, "us")
        return self.left[count - 1] - 1, self.left[count - 1] + TRANSFER

    # ---- the start of a node frame (Section 8)
    async def start(self, cmd, again=False):
        """Waits for the start edge of the command that ends with byte number `cmd`, and checks when it comes."""
        p = self.p
        repeat = "the repeated frame" if again else "the node frame"
        while len(p.node) == p.known:
            p.check()
            if len(self.left) < cmd:
                since = max(self.asked, p.wire[-1][0], *self.left[-1:], *self.pc.got.at[-1:])
                p.need(now() < since + 2500, "R10", f"no start: the node leaves {cmd - len(self.left)} bytes of the command with the computer")
            elif p.wire[-1][1] == 1:            # a start that comes later is told apart from one that never comes
                limit = self._latest(cmd, p.wire[-1][0])
                p.need(now() <= limit + 400, "R13" if again else "R10", f"{repeat} does not come: W is high since {now() - p.wire[-1][0]:.0f} us, "
                       f"the node has the whole command, and the computer got {hexs(self.pc.got[self.told:])} meanwhile")
            await First(p.line.value_change, Timer(10, "us"))
            await ReadOnly()
            p.see()
            await Timer(1, "ns")
        p.check()
        t0 = p.node[p.known][0]
        p.need([level for t, level in p.wire if t < t0][-1] == 1, "R9", f"{repeat} starts while W is low")
        rise = p.last_rise(t0)
        p.need(len(self.left) >= cmd, "R9", f"{repeat} starts while {cmd - len(self.left)} bytes of the command are missing")
        high = t0 - rise
        p.need(high >= 1500 - EPS, "R9", f"{repeat} starts after {high:.2f} us of high wire, not 1500")
        p.need(t0 >= self.left[cmd - 1] - 1, "R9", f"{repeat} starts {self.left[cmd - 1] - t0:.0f} us before the last byte of the command came")
        p.need(t0 >= self.reported[0], "R9", f"{repeat} starts {self.reported[0] - t0:.0f} us before the last report was sent")
        self.silent("Section 10", f"{repeat} starts, no report is due, and")
        limit = self._latest(cmd, rise)
        p.need(t0 <= limit + EPS, "R10", f"{repeat} starts {t0 - limit + 100:.2f} us after the moment that Section 8 names, not within 100")
        return t0

    def _latest(self, cmd, rise):
        a = max(rise, self.p.ready) + 1500
        b = max(self.left[cmd - 1] + TRANSFER, self.reported[1])     # a repeat waits for its 11 or 21, a new command for 10 or 20
        return max(a, b) + 100

    # ---- reports (Section 10)
    async def report(self, want, cause, rule, more=0, back=None):
        """The next bytes for the computer must be `want`, all between `cause` = (earliest, latest) and 500 after it.
        more: bytes of an earlier report with the same cause; back: when the computer came back, if it was away."""
        p, got, first = self.p, self.pc.got, self.told
        end = first + len(want)
        over = len(want) + more - 4
        wait = TO_COMPUTER + (NEXT_LOOK + PER_BYTE * over if over > 0 else 0)
        limit = max(cause[1] + 500, back or 0) + wait
        while len(got) < end and now() <= limit + 1000 and list(got[first:]) == want[:len(got) - first]:
            await Timer(5, "us")                # past the limit only to tell a late report from a missing one
        p.check()
        have = list(got[first:end])
        p.need(have == want, rule, f"the computer should get {hexs(want)} and has {hexs(have)}, {now() - cause[0]:.0f} us after the cause")
        p.need(got.at[first] >= cause[0], "R24", f"the report {hexs(want)} came {cause[0] - got.at[first]:.0f} us before its cause")
        p.need(got.at[end - 1] <= limit, "R24", f"the report {hexs(want)} was complete {got.at[end - 1] - cause[1]:.0f} us after its cause, "
               f"not within 500 (and {wait:.0f} for the computer)")
        self.told = end
        self.reported = (max(got.at[end - 1] - TO_COMPUTER, back or 0), got.at[end - 1])

    async def refused(self, count):
        """20 09 for the bad command that ends with byte number `count`. It is due when that byte has come and the report
        before it has been sent."""
        came = await self.taken(count, "R23")
        await self.report([0x20, 0x09], [max(two) for two in zip(came, self.reported)], "R23")

    def silent(self, rule, text):
        extra = list(self.pc.got[self.told:])
        self.p.need(not extra, rule, f"{text} the computer gets {hexs(extra)}")

    async def close(self, wait=60):
        """The end of a test: nothing more on W and nothing more for the computer."""
        await Timer(wait, "us")
        self.silent("Section 10", "after the last report")
        self.p.quiet("R1", "the node drives W low although it has nothing to send")
        self.p.what = ""

# inv_fs 상대 장치 모형: 교환을 시작하고, 노드의 선 시각·프레임·보고를 spec.md 의 R1~R22 와 대조하는 검사기
"""The partner of inv_fs, written against drive(pin, level or None), line(pin), level(pin) and other(pin).

Wires in the order in which the text names them: P0 SEL, P1 CLK, P2 PD (driven by the partner), P3 ND (by the node).

  p = Partner(bus, pc, start)       start: the time in ps at which the node began to run
  p.command([..])                   gives the computer a command: n and the n bytes
  await p.exchange(p.frame(...))    one exchange; the frame is any list of bits, right or wrong
  await p.pause(us)                 the computer moves nothing for that long
  await p.finish()                  waits for every report that is due and looks that no other one comes

The class Wires makes the exchanges and looks at the wires all the time (sections 2 and 3, R1, R2, R12). The class
Partner keeps what a node that follows the text must know at every moment, from the bits that really went over the wires
and from section 9 alone, and compares every frame and every report byte with it. Where the text leaves the node a
choice (a payload one exchange later, P=0 between 900 and 1000 us, ...), each allowed answer is accepted.

The first thing that breaks the text is kept in .fault and raised at the next step of the test."""
import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

SEL, CLK, PD, ND = 0, 1, 2, 3
NAME = ("SEL", "CLK", "PD", "ND")
NS, US = 1000, 1000000                  # all times in the models are whole ps
PATH = 60 * US                          # a byte needs up to 60 us from the node to pc.got (BENCH.md)


def now():
    return round(get_sim_time("ps"))


def header_check(flags):
    c = flags
    for _ in range(8):
        c = (c >> 1) ^ 0xC4 if c & 1 else c >> 1
    return c


def payload_check(data):
    return sum(data) % 255


def to_bits(data):
    return [b >> i & 1 for b in data for i in range(8)]


def to_bytes(bits):
    """The whole bytes in a list of bits."""
    return [sum(b << i for i, b in enumerate(bits[k:k + 8])) for k in range(0, len(bits) // 8 * 8, 8)]


def frame_bytes(a, s=0, data=None):
    flags = 0xB0 | (4 if data else 0) | a << 1 | s
    return [flags, header_check(flags)] + (list(data) + [payload_check(data)] if data else [])


def hexa(data):
    return " ".join(f"{b:02X}" for b in data) or "nothing"


def show(bits):
    """Bits as bytes, and the bits of a last byte that is not whole."""
    rest = bits[len(bits) // 8 * 8:]
    return hexa(to_bytes(bits)) + (f" + bits {''.join(map(str, rest))}" if rest else "")


def judge(bits):
    """Section 9: what a frame is to the side that gets it: (kind, A, S, payload, why). kind is 'header' for a wrong
    header, 'none' for a good header without a payload, 'wrong' for a wrong payload, 'right' for a right one."""
    if len(bits) < 16:
        return "header", None, None, None, f"only {len(bits)} bits came"
    flags, check = to_bytes(bits[:16])
    if check != header_check(flags):
        return "header", None, None, None, f"header check {check:02X} of flags {flags:02X} is wrong"
    if flags >> 3 != 0b10110:
        return "header", None, None, None, f"bits 7 to 3 of the flags {flags:02X} are wrong, the check is right"
    p, a, s = flags >> 2 & 1, flags >> 1 & 1, flags & 1
    if not p:
        return "none", a, s, None, f"good header, P=0, {len(bits)} bits"
    if len(bits) > 152 or len(bits) % 8:
        return "wrong", a, s, None, f"payload with {len(bits)} bits in the frame"
    rest = to_bytes(bits[16:])
    while rest and rest[-1] == 0xFF:
        rest.pop()
    if len(rest) < 2:
        return "wrong", a, s, None, f"{len(rest)} bytes stay behind the header without the FF"
    if payload_check(rest[:-1]) != rest[-1]:
        return "wrong", a, s, None, f"payload check {rest[-1]:02X} instead of {payload_check(rest[:-1]):02X}"
    return "right", a, s, rest[:-1], f"right payload with S={s}"


class Exchange:
    """What went over the wires in one exchange: times in ps, bits in the order of the wire."""

    def __init__(self, no, fall, options):
        self.no, self.fall, self.options = no, fall, options
        self.end = None                 # the rise of SEL
        self.pd, self.nd = [], []       # taken at the falling edges of CLK
        self.missing = False            # SEL was low for 100 us


class Wires:
    """The exchanges, and a look at all four wires during the whole test."""

    def __init__(self, bus, start=None):
        self.bus, self.t0 = bus, now() if start is None else start
        self.rng = random.Random(62)
        self.fault, self.x = None, None
        self.fall = self.end = self.rise = None         # last fall and last rise of SEL, last rise of CLK in it
        self.low, self.clocks = False, 0                # SEL is low; number of bits in the last exchange
        self.shift, self.pausing = 0, False             # a pause of the computer moves the next exchange
        self.mine = {SEL: 1, CLK: 0, PD: 1}             # all wires at rest
        for pin, level in self.mine.items():
            bus.drive(pin, level)
        cocotb.start_soon(self._watch_nd())
        cocotb.start_soon(self._watch_drivers())
        for pin in self.mine:
            cocotb.start_soon(self._watch_own(pin))

    # ---- what breaks the text
    def us(self, t):
        return f"{(t - self.t0) / US:.3f} us"

    def broken(self, rule, demand, seen, t=None):
        """Keeps the first thing that breaks the text."""
        if self.fault is None:
            self.fault = (f"{rule} broken at {self.us(now() if t is None else t)} after the start. "
                          f"Demanded: {demand}. Seen: {seen}.{self.story()}")

    def story(self):
        return ""

    def check(self):
        if self.fault:
            raise AssertionError(self.fault)

    # ---- time
    async def _to(self, t):
        if t > now():
            await Timer(t - now(), "ps")

    async def until(self, t):
        """Waits until t and raises on the way what broke the text."""
        while now() < t:
            await self._to(min(t, now() + 40 * US))
            self.check()

    async def sleep(self, us):
        await self.until(now() + round(us * US))

    # ---- the four wires
    def _drive(self, pin, level):
        self.mine[pin] = level
        self.bus.drive(pin, level)

    def _level(self, pin):
        try:
            return self.bus.level(pin)
        except ValueError:                              # x: two sides drive different levels
            return None

    async def _watch_own(self, pin):
        while True:
            await self.bus.line(pin).value_change
            if self._level(pin) != self.mine[pin]:
                self.broken("section 2 (wires)", f"the partner alone drives {NAME[pin]}", "the node drives it as well")

    async def _watch_nd(self):
        while True:
            await self.bus.line(ND).value_change
            self._nd_changes(now(), self._level(ND))

    def _nd_changes(self, t, level):
        """R1, R2, R12: when ND may change."""
        to = f"ND goes {'high' if level else 'low'}"
        if self.low and t - self.fall >= 100 * US:
            if t - self.fall > 110 * US:
                self.broken("R12", "with SEL stuck low ND is released and high from 110 us after the fall of SEL on",
                            f"{to} {(t - self.fall) / US:.3f} us after the fall", t)
        elif self.low and self.rise is None:
            self.broken("R1", "ND is high from 125 ns after an end to the next first rising edge of CLK",
                        f"{to} {(t - self.fall) / NS:.1f} ns after the fall of SEL, before any clock", t)
        elif self.low:
            d = (t - self.rise) / NS
            if not 40 <= d <= 125:
                self.broken("R2", "ND changes only 40 to 125 ns after a rising edge of CLK",
                            f"{to} {d:.1f} ns after the rising edge of bit {len(self.x.nd)} (counted from 0)", t)
        elif self.end is None:
            self.broken("R1", "ND is at rest, high, before the first exchange", to, t)
        elif t - self.end > 125 * NS:
            self.broken("R1", "ND is high from 125 ns after an end to the next first rising edge of CLK",
                        f"{to} {(t - self.end) / NS:.1f} ns after the end", t)

    def _nd_must(self, t):
        """Has the node to drive ND at t? (True, False or None for either, the statement, its words)"""
        if self.fall is None:
            return False, "section 2 (wires)", "outside of an exchange the node releases ND"
        if self.low:
            d = t - self.fall
            if d < 40 * NS:
                return False, "section 3, point 1", "the node begins to drive ND 40 to 125 ns after the fall of SEL"
            if 125 * NS < d < 100 * US:
                return True, "section 3, point 1", ("the node begins to drive ND 40 to 125 ns after the fall of SEL "
                                                    "and drives it in the whole exchange")
            return (False if d > 110 * US else None), "R12 (section 9, missing end)", \
                "with SEL stuck low the node releases ND 100 to 110 us after the fall"
        d, words = t - self.end, "the node releases ND 40 to 125 ns after the end"
        if self.x.missing or d > 125 * NS:
            return False, "section 3, point 5 (R1)", words
        return (True if d < 40 * NS else None), "section 3, point 5", words

    def _look(self, t):
        """Who drives the four wires at this moment?"""
        must, rule, words = self._nd_must(t)
        does = self.bus.other(ND)
        if must is not None and must != (does is not None):
            since = self.fall if self.low else self.end
            when = f", {(t - since) / US:.4f} us after SEL went {'low' if self.low else 'high'}" if since else ""
            self.broken(rule, words, f"the node {'does not drive' if does is None else 'drives'} ND{when}", t)
        for pin in (SEL, CLK, PD):
            if self.bus.other(pin) is not None:
                self.broken("section 2 (wires)", f"the partner alone drives {NAME[pin]}", "the node drives it as well", t)

    async def _watch_drivers(self):
        while True:
            await Timer(970300, "ps")
            self._look(now())

    async def _look_after(self, t):
        for ns in (20, 39.9, 80, 125.1):
            await self._to(t + round(ns * NS))
            self._look(now())

    # ---- one exchange
    def _start_time(self, at, gap):
        """When the next exchange starts, and a guard: the partner itself keeps to section 6. A pause of the computer
        moves the start by its whole length (section 10)."""
        if self.fall is None:
            t = self.t0 + round((1500 if at is None else at) * US)
            low, high = self.t0 + 1000 * US, self.t0 + 2000 * US
        else:
            sign_of_life = self.clocks <= 16            # else 600 to 700 us after the end
            low = self.end + 600 * US
            high = self.fall + 2010 * US if sign_of_life else self.end + 700 * US
            t = self.fall + 2000 * US if sign_of_life else self.end + 650 * US
            if gap is not None:
                t = self.end + round(gap * US)          # after 16 bits or fewer: the partner has a payload to send
            t = self.t0 + round(at * US) if at is not None else t + self.shift
        low, high = low + self.shift, high + self.shift
        assert low <= t <= high, f"the test itself breaks section 6: start at {self.us(t)}, allowed {self.us(low)} to {self.us(high)}"
        return min(t + self.rng.randrange(20 * NS), high) if at is None else t

    async def exchange(self, bits, *, at=None, gap=None, clocks=None, lead=5.0, tail=0.55, period=340.0, jitter=0.0,
                       stuck=None, deaf=False, byte=None):
        """One exchange with the partner's frame `bits` (0 and 1 in the order of the wire).

        at: start in us after the start of the node; gap: start in us after the last end; neither: as section 6 says.
        clocks: exactly so many bits. Without it section 3 counts: 19 bytes if bit P of the node came as 1, else len(bits).
        lead: fall of SEL to the first rise of CLK, us; tail: last falling edge to the rise of SEL, us;
        period and jitter: ns; stuck: SEL stays low for so many us, counted from its fall (missing end), or until the
        function `stuck` says True.
        deaf: the partner does not take a payload that comes in this exchange (its bits were damaged on the way).
        byte: (command, us): the next byte that the computer holds back of this command is in the chip's queue so many us
        after the fall of SEL, before it if negative."""
        while self.pausing:
            await self.sleep(1)
        t = self._start_time(at, gap)
        if byte:
            cocotb.start_soon(self._arrive(byte[0], t + round(byte[1] * US)))
        await self.until(t)
        self.shift = 0
        x = self.x = Exchange(1 if self.x is None else self.x.no + 1, t, self._begin(t))
        self.fall, self.low, self.rise = t, True, None
        self._drive(SEL, 0)
        await self._look_after(t)
        half, per = round(period * NS / 2), round(period * NS)
        first = last = t + round(lead * US)
        n = len(bits) if clocks is None else clocks

        def j():
            return round(self.rng.uniform(-jitter, jitter) * NS)

        i = 0
        while i < n:
            ideal = first + i * per
            rise = ideal + (j() if i else 0)
            own = bits[i] if i < len(bits) else 1
            for when, pin, level in sorted([(rise + j(), PD, own), (rise, CLK, 1)]):
                await self._to(when)
                if pin == CLK:
                    self.rise = now()
                self._drive(pin, level)
            last = ideal + half + j()
            await self._to(last)
            if not x.missing and last - t >= 100 * US:
                self._missing_end(x)
            self._look(last)
            x.nd.append(self._level(ND))
            x.pd.append(own)
            self._drive(CLK, 0)
            i += 1
            if i == 3 and clocks is None and x.nd[2]:
                n = 152
        self.clocks = n
        until, stuck = (stuck, max(111, (last - t) / US + 1)) if callable(stuck) else (None, stuck)
        end = last + round(tail * US) if stuck is None else t + round(stuck * US)
        assert stuck is None and end - t < 100 * US or stuck and stuck > 110 and end > last, "the test itself breaks section 3 or 9"
        if stuck is not None:
            await self._to(t + 100 * US)
            if not x.missing:
                self._missing_end(x)
            await self._to(t + 110 * US + 100)
            self._look(now())
            if self._level(ND) != 1:
                self.broken("R12", "with SEL stuck low ND is high from 110 us after the fall of SEL on", "ND is low")
            await self.until(end)
            while until and not until():
                await self.sleep(5)
            end = now()
        else:
            await self._to(end)
        x.end = self.end = end
        self.low = False
        self._drive(SEL, 1)
        self._drive(PD, 1)
        await self._look_after(end)
        if self._level(ND) != 1:
            self.broken("R1", "ND is high from 125 ns after an end to the next first rising edge of CLK", "ND is low 125.1 ns after the end")
        self._after(x, deaf)
        self.check()
        return x

    # ---- the class Partner fills these
    def _begin(self, t):
        return []

    def _missing_end(self, x):
        x.missing = True

    def _after(self, x, deaf):
        pass


class Command:
    def __init__(self, data, mark):
        self.data, self.mark = data, mark       # mark: how many bytes the computer has sent when this one is complete
        self.held = []                          # bytes that the computer does not have yet
        self.given = self.left = None           # when the computer had it all, when its last byte left the computer


class Own:
    """The node's payload under way."""

    def __init__(self, data, s):
        self.data, self.s, self.count, self.end = data, s, 0, None


class Due:
    """A report that the text demands. maybe: the text leaves it open (0xE4 with a good header within 5.4 ms)."""

    def __init__(self, data, cause, rule, words):
        self.data, self.cause, self.rule, self.words, self.maybe = data, cause, rule, words, False


class Partner(Wires):
    def __init__(self, bus, pc, start=None):
        super().__init__(bus, start)
        self.pc = pc
        self.a = 1                                      # the partner's own A
        self.node_a = 1                                 # the A that the node must send
        self.good_a, self.good_end, self.told = None, self.t0, False    # last good header; 0xE4 is owed or told
        self.own, self.free = None, None                # node's payload under way; since when section 7 allows a new one
        self.waiting, self.put = [], 0                  # commands not yet sent on the wires; bytes put into pc.out
        self.due, self.part, self.seen = [], 0, 0       # reports still to come, bytes of the first one, bytes read in pc.got
        self.pauses, self.looks = [], []                # pauses of the computer; looks of nothing_before()
        cocotb.start_soon(self._watch_reports())

    # ---- for the tests
    def frame(self, data=None, *, a=None, s=None, flags_xor=0, hcheck_xor=0, check=None):
        """The partner's frame as bits. Without more words it is right and new: A of the partner, S the opposite of the
        node's A. flags_xor changes the flags under a right header check, hcheck_xor only the check."""
        a = self.a if a is None else a
        s = (1 - self.node_a if data else 0) if s is None else s
        out = frame_bytes(a, s, data)
        out[0] ^= flags_xor
        out[1] = header_check(out[0]) ^ hcheck_xor
        if check is not None:
            out[-1] = check
        return to_bits(out)

    def command(self, data, hold=0):
        """Gives the computer the command n, data; the last `hold` bytes only with more()."""
        text = [len(data)] + list(data)
        assert not (self.waiting and self.waiting[-1].held), "the test itself: a command is not complete yet"
        c = Command(list(data), self.put + len(text))
        self.waiting.append(c)
        c.held = text
        self.more(c, len(text) - hold)
        return c

    def more(self, c, n=99):
        part, c.held = c.held[:n], c.held[n:]
        self.pc.out.extend(part)
        self.put += len(part)
        if not c.held:
            c.given = now()

    async def _arrive(self, c, t):
        """The next byte of c that the computer holds back is in the chip's queue at the time t. The queue has room for four
        bytes, and the node need not take them early: use it for commands with 3 payload bytes at most."""
        raw = getattr(self.bus, "xfer", None) or self.pc.raw
        await self._to(t - 80 * US)
        async with self.pc.lock:
            begin = now()
            wait = (await raw([0x03, 0, 0, 0, 0]))[4] >> 4 & 7
            takes = (now() - begin) * 5 // 12           # two bytes on the link instead of five
            assert wait < 4 and not self.pc.out and now() < t - takes, "the test itself: no room for this byte"
            await self._to(t - takes)
            await raw([0x20, c.held.pop(0)])
            self.put += 1
            self.looks.append((begin, now()))
            if not c.held:
                c.given = now()

    async def pause(self, us):
        """The computer moves nothing in either direction for so long."""
        self.pausing = True
        async with self.pc.lock:
            this = [now(), None]
            self.pauses.append(this)
            await Timer(round(us * US), "ps")
            this[1] = now()
        self.shift += this[1] - this[0]
        self.pausing = False

    async def reports(self):
        """Waits until every report that is due now has come."""
        while [d for d in self.due if not d.maybe]:
            await self.sleep(5)
        self.check()

    async def demanded(self, c):
        """The time in us after the start from which on the text demands the payload of c, once its last byte is on the way."""
        while c.left is None:
            await self.sleep(2)
        return (self._demanded(c) - self.t0) / US + 1

    async def finish(self, quiet=120):
        await self.reports()
        await self.sleep(quiet)

    async def nothing_before(self, t, rule, words):
        """Looks into the chip's queue to the computer just before the time t: no byte may wait there that is not due. The
        report itself reaches the computer up to 60 us later, so its time alone does not show that it was too early."""
        raw = getattr(self.bus, "xfer", None) or self.pc.raw
        await self._to(t - 300 * US)
        async with self.pc.lock:                        # how long does one look take?
            begin = now()
            await raw([0x03, 0, 0, 0, 0])
            takes = now() - begin
        await self._to(t - takes - 40 * US)             # the computer may be in the middle of its own look
        async with self.pc.lock:
            begin = now()
            await self._to(t - takes - NS)
            waits = (await raw([0x03, 0, 0, 0, 0]))[4] & 7
            self.looks.append((begin, now()))
        self._read_reports()
        if waits > sum(len(d.data) for d in self.due) - self.part:
            self.broken(rule, words, f"{waits} byte(s) of a report wait for the computer already")

    # ---- limits
    def latest(self, since, us):
        """The latest time of something that has `us` from `since` on: a pause of the computer moves it by its whole
        length if the count began before the pause ended (section 10)."""
        t = since + round(us * US)
        for a, b in self.pauses:
            b = now() if b is None else b
            if since < b and a <= t:
                t += b - a
        return t

    def _timers(self, t):
        """0xF1 and 0xE4, whose cause is a time, in the order of the causes."""
        todo = [] if self.told else [(self.good_end + 5000 * US, 0xE4)]
        if self.own and self.own.count == 4:
            todo.append((self.own.end + 900 * US, 0xF1))
        for cause, what in sorted(todo):
            if cause > t:
                continue
            if what == 0xF1:
                self._owe([0xF1], cause, "R18", "0xF1 comes 900 to 1300 us after the end of the fourth sending")
                self.own = self.good_a = self.free = None
            else:
                self._owe([0xE4], cause, "R20", "0xE4 comes 5.0 to 5.4 ms after the end of the exchange with the last good "
                                                "header, or after the start")
                self.told = True

    def _owe(self, data, cause, rule, words):
        self.due.append(Due(data, cause, rule, words))

    # ---- what the node may send
    def _begin(self, t):
        self._timers(t)
        self._read_reports()
        return self._options(t)

    def _options(self, t):
        """The frames that the node may send in an exchange that starts at t: [(payload or None, S, statement, words)]."""
        own = self.own
        if own:
            d = f"(here {(t - own.end) / US:.1f} us)"
            if t < own.end + 900 * US:
                return [(None, 0, "R15", f"P=0 in an exchange that starts less than 900 us after the end of an unacknowledged sending {d}")]
            again = (own.data, own.s, "R17", "the first exchange that starts 1000 us or more after the end of a sending without "
                                             f"acknowledgment {d} carries the same payload and S")
            none = (None, 0, "R17", f"P=0 or the same payload again between 900 and 1000 us after the end of a sending {d}")
            return [again, none] if t < self.latest(own.end, 1000) else [again]
        if self.good_a is None:
            return [(None, 0, "R19", "P=0: after the start and after each 0xF1 no payload before a new good header")]
        if not self.waiting:
            return [(None, 0, "R4", "P=0 without a payload to send")]
        c = self.waiting[0]
        none = (None, 0, "R13 (section 10)", "P=0 until all n bytes of the command have come")
        if c.left is None:
            return [none]
        new = (c.data, 1 - self.good_a, "R13", "the payload of the waiting command is in this exchange: its last byte left the computer "
               f"{(t - c.left) / US:.0f} us before, section 7 allows it since {(t - max(c.given, self.free)) / US:.0f} us")
        return [new] if t >= self._demanded(c) else [new, none]

    def _demanded(self, c):
        """From when on an exchange that section 7 allows must have the payload of c: its last byte has left the computer 600 us
        before (and 10 us, because the partner looks at the computer now and then), and the node had its time to take it."""
        return max(self.latest(c.left, 610), self._take_until(c))

    def _take_until(self, c):
        """The latest time at which the node takes a command that waits: 600 us and 25 us for each byte (section 10)."""
        return self.latest(max(c.given, self.free), 600 + 25 * (len(c.data) + 1))

    def _judge_node(self, x, end):
        """Compares the node's frame with the allowed ones; a frame with P=1 is a sending that ends at `end`."""
        c = self.waiting[0] if self.waiting else None
        if self.own is None and self.good_a is not None and c and c.left is not None and x.options[0][0] is None \
                and c.left <= x.fall + 11 * US:         # the last byte came between the fall of SEL and the first bits
            x.options.append((c.data, 1 - self.good_a, "R13", "the payload of the command"))
        n = len(x.nd)
        fits = [o for o in x.options if x.nd == (to_bits(frame_bytes(self.node_a, o[1], o[0])) + [1] * n)[:n]]
        if not fits:
            return self._explain(x)
        assert len(fits) == 1 and (n > 2 or fits[0][0] is None), "the test itself: too few bits to see whether this is a sending"
        data, s = fits[0][:2]
        if data:
            if self.own is None:
                self.waiting.pop(0)
                self.own = Own(data, s)
            self.own.count += 1
            self.own.end = end
            x.sending = self.own.count

    def _explain(self, x):
        """Which statement does the node's frame break?"""
        nd, best = x.nd, x.options[0]
        flags = to_bytes(nd[:8])[0] if len(nd) > 7 and None not in nd[:8] else None
        want = f"the node's frame {hexa(frame_bytes(self.node_a, best[1], best[0]))} and ones behind it"
        saw = f"ND {show([b or 0 for b in nd])}"
        both = f"{want} [{best[3]}]"
        if None in nd:
            return self.broken("section 2 (wires)", "only the node drives ND", "two levels at once on ND", x.fall)
        if flags is not None and flags >> 3 != 0b10110:
            return self.broken("R3", f"bits 7 to 3 of the node's flags are 10110; {both}", saw, x.fall)
        if len(nd) > 1 and nd[1] != self.node_a:
            return self.broken("R5", f"A={self.node_a}, the S of the last payload taken (1 before the first); {want}", f"A={nd[1]}: {saw}", x.fall)
        if len(nd) > 2 and all(nd[2] != (o[0] is not None) for o in x.options):
            return self.broken(best[2], best[3], f"P={nd[2]}: {saw}; right would be {want}", x.fall)
        mine = [o for o in x.options if len(nd) > 2 and nd[2] == (o[0] is not None)] or [best]
        data, s, rule, words = mine[0]
        want = f"{hexa(frame_bytes(self.node_a, s, data))} and ones behind it"
        if nd and nd[0] != s:
            if data is None:
                return self.broken("R4", f"S=0 without a payload; {want}", saw, x.fall)
            rule, words = ("R17", "sent again with the same S") if self.own else \
                ("R14", f"S={s}, the opposite of the A in the last good header" + ("" if self.good_a else " (A=0)"))
            return self.broken(rule, f"{words}; {want}", f"S={nd[0]}: {saw}", x.fall)
        got = to_bytes(nd)
        if len(got) > 1 and got[1] != header_check(got[0]):
            return self.broken("R3", f"header check {header_check(got[0]):02X} for the flags {got[0]:02X}; {want}", saw, x.fall)
        if data is None:
            return self.broken("R4", f"ones behind the header without a payload; {want}", saw, x.fall)
        k = 2 + len(data)
        if got[2:k] != list(data)[:len(got) - 2]:
            return self.broken("R17" if self.own else "R13 (R22)", f"the payload {hexa(data)} [{words}]; {want}", saw, x.fall)
        if len(got) > k and got[k] != payload_check(data):
            return self.broken("R9" if sum(data) % 255 == 0 else "section 5 (R9)", f"payload check {payload_check(data):02X}, the sum "
                               f"{sum(data)} modulo 255; {want}", saw, x.fall)
        self.broken("section 4 (R4)", f"ones behind the last field; {want}", saw, x.fall)

    # ---- what the node must make of the exchange
    def _missing_end(self, x):
        x.missing = True
        t = x.fall + 100 * US
        self._timers(t)
        self._judge_node(x, t)
        x.judged = "missing end: neither frame counts"
        self._owe([0xE3], t, "R12", "0xE3 comes 100 to 500 us after the fall of SEL when SEL stays low")

    def _after(self, x, deaf):
        if x.missing:
            return self._log(x)
        t = x.end
        self._timers(t)
        self._judge_node(x, t)
        kind, a, s, data, x.judged = judge(x.pd)
        if kind == "header":
            self._owe([0xE1], t, "R10", f"0xE1 for a wrong header ({x.judged})")
            return self._log(x)
        for d in self.due:                              # a good header within 5.4 ms may prevent 0xE4 (section 8)
            if d.data == [0xE4] and t <= self.latest(d.cause, 400):
                d.maybe = True
        self.good_end, self.good_a, self.told = t, a, False
        if self.own and self.own.s == a:
            self._owe([0xA1], t, "R16", f"0xA1 for a good header whose A={a} equals the S of the payload under way")
            self.own, self.free = None, t
        elif self.own is None and self.free is None:
            self.free = t
        if kind == "wrong":
            self._owe([0xE2], t, "R11", f"0xE2 for a wrong payload ({x.judged})")
        elif kind == "right" and s != self.node_a:
            self.node_a = s
            rule = "R8" if data[-1] == 0xFF else "R9" if sum(data) % 255 == 0 else "R6"
            self._owe([0xD1, len(data)] + data, t, rule, "0xD1, n and the n bytes of a new payload")
        elif kind == "right":
            x.judged += ", equal to the node's A: it has come again, no report (R7)"
        came = judge(x.nd)
        if came[0] == "right" and not deaf:             # section 9 for the partner's own side
            self.a = came[2]
        self._log(x)

    def _log(self, x):
        cocotb.log.info("%s", self._tell(x))

    def _tell(self, x):
        text = f"exchange {x.no}: SEL falls at {self.us(x.fall)}"
        if x.end or x.missing:
            text += f", {len(x.pd)} bits, " + (f"SEL rises at {self.us(x.end)}" if x.end else "SEL still low") + \
                f"; partner {show(x.pd)} [{getattr(x, 'judged', '')}]; node {show([b or 0 for b in x.nd])}"
            if getattr(x, "sending", 0):
                text += f" [sending {x.sending}]"
        return text

    # ---- what comes to the computer
    async def _watch_reports(self):
        while True:
            await Timer(2, "us")
            t = now()
            gone = self.put - len(self.pc.out)
            for c in self.waiting:
                if c.left is None and c.given is not None and gone >= c.mark:
                    c.left = t
            self._timers(t)
            self._read_reports()
            c = self.waiting[0] if self.waiting else None
            if c and c.given is not None and c.left is None and self.own is None and self.free is not None \
                    and t > self._take_until(c) + 30 * US:
                self.broken("R13 (section 10)", f"the node takes the waiting command of {len(c.data) + 1} bytes within 600 us and 25 us for each "
                            f"byte after section 7 allows it, so until {self.us(self._take_until(c))}",
                            f"{len(self.pc.out)} of its bytes are still in the computer")

    def _read_reports(self):
        got = self.pc.got
        while self.seen < len(got) and self.fault is None:
            b, t = got[self.seen], round(got.at[self.seen] * US)
            if self.due and self.due[0].maybe and b != 0xE4:
                self.due.pop(0)
            elif not self.due:
                return self._not_due(b, t)
            else:
                self._one_byte(self.due[0], b, t)
        if self.due and now() > self._limit(self.due[0]) + 3 * US:
            d = self.due[0]
            if d.maybe:
                self.due.pop(0)
            else:
                self.broken(d.rule, f"{d.words}: {hexa(d.data)}, all of it until {self.us(self._limit(d))} (400 us after its cause "
                            f"at {self.us(d.cause)}, 60 us more for the way to the computer)",
                            f"only {self.part} of its {len(d.data)} bytes" if self.part else "nothing")

    def _limit(self, d):
        t = self.latest(d.cause, 400) + PATH
        return t + sum(b - a for a, b in self.looks if b > d.cause and a <= t)     # our own looks hold the computer up

    def _one_byte(self, d, b, t):
        if b != d.data[self.part]:
            place = f"byte {self.part + 1} of it is {b:02X}" if self.part else f"{b:02X}"
            also = f" (then {', '.join(hexa(o.data) for o in self.due[1:])})" if self.due[1:] else ""
            return self.broken(d.rule, f"{d.words}: {hexa(d.data)}{also}; reports in the order of their causes", place, t)
        if t < d.cause:
            return self.broken("section 10 (reports)", f"no byte of a report before its cause at {self.us(d.cause)}", f"{b:02X}", t)
        self.part += 1
        self.seen += 1
        if self.part == len(d.data):
            if t > self._limit(d):
                self.broken(d.rule, f"{d.words}, the last byte until {self.us(self._limit(d))} (400 us after the cause, 60 us more for the "
                            "way to the computer)", f"it came {(t - d.cause) / US:.0f} us after the cause", t)
            self.due.pop(0)
            self.part = 0

    def _not_due(self, b, t):
        """A byte that no report explains."""
        rule, demand, saw = "section 10 (reports)", "no report now", f"byte {b:02X}"
        if b == 0xE4:
            rule = "R20"
            demand = "0xE4 only once until another good header has come" if self.told else \
                "0xE4 not before 5.0 ms without a good header"
            saw += f" {(t - self.good_end) / US / 1000:.3f} ms after the last good header or the start"
        elif b == 0xF1:
            rule, demand = "R18", "0xF1 only when 900 us are over after the end of the fourth sending"
            if self.own and self.own.end:
                saw += f" {(t - self.own.end) / US:.0f} us after the end of sending {self.own.count}"
        elif self.low:
            demand = "no byte of a report before its cause, the end of the exchange (or 100 us with SEL low)"
        elif b == 0xA1:
            rule, demand = "R16", "0xA1 once, and only for a good header that acknowledges the payload under way"
        elif b == 0xD1:
            rule, demand = "R7 / R6", "0xD1 only for a right payload that is new"
        elif self.x and self.x.end:
            demand = f"no report more after exchange {self.x.no}"
        self.broken(rule, demand, saw, t)

    def story(self):
        """What a stranger needs to follow a failure."""
        text = f"\n  Last: {self._tell(self.x)}" if self.x else "\n  No exchange yet"
        if self.own:
            text += f"\n  Node's payload under way: {hexa(self.own.data)}, S={self.own.s}, sent {self.own.count} times"
            text += f", last sending ended at {self.us(self.own.end)}" if self.own.end else ""
        came = [f"{b:02X} at {self.us(round(t * US))}" for b, t in list(zip(self.pc.got, self.pc.got.at))[-6:]]
        return text + f"\n  Last bytes at the computer: {', '.join(came) or 'none'}. Times are us after the start of the node."

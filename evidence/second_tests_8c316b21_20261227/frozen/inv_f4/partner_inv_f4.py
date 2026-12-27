# Quadrille(inv_f4) 상대 장치 모형: 선을 끝까지 지켜보며 노드를 판정하고, 답 프레임에서 ACK 또는 일부러 틀린 답을 보냄
"""The partner of protocol inv_f4 and the computer behind the node, both as judges of the node.

  Reply     what the partner does in one answer frame: a good ACK, or one of the bad answers of section 6
  Partner   watches every change of the wires and of the node's drivers, judges it, and speaks in the answer frames
  Desk      the computer: moves the bytes itself, so the begin and the end of every transfer are known

Partner uses only drive(pin, level or None), line(pin), level(pin) and other(pin) of its side. The first breach of the
text is kept in Partner.broken, a sentence that begins with the number of the statement."""
import cocotb
from cocotb.triggers import Event, First, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time

# The pins in the order in which the text names the wires
CK, FR, D0, D1, D2, D3 = PINS = range(6)
DATA = (D0, D1, D2, D3)
NAMES = ("CK", "FR", "D0", "D1", "D2", "D3")

NS = 1000                       # every time in this file is a whole number of picoseconds
US = 1000 * NS
EDGE = 15 * NS                  # section 2: the node makes each change within 15 ns of its time
SLACK = 30 * NS                 # section 5: limits in us count from real edges, plus or minus 30 ns


def now():
    return round(get_sim_time("ps"))


def check(data):
    """Section 4, word by word: the field Check of these bytes."""
    r = 0xFFFF
    for byte in data:
        for i in range(8):
            r = (r >> 1) ^ 0x8A68 if (r ^ (byte >> i)) & 1 else r >> 1
    return r ^ 0xFFFF


def with_check(data):
    c = check(data)
    return bytes(data) + bytes([c & 255, c >> 8])


def to_nibbles(data):
    """Section 3: bits 0 to 3 of a byte go in its first clock period, bits 4 to 7 in its second."""
    return [x for byte in data for x in (byte & 15, byte >> 4)]


def to_bytes(nibbles):
    return bytes(a | b << 4 for a, b in zip(nibbles[::2], nibbles[1::2]))


def hexa(data):
    return " ".join(f"{b:02X}" for b in data)


def good_answer(nibbles, s):
    """Section 5, rule 4, on what the node reads: a released wire reads 1."""
    data = to_bytes([15 if n is None else n for n in nibbles])
    return data[0] == 0x50 + s and with_check(data[:3]) == data


# ---------------------------------------------------------------- what the partner does in an answer frame
class Reply:
    """nibbles(s): ten entries, None where the partner leaves the wires released. good: the node has to take it.
    why: the statement that rules what follows. pace: the times after the rise of CK, see PACES."""

    def __init__(self, name, why, make, count=None, pace=None):
        self.name, self.why, self.make, self.count, self.pace = name, why, make, count, pace
        self.good = count is not None

    def nibbles(self, s):
        out = self.make(s)
        assert len(out) == 10 and good_answer(out, s) == self.good, f"the test itself is wrong: {self.name}, {out}"
        return out


def ack(s, count):
    return with_check([0x50 + s, count & 255, count >> 8])


def good(count, pace=None):
    return Reply(f"a good ACK with Count 0x{count:04X}", "R10", lambda s: to_nibbles(ack(s, count)), count, pace)


def silent():
    return Reply("no answer, the data wires stay released", "R11", lambda s: [None] * 10)


def late(k, count, pace=None):
    """The right ACK, k nibbles late; FR rises before it is complete."""
    return Reply(f"a right ACK that starts {k} nibble(s) late", "R12",
                 lambda s: ([None] * k + to_nibbles(ack(s, count)))[:10], pace=pace)


def flipped(bit, count, pace=None):
    """The right ACK with one of its 40 bits inverted, numbered in the order of sending."""
    def make(s):
        data = bytearray(ack(s, count))
        data[bit // 8] ^= 1 << bit % 8
        return to_nibbles(data)
    field = ("Kind", "Count, low byte", "Count, high byte", "Check, low byte", "Check, high byte")[bit // 8]
    return Reply(f"an ACK with bit {bit % 8} of its {field} inverted", "R13", make, pace=pace)


def broken_off(k, count, pace=None):
    """The right ACK up to nibble k-1, then the wires are released."""
    return Reply(f"an ACK that breaks off after {k} nibble(s)", "R13",
                 lambda s: to_nibbles(ack(s, count))[:k] + [None] * (10 - k), pace=pace)


def other_s(count, pace=None):
    return Reply("an ACK with a right Check but the other S", "R14",
                 lambda s: to_nibbles(ack(1 - s, count)), pace=pace)


def other_kind(kind, count, pace=None):
    return Reply(f"an answer with a right Check but Kind 0x{kind:02X}", "R14",
                 lambda s: to_nibbles(with_check([kind, count & 255, count >> 8])), pace=pace)


def kind_flipped(bit, count, pace=None):
    return Reply(f"an answer with a right Check but bit {bit} of its Kind inverted", "R14",
                 lambda s: to_nibbles(with_check([(0x50 + s) ^ (1 << bit), count & 255, count >> 8])), pace=pace)


def raw_answer(name, make, pace=None):
    """An answer whose Check is wrong in more than one bit: section 6, first line."""
    return Reply(name, "R13", lambda s: to_nibbles(make(s)), pace=pace)


# Section 2: nibble k comes 5 to 25 ns after CK rises, the release 5 to 25 ns after FR rises. One entry for each wire;
# the wires need not change together. The odd numbers keep off the grid of the chip's clock.
PACES = {
    "early": lambda k: (5, 5, 5, 5),
    "late": lambda k: (25, 25, 25, 25),
    "skew": lambda k: ((5, 25, 5, 25), (25, 5, 25, 5))[k % 2],
    "middle": lambda k: (15, 15, 15, 15),
    "swing": lambda k: ((5, 5, 5, 5), (25, 25, 25, 25))[k % 2],
}


# ---------------------------------------------------------------- one command, one frame
class Command:
    def __init__(self, number, data, replies, s):
        self.number, self.data, self.replies, self.s = number, bytes(data), list(replies), s
        self.n = self.data[0]
        assert self.n <= 32 and len(self.data) == 1 + self.n, "the test itself is wrong: no command of section 9"
        bad = [r for r in replies if not r.good]
        assert len(bad) == 4 == len(replies) or (len(bad) == len(replies) - 1 < 4 and replies[-1].good), \
            "the test itself is wrong: bad answers, then a good one, or four bad ones"
        for r in replies:
            r.nibbles(s)                    # it is as good or as bad as it says
        self.kind = 0x30 + s if self.n else 0x60
        self.begun = None                   # when the transfer of its first byte began
        self.first = self.last = None       # when the transfer of its last byte began and ended
        self.frames = []                    # its node frames
        self.over = None                    # the end of its last answer frame
        self.report = None                  # the three bytes that the text demands
        self.taken = None                   # when the computer had them

    def __str__(self):
        what = f"DATA with {self.n} payload byte(s), S = {self.s}" if self.n else "ZERO"
        return f"command {self.number} since power-on ({what})"


class Frame:
    def __init__(self, start, answer, levels, zeros, zero_good=False):
        self.start, self.answer, self.end = start, answer, None     # fall of FR, answer frame or node frame, rise of FR
        self.ck = []                        # (time, level) of every change of CK
        self.d = [(start, levels)]          # (time, levels) of every change of the data wires
        self.zeros, self.zero_good = list(zeros), zero_good     # the ends of all ZERO frames before this one; was the last answered well
        self.stray = None                   # why no frame could come now

    @property
    def length(self):
        """N, from the nearest of the times that section 2 allows for the rise of FR."""
        return max(0, round((self.end - self.start - 140 * NS) / (280 * NS)))

    @property
    def close(self):
        """The time that section 2 gives for the rise of FR and for the release of the data wires."""
        return self.start + (140 + 280 * self.length) * NS

    def levels_at(self, t):
        return [lev for at, lev in self.d if at <= t][-1]


# ---------------------------------------------------------------- the partner
class Partner:
    """side: an object with drive, line, level and other. moved: a cocotb handle that changes when the drivers of the
    node change; without it the drivers are looked at every 100 ns. begun: when the program of the node started."""

    def __init__(self, side, moved=None, begun=None):
        self.side, self.moved, self.begun = side, moved, begun
        self.broken, self.bell = None, Event()
        self.t0 = now()                     # the messages count from here as well
        self.lost = None                    # the statement for a wrong report while the computer is slow (R24)
        self.ready = None                   # when the node was ready
        self.wires = None                   # (time, levels, drivers) at the last look
        self.frame = None                   # the frame that runs, or the last one
        self.turn = "command"               # what comes next: a new command, the answer or the repeat
        self.lead = None                    # since when the node drives a data wire between frames
        self.zeros = []                     # the ends of all ZERO frames
        self.zero_good = False              # whether the last one had a good answer
        self.commands, self.now, self.reply = [], None, None
        self.got, self.looks = [], 0
        self.pace = 0                       # answers so far, for the choice of the pace
        self.moved_at = 0                   # the last edge on the wires or the last byte of the computer
        self.desk = None
        cocotb.start_soon(self._watch())
        cocotb.start_soon(self._tick())

    # ---- reports of a failure
    def fault(self, why, t, demand, seen):
        if self.broken is None:
            where = f" (during {self.now}, try {len(self.now.frames)})" if self.now else " (before the first node frame)"
            since = f"{(t - self.t0) / US:.3f} us after the start of this test" if self.begun is None else \
                f"{(t - self.begun) / US:.3f} us after the start of the node's program"
            self.broken = f"{why} broken at {t / US:.3f} us of the simulation, {since}{where}. The text: {demand}. Seen: {seen}."
            self.bell.set()

    # ---- for the tests
    def ask(self, data, *replies, pauses=0, at=None):
        """The computer sends one more command, and the partner answers its node frames with these replies in turn.
        pauses and at: see Desk.send."""
        last = self.commands[-1].s if self.commands else 0
        c = Command(len(self.commands) + 1, data, replies or [good(0x1234)], 1 - last if data[0] else 0)
        self.commands.append(c)
        self.desk.send(c, pauses, at)
        return c

    async def until(self, done, patience=2000):
        """Waits for done(). The judge watches the limits of the text all the time; what the text does not limit ends when
        nothing has moved for so many us, neither an edge on the wires nor a byte of the computer."""
        start = now()
        while self.broken is None and not done():
            await First(self.bell.wait(), Timer(1, "us"))
            if now() > max(start, self.moved_at) + patience * US:
                wait = "take the bytes of the next command" if self.desk.todo else "go on"
                self.fault("R23", now(), "commands are carried out in order, each with one report",
                           f"for {patience} us no edge came on the wires and no byte moved, while the test waits for the node to {wait}")
        assert self.broken is None, self.broken

    async def finish(self):
        """All commands are reported; then nothing more may come: no frame (R10, R16) and no byte (section 9)."""
        await self.until(lambda: all(c.taken is not None for c in self.commands))
        end, looks = self.frame.end, self.looks
        await self.until(lambda: now() > end + 110 * US and self.looks > looks + 1)

    # ---- the wires
    def _level(self, pin):
        try:
            return self.side.level(pin)
        except ValueError:
            return None                     # x: two drivers with different levels, or nothing defined

    async def _watch(self):
        await ReadOnly()
        self._look()                        # how the wires are from the start
        while self.broken is None:
            changes = [self.side.line(p).value_change for p in PINS]
            changes.append(self.moved.value_change if self.moved is not None else Timer(100, "ns"))
            await First(*changes)
            await ReadOnly()
            self._look()

    async def _tick(self):
        """Every 2 us: did something fail to come?"""
        while self.broken is None:
            await Timer(2, "us")
            await ReadOnly()
            self._look()
            self._overdue(now())

    def _look(self):
        t = now()
        lev = [self._level(p) for p in PINS]
        drv = [self.side.other(p) for p in PINS]
        was, self.wires = self.wires or (t, lev, drv), (t, lev, drv)
        if self.ready is None:
            self._before_ready(t, lev, drv)
            return
        for p in (CK, FR):
            if drv[p] is None:
                self.fault("R1", t, f"the node always drives {NAMES[p]} once it is ready (section 1)", f"nobody drives {NAMES[p]}")
        if any(v is not None for v in was[2][D0:]):
            self._driven(was[0], t, was[2], drv)
        f = self.frame
        self.moved_at = t if lev != was[1] else self.moved_at
        if lev[FR] != was[1][FR]:
            (self._rises if lev[FR] else self._falls)(t, lev)
        elif f and f.end is None and lev[CK] != was[1][CK]:
            f.ck.append((t, lev[CK]))
        if lev[FR] and lev[CK] != 0:
            self.fault("R1", t, "between frames FR is high and CK low", f"CK is {lev[CK]} while FR is high")
        if f and not f.answer and lev[D0:] != was[1][D0:]:
            f.d.append((t, lev[D0:]))

    def _before_ready(self, t, lev, drv):
        """Section 1: before the node is ready FR stays high and D0 to D3 stay released."""
        if lev[FR] != 1:
            self.fault("R1", t, "before the node is ready FR stays high (section 1)", f"FR is {lev[FR]}, the node drives {drv[FR]}")
        for p in DATA:
            if drv[p] is not None:
                self.fault("R4", t, "before the node is ready D0 to D3 stay released (section 1)", f"the node drives {NAMES[p]} to {drv[p]}")
        if drv[CK] == 0 and drv[FR] == 1:
            self.ready = t

    def _driven(self, a, b, drv, after):
        """The node drove a data wire from a to b."""
        f = self.frame
        if f and not f.answer and (f.end is None or b <= f.close + EDGE):
            return                          # in its own frame, up to 15 ns after the time of the release
        who = ", ".join(f"{NAMES[p]} to {drv[p]}" for p in DATA if drv[p] is not None)
        if f and f.answer and f.end is None:
            self.fault("R4", a, "the node keeps D0 to D3 released in an answer frame", f"it drives {who}, {(a - f.start) / NS:g} ns after the fall of FR")
            return
        # Between frames. A change that belongs to the start of a node frame may come 15 ns early, but nothing else.
        self.lead = a if self.lead is None else self.lead
        if b - self.lead > EDGE or self.turn == "answer" or all(v is None for v in after[D0:]) and self.side.level(FR):
            since = f"{(a - f.end) / NS:g} ns after the end of the last frame" if f else "before the first frame"
            self.fault("R4", a, "the node never drives D0 to D3 between frames", f"it drives {who}, {since}")

    # ---- when a frame may begin and has to begin: the table of section 5
    def _next(self):
        """(earliest, latest or None, statement, what the text says) for the next fall of FR; None: no frame may come."""
        end = self.frame.end if self.frame else self.ready
        if self.turn == "answer":
            return end + 20 * US, end + 40 * US, "R9", "exactly one answer frame starts 20 to 40 us after the end of every node frame"
        if self.turn == "repeat":
            return end + 20 * US, end + 100 * US, self.reply.why, \
                f"after a bad answer (here: {self.reply.name}) a repeat starts 20 to 100 us after the end of the answer frame"
        prev = self.now
        i = prev.number if prev else 0
        if i == len(self.commands) or self.commands[i].first is None:
            return None
        c, latest = self.commands[i], None
        if c.last is not None and (prev is None or prev.taken is not None):
            latest = max(c.last, self.ready, prev.taken if prev else 0) + (200 + 10 * len(c.data)) * US
        return max(end + 20 * US, c.first), latest, "R8", \
            f"the node frame of {c} starts after its last byte is sent and at most 200 us + {len(c.data)} x 10 us after that, " \
            "or after the moment when the computer has taken the report before"

    def _overdue(self, t):
        if self.ready is None:
            if self.begun is not None and t > self.begun + 100 * US + SLACK:
                self.fault("R1", t, "within 100 us after its program starts the node drives CK low and FR high (section 1)",
                           f"it drives CK to {self.wires[2][CK]} and FR to {self.wires[2][FR]}, where None means released")
            return
        f = self.frame
        if f and f.end is None:
            if t > f.start + (140 + 280 * 37) * NS + EDGE:
                self.fault("R2", t, "FR rises 140 + 280 x N ns after its fall, with N = 37 bytes at most",
                           f"FR is still low {(t - f.start) / US:.2f} us after its fall, after {len(f.ck)} changes of CK")
            return
        due = self._next()
        if due and due[1] is not None and t > due[1] + SLACK:
            end = f.end if f else self.ready
            self.fault(due[2], t, due[3], f"no frame came; the last one ended (or the node was ready) at {end / US:.3f} us")

    def _falls(self, t, lev):
        f, due = self.frame, self._next()
        end = f.end if f else self.ready
        gap = f"FR falls {(t - end) / US:.3f} us after " + ("the end of the last frame" if f else "the node was ready")
        if t < end + 20 * US - SLACK:
            self.fault("R1", t, "between frames FR is high for 20 us or more", gap)
        elif due is None:
            self.frame = Frame(t, False, lev[D0:], [])
            self.frame.stray, self.lead = gap, None
            return
        elif t < due[0] - SLACK:
            self.fault(due[2], t, due[3], f"{gap}, {(due[0] - t) / US:.3f} us too early")
        elif due[1] is not None and t > due[1] + SLACK:
            self.fault(due[2], t, due[3], f"{gap}, {(t - due[1]) / US:.3f} us too late")
        if self.broken is not None:
            return
        if self.turn == "command":
            self.now = self.commands[self.now.number if self.now else 0]
        self.frame = Frame(t, self.turn == "answer", lev[D0:], self.zeros, self.zero_good)
        self.lead = None
        if not self.frame.answer:
            self.now.frames.append(self.frame)

    def _rises(self, t, lev):
        f, c = self.frame, self.now
        f.end = t
        if f.stray:
            cocotb.start_soon(self._judge_stray(f))
            return
        if not f.answer:
            if c.n == 0:
                self.zeros.append(t)
                self.zero_good = False
            self.turn, self.reply = "answer", c.replies[len(c.frames) - 1]
            cocotb.start_soon(self._close(f))
            return
        self._times(f)
        if f.length != 5:
            self.fault("R9", t, "the answer frame has 5 bytes", f"it has {f.length}")
        if self.reply.good:
            c.report = [len(c.frames) - 1, self.reply.count & 255, self.reply.count >> 8]
            self.zero_good = self.zero_good or c.n == 0
        elif len(c.frames) == 4:
            c.report = [0xEE, 0, 0]
        c.over = t if c.report else None
        self.turn = "command" if c.report else "repeat"

    async def _close(self, f):
        """The verdict on a node frame, 1 ns after the last moment at which its data wires may be released."""
        await Timer(max(NS, f.close + EDGE + NS - now()), "ps")
        for verdict in (self._times, self._data, self._contents):
            verdict(f)
            if self.broken is not None:
                return
        await self._speak(self.reply, self.now.s)

    async def _judge_stray(self, f):
        """A frame that nobody asked for: one try too many, or the start of a command that is not complete."""
        await Timer(max(NS, f.close + EDGE + NS - now()), "ps")
        c, data = self.now, self._read(f) or b""
        i = c.number if c else 0
        partly = i < len(self.commands) and self.commands[i].begun is not None
        seen = f"{f.stray}; this frame is {hexa(data)}"
        if c and (not partly or data[:1] + data[3:-2] == bytes([c.kind]) + c.data[1:]):
            why, what = ("R16", "after four bad answers no frame follows for this command") if c.report[0] == 0xEE else \
                ("R10", "after a good answer no repeat follows")
            self.fault(why, f.start, what, f"{seen}, and no other command was complete")
        elif partly:
            self.fault("R8", f.start, "the node waits until it has every byte of a command, then sends the node frame",
                       f"{seen}, but the transfer of the last byte of {self.commands[i]} had not begun")
        else:
            self.fault("R8", f.start, "a node frame starts after the last byte of its command is sent", f"{seen}, but there was no command")

    # ---- the answer
    async def _speak(self, reply, s):
        """Section 2: nibble k comes 5 to 25 ns after CK rises for it; the release 5 to 25 ns after FR rises, finished or not."""
        ck, fr = self.side.line(CK), self.side.line(FR)
        pace = PACES[reply.pace or list(PACES)[self.pace % len(PACES)]]
        self.pace += 1
        for k, nibble in enumerate(reply.nibbles(s)):
            await First(RisingEdge(ck), RisingEdge(fr))
            if self.side.level(FR):
                break                       # the node ended the frame too early; the judge says so
            await self._put(nibble, pace(k))
        else:
            await RisingEdge(fr)
        await self._put(None, pace(10))

    async def _put(self, nibble, delays):
        at = 0
        for d in sorted(set(delays)):
            await Timer(d - at, "ns")
            at = d
            for i, p in enumerate(DATA):
                if delays[i] == d:
                    self.side.drive(p, None if nibble is None else nibble >> i & 1)

    # ---- the verdict on a frame
    def _times(self, f):
        """R2: the edges of CK and FR, counted from the fall of FR."""
        what, n = "answer frame" if f.answer else "node frame", f.length
        if n < 1 or abs(f.end - f.close) > EDGE:
            self.fault("R2", f.end, "FR rises 140 + 280 x N ns after its fall, within 15 ns",
                       f"in this {what} it rises {(f.end - f.start) / NS:g} ns after its fall")
        for i, (t, level) in enumerate(f.ck):
            due = f.start + (140 + 70 * i) * NS
            if i < 4 * n and abs(t - due) > EDGE:
                self.fault("R2", t, f"CK {'falls' if i % 2 else 'rises'} for nibble {i // 2} {(due - f.start) / NS:g} ns after the "
                           "fall of FR, within 15 ns", f"in this {what} it does so after {(t - f.start) / NS:g} ns")
        if len(f.ck) != 4 * n:
            self.fault("R2", f.end, f"a frame of {n} bytes has exactly {2 * n} clock periods", f"CK changes {len(f.ck)} times in this {what}")

    def _data(self, f):
        """R3: D0 to D3 change only within 15 ns of 140 + 140 x k ns, and are released with the rise of FR."""
        if f.d[0][1] != [1, 1, 1, 1]:
            self.fault("R3", f.start, "before nibble 0 the data wires are high", f"D0 to D3 are {f.d[0][1]} when FR falls")
        for t, lev in f.d[1:]:
            k = min(max(0, round((t - f.start - 140 * NS) / (140 * NS))), 2 * f.length)
            due = f.start + (140 + 140 * k) * NS
            if abs(t - due) > EDGE:
                self.fault("R3", t, "D0 to D3 change 140 + 140 x k ns after the fall of FR (the last time, with the rise of FR, "
                           "to be released), within 15 ns", f"they become {lev} after {(t - f.start) / NS:g} ns")
        for p in DATA:
            if self.side.other(p) is not None:
                self.fault("R3", now(), "D0 to D3 are released with the rise of FR, within 15 ns of its time",
                           f"the node still drives {NAMES[p]} {(now() - f.close) / NS:g} ns after that time")

    def _read(self, f):
        """The bytes of a frame, taken when CK falls."""
        nibbles = []
        for k in range(2 * f.length):
            lev = f.levels_at(f.start + (210 + 140 * k) * NS)
            if None in lev:
                self.fault("R3", f.start, "every data wire is high or low when CK falls", f"D0 to D3 are {lev} at nibble {k}")
                return None
            nibbles.append(sum(v << i for i, v in enumerate(lev)))
        return to_bytes(nibbles)

    def _contents(self, f):
        c, n = self.now, f.length
        data = f.data = self._read(f)
        if data is None:
            return
        t, seen = f.start, f"the node frame that begins here is {hexa(data)}"
        again = len(c.frames) > 1
        if set(data) == {255}:
            self.fault("R9", t, f"exactly one answer frame follows every node frame, and here a node frame for {c} is due",
                       "a frame in which all data wires stay high, like a second answer frame")
            return
        before = self.commands[c.number - 2] if c.number > 1 else None
        body = bytes([c.kind]) + c.data[1:]
        if not again and before and data[:1] + data[3:-2] == bytes([before.kind]) + before.data[1:] != body:
            why, what = ("R16", "after four bad answers no frame follows") if before.report[0] == 0xEE else ("R10", "after a good answer no repeat follows")
            self.fault(why, t, f"{what} for {before}", f"{seen}, that command again")
        name = "R15" if again else "R6" if c.n else "R5"
        if n != 5 + c.n:
            self.fault(name, t, f"the node frame of {c} has {5 + c.n} bytes" + (", in a repeat too" if again else ""), seen)
            return
        if with_check(data[:-2]) != data:
            self.fault("R7", t, f"the Check of every node frame is right, here {hexa(with_check(data[:-2])[-2:])}", seen)
        if data[0] != c.kind:
            if not again and c.n and data[0] == c.kind ^ 1:
                self.fault("R17", t, "S is 1 in the first DATA command after power-on or after ZERO and changes with each further one, "
                           f"also after a give-up; so Kind is 0x{c.kind:02X}", seen)
            self.fault(name, t, f"{'a repeat keeps Kind, ' if again else 'Kind is '}0x{c.kind:02X}", seen)
        if data[3:-2] != c.data[1:]:
            self.fault(name, t, f"{'a repeat keeps the payload' if again else 'the payload is that of the command, in order'}, {hexa(c.data[1:])}", seen)
        self._count(f, data[1] | data[2] << 8)

    def _count(self, f, count):
        """Section 8. The time v counts between real edges, so it gets the 30 ns of section 5 as well."""
        if not f.zeros:
            if count != 65535:
                self.fault("R18", f.start, "until the first ZERO frame has ended every node frame has the Count 65535", f"Count is {count}")
            return

        def limits(zero):
            return [min(65535, (f.start - zero + s) // US + d) for s, d in ((-SLACK, -10), (SLACK, 1))]
        low, high = limits(f.zeros[-1])
        if not low <= count <= high:
            older = count == 65535 or any(a <= count <= b for a, b in map(limits, f.zeros[:-1]))
            self.fault("R20" if older and not f.zero_good else "R19", f.start, "Count is from v-10 to v+1, where v counts from the "
                       "end of the last ZERO frame, with or without a good answer, and also in a repeat; that frame ended at "
                       f"{f.zeros[-1] / US:.3f} us, v is {(f.start - f.zeros[-1]) / US:.2f} us, so Count is {low} to {high}",
                       f"Count is {count}" + (", as if that ZERO frame had not set T to 0" if older else ""))

    # ---- the reports: called by the Desk
    def looked(self, begin, total):
        """The computer has just looked at the output queue: total bytes have entered it since power-on, the look began at begin."""
        self.looks += 1
        over = [c for c in self.commands if c.over is not None]
        i = total // 3                      # the first report that is not complete
        if total > 3 * len(over):
            if self.turn == "repeat":
                self.fault(self.reply.why, now(), f"after a bad answer (here: {self.reply.name}) the node sends its frame again, and no "
                           "byte of a bad answer reaches the computer", f"no repeat, but {total - 3 * len(over)} byte(s) of a report")
            elif self.now and self.now.over is None:
                self.fault("R22", now(), "a report begins after the end of the last answer frame, and no byte of a bad answer reaches the computer",
                           f"{total} bytes have entered the output queue, but only {len(over)} command(s) are finished")
            else:
                self.fault("R23", now(), "exactly one report of three bytes for every command, and nothing else",
                           f"{total} bytes for {len(over)} command(s)")
        elif i < len(over):
            before = self.commands[i - 1].taken if i else 0
            if before is not None and begin > max(over[i].over, before) + 230 * US + SLACK:
                self.fault(self.lost or "R22", begin, "a report is complete at most 230 us after the end of the last answer frame, or after "
                           "the moment when the computer has taken the bytes before", f"{total - 3 * i} of 3 bytes of the report on {over[i]}, "
                           f"whose last answer frame ended at {over[i].over / US:.3f} us")

    def took(self, data):
        self.moved_at = now()
        if self.broken is not None:
            return                          # there may be bytes that belong to no command
        for b in data:
            self.got.append(b)
            if len(self.got) % 3 == 0:
                c = self.commands[len(self.got) // 3 - 1]
                c.taken = now()
                if self.got[-3:] != c.report:
                    what = f"0xEE 0x00 0x00 after four bad answers (the last: {c.replies[-1].name})" if c.report[0] == 0xEE else \
                        f"the number of repeats, {c.report[0]}, and the Count of the good answer as it came, 0x{c.report[2]:02X}{c.report[1]:02X}"
                    self.fault(self.lost or ("R16" if c.report[0] == 0xEE else "R10"), now(), f"the report on {c} is {what}: {hexa(c.report)}",
                               f"{hexa(self.got[-3:])}; all report bytes so far: {hexa(self.got)}")


# ---------------------------------------------------------------- the computer
class Desk:
    """The computer behind the node. It holds the lock of pc and moves every byte itself: a byte counts as sent when its
    transfer ends (for the earliest time: when it begins), a report byte as taken when its transfer ends."""

    def __init__(self, xfer, lock, judge):
        self.xfer, self.lock, self.judge = xfer, lock, judge
        self.todo = []                      # (byte, its command, place in the command, pause before it, time of its begin)
        self.taking = True                  # False: the reports stay in the queue of the node
        self.total, self.on, self.free = 0, True, now()
        judge.desk = self
        self.task = cocotb.start_soon(self._run())

    def send(self, command, pauses, at):
        """pauses: us before each byte, counted from the end of the byte before; one number stands for the first byte.
        at: if not None, the time in ps at which the transfer of the first byte begins, exactly."""
        if not isinstance(pauses, (list, tuple)):
            pauses = [pauses]
        pauses = list(pauses) + [0] * (len(command.data) - len(pauses))
        self.todo += [(b, command, i, p * US, None if i else at) for i, (b, p) in enumerate(zip(command.data, pauses))]

    async def _run(self):
        async with self.lock:
            while self.on:
                begin = now()
                counts = (await self.xfer([0x03, 0, 0, 0, 0]))[4]
                waiting, room = counts & 7, 4 - (counts >> 4 & 7)
                self.judge.looked(begin, self.total + waiting)
                if waiting and self.taking:
                    data = (await self.xfer([0x21] + [0] * waiting))[1:]
                    self.total += waiting
                    self.judge.took(data)
                while room > 0 and self.todo and now() >= self.free + self.todo[0][3]:
                    at = self.todo[0][4]
                    if at is not None:
                        if at > now() + 15 * US:
                            break               # there is time for one more look at the reports
                        await Timer(max(NS, at - now()), "ps")
                    await self._send(*self.todo.pop(0)[:3])
                    room -= 1

    async def _send(self, byte, command, i):
        t = now()
        command.begun = t if i == 0 else command.begun
        command.first = t if i == command.n else None
        await self.xfer([0x20, byte])
        self.free = self.judge.moved_at = now()
        command.last = self.free if i == command.n else None

    async def stop(self):
        self.on = False
        await self.task

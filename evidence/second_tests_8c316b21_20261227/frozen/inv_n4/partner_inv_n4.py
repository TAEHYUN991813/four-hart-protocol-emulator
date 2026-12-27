# Tessel-4 상대 장치 모형(프레임 수신, 답 니블 구동, 선 시각 검사)과 명령·시도·보고를 본문과 맞춰 보는 장부
"""The partner of a Tessel-4 node, written from spec.md alone against drive, line, level and other of its side.

Partner   receives frames, answers them as its plan says, and notes every rule that the node breaks on the wires.
Book      the computer's side: it sends the commands, keeps the times, and at the end compares commands, attempts and
          reports with the text.
Both write what they find into one list of faults. A fault names the statement, the time, the demand and what was seen."""
import contextlib

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

CK, D = 0, (1, 2, 3, 4)          # P0 = CK, P1 = D0, P2 = D1, P3 = D2, P4 = D3: the order of the table in section 1
OK = "the right answer"          # stands in a plan for 0x6 or 0x9, whichever the frame on the wires asks for
US = 1000                        # all times are whole ns


def now():
    return round(get_sim_time("ns"))


def us(t):
    return f"{t / US:.2f} us"


def bits(nibble):
    return "D3..D0 = " + "".join("?" if nibble is None else str(nibble >> i & 1) for i in (3, 2, 1, 0))


# ---- the frame of section 3
def crc5(length, seq):
    r = 0x1F
    for byte in (length, seq):
        for i in range(8):
            f = (byte >> i & 1) ^ (r >> 4 & 1)
            r = (r << 1) & 0x1F
            if f:
                r ^= 0x1D
    return r


def table_order(n):
    """The numbers of the payload bytes in the order in which they go over the wires."""
    return [i for c in range(8) for i in range(c, n, 8)]


def frame_bytes(payload, seq):
    n = len(payload)
    return [n, seq, crc5(n, seq)] + [payload[i] for i in table_order(n)] + [sum(payload) % 255]


def nibbles_of(frame):
    return [x for b in frame for x in (b & 15, b >> 4)]


class Faults(list):
    """(time, statement, text) of everything that broke a rule, each kind of fault of one place once."""

    def add(self, rule, text, t=None):
        if (rule, text) not in [(r, x) for _, r, x in self]:
            self.append((now() if t is None else t, rule, text))

    def __str__(self):
        """The first two faults of each statement, in the order of the times."""
        by_rule = {}
        for t, rule, text in sorted(self, key=lambda f: f[0]):
            by_rule.setdefault(rule, []).append(f"{rule} broken at {us(t)}: {text}")
        return "\n".join(line for lines in by_rule.values()
                         for line in lines[:2] + ([f"... and {len(lines) - 2} more faults of {lines[0].split(' broken')[0]}"] if len(lines) > 2 else []))


class Say:
    """What the partner drives in one attempt: {position: nibble or OK}. Position 0 is the turn slot, 1 to 20 are W1 to W20,
    and a position after the last slot is timed as if CK went on. `on` and `off` (ns) are the times of the change and of the
    release after the rising edge, 300 to 1500; `spread` (ns, up to 60) is the time between the first wire and the last. `pokes` is
    for a partner that breaks the rules: (position, from, to, nibble or OK) drives between two times (ns) after a rising edge."""

    def __init__(self, at=None, on=900, off=900, spread=0, order=(0, 1, 2, 3), pokes=()):
        self.at, self.on, self.off, self.spread, self.order, self.pokes = dict(at or {}), on, off, spread, order, pokes

    def told(self, answer):
        """What this side drives, in words, for the messages."""
        def slot(k):
            return f"W{k}" if k else "the turn slot"
        parts = [f"0x{answer if v == OK else v:X} in {slot(k)}" for k, v in sorted(self.at.items())]
        parts += [f"0x{answer if v == OK else v:X} in {slot(k)} only from {us(t0)} to {us(t1)} after the rising edge" for k, t0, t1, v in self.pokes]
        return "the partner drives " + (", ".join(parts) or "nothing")


SILENT = Say()


def right(k=1, **times):
    return Say({k: OK}, **times)


class Attempt:
    """One attempt as it was on the wires. outcome: right, wrong, silent (20 times 0xF), bad (the frame), broken (the clock)."""

    def __init__(self, start, number):
        self.start, self.number, self.last_fall = start, number, None
        self.nibbles, self.window, self.slots, self.outcome, self.answer = [], [], 0, "broken", None
        self.payload = self.seq = self.frame = self.why = None
        self.over = False                              # True from its last falling edge on
        self.loose = False                             # True once the node was seen not driving a wire inside the frame
        self.drives = "the partner drives nothing"     # what this side does in the attempt, in words

    def told(self):
        """The outcome in words."""
        if self.outcome in ("right", "wrong"):
            return f"0x{self.window[-1]:X} read in W{len(self.window)}, the right answer is 0x{self.answer:X}; {self.drives}"
        return {"silent": f"0xF in all 20 window slots; {self.drives}", "broken": f"CK stopped too early; {self.drives}",
                "bad": f"the frame was not good, so there was no answer: {self.why}"}[self.outcome]


class Partner:
    def __init__(self, side, plan=(), faults=None, fine=False):
        self.side, self.plan, self.default = side, list(plan), right(1)
        self.faults = Faults() if faults is None else faults
        self.attempts, self.delivered, self.memory = [], [], None
        self.slot, self.kind = 0, "rest"               # where the attempt stands: rest, frame, turn, window, closing, ignored
        self.rise = self.fall = self.last_change = self.own = now()
        self.moves = []                                # times of the node's data changes of this slot
        self.driving = None                            # the nibble that this side drives
        for i in range(4):
            cocotb.start_soon(self._watch(i))
        self.task = cocotb.start_soon(self._run())
        self.idle_task = cocotb.start_soon(self._idle())
        if fine:
            cocotb.start_soon(self._fine())

    # ---- small tools
    def where(self):
        a = f"attempt {len(self.attempts)} since the start of the test"
        if self.kind == "rest":
            return f"at rest after {a}" if self.attempts else "at rest before the first attempt"
        w = f"W{self.slot - len(self.attempts[-1].nibbles) - 1} of the window" if self.kind == "window" else self.kind
        return f"in slot {self.slot} ({w}) of {a}"

    def node(self):
        """What the node drives on D0..D3: a list of 0, 1 or None."""
        return [self.side.other(p) for p in D]

    def nibble(self):
        """What D0..D3 show; a wire on which the two sides fight (x on tb_wires.v) counts as low."""
        return sum((str(self.side.line(p).value) == "1") << i for i, p in enumerate(D))

    async def _ck(self, until=None):
        """Waits for the next change of CK, at most until the time `until`. True if CK changed."""
        edge = self.side.line(CK).value_change
        if until is None:
            await edge
        else:
            if until <= now():
                return False
            end = Timer(until - now(), "ns")
            if await First(edge, end) is end:
                return False
        self.last_change = now()
        return True

    async def _watch(self, i):
        """Every change of one data wire that this side did not make: R1, R3 and R8."""
        line = self.side.line(D[i])
        while True:
            await line.value_change
            t = now()
            if t == self.own:
                continue
            self.last_change = t
            after = t - self.rise
            if self.kind == "rest":
                self.faults.add("R1", f"D0..D3 must stay released at rest; the node changed D{i} {self.where()}")
            elif self.kind in ("window", "closing"):
                self.faults.add("R8", f"the node must keep D0..D3 released to the end of the attempt; it changed D{i} "
                                f"{us(after)} after the rising edge {self.where()}")
            elif self.kind != "ignored":
                if not 800 <= after <= 1200:
                    self.faults.add("R3", f"the node may change data only 0.8 to 1.2 us after a rising edge of CK; D{i} changed "
                                    f"{us(after)} after it, {self.where()}")
                self.moves.append(t)
                if self.moves[-1] - self.moves[0] > 60:
                    self.faults.add("R3", "the four data wires change in one step, spread at most 60 ns (section 2); seen "
                                    f"{self.moves[-1] - self.moves[0]} ns {self.where()}")

    async def _idle(self):
        """Between the attempts: CK is driven low and D0..D3 are released, also where the level of the wire does not tell it (R1)."""
        def odd():
            return self.kind == "rest" and (self.side.other(CK) != 0 or self.node() != [None] * 4)

        await Timer(20, "us")                           # the rest levels hold from 50 us after power-up (section 1)
        while True:
            await Timer(37, "us")
            if not odd():
                continue
            await Timer(1, "ns")                        # not the first rising edge of an attempt at this very moment
            if odd():
                self.faults.add("R1", f"at rest CK is driven low and D0..D3 are released; the node drives {self.side.other(CK)} on CK and "
                                f"{self.node()} on [D0, D1, D2, D3], {self.where()}")

    async def _fine(self):
        """Looks at the node's drive of D0..D3 every 20 ns in the first 1.5 us of a slot and every 200 ns otherwise: a wire that is
        released, or driven high, between the other looks shows here."""
        old = self.node()
        await Timer(10, "ns")
        while True:
            await Timer(20 if now() - self.rise < 1500 else 200, "ns")
            seen, after = self.node(), now() - self.rise
            if seen != old:
                text = f"D0..D3 went from {old} to {seen} {us(after)} after the last rising edge, {self.where()}"
                if self.kind == "rest":
                    self.faults.add("R1", f"at rest the node leaves D0..D3 released; {text}")
                elif self.kind in ("window", "closing"):
                    self.faults.add("R8", f"the node leaves D0..D3 released to the end of the attempt; {text}")
                elif self.kind != "ignored" and not 780 <= after <= 1430:
                    self.faults.add("R3", f"the node changes or releases data only 0.8 to 1.2 us after a rising edge; {text}")
                old = seen

    # ---- this side of the data wires
    async def _put(self, nibble, at, say):
        """Drives a nibble, or releases (None), at the time `at`, one wire after the other within say.spread."""
        for step, i in enumerate(say.order):
            t = at + say.spread * step // 3
            if t > now():
                await Timer(t - now(), "ns")
            self.own = now()
            self.side.drive(D[i], None if nibble is None else nibble >> i & 1)
        self.driving = nibble

    def _act(self, say, position, rise):
        """The change of this side in the slot that starts at `rise`, if there is one."""
        for place, start, end, nibble in say.pokes:
            if place == position:
                cocotb.start_soon(self._poke(self.attempts[-1].answer if nibble == OK else nibble, rise + start, rise + end, say))
        want = say.at.get(position)
        if want == OK:
            want = self.attempts[-1].answer
        if want == self.driving:
            return
        t = say.off if want is None else say.on
        cocotb.start_soon(self._put(want, rise + (t if t + say.spread <= 1500 else t - say.spread), say))

    async def _poke(self, nibble, start, end, say):
        await self._put(nibble, start, say)
        await self._put(None, end, say)

    # ---- one attempt
    async def _slot(self, kind):
        """From a rising edge (now) to the falling edge. Returns the nibble at the falling edge, None if CK does not fall."""
        a = self.attempts[-1]
        self.kind, self.rise, self.moves = kind, now(), []
        self.slot += 1
        first = self.slot == 1
        old = [None] * 4 if first else [a.nibbles[-1] >> i & 1 for i in range(4)] if kind in ("frame", "turn") else [None] * 4
        if self.side.other(CK) != 1:
            self.faults.add("section 1", f"the node always drives CK; it does not drive it high {self.where()}")
        for limit in (0, 790, 1210, None):
            if limit and await self._ck(self.rise + limit):
                break                                   # CK fell already: the high time tells
            if limit is None and not await self._ck(self.rise + 20 * US):
                self.faults.add("R2", f"CK is high for 4.9 to 5.1 us; it is still high after 20 us, {self.where()}")
                await self._ck()
            if kind != "ignored":
                self._drives(kind, limit, first, old, a)
        self.fall = now()
        high = self.fall - self.rise
        if kind != "ignored" and not 4900 <= high <= 5100:
            self.faults.add("R2", f"CK is high for 4.9 to 5.1 us; it was high for {us(high)}, {self.where()}")
        a.slots, a.last_fall = self.slot, self.fall
        return self.nibble()

    def _drives(self, kind, limit, first, old, a):
        """Who drives D0..D3 at four times of a slot: 0, 0.79 and 1.21 us after the rising edge and at the falling edge."""
        seen, when = self.node(), "at the falling edge" if limit is None else f"{us(limit)} after the rising edge"
        text = f"{when} it drives {seen} on [D0, D1, D2, D3], {self.where()}"
        if limit in (0, 790) and kind in ("frame", "turn"):
            if seen == old or a.loose:
                return
            if first:
                self.faults.add("R3" if limit else "R1", "the node must leave D0..D3 released at rest and until 0.8 us after the first "
                                "rising edge; " + text)
            else:
                self.faults.add("R3", f"the node must hold its data {old} until 0.8 us after the next rising edge; " + text)
        elif kind == "frame":
            if first and limit == 1210 and seen == [None] * 4 and not (a.loose or self.moves):
                self.faults.add("R3", "the node must make its first change, from released to the first nibble, 0.8 to 1.2 us after the first "
                                "rising edge; " + text)
            elif None in seen:
                a.loose = True
                self.faults.add("section 2", "from its change in slot 1 until its release the node drives all four wires, a 1 as high; "
                                + text)
        elif seen != [None] * 4:
            self.faults.add("R8", "the node must release D0..D3 0.8 to 1.2 us after the rising edge of slot 2N+9 and keep them "
                            "released to the end of the attempt; " + text)

    async def _low(self):
        """From a falling edge to the next rising edge of the same attempt. False if CK stays low for 20 us."""
        if not await self._ck(self.fall + 20 * US):
            return False
        low = now() - self.fall
        if self.kind != "ignored" and not 4900 <= low <= 5100:
            self.faults.add("R2", f"CK is low for 4.9 to 5.1 us inside an attempt; it was low for {us(low)} after the falling edge "
                            f"{self.where()}")
        return True

    def _receive(self, a):
        """Section 6: is the frame good? If it is: its payload in the original order, delivered unless it is a repeat."""
        b = a.frame = [lo | hi << 4 for lo, hi in zip(a.nibbles[::2], a.nibbles[1::2])]
        n = b[0]
        if not 1 <= n <= 64:
            a.why = f"LEN is {n:02X}"
        elif len(b) > 1 and b[1] > 1:
            a.why = f"SEQ is {b[1]:02X}"
        elif len(b) > 2 and b[2] != crc5(n, b[1]):
            a.why = f"CRC is {b[2]:02X}, not {crc5(n, b[1]):02X}"
        elif len(b) == n + 4 and b[-1] != sum(b[3:-1]) % 255:
            a.why = f"SUM is {b[-1]:02X}, not {sum(b[3:-1]) % 255:02X}"
        if a.why or len(b) < n + 4:
            return False
        a.seq, a.payload, a.answer = b[1], [0] * n, 0x9 if b[1] else 0x6
        for place, i in enumerate(table_order(n)):
            a.payload[i] = b[3 + place]
        if self.memory != a.seq:
            self.delivered.append(a.payload)
            self.memory = a.seq
        return True

    async def _attempt(self, say):
        """The frame, the turn slot, the window and the closing slot, from the first rising edge (now) to the last falling edge."""
        a = self.attempts[-1]
        total = 4                                       # slots of the frame; LEN tells the real number
        while len(a.nibbles) < total:
            if a.nibbles and not await self._low():
                self.faults.add("R2", f"CK is low for 4.9 to 5.1 us inside an attempt; it stays low for more than 20 us {self.where()}")
                return
            v = await self._slot("frame")
            a.nibbles.append(v)
            if len(a.nibbles) == 2 and 1 <= a.nibbles[0] | v << 4 <= 64:
                total = 2 * (a.nibbles[0] | v << 4) + 8
        if not self._receive(a):
            a.outcome, self.kind = "bad", "ignored"
            while await self._low():
                await self._slot("ignored")
            return
        a.drives = say.told(a.answer)
        for k in range(21):                             # 0 is the turn slot, 1 to 20 are W1 to W20
            if not await self._low():
                self.faults.add("R13", "while no answer has come CK runs through the turn slot and the window W1 to W20 (section 4); it "
                                f"stopped {self.where()}, {k} slots after the frame; in this attempt {a.drives}")
                break
            self._act(say, k, now())
            v = await self._slot("window" if k else "turn")
            if k:
                a.window.append(v)
                if v != 0xF:
                    a.outcome = "right" if v == a.answer else "wrong"
                    break
        else:
            a.outcome = "silent"
        position = k + 1
        if a.outcome in ("right", "wrong"):
            if await self._low():
                self._act(say, position, now())
                await self._slot("closing")
                position += 1
            else:
                self.faults.add("R12", f"exactly one more slot follows the first window value other than 0xF; {bits(v)} was read in W{k} "
                                f"and CK stopped at once, {self.where()}; in this attempt {a.drives}")
        cocotb.start_soon(self._after(say, position, self.fall + 5 * US))

    async def _after(self, say, position, rise):
        """What a partner that breaks the rules drives after the last slot, timed as if CK went on; and the release."""
        while position <= max(say.at, default=0) + 1:
            if rise > now():
                await Timer(rise - now(), "ns")
            self._act(say, position, rise)
            position, rise = position + 1, rise + 10 * US

    async def _rest(self):
        """From the last falling edge of an attempt until CK has been low for 20 us."""
        a, last = self.attempts[-1], self.kind
        while await self._ck(self.fall + 20 * US):      # a clock too many
            if last in ("closing", "window") and a.outcome != "broken":
                rule, what = ("R12", "exactly one closing slot follows the first window value other than 0xF, then CK stays low") \
                    if last == "closing" else ("R13", "if all 20 window values are 0xF, CK stops after W20")
                self.faults.add(rule, f"{what}; it rose again {us(now() - self.fall)} after the last falling edge, {self.where()}; in this attempt "
                                f"{a.drives}")
            last = self.kind = "ignored"
            await self._slot("ignored")
        self.kind = "rest"
        if self.node() != [None] * 4:
            self.faults.add("R1", f"D0..D3 must be released at rest; 20 us after the last falling edge the node drives {self.node()} on "
                            f"[D0, D1, D2, D3], {self.where()}")

    async def _run(self):
        while self.side.level(CK) != 0:                 # before the node's program has set CK low
            await self._ck()
        self.fall = now()
        while True:
            await self._ck()                            # slot 1: the first rising edge after a pause of 20 us or after power-up
            if self.attempts and now() - self.fall >= 500 * US:
                self.memory = None
            self.attempts.append(Attempt(now(), len(self.attempts) + 1))
            self.slot = 0
            await self._attempt(self.plan.pop(0) if self.plan else self.default)
            self.attempts[-1].over = True
            await self._rest()


# ---- the computer's side
class Out(list):
    """pc.out, which notes when the link takes each byte."""

    def __init__(self, book):
        super().__init__()
        self.book = book

    def pop(self, i=-1):
        b = super().pop(i)
        self.book.note(b, now() + self.book.link)
        return b


class Book:
    """Sends commands, keeps the times, and compares what happened with sections 5 and 7."""

    WAY = 65 * US                 # a report byte needs up to 60 us from the node's queue to pc.got (BENCH.md); 5 us of margin
    QUIET = 1650 * US             # nothing may be awaited for longer after the last event: 1000 us + 500 us, and a margin
    LONGEST = 40_000 * US         # the end of every test, also if CK never stops; the slowest node that keeps to the text needs half of it

    def __init__(self, pc, xfer, partner, power_up):
        self.pc, self.xfer, self.partner, self.faults, self.power_up = pc, xfer, partner, partner.faults, power_up
        self.sent, self.holds, self.brief, self.link = [], [], [], 5000
        pc.out = Out(self)
        cocotb.start_soon(self._measure())

    async def _measure(self):
        """How long the link takes for one byte to the node: as long as for any transfer of two bytes."""
        async with self.pc.lock:
            t = now()
            await self.xfer([0x03, 0])
            self.link = now() - t

    def note(self, b, t):
        """Byte b enters the node's input queue at the end of a transfer, at the time t: noted as the earliest and latest time."""
        self.sent.append((b, t - 600, t + 100))

    def send(self, *parts):
        """Appends bytes to pc.out: the computer sends them one by one as fast as the node takes them."""
        for part in parts:
            self.pc.out.extend(part)

    def block(self, payload):
        self.send([1, len(payload)], payload)

    @contextlib.asynccontextmanager
    async def hold(self, brief=False):
        """The computer stands still: it neither sends nor fetches until the block ends, except by feed(). `brief`: the test only borrows the
        link for a transfer or two (up to 40 us), which does not count as standing still."""
        async with self.pc.lock:
            span = [now(), None]
            (self.brief if brief else self.holds).append(span)
            try:
                yield
            finally:
                span[1] = now()

    async def counts(self):
        """Inside hold(): the numbers of bytes that wait in the node's input queue and in its output queue."""
        v = (await self.xfer([0x03, 0, 0, 0, 0]))[4]
        return v >> 4 & 7, v & 7

    async def put(self, b):
        """Inside hold(): one byte into the node's input queue, which the caller knows to have room."""
        await self.xfer([0x20, b])
        self.note(b, now())

    async def feed(self, data, limit_us=3000):
        """Inside hold(): writes bytes straight into the node's input queue, up to four at a time."""
        data, t0 = list(data), now()
        while data:
            room = 4 - (await self.counts())[0]
            for _ in range(min(room, len(data))):
                await self.put(data.pop(0))
                t0 = now()
            if now() - t0 > limit_us * US:
                self.faults.add("section 7", f"the node must take the bytes of its commands; for {limit_us} us it left four in its queue")
                return

    async def quick(self, payload):
        """One block sent faster than the computer does it by itself: whenever the node's queue has room, as many bytes as fit."""
        data, t0 = [1, len(payload)] + list(payload), now()
        while data:
            async with self.hold(brief=True):
                for _ in range(min(4 - (await self.counts())[0], len(data))):
                    await self.put(data.pop(0))
            if self.idle(t0):
                self.faults.add("section 7", "the node must take the bytes of its commands one after the other; nothing has happened on the wires "
                                f"or on the link for {us(self.QUIET)}, and its input queue is full")
                return
            await Timer(1, "us")

    def commands(self, waiting=()):
        """The commands in the bytes sent so far as section 7 reads them: (kind, content, time of the last byte: earliest, latest)."""
        out, i, s = [], 0, self.sent + [(b, 0, 0) for b in waiting]
        while i < len(s):
            n = s[i + 1][0] if i + 1 < len(s) else None
            if s[i][0] != 1:
                out.append(("command byte", s[i][0], *s[i][1:]))
                i += 1
            elif n is None or (1 <= n <= 64 and i + 2 + n > len(s)):
                break
            elif not 1 <= n <= 64:
                out.append(("N", n, *s[i + 1][1:]))
                i += 2
            else:
                out.append(("block", [b for b, _, _ in s[i + 2:i + 2 + n]], *s[i + 1 + n][1:]))
                i += 2 + n
        return out

    def last_event(self):
        """The last change on the wires, or the last byte on the link in either direction."""
        return max([self.power_up, self.partner.last_change] + [t for _, t, _ in self.sent[-1:]]
                   + [round(t * US) for t in self.pc.got.at[-1:]])

    def idle(self, since=0):
        """True if there is nothing left to wait for: no event for QUIET, counted from `since` at the earliest, or the test is too long."""
        return now() - max(since, self.last_event()) > self.QUIET or now() > self.power_up + self.LONGEST

    async def done(self, linger_us=120):
        """Waits until every complete command has its report, or until nothing has happened for longer than the text allows."""
        t0 = now()
        cap = t0 + sum((4 * (2 * len(c[1]) + 40) * 11 + 40 * len(c[1]) + 2700 if c[0] == "block" else 700) * US
                          for c in self.commands(self.pc.out)) + self.QUIET
        need = seen = -1
        while True:
            if seen != len(self.sent):
                need, seen = 2 * len(self.commands()), len(self.sent)
            if not self.pc.out and len(self.pc.got) >= need and self.partner.kind == "rest":
                break
            if self.idle(t0) or now() > cap:
                break
            await Timer(5, "us")
        await Timer(linger_us, "us")

    def story(self):
        """What happened, one line for each command byte, attempt and report byte, in the order of the times (for the log)."""
        lines = [(t, f"byte {b:02X} received by the node") for b, _, t in self.sent]
        lines += [(round(t * US), f"byte {b:02X} at the computer") for b, t in zip(self.pc.got, self.pc.got.at)]
        lines += [(a.start, f"attempt {a.number}: {a.slots} slots, last falling edge {us(a.last_fall or 0)}, {a.outcome}, {a.drives}, window "
                   f"{''.join(f'{x:X}' for x in a.window)}, frame {bytes(a.frame or []).hex(' ')}") for a in self.partner.attempts]
        lines += [(h[0], f"the computer stops until {us(h[1] or now())}") for h in self.holds]
        return "\n".join(f"{us(t):>14}  {x}" for t, x in sorted(lines))

    # ---- the comparison at the end
    def judge(self):
        """Walks through the commands in their order: attempts against sections 3 to 5, reports against section 7."""
        tries, got = list(self.partner.attempts), list(self.pc.got)
        at = [round(t * US) for t in self.pc.got.at]
        seq, last_fall, failed, arrived, delayed, self.expected = 0, None, False, None, False, []
        commands = self.commands()
        for j, (kind, what, t_lo, t_hi) in enumerate(commands):
            report, there = tuple(got[2 * j:2 * j + 2]), at[2 * j + 1] if len(at) > 2 * j + 1 else None
            resumed = [h[1] for h in self.holds if h[1] and (there is None or h[1] <= there)][-1:]
            if kind != "block":
                name = f"command {j + 1} (bad {kind} {what:02X})"
                want, rule = (0x1F, what), "R21" if kind == "command byte" else "R20"
                cause = max(t_hi, arrived or 0)
                why = "the later of the offending byte's arrival and the arrival of the report before"
                sooner = None
            else:
                name = f"command {j + 1} (block of {len(what)}: {' '.join(f'{b:02X}' for b in what[:8])}{' ...' if len(what) > 8 else ''})"
                window = self._window(t_lo, t_hi, last_fall, failed, arrived if delayed else None)
                follow = next((nibbles_of(frame_bytes(c[1], seq ^ 1)) for c in commands[j + 1:] if c[0] == "block"), None)
                number, outcome, end = self._block(name, what, seq, tries, window, report, there, follow)
                if number == 0:
                    return                          # nothing on the wires: what follows cannot be assigned
                seq, last_fall, failed = seq ^ 1, end, outcome != "right"
                want, rule = ((0x11, 4), "R17") if failed else ((0x10, number), "R16")
                cause = sooner = last_fall
                why = "the last falling edge of CK of the deciding attempt"
            self.expected += want
            if there is None:
                self.faults.add(rule, f"{name}: the report {want[0]:02X} {want[1]:02X} must be sent, within 500 us (R23) "
                                f"of {why} at {us(cause)}; the computer had {' '.join(f'{b:02X}' for b in report) or 'nothing'} of it when the "
                                f"test ended at {us(now())}")
                return
            if report != want:
                if kind == "block" and report[0] == 0x1F:
                    rule = "R20"                    # only N = 0 or above 64 makes such a command bad
                self.faults.add(rule, f"{name}: the report must be {want[0]:02X} {want[1]:02X}; the computer got {report[0]:02X} {report[1]:02X} "
                                f"(all reports: {' '.join(f'{b:02X}' for b in got)})", there)
            if sooner is not None and at[2 * j] < sooner:
                self.faults.add("R23", f"{name}: the report is sent after its cause, {why} at {us(sooner)} (section 7); its first byte was at the "
                                f"computer at {us(at[2 * j])}", at[2 * j])
            way = self.WAY + (40 * US if any(h[1] and h[1] >= cause and h[0] <= there for h in self.brief) else 0)
            limit = max([cause] + resumed) + 500 * US + way
            if there > limit:
                self.faults.add("R23", f"{name}: the report must be sent within 500 us of {why} at {us(cause)}"
                                + (f" (the computer last began to fetch again at {us(resumed[0])})" if resumed and resumed[0] > cause else "")
                                + f", so it is at the computer by {us(limit)}, {us(way)} for the way included; it came at {us(there)}", there)
            # did a stopped computer keep this report, or one that this one had to wait for?
            delayed = any(h[1] and cause <= h[1] <= there for h in self.holds) or (delayed and cause == arrived)
            arrived = there
        if tries:
            self._too_many(tries)
        if len(got) > len(self.expected):
            self.faults.add("section 7", f"one report for each command: the text demands {' '.join(f'{b:02X}' for b in self.expected)}, the computer "
                            f"got {' '.join(f'{b:02X}' for b in got)}")

    def _too_many(self, tries):
        last = (self.commands() or [("none", 0, 0, 0)])[-1][0]
        rule = {"N": "R20", "command byte": "R21"}.get(last, "R1")
        self.faults.add(rule, f"no command was left, so CK must stay low; {len(tries)} more attempt(s) were seen, the first with "
                        f"{len(tries[0].nibbles)} slots of a frame", tries[0].start)

    def _window(self, t_lo, t_hi, last_fall, failed, waited):
        """The earliest and the latest first rising edge of a command (section 5), with the words for the message."""
        if last_fall is None:
            free, why = self.power_up + 1000 * US, "1000 us after power-up"
            free_lo = free - 1 * US                 # the program starts up to about 0.5 us before start_node counts its 50 us
        else:
            free_lo = free = last_fall + (1000 if failed else 30) * US
            why = f"{1000 if failed else 30} us after the last falling edge of the {'failed' if failed else 'successful'} command before"
        e_lo, e_hi = max(t_lo + 5 * US, free_lo), max(t_hi + 5 * US, free)
        text = f"E is the later of 5 us after the last byte (received at {us(t_hi)}) and {why} ({us(free)})"
        rule_early = "R19" if failed and t_lo + 5 * US < free_lo else "R22"
        latest = e_hi + 500 * US
        if waited is not None and waited + 500 * US > latest:
            latest = waited + 500 * US
            text += f"; the report before it had waited for the computer until {us(waited)}"
        return e_lo, latest, text, rule_early

    def _block(self, name, payload, seq, tries, window, report, there, follow):
        """The attempts of one block, taken from `tries`. Returns their number, the outcome of the last one, its last falling edge."""
        earliest, latest, text, rule = window
        if not tries:
            self.faults.add("R22", f"{name}: its first rising edge must come by {us(latest)}, 500 us after E; {text}; no attempt was seen "
                            f"until the test ended at {us(now())}")
            return 0, None, None
        start, number, before = tries[0].start, 0, None
        if start < earliest:
            self.faults.add(rule, f"{name}: its first rising edge may not come before E = {us(earliest)}; {text}; it came at {us(start)}", start)
        if start > latest:
            self.faults.add("R22", f"{name}: its first rising edge must come by {us(latest)}, 500 us after E; {text}; it came at {us(start)}",
                            start)
        want = nibbles_of(frame_bytes(payload, seq))
        while True:
            a, number = tries.pop(0), number + 1
            if before:
                gap = a.start - before.last_fall
                if not 30 * US <= gap <= 100 * US:
                    self.faults.add("R14", f"{name}: a resend starts 30 to 100 us after the last falling edge of the failed attempt; attempt "
                                    f"{number} started {us(gap)} after it", a.start)
            self._content(f"{name}, attempt {number}", a, want, before, seq)
            again = tries and (tries[0].nibbles == a.nibbles or tries[0].nibbles != follow and (there is None or there > tries[0].start))
            if a.outcome == "right" or number == 4:
                break
            if not again:
                self.faults.add("R11" if a.outcome == "wrong" else "R14", f"{name}: attempt {number} failed ({a.told()}), so the same frame must start "
                                f"again 30 to 100 us after its last falling edge at {us(a.last_fall)}; it did not, and the report of the node "
                                f"was {' '.join(f'{b:02X}' for b in report) or 'missing'}", a.last_fall)
                break
            before = a
        end = a
        while tries and tries[0].nibbles == a.nibbles and tries[0].start - end.last_fall < 700 * US:
            end = tries.pop(0)
            self.faults.add(*(("R15", f"{name}: no command gets more than four attempts; the frame was sent once more") if a.outcome != "right" else
                              ("R9", f"{name}: attempt {number} got its answer ({a.told()} for SEQ {seq}, R10), which ends the command; the "
                               "frame was sent once more")), end.start)
        return number, a.outcome, end.last_fall

    def _content(self, name, a, want, before, seq):
        """The nibbles of one frame against section 3."""
        if a.nibbles == want:
            return
        got, n = a.nibbles, (len(want) - 8) // 2
        s = next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))
        if s == len(got):                              # the clock stopped inside the frame: noted as R2 already
            return
        byte, pair = s // 2, want[s // 2 * 2:s // 2 * 2 + 2]
        field = ["LEN", "SEQ", "CRC"][byte] if byte < 3 else "SUM" if byte == n + 3 else f"P{table_order(n)[byte - 3]}"
        rule = "R5" if byte < 3 else "R7" if byte == n + 3 else "R6"
        seen = got[byte * 2:byte * 2 + 2]
        if seen == pair[::-1] or seen == [int(f"{x:04b}"[::-1], 2) for x in pair]:
            rule = "R4"
        elif field == "SEQ" and got[2:4] == [seq ^ 1, 0]:
            rule = "R18"
        if before and before.nibbles[:len(got)] != got:
            rule = "R14"
        text = [" ".join(f"{lo | hi << 4:02X}" for lo, hi in zip(x[::2], x[1::2])) for x in (want, got)]
        self.faults.add(rule, f"{name}, slot {s + 1} ({field}, {'second' if s % 2 else 'first'} slot): the text demands {bits(want[s])}, the wires "
                        f"showed {bits(got[s])}; demanded bytes {text[0]}; seen {text[1]}", a.start)

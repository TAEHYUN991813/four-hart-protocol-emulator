# 지어낸 버스 Quadrille(inv_f4)의 상대 장치 모형: 노드의 프레임에 답하고, 글(spec.md)이 노드에 요구하는 것을 모두 판정함
"""The partner of Quadrille (inv_f4), written against drive(pin, level or None), line(pin), level(pin) and other(pin).

It answers as section 5 says (or as a test plans it) and judges the node all the time. Every broken statement goes into
Partner.broken with its number (R1 ...); check(), which every waiting function calls, raises the first ones.

How it watches: look() notes the levels of the six wires and what the node drives on them, at every change of a wire, at
every change of the signals in `wake` (the node's drivers), at the ends of the time windows and every 5 us. A frame is
judged when it has ended, the time between two frames when the next one starts or when check() is called. A limit that
runs out while nothing happens is found by check().

All times are in ns unless a name says us."""
import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

CK, FR, D0, D1, D2, D3 = range(6)       # P0 to P5, in the order in which section 1 names the wires
D = (D0, D1, D2, D3)
NAMES = ("CK", "FR", "D0", "D1", "D2", "D3")
ZERO, DATA, ACK = 0x60, 0x30, 0x50      # Kinds with S = 0

US = 1000
EDGE = 15.01                            # every change of the node lies within 15 ns of its time (0.01: rounding)
SLACK = 30                              # all limits in us count from real edges, plus or minus 30 ns (section 5)
SEND = 5 * US                           # the computer needs this time to send one byte
TAKE = 60 * US                          # a byte needs up to this time from the node to the computer (BENCH.md)
SPARE = 2 * US                          # for the pace of check(), when a limit runs out and nothing happens


def now():
    return round(get_sim_time("ps")) / 1000


async def until(t):
    d = round((t - now()) * 1000)
    if d > 0:
        await Timer(d, "ps")


# ---- sections 3 and 4: the bytes of a frame
def crc(data):
    """The field Check as a number."""
    r = 0xFFFF
    for byte in data:
        for i in range(8):
            r = (r >> 1) ^ (0x8A68 if (r ^ (byte >> i)) & 1 else 0)
    return r ^ 0xFFFF


def frame(kind, count, payload=()):
    body = [kind, count & 255, count >> 8, *payload]
    return body + [crc(body) & 255, crc(body) >> 8]


def nibbles(data):
    return [n for byte in data for n in (byte & 15, byte >> 4)]


def joined(nib):
    return [lo | hi << 4 for lo, hi in zip(nib[::2], nib[1::2])]


def text(data):
    return " ".join(f"{b:02X}" for b in data)


# ---- what the partner can put on the wires in an answer frame
class Answer:
    """rule: the statement that says what the node does after it. shape(s, count): the nibbles, None where the data wires
    are released (also after the last one given). put and release: the delays of section 2, 5 to 25 ns, one number or
    one for each data wire."""

    def __init__(self, rule, what, shape, good=False, count=None, put=15, release=15):
        self.rule, self.what, self.shape, self.good, self.count = rule, what, shape, good, count
        self.put, self.release = [tuple(d) if isinstance(d, tuple) else (d,) * 4 for d in (put, release)]
        assert all(5 <= d <= 25 for d in self.put + self.release), "a delay that the text does not allow"

    def nibbles(self, s, count):
        nib = (self.shape(s, count) + [None] * 10)[:10]
        read = joined([15 if n is None else n for n in nib])
        assert (read == frame(ACK + s, read[1] | read[2] << 8)) == self.good, f"the test is wrong: {self.what} {text(read)}"
        return nib


def good(count=None, **how):
    return Answer("R10", "a good answer", lambda s, c: nibbles(frame(ACK + s, c)), True, count, **how)


def silent():
    return Answer("R11", "no answer", lambda s, c: [])


def broken_off(n, kind=None, **how):
    """The first n nibbles of an answer (with a right or with another Kind), then nothing."""
    what = f"an answer {'' if kind is None else f'of Kind 0x{kind:02X} '}that stops after {n} nibbles"
    return Answer("R13", what, lambda s, c: nibbles(frame(ACK + s if kind is None else kind, c))[:n], **how)


def late(n, **how):
    return Answer("R12", f"an answer {n} nibbles late", lambda s, c: [None] * n + nibbles(frame(ACK + s, c)), **how)


def inverted(bit, **how):
    def shape(s, c):
        nib = nibbles(frame(ACK + s, c))
        nib[bit // 4] ^= 1 << bit % 4
        return nib
    return Answer("R13", f"an answer with bit {bit % 8} of byte {bit // 8} inverted", shape, **how)


def other_s(**how):
    return Answer("R14", "an answer with a right Check and the other S", lambda s, c: nibbles(frame(ACK + 1 - s, c)), **how)


def other_kind(kind, **how):
    return Answer("R14", f"an answer with a right Check and Kind 0x{kind:02X}", lambda s, c: nibbles(frame(kind, c)), **how)


# ---- what the partner keeps
class Sent(list):
    """Takes the place of pc.out: a list that keeps in .at when the computer began to send each byte."""

    def __init__(self, data=()):
        super().__init__(data)
        self.at = []

    def pop(self, i=-1):
        self.at.append(now())
        return super().pop(i)


class Command:
    def __init__(self, data, answers, s, last):
        self.data, self.answers, self.s = list(data), list(answers), s
        self.last = last                # number of its last byte among all bytes of the computer
        self.zero, self.payload = data[0] == 0, list(data[1:])
        self.tries, self.reply = 0, None                # node frames so far, the answer to the last one
        self.end = self.report = None                   # end of the last answer frame, and what the computer must get

    def kind(self):
        return ZERO if self.zero else DATA + self.s


class Frame:
    def __init__(self, t0, answer):
        self.t0, self.t1, self.answer = t0, None, answer
        self.k = 0                      # clock periods so far
        self.nibbles, self.data = [], []                # on the wires when CK falls


class Partner:
    def __init__(self, side, wake=()):
        self.side = side
        self.broken, self.frames, self.commands = [], [], []
        self.log = []                   # (time, levels, what the node drives), one for each look
        self.on = False
        self.pc = self.ready = self.end = self.open = None      # end: of the last frame, or the moment ready
        self.closing = self.answering = self.held = False
        self.turn = 0                   # number of the command whose exchange runs or comes next
        self.read = 0                   # report bytes judged
        self.zero, self.zero_good = None, True          # end of the last ZERO frame, and whether it was acknowledged
        self.s, self.count_from, self.obeyed = 0, None, []      # the partner's own S and T, and the payloads it used
        self.asked = self.freed = 0
        self.tasks = [cocotb.start_soon(self._watch(side.line(p), p)) for p in range(6)]
        self.tasks += [cocotb.start_soon(self._watch(h)) for h in wake]

    # ---- for the tests
    def begin(self, pc, started, link):
        """The program of the node has run since `started`; from now on pc is there and the partner answers. link: the
        transfers of the bench (BENCH.md), for the time in which pc.lock is held."""
        self.pc, self.started, self.link, self.on = pc, started, link, True
        pc.out = Sent(pc.out)
        before = [r for r in self.log if r[0] < started][-1:]
        self.log = [r for r in self.log if r[0] >= started]
        if before and not (self.log and self.log[0][0] == started):
            self.log.insert(0, (started, *before[0][1:]))       # the state in which the program found the wires
        for t, lv, dr in self.log:
            self._ready(t, dr)
            if lv[FR] != 1:
                self._break("R1", "FR is low before the node is ready", t)
        self.look()
        self.tasks.append(cocotb.start_soon(self._poll()))

    def expect(self, data, *answers):
        """The computer will send this command. The answers are for its first, second ... node frame; after them come good
        ones. The caller puts the bytes into pc.out."""
        before = self.commands[-1] if self.commands else None
        s = 0 if data[0] == 0 or (before and before.s) else 1
        self.commands.append(Command(data, answers, s, (before.last if before else -1) + len(data)))
        self.asked = now()
        return self.commands[-1]

    def send(self, data, *answers):
        c = self.expect(data, *answers)
        self.pc.out += data
        return c

    async def done(self):
        """Waits until every command has its report."""
        while len(self.pc.got) < 3 * len(self.commands):
            await self.rest(1)
        self.check()

    async def rest(self, us):
        end = now() + us * US
        while end - now() > 0.001:
            self.check()
            await until(min(end, now() + US))
        self.check()

    async def hold(self, us=0, *commands, data=None, at=0):
        """The computer sends what is left in pc.out, then at the time `at` the bytes of these commands (or data) at once: 5 us
        for a byte, and the queue of the chip has four places. After that it neither sends nor takes a byte for this time,
        or until 230 us after the last answer frame of the last command, when the node has tried to report it."""
        while self.pc.out:
            await self.rest(1)
        async with self.pc.lock:
            self.held = True
            await self.rest((at - now()) / US)
            for byte in data or [b for c in commands for b in c.data]:
                self.pc.out.at.append(now())
                await self.link([0x20, byte])
            end = now() + us * US
            while now() < end and not (commands and commands[-1].end and now() > commands[-1].end + 230 * US):
                await self.rest(1)
        self.held, self.freed = False, now()

    async def time_report(self):
        """R22 for the last command, without the delay of the computer: while it is held, the link tells every 12 us how many
        bytes the node has handed over. The state is that of some moment during the transfer, so only a transfer that is
        over before the time or begins after it proves anything; one begins right after the 230 us. To be called right
        after send(), when every command before has its report."""
        c, n = self.commands[-1], 0
        while self.pc.out:
            await self.rest(1)
        assert len(self.pc.got) == 3 * len(self.commands) - 3, "the test is wrong: other reports are on their way"
        async with self.pc.lock:
            self.held = True
            while n < 3:
                if c.end is not None and now() < c.end + 230 * US < now() + 13 * US:
                    await self.rest((c.end - now()) / US + 230.1)
                first = now()
                n = (await self.link([0x03, 0, 0, 0, 0]))[4] & 7
                last = now()
                await self.rest(0.1)
                if n and (c.end is None or last < c.end):
                    self._break("R22", f"{n} bytes of the report are there before the last answer frame has ended")
                elif n < 3 and c.end is not None and first > c.end + 230 * US + SLACK:
                    self._break("R22", f"only {n} of the 3 bytes of the report are there {(first - c.end) / US:.1f} us after the end of the last answer frame; 230 us is the latest")
        self.held, self.freed = False, now()
        await self.done()

    async def carry(self, *payload):
        """R19 where the low byte of Count goes from 255 to 0: a node that keeps T in two bytes can send an old one and a new
        one. For each byte of payload there is a command [1, byte], and the computer sends its last byte at such a time that
        the node frame should begin close to that moment. How long the node waits, the frame before tells, and how far its
        Count is behind, all of them: each one halves the range in which the moment lies, the last but one is to begin 20 ns
        after this range and the last one 20 ns before it. Only the frames are judged: a node with a pace of its own may
        miss the moment. To be called when the ZERO command before has its report. Returns the starts, in us from the
        nearest multiple of 256 us."""
        low, high, starts = -1, 11, []          # Count steps this far after a multiple of 1 us (section 8: v-10 to v+1)
        for left, byte in zip(reversed(range(len(payload))), payload):
            aim = high + 0.02 if left == 1 else low - 0.02 if left == 0 else (low + high) / 2 if starts else 0.5
            wait = self.frames[-2].t0 - self.pc.out.at[-1]
            at = self.zero + aim * US - wait
            while at < now() + 40 * US:
                at += 256 * US
            self.expect([1, byte])
            self.pc.out.append(1)
            await self.hold(data=[byte], at=at)
            await self.done()
            f = self.frames[-2]
            v = (f.t0 - self.zero) / US
            behind = v - (f.data[1] | f.data[2] << 8)
            low, high = max(low, behind - 1), min(high, behind)
            if low > high:                      # not always the same: begin again
                low, high = behind - 1, behind
            starts.append(round((v + 128) % 256 - 128, 3))
        return starts

    async def quiet(self):
        """For the end of a test: every command has its report, and nothing more comes, though a repeat would be due."""
        await self.done()
        while now() < max(self.end + 130 * US, self.pc.got.at[-1] * US + TAKE):
            await self.rest(1)

    def check(self):
        if not self.closing:
            self._between(now())
        self._reports()
        self._limits()
        assert not self.broken, " | ".join(self.broken[:4])

    def stop(self):
        for t in self.tasks:
            t.cancel()

    def _break(self, rule, what, t=None):
        c = self.commands[self.turn] if self.turn < len(self.commands) else None
        where = f"{(now() if t is None else t) / US:.2f} us, frame {len(self.frames)}"
        if c:
            where += f", command {self.turn + 1} = {text(c.data)}, node frames so far {c.tries}"
        self.broken.append(f"{rule} broken: {what} [{where}]")

    # ---- watching
    async def _watch(self, handle, pin=None):
        while True:
            await handle.value_change
            self.look()
            if self.on and pin == FR:
                self._frame_edge()
            if self.on and pin == CK and self.open:
                self._clock_edge()

    async def _poll(self):
        while True:
            await Timer(5, "us")
            if not self.open and not self.closing:
                self.look()

    def look(self):
        def read(f, p):
            try:
                return f(p)
            except ValueError:          # x: before the reset, or both sides drive different levels
                return "x"
        t = now()
        seen = (t, [read(self.side.level, p) for p in range(6)], [read(self.side.other, p) for p in range(6)])
        if self.log and self.log[-1][0] == t:
            self.log[-1] = seen         # only the last state of a moment counts
        else:
            self.log.append(seen)
        if self.on:
            self._ready(t, seen[2])

    def _ready(self, t, drives):
        if self.ready is None and drives[CK] == 0 and drives[FR] == 1:
            self.ready = self.end = t
            if t - self.started > 100 * US + SLACK:
                self._break("R1", f"the node drives CK low and FR high only {(t - self.started) / US:.2f} us after its program started; 100 us is the latest (section 1)", t)

    # ---- the wires between frames: section 1, R1 and R4
    def _between(self, before):
        """Judges the looks since the last frame that are older than `before`."""
        if self.open:
            return
        for t, lv, dr in self.log:
            if t >= before:
                break
            for p in D:
                if dr[p] is not None:
                    self._break("R4", f"the node drives {NAMES[p]} = {dr[p]} between frames", t)
            if self.ready is not None and t >= self.ready:
                if lv[CK] != 0:
                    self._break("R1", "CK is not low between frames", t)
                for p in (CK, FR):
                    if dr[p] is None:
                        self._break("R1", f"the node does not drive {NAMES[p]} between frames (section 1: always)", t)
        self.log = [r for r in self.log if r[0] >= before]

    # ---- a frame begins
    def _frame_edge(self):
        t = now()
        if self.log[-1][1][FR] == 0 and self.closing:
            self._break("R1", f"FR falls again {t - self.end:.0f} ns after the end of a frame", t)
        elif self.log[-1][1][FR] == 0 and not self.open:
            self._between(t)
            self.open = Frame(t, self.answering)
            self.frames.append(self.open)
            self._begins(self.open)
        elif self.log[-1][1][FR] == 1 and self.open:
            f, self.open = self.open, None
            f.t1 = self.end = t
            self.closing = True
            self.tasks.append(cocotb.start_soon(self._ends(f)))

    def _begins(self, f):
        c = self.commands[self.turn] if self.turn < len(self.commands) else None
        f.nib = [None] * 10
        if self.ready is None:
            self.end = f.t0
            return self._break("R1", "FR falls before the node is ready (section 1: CK driven low and FR driven high)")
        gap = f.t0 - self.end
        if gap < 20 * US - SLACK:
            rule, after = ("R9", "a node frame") if f.answer else (c.reply.rule, c.reply.what) if c and c.tries else ("R8", "the last frame" if self.turn else "the moment when the node was ready")
            self._break(f"R1, {rule}", f"FR was high for {gap / US:.2f} us after {after}, not for 20 us or more")
        if f.answer:
            if gap > 40 * US + SLACK:
                self._break("R9", f"the answer frame starts {gap / US:.2f} us after the end of the node frame; 40 us is the latest")
            f.nib = c.reply.nibbles(c.s, self.count() if c.reply.count is None else c.reply.count)
        elif c is None:
            self._nobody_asked("no command waits")
        elif c.tries:
            if gap > 100 * US + SLACK:
                self._break(c.reply.rule, f"the repeat starts {gap / US:.2f} us after {c.reply.what}; 100 us is the latest")
        elif len(self.pc.out.at) <= c.last:
            self._nobody_asked(f"the computer has sent {len(self.pc.out.at) - c.last - 1 + len(c.data)} of the {len(c.data)} bytes of its command")
        else:
            since = self._since(c)
            limit = (200 + 10 * len(c.data)) * US
            if since is not None and f.t0 - since > limit + SLACK:
                self._break("R8", f"the node frame starts {(f.t0 - since) / US:.2f} us after its command; {limit / US:.0f} us is the latest")

    def _nobody_asked(self, why):
        """A node frame that should not be there: a repeat too many, or a start without a (whole) command."""
        before = self.commands[self.turn - 1] if self.turn else None
        if before and now() - before.end < 101 * US:
            rule = "R10" if before.reply.good else "R16"
            self._break(f"{rule}, R8", f"a node frame follows {before.reply.what} to node frame {before.tries} of the command before, and {why}")
        else:
            self._break("R8", f"a node frame starts, and {why}")

    def _since(self, c):
        """The moment from which the latest start of the first node frame of c counts, None if it does not count yet."""
        k = self.commands.index(c)
        if len(self.pc.out.at) <= c.last or len(self.pc.got) < 3 * k:
            return None
        return max(self.pc.out.at[c.last] + SEND, self.ready, self.pc.got.at[3 * k - 1] * US if k else 0)

    # ---- the partner's side of an answer frame: section 2
    def _clock_edge(self):
        f = self.open
        if self.log[-1][1][CK] == 1:
            f.k += 1
            if f.answer and f.k <= 10 and (f.nib[f.k - 1] is not None or any(n is not None for n in f.nib[:f.k])):
                self.tasks.append(cocotb.start_soon(self._put(f.nib[f.k - 1], self.commands[self.turn].reply.put)))

    async def _put(self, nibble, delays):
        t = now()
        for d in sorted(set(delays)):
            await until(t + d)
            for i in range(4):
                if delays[i] == d:
                    self.side.drive(D[i], None if nibble is None else nibble >> i & 1)

    def count(self):
        """The partner's own T."""
        return 65535 if self.count_from is None else min(65535, int((now() - self.count_from) // US))

    # ---- a frame has ended
    async def _ends(self, f):
        if f.answer:
            self.tasks.append(cocotb.start_soon(self._put(None, self.commands[self.turn].reply.release)))
        f.n = max(1, round((f.t1 - f.t0 - 140) / 280))
        f.end = f.t0 + 140 + 280 * f.n                  # the time at which FR should have risen
        await until(max(f.end + EDGE + 0.5, f.t1 + 1))
        self.look()                                     # the node has had 15 ns to release the data wires
        self._clocks(f)
        if f.answer:
            self._judge_answer(f)
        else:
            self._judge_node(f)
        self.log = self.log[-1:]
        self.closing = False
        self.tasks = [t for t in self.tasks if not t.done()]

    def _clocks(self, f):
        """R2, and the drivers of CK and FR. Finds the nibbles."""
        looks = [r for r in self.log if r[0] >= f.t0]
        rises, falls = [], []
        if looks[0][1][CK] != 0:
            self._break("R2", "CK is not low when FR falls", f.t0)
        for (_, was, _), (t, lv, _) in zip(looks, looks[1:]):
            if was[CK] != lv[CK]:
                if t > f.t1:
                    self._break("R1", "CK changes after FR has risen", t)
                elif lv[CK] == 1:
                    rises.append(t - f.t0)
                else:
                    falls.append(t - f.t0)
                    f.nibbles.append(sum((lv[p] == 1) << i for i, p in enumerate(D)))
        for t, _, dr in looks:
            for p in (CK, FR):
                if dr[p] is None:
                    self._break("R1", f"the node does not drive {NAMES[p]} (section 1: always)", t)
        what = "the answer frame" if f.answer else "the node frame"
        n, dur = f.n, f.t1 - f.t0
        f.whole = False
        if abs(dur - 140 - 280 * n) > EDGE:
            self._break("R2", f"FR rises {dur:.0f} ns after its fall in {what}; the nearest legal time is {140 + 280 * n} ns, for {n} bytes")
        elif len(rises) != 2 * n or len(falls) != 2 * n:
            self._break("R2", f"{what} is as long as {n} bytes and has {len(rises)} rises and {len(falls)} falls of CK instead of {2 * n}")
        else:
            f.whole = True
            for edges, first, name in ((rises, 140, "rises"), (falls, 210, "falls")):
                for k, t in enumerate(edges):
                    if abs(t - first - 140 * k) > EDGE:
                        self._break("R2", f"CK {name} for nibble {k} at {t:.0f} ns in {what}; {first + 140 * k} ns is its time", f.t0 + t)
                        break
            f.data = joined(f.nibbles)

    def _judge_answer(self, f):
        for t, _, dr in self.log:
            for p in D:
                if t >= f.t0 and dr[p] is not None:
                    self._break("R4", f"the node drives {NAMES[p]} = {dr[p]} in an answer frame, {t - f.t0:.0f} ns after its start", t)
        if f.whole and f.n != 5:
            self._break("R9", f"the answer frame has {f.n} bytes instead of 5")
        c = self.commands[self.turn]
        self.answering = False
        if c.reply.good or c.tries == 4:
            c.end = f.t1
            sent = joined(f.nib) if c.reply.good else None
            c.report = [c.tries - 1, sent[1], sent[2]] if sent else [0xEE, 0, 0]
            self.zero_good |= c.reply.good and c.zero
            self.turn += 1

    # ---- a node frame: R3, R5 to R7, R15, R17 to R21
    def _judge_node(self, f):
        looks = [r for r in self.log if r[0] >= f.t0]
        if any(looks[0][1][p] != 1 for p in D):
            self._break("R3", "a data wire is low when FR falls; it is released until CK rises", f.t0)
        for (_, was, _), (t, lv, _) in zip(looks, looks[1:]):
            x = t - f.t0 - 140
            k = min(max(round(x / 140), 0), 2 * f.n)
            for p in D:
                if was[p] != lv[p] and abs(x - 140 * k) > EDGE:
                    self._break("R3", f"{NAMES[p]} changes {x + 140:.0f} ns after the fall of FR; the nearest legal time is {140 + 140 * k} ns", t)
        for t, _, dr in looks:
            for p in D:
                if t > f.end + EDGE and dr[p] is not None:
                    self._break("R3, R4", f"the node still drives {NAMES[p]} {t - f.end:.0f} ns after the time for the rise of FR", t)
        c = self.commands[self.turn] if self.turn < len(self.commands) else None
        ok = f.whole and f.n >= 5 and f.data[-2:] == frame(f.data[0], f.data[1] | f.data[2] << 8, f.data[3:-2])[-2:]
        if f.whole and c:
            self._contents(f, c, ok)
        # what the partner does with it (sections 5 and 7)
        s = f.data[0] & 1 if ok else 0
        ok = ok and (f.data[0] == ZERO and f.n == 5 or f.data[0] in (DATA, DATA + 1) and 6 <= f.n <= 37)
        if ok:
            if f.data[0] == ZERO:
                self.count_from = f.t1
            elif s != self.s:
                self.obeyed.append(f.data[3:-2])
            self.s = s
        if c:
            plan = c.answers[c.tries] if c.tries < len(c.answers) else good()
            c.reply = plan if ok else silent()
            c.tries += 1
            self.answering = True
            if c.zero:
                self.zero, self.zero_good = f.t1, False

    def _contents(self, f, c, check_ok):
        d, again = f.data, c.tries > 0
        rule = "R5" if c.zero else "R6"
        if all(n == 15 for n in f.nibbles):
            return self._break("R9", "a node frame was due, and nobody drives the data wires: a second answer frame?")
        if f.n < 5:
            return self._break(rule, f"a node frame of {f.n} bytes: {text(d)}")
        before = self.commands[self.turn - 1] if self.turn else None
        if before and not again and check_ok and d[0] != c.kind() and [d[0], *d[3:-2]] == [before.kind(), *before.payload]:
            return self._break("R10" if before.reply.good else "R16", f"the node sends the command before once more, after {before.reply.what} to its node frame {before.tries}: {text(d)}")
        later = [k for k in range(self.turn + 1, len(self.commands)) if self.commands[k].payload == d[3:-2]]
        if check_ok and not again and d[3:-2] != c.payload and later:
            return self._break("R23", f"the node carries out command {later[0] + 1} before command {self.turn + 1}: {text(d)}")
        if not check_ok:
            self._break("R7", f"wrong Check in {text(d)}; right is {text(frame(d[0], d[1] | d[2] << 8, d[3:-2])[-2:])}")
        if f.n != 5 + len(c.payload):
            self._break("R15" if again else rule, f"the node frame has {f.n} bytes instead of {5 + len(c.payload)}: {text(d)}")
        if d[0] != c.kind():
            self._break("R15" if again else "R17" if d[0] == c.kind() ^ 1 and not c.zero else rule, f"Kind is 0x{d[0]:02X} instead of 0x{c.kind():02X}")
        if d[3:-2] != c.payload:
            self._break("R15" if again else rule, f"the payload is {text(d[3:-2])} instead of {text(c.payload)}")
        self._count(f, d[1] | d[2] << 8)

    def _count(self, f, count):
        """R18 to R21: from v-10 to v+1, 65535 for every higher value."""
        if self.zero is None:
            if count != 65535:
                self._break("R18", f"Count is {count} instead of 65535 before the first ZERO frame has ended")
            return
        dt = f.t0 - self.zero
        low, high = int((dt - SLACK) // US) - 10, int((dt + SLACK) // US) + 1
        if not min(low, 65535) <= count <= min(high, 65535):
            rule = "R21" if low >= 65535 else "R19" if self.zero_good else "R19, R20"
            self._break(rule, f"Count is {count}, {dt / US:.2f} us after the end of the last ZERO frame; {min(low, 65535)} to {min(high, 65535)} is right")

    # ---- the computer: R10, R16, R22 to R24
    def _reports(self):
        got, at = self.pc.got, self.pc.got.at
        while self.read < len(got):
            i, j = self.read % 3, self.read // 3
            byte, t = got[self.read], at[self.read] * US
            self.read += 1
            c = self.commands[j] if j < len(self.commands) else None
            if c is None:
                self._break("R23", f"the computer gets the byte 0x{byte:02X} after the last report; every command has exactly one", t)
            elif c.end is None or t < c.end:
                if c.tries and c.reply and not c.reply.good:
                    self._break(c.reply.rule, f"after {c.reply.what} the node reports 0x{byte:02X} instead of sending its frame again", t)
                else:
                    self._break("R22", f"the computer gets 0x{byte:02X} before the last answer frame of its command has ended", t)
                return
            elif byte != c.report[i]:
                rule = ("R10" if c.reply.good else "R16") + (", R24" if self.freed > c.end else "")
                self._break(rule, f"byte {i} of report {j + 1} is 0x{byte:02X}; the report is {text(c.report)} after {c.reply.what} to node frame {c.tries}", t)
            elif t > self._due(j):
                self._break("R22", f"byte {i} of report {j + 1} is there {(t - c.end) / US:.0f} us after the end of the last answer frame", t)

    def _due(self, j):
        """The latest time for the last byte of report j at the computer."""
        taken = self.pc.got.at[3 * j - 1] * US if j else 0
        return max(self.commands[j].end, taken, self.freed) + 230 * US + TAKE + SPARE

    # ---- limits that run out while nothing happens
    def _limits(self):
        t = now()
        if self.ready is None:
            if t > self.started + 100 * US + SPARE:
                self._break("R1", "100 us after its program started the node does not drive CK low and FR high (section 1)")
            return
        if self.open:
            if t > self.open.t0 + 12 * US:
                self._break("R2", "FR is low for more than 12 us; the longest frame, 37 bytes, needs 10.5 us")
            return
        if self.closing:
            return
        c = self.commands[self.turn] if self.turn < len(self.commands) else None
        gap = t - self.end
        if self.answering:
            if gap > 40 * US + SPARE:
                self._break("R9", "no answer frame within 40 us after the end of the node frame")
        elif c and c.tries:
            if gap > 100 * US + SPARE:
                self._break(c.reply.rule, f"no repeat within 100 us after {c.reply.what}")
        elif c:
            since = self._since(c)
            if since is not None and t - since > (200 + 10 * len(c.data)) * US + SPARE:
                early = self.turn and self.pc.out.at[c.last] < self.pc.got.at[3 * self.turn - 1] * US
                self._break("R8, R23" if early else "R8", f"no node frame within {200 + 10 * len(c.data)} us after the command{' that came early' if early else ''}")
        got = self.pc.got
        j = len(got) // 3
        if not self.held and j < self.turn and t > self._due(j):
            c = self.commands[j]
            self._break("R22" + (", R24" if self.freed > c.end else ""), f"{len(got) % 3} of the 3 bytes of report {j + 1} ({text(c.report)}) have come {(t - c.end) / US:.0f} us after the end of the last answer frame")
        if len(got) < 3 * len(self.commands) and not self.held:
            moved = max([self.end, self.asked, self.freed] + self.pc.out.at[-1:] + [x * US for x in got.at[-1:]])
            if t - moved > 2000 * US:
                self._break("R8", f"nothing has happened for 2 ms; {len(self.pc.out)} bytes of the computer wait")

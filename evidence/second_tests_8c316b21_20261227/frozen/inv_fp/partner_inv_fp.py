# Tiltpair(inv_fp) 상대 장치 모형: 요청·재시작·틀린 프레임을 보내고, 노드가 두 선에 한 일과 컴퓨터에 준 보고를 규격 문장(R1..R29)별로 판정
"""The partner of Tiltpair, written from spec.md alone, against drive(pin, level or None), line(pin), level(pin), other(pin).

  frame arithmetic   crc11, body, frame, unframe
  Partner(side)      sends frames, restarts and short lows with every bit time and shake the text allows, watches the
                     drivers of both wires during the whole test, and reads and judges the answers
  Scene(side, pc)    a Partner and the computer together: what the node has to remember, answer and report, exchange by
                     exchange. Every broken statement is noted with its time; finish() raises them all.

All times are picoseconds (int) inside, microseconds in the messages."""
import random

import cocotb
from cocotb.triggers import First, ReadOnly, Timer
from cocotb.utils import get_sim_time

P, N = 0, 1                             # the wires in the order in which the text names them
NS, US = 1_000, 1_000_000
BIT = 150 * NS
RUN = "01" * 12
START = 0x27
REQUEST, FULL, EMPTY = 0xF0, 0xA0, 0x50
LEVELS = {"0": (0, 1), "1": (1, 0), "H": (1, 1), "L": (0, 0), "Z": (None, None)}


def now():
    return int(get_sim_time("ps"))


def us(ps):
    return f"{ps / US:.3f} us"


def hexs(data):
    return " ".join(f"{b:02X}" for b in data[:40]) + (f" ... ({len(data)} bytes)" if len(data) > 40 else "")


# ---------------------------------------------------------------- the frame, sections 4 and 5
def bits_of(data):
    return "".join(f"{b:08b}" for b in data)


def crc11(bits):
    reg = 0
    for b in bits:
        differ = (reg >> 10) != int(b)
        reg = (reg << 1) & 0x7FF
        if differ:
            reg ^= 0x5F3
    return reg


def body(kind, tag, payload):
    """The 13 bytes after the start word, with right checks."""
    c = crc11(bits_of([kind, tag]))
    return [kind, tag, c >> 8, c & 0xFF, *payload, sum(payload) % 255]


def stuff(bits):
    """The bits with the stuffed ones, and the places of the stuffed ones."""
    out, at, last, n = "", [], None, 0
    for b in bits:
        n = n + 1 if b == last else 1
        last = b
        out += b
        if n == 7:
            last, n = "10"[int(b)], 1
            at.append(len(out))
            out += last
    return out, at


def wrong_stuffing(data):
    """The same bytes with a stuffing that is not that of the text: (statement, what is wrong, bits)."""
    word, rest = bits_of([START]), bits_of(data)

    def row(bits, last, n, most=7, first=1, end=True):
        out = ""
        for i, b in enumerate(bits):
            n = n + 1 if b == last else 1
            last = b
            out += b
            if n == most and (end or i < len(bits) - 1):
                last, n = "10"[int(b)], first
                out += last
        return out
    yield "R6", "there is no stuffed bit at all", RUN + word + rest
    yield "R6", "the stuffed bit after the payload check is missing", RUN + row(word + rest, None, 0, end=False)
    yield "R7", "a stuffed bit is not counted as the first of the next equal bits", RUN + row(word + rest, None, 0, first=0)
    yield "R6", "the equal bits are counted from the kind on, not from the start word on", RUN + word + row(rest, None, 0)
    yield "R6", "a stuffed bit comes after six equal bits", RUN + row(word + rest, None, 0, most=6)
    yield "R6", "a stuffed bit comes after eight equal bits", RUN + row(word + rest, None, 0, most=8)


def frame(data, start=START):
    """All bits of a frame with these 13 bytes, and the places of its stuffed bits, both counted from the start."""
    bits, at = stuff(bits_of([start]) + bits_of(data))
    return RUN + bits, [24 + k for k in at]


def flip(bits, k):
    return bits[:k] + "10"[int(bits[k])] + bits[k + 1:]


def put(bits, k, symbol):
    return bits[:k] + symbol + bits[k + 1:]


def unframe(bits):
    """The bytes after the start word of an answer, as (bytes, statement, trouble); trouble is None for a sound frame."""
    if bits[:24] != RUN:
        return [], "R4", f"the run is {bits[:24]}, not 24 bits 0101...01"
    if bits[24:32] != bits_of([START]):
        return [], "R4", f"the start word is {bits[24:32]}, not 00100111"
    data, last, n = "", None, 0
    k = 24
    while k < len(bits):
        b = bits[k]
        if b == "x":
            return [int(data[i:i + 8], 2) for i in range(8, len(data) - 7, 8)], "R3", f"P and N are not opposite in bit {k}"
        if n == 7:
            if b == last:
                return [], "R6", f"no stuffed bit after seven equal bits: bit {k} is the eighth {b} in a row"
            last, n = b, 1
            k += 1
            continue
        if len(data) == 112:
            break
        n = n + 1 if b == last else 1
        last = b
        data += b
        k += 1
    got = [int(data[i:i + 8], 2) for i in range(8, len(data) - 7, 8)]
    if len(data) < 112:
        return got, "R5", f"the frame ends after {len(data) - 8} bits behind the start word (stuffed ones not counted), not 104"
    if n == 7 and k == len(bits):
        return got, "R6", "no stuffed bit follows the seven equal bits that end the payload check"
    if k < len(bits):
        return got, "R5", f"{len(bits) - k} bits follow the last bit of the frame"
    return got, None, None


# ---------------------------------------------------------------- the wires: sending and watching
SHAKES = {                              # how far (ps) the change of a pin at the beginning of bit k is from k bit times
    "none": lambda k, pin, rng: 0,
    "late": lambda k, pin, rng: 5000,
    "early": lambda k, pin, rng: -5000,
    "P first": lambda k, pin, rng: -5000 if pin == P else 5000,
    "N first": lambda k, pin, rng: 5000 if pin == P else -5000,
    "random": lambda k, pin, rng: rng.randint(-5000, 5000),
}


SHAKE_TURN = ["late", "early", "random", "P first", "N first"]


def drivers(dut):
    """What the node drives on tb.v or on tb_wires.v; a change of it wakes the watcher of the partner at once."""
    return [getattr(dut, n) for n in (("uio_oe", "uio_out") if hasattr(dut, "uio_oe") else ("b_oe", "b_out"))]


class Partner:
    """The wires' side of the partner. It never looks at the computer."""

    def __init__(self, side, seed=1, wake=None):
        self.side, self.rng, self.wake = side, random.Random(seed), wake
        self.log = [(now(), side.other(P), side.other(N))]      # (time, what the node drives on P, on N) at every change
        self.fine = 0                                           # until this time the drivers are looked at every 10 ns
        self.task = cocotb.start_soon(self._watch() if wake else self._poll())

    # ---- watching the drivers of the node during the whole test
    async def _watch(self):
        """Every change of a driver, at its time."""
        while True:
            await First(*[w.value_change for w in self.wake])
            await ReadOnly()
            state = (self.side.other(P), self.side.other(N))
            if state != self.log[-1][1:]:
                self.log.append((now(), *state))

    async def _poll(self):
        """The same with nothing but the four functions. The changes of the chip lie on a grid of 10 ns, and so did the end of
        start_node: a look 5 ns after each grid point sees every change, and its time is the grid point before. Outside the
        window of an answer the looks come every 200 ns, and at once after a change of a wire."""
        side, lines = self.side, (self.side.line(P), self.side.line(N))
        grid = now() % (10 * NS)
        while True:
            t = now()
            if t < self.fine:
                step = (grid + 5 * NS - t) % (10 * NS) or 10 * NS
                await Timer(step, "ps")
                back = 5 * NS
            else:
                step = 200 * NS + (grid + 5 * NS - t) % (10 * NS)
                await First(lines[0].value_change, lines[1].value_change, Timer(step, "ps"))
                back = 0
            await ReadOnly()
            state = (side.other(P), side.other(N))
            if state != self.log[-1][1:]:
                self.log.append((now() - back, *state))
                if state != (None, None):
                    self.fine = max(self.fine, now() + 2 * US)

    def trace(self, t1, t2):
        """What the node drove from t1 to t2: [(time, P, N)], the first entry at t1."""
        out = []
        for t, p, n in self.log:
            if t <= t1:
                out = [(t1, p, n)]
            elif t <= t2:
                out.append((t, p, n))
        return out

    # ---- sending
    async def until(self, t):
        if t > now():
            await Timer(t - now(), "ps")

    async def play(self, at, events):
        """events: (time from `at`, pin, level). Returns the time from which both wires stayed high."""
        level, end = [1, 1], at
        for t, pin, new in sorted(events, key=lambda e: e[0]):
            await self.until(at + t)
            self.side.drive(pin, new)
            before, level[pin] = list(level), 1 if new is None else new
            if level == [1, 1] and before != [1, 1]:
                end = at + t
        return end

    async def send(self, symbols, at=None, bit=BIT, shake="none"):
        """Sends one symbol a bit: 0, 1, H (both high), L (both low), Z (both released); then both wires are released.
        Returns (start, end): the fall of P and the last rise."""
        move, old, events = SHAKES[shake], LEVELS["Z"], []
        for k, s in enumerate(symbols + "Z"):
            for pin in (P, N):
                if LEVELS[s][pin] != old[pin]:
                    events.append((k * bit + (move(k, pin, self.rng) if k else 0), pin, LEVELS[s][pin]))
            old = LEVELS[s]
        at = max(now(), at or 0)
        self.fine = 0
        end = await self.play(at, events)
        self.fine = max(self.fine, end + 21 * US)               # the window in which an answer can start
        return at, end

    async def low(self, length, at=None, falls=(0, 0), rises=(0, 0)):
        """Both wires low for `length`, from rest: a restart or a short low. The shifts are those of P and N."""
        at = max(now(), at or 0)
        shift = -min(0, *falls)
        end = await self.play(at + shift, [(falls[P], P, 0), (falls[N], N, 0), (length + rises[P], P, None),
                                           (length + rises[N], N, None)])
        self.fine = max(self.fine, end + 21 * US)
        return at, end

    # ---- reading what the node sent
    def answer(self, t1, t2):
        """What the node drove first between t1 and t2, read as a frame (class Answer), or None."""
        tr = self.trace(t1, t2)
        on = next((t for t, p, n in tr if (p, n) != (None, None)), None)
        return None if on is None else Answer(tr, on, t2)


def show(state):
    return ", ".join(f"{name} {'released' if d is None else 'driven high' if d else 'driven low'}" for name, d in zip("PN", state))


class Answer:
    """bits: the levels of P in the middle of each bit (x: the wires were not opposite); start, end: ps; troubles: what is
    wrong with the times and the drivers, as (statement, what the text demands, what was seen)."""

    def __init__(self, tr, on, t2):
        self.troubles, self.bits = [], ""
        fall = next((t for t, p, n in tr if t >= on and p == 0), None)
        self.start = self.end = on
        if fall is None:
            self.troubles.append(("R4", "that an answer begins with the fall of P", f"the node drives a wire at {us(on)}, and P does not fall"))
            return
        self.start = t0 = fall
        if on < t0 - 15 * NS:
            self.troubles.append(("R3, section 13 (Question 6)", "that the drivers switch on within 15 ns of the start, the fall of P",
                                  f"the node drives a wire {(t0 - on) / NS:.0f} ns before the start"))

        def at(t):
            return [e for e in tr if e[0] <= t][-1][1:]
        odd = []
        for k in range(200):
            a, b = t0 + k * BIT + 15 * NS, t0 + (k + 1) * BIT - 15 * NS
            if b > t2:
                break
            mid = at(t0 + k * BIT + BIT // 2)
            for t, p, n in tr:
                if a < t < b:
                    off = (t - t0 + BIT // 2) % BIT - BIT // 2
                    odd.append((t, k, off))
            if mid == (None, None):
                break
            if mid in ((0, 1), (1, 0)):
                self.bits += str(mid[0])
            else:
                self.bits += "x"
                if None in mid:
                    self.troubles.append(("section 2, R5", "that the sender drives both wires, high or low, from the start of its frame "
                                          "to the end, and then releases both", f"in the middle of bit {k}: {show(mid)}"))
                else:
                    self.troubles.append(("R3", "that N is opposite to P in each steady part", f"in the middle of bit {k}: {show(mid)}"))
        self.end = t0 + len(self.bits) * BIT
        if odd:
            t, k, off = odd[0]
            self.troubles.insert(0, ("R3", "that each change is within 15 ns of a multiple of 150 ns after the start of the answer",
                                     f"{len(odd)} change(s) of the drivers farther away; the first at {us(t)}, at bit {k}: {off / NS:+.0f} ns"))
        again = next(((t, p, n) for t, p, n in tr if t >= self.end + BIT // 2 and (p, n) != (None, None)), None)
        if again:
            self.troubles.append(("R1", "that the node drives nothing after the end of its answer", f"at {us(again[0])}: {show(again[1:])}"))


# ---------------------------------------------------------------- the partner and the computer together
PAUSE = 500 * US                        # section 6: from the end of a request or restart to the next start, at least
LINK = 6 * US                           # one byte from the computer to the node is on its way for less than this
REPORT = 380 * US                       # R28: 300 us in the node, and up to 60 us (here 80) on the way to pc.got


class Broken(AssertionError):
    pass


def names(note, statement):
    """Whether this note names the statement as a broken one."""
    return any(s.startswith(statement) for s in note[1:].split("]")[0].split(", "))


class Feed(list):
    """The bytes that the computer still has to give; at[i] is the time (ps) at which byte i went on its way."""

    def __init__(self):
        super().__init__()
        self.at = []

    def pop(self, i=-1):
        self.at.append(now())
        return super().pop(i)


class Scene:
    """What the node has to remember, to answer and to report, exchange by exchange. Every call of new, copy, wrong, restart
    and short starts at the earliest time that the text allows, waits until the answer and the report have to be there,
    judges both, and goes on from what the node really did, so that one mistake is noted once."""

    enough = None                       # selftalk only: stop at the first note of this statement

    def __init__(self, side, pc, born, link, seed=1, log=None, most=8, wake=None):
        self.side, self.pc, self.link, self.log, self.most = side, pc, link, log, most
        self.partner, self.rng = Partner(side, seed, wake), random.Random(seed)
        self.feed = pc.out = Feed()
        self.given = []                 # every byte given or to be given; load i is given[9 * i:9 * i + 9]
        self.used = 0                   # so many loads are used
        self.free = born + PAUSE        # the next frame may start from here on
        self.judged = now()             # the wires are judged up to here
        self.known = self.said = None   # what the node remembers: the sequence bit of the last good request, its answer (bits)
        self.seq = 1                    # sequence bit of the last request; the first one after power-on has 0
        self.asked = None               # (tag, payload) of the last new request
        self.reports = 0                # so many bytes in pc.got are judged
        self.owed = []                  # reports that a sleeping computer has not taken: (bytes, end, statement, what)
        self.asleep, self.late = False, 0
        self.lows = self.before = ""    # the short lows since the last exchange, and those before it
        self.dipped = False             # whether a short low lies in the pause after the present frame
        self.early = None               # when the computer saw that a report byte was there before the end of its cause
        self.pace = 2_400 * NS          # one byte on the link between computer and node
        self.notes, self.turn, self.dead = [], seed, 0

    # ---- the notes
    def note(self, statement, what, demand, seen):
        self.notes.append(f"[{statement}] (noted at {us(now())}) {what}: the text demands {demand}; seen: {seen}")
        if self.log:
            self.log.warning(self.notes[-1])
        if len(self.notes) >= self.most:
            self.stop(f"stopped after {self.most} broken statements")
        if self.enough and names(self.notes[-1], self.enough):
            self.stop("the mistake was noticed")

    def tell(self, text):
        if self.log:
            self.log.info(text)

    def stop(self, why=""):
        if self.notes:
            raise Broken(f"{len(self.notes)} time(s) the node does not follow the text\n" + "\n".join(self.notes) + ("\n" + why if why else ""))

    # ---- the computer
    def give(self, data):
        """The computer gives these bytes at its pace; nine of them make a load."""
        self.given += list(data)
        self.feed += list(data)

    def load_time(self, i):
        """When the last byte of load i went on its way, or None."""
        return self.feed.at[9 * i + 8] if len(self.feed.at) > 9 * i + 8 else None

    async def fed(self, count=True):
        """Waits until the computer has given the oldest unused load (or the part of it that there is); then, with count,
        the next frame waits until this load counts. The bytes after it stay in the queue while the node holds a load."""
        goal = min(len(self.given), 9 * self.used + 9)
        seen, since = len(self.feed.at), max(now(), self.free - PAUSE + 43 * US)
        while len(self.feed.at) < goal:
            await Timer(5, "us")
            if len(self.feed.at) != seen:
                seen, since = len(self.feed.at), max(now(), since)
            if now() - since > 700 * US:
                self.note("section 9 (Question 8), R11", f"the node holds no load and {goal - seen} bytes of the next one still wait",
                          "that a node without a load takes waiting bytes within 500 us", f"no byte taken since {us(since)}")
                self.stop("the computer cannot give its loads")
        if count and goal:
            self.free = max(self.free, self.feed.at[goal - 1] + LINK + PAUSE)

    async def give_at(self, t, byte):
        """The computer gives one byte at the time t, not at its next look; all others must be on their way."""
        await self.partner.until(t - 60 * US)
        async with self.pc.lock:
            await self.partner.until(t - 15 * US)
            room = 4 - ((await self.link([0x03, 0, 0, 0, 0]))[4] >> 4 & 7)
            self.given.append(byte)
            if room and not self.feed:
                await self.partner.until(t)
                self.feed.at.append(now())
                await self.link([0x20, byte])
            else:
                self.feed.append(byte)

    async def look_at(self, t):
        """The computer asks the chip 1 us before the time t, the end of a cause, whether a byte of its report is there."""
        await self.partner.until(t - 65 * US)
        async with self.pc.lock:
            await self.partner.until(t - 5 * self.pace - US)
            n = (await self.link([0x03, 0, 0, 0, 0]))[4] & 7
            if n:
                self.early = now()
                self.pc.got += (await self.link([0x21] + [0] * n))[1:]

    # ---- the wires: judging
    def quiet(self, t1, t2, statement, what, demand):
        """The node drives nothing from t1 to t2."""
        bad = next(((t, p, n) for t, p, n in self.partner.trace(t1, t2) if (p, n) != (None, None)), None)
        if bad:
            self.note(statement, what, demand, f"the node drives at {us(bad[0])}: {show(bad[1:])}")
        return not bad

    def judge_reports(self, want, begin, end, limit, statement, what):
        """The reports since the last judgement are exactly `want`, and came between end and limit."""
        got, at = list(self.pc.got[self.reports:]), self.pc.got.at[self.reports:]
        self.reports = len(self.pc.got)
        if self.dipped and got != want:
            statement = f"R27, {statement}"
        elif got.count(0xB0) > want.count(0xB0) and self.before:
            statement, what = f"R27, {statement}", f"{what}, after {self.before}"
        early, self.early = self.early or next((int(t * US) for t in at if int(t * US) < end), None), None
        if len(got) < len(want) and got == want[:len(got)]:
            self.note(f"{statement}, R28", what, f"the report {hexs(want)}, complete at most 300 us after the end of its cause",
                      f"{hexs(got) or 'no byte'} until now, {(now() - end) / US:.0f} us after the end")
        elif got != want:
            self.note(statement, what, f"{'the report ' + hexs(want) if want else 'no report'}",
                      f"{hexs(got) or 'no byte'}" + (f", the first at {at[0]:.3f} us" if at else ""))
        elif early:
            self.note("section 9, R28", what, f"that no report byte leaves the node before the end of its cause at {us(end)}",
                      f"{hexs(got)}, a byte of it already at {us(early)} (the cause began at {us(begin)})")
        elif at and int(at[-1] * US) > limit:
            self.note("R28", what, "the last report byte at most 300 us after the end of its cause (380 us at the computer)",
                      f"it came {at[-1] - end / US:.1f} us after the end at {us(end)}")
        return got

    async def reported(self, want, begin, end, statement, what):
        """Judges the reports 400 us after the end of their cause, or later if the computer sleeps."""
        if self.asleep:
            self.owed.append((want, begin, end, statement, what))
            await self.partner.until(end + 45 * US)
            return want
        await self.partner.until(end + REPORT + 5 * US)
        if len(self.pc.got) - self.reports < len(want):
            await self.partner.until(end + PAUSE - 5 * US)
        return self.judge_reports(want, begin, end, end + REPORT, statement, what)

    def judge_answer(self, end, t2, wants, what, repeat):
        """The node sends one of the answers `wants` ({name: 13 bytes}, or {name: bits} for a repeat) after the request that
        ended at `end`. Returns (name or None, bits or None)."""
        got = self.partner.answer(end, t2)
        if got is None:
            self.note(("R27, " if self.dipped else "") + ("R14, R2" if repeat else "R11, R2" if "full" in wants else "R12, R2"), what,
                      f"a{'n' if 'empty' in wants else ''} {' or '.join(wants)} answer 10 to 20 us after the end of the request",
                      "the node drives nothing")
            return None, None
        after = got.start - end
        answer = f"the answer, {us(got.start)} to {us(got.end)}, to {what}"
        if not 10 * US <= after <= 20 * US:
            self.note("R2", answer, "that the answer starts 10 to 20 us after the end of the request", f"it starts {us(after)} after it")
        for statement, demand, seen in got.troubles[:2]:
            self.note(statement, answer, demand, seen)
        bits = {name: w if isinstance(w, str) else frame(w)[0] for name, w in wants.items()}
        name = next((name for name, b in bits.items() if b == got.bits), None)
        if name is None and "x" not in got.bits:
            self.explain(got.bits, wants, bits, answer, repeat)
        return name, got.bits

    def explain(self, bits, wants, want_bits, what, repeat):
        """Says which statement an answer with wrong bits breaks."""
        data, statement, trouble = unframe(bits)
        name = next(iter(wants))
        if repeat:
            k = next((k for k, (a, b) in enumerate(zip(bits, want_bits[name])) if a != b), min(len(bits), len(want_bits[name])))
            self.note("R14", what, f"the same answer as before, bit for bit\n   {want_bits[name]}",
                      f"another one from bit {k} on ({trouble or hexs(data)})\n   {bits}")
            return
        for w, b in ((w, b) for w in wants for b in wrong_stuffing(wants[w])):
            if b[2] == bits:
                self.note(b[0], what, f"the bits\n   {want_bits[w]}", f"{b[1]}\n   {bits}")
                return
        if trouble:
            self.note(statement, what, f"the bits\n   {want_bits[name]}", f"{trouble}\n   {bits}")
            return
        want = wants[name]
        full = {FULL: "full", EMPTY: "empty"}.get(data[0] & 0xFE)
        if full is None:
            say = "section 4, R10", f"the kind {want[0]:02X}", f"{data[0]:02X}"
        elif data[0] & 1 != want[0] & 1:
            say = "R10", f"the sequence bit {want[0] & 1} of its request", f"kind {data[0]:02X}"
        elif full not in wants:
            say = ("R11" if "full" in wants else "R12, R15"), f"the {name} answer {hexs(want)}", f"the {full} answer {hexs(data)}"
        elif data[4:12] != wants[full][4:12] or data[1] != wants[full][1]:
            say = ("R11" if full == "full" else "section 4, R12"), f"the tag and payload of {hexs(wants[full])}", hexs(data)
        elif data[2:4] != wants[full][2:4]:
            say = "R8", f"the header check {hexs(wants[full][2:4])}", hexs(data[2:4])
        else:
            say = "R9", f"the payload check {wants[full][12]:02X}", f"{data[12]:02X}"
        self.note(say[0], what, *say[1:])

    # ---- the exchanges
    async def start(self):
        """Waits for the earliest start of the next frame; until then nothing may have come from the node."""
        await self.partner.until(self.free)
        why = ("R27", f"after {self.lows}") if self.lows else ("R1", "in the pause before the next frame")
        self.quiet(self.judged, now(), *why, "that the node drives nothing")
        self.judged = now()
        extra = self.pc.got[self.reports:]
        if extra and not self.asleep:
            self.reports = len(self.pc.got)
            self.note("R27" if self.lows else "R13, R14", why[1], "no report", hexs(extra))
        self.lows, self.before, self.dipped = "", self.lows, False
        return now()

    async def dip(self, t, what):
        """A low of 5 us from the time t on, in the pause after a frame or restart: it has no effect (R27, Question 7)."""
        await self.partner.until(t)
        await self.short()
        self.dipped = True
        return f"{what}, then {self.lows}"

    def right_answers(self, seq, begin, end):
        """Section 9: what a new request from begin to end may get: {"full": bytes}, {"empty": bytes} or both."""
        t, i = self.load_time(self.used), 9 * self.used
        wants = {}
        if t is not None and t <= end:
            wants["full"] = body(FULL + seq, self.given[i], self.given[i + 1:i + 9])
        if t is None or t + LINK + PAUSE > begin:
            wants["empty"] = body(EMPTY + seq, 0, [0] * 8)
        return wants

    def wave(self, bit, shake):
        """The next pair of bit time and shake, one end of the range right after the other, unless the test names them."""
        self.turn += 1
        return bit or (149_700, 150_300)[self.turn % 2], shake or SHAKE_TURN[self.turn % len(SHAKE_TURN)]

    async def request(self, seq, tag, payload, what, bit=None, shake=None, late=None, dip=0):
        """A good request; what it has to bring follows from the exchanges before. Returns full, empty, same or None.
        late: a byte that the computer gives 0.1 us after the end of the request.
        dip (here, in wrong and in restart): both wires go low for 5 us so many ps after the end."""
        data, (bit, shake) = body(REQUEST + seq, tag, payload), self.wave(bit, shake)
        bits = frame(data)[0]
        if late is not None:
            cocotb.start_soon(self.give_at(max(self.free, now()) + len(bits) * bit + 100 * NS, late))
        begin, end = await self.partner.send(bits, await self.start(), bit, shake)
        repeat = self.known == seq
        what = f"{what} ({hexs(data)}, {us(begin)} to {us(end)}, bit time {bit / NS:g} ns)"
        self.quiet(self.judged, end, "R1", what, "that the node drives nothing before the end of the request")
        self.free = end + PAUSE
        if dip:
            what = await self.dip(end + dip, what)
        await self.partner.until(end + (45 * US if self.asleep else REPORT + 5 * US))
        wants = {"same": self.said} if repeat else self.right_answers(seq, begin, end)
        name, bits = self.judge_answer(end, now(), wants, what, repeat)
        self.judged = now()
        sent = unframe(bits)[0] if bits else []
        full = bool(sent) and sent[0] & 0xFE == FULL or not bits and "full" in wants
        want = [] if repeat else [0x61 if full else 0x60, tag, *payload]
        got = await self.reported(want, begin, end, "R14" if repeat else "R13", what)
        if self.notes and not bits and not self.pc.got and not self.asleep:
            self.dead += 1
            if self.dead == 2:
                self.stop("stopped: the node has given no answer to two good requests and no byte to the computer")
        self.tell(f"{what}, right: {' or '.join(wants)}, answered: {name}, reported: {hexs(got) or 'nothing'}")
        if not repeat and (bits or got[:1] in ([0x60], [0x61])):
            self.known, self.said = seq, bits or frame(next(iter(wants.values())))[0]
            if full:
                self.used += 1
        elif repeat and name is None and full and self.load_time(self.used):
            self.used += 1                                      # it took a load for a repeat, which is noted above
        return name

    async def new(self, tag=None, payload=None, seq=None, what="a new request", **wave):
        """The next new request as section 6.1 asks: the other sequence bit, 0 after power-on or a restart."""
        self.seq = 1 - self.seq if seq is None else seq
        self.asked = (self.rng.randrange(256) if tag is None else tag, payload or self.bytes())
        return await self.request(self.seq, *self.asked, f"{what} with bit {self.seq}", **wave)

    async def copy(self, tag=None, payload=None, what="a repeat", **wave):
        """The last request again: the same bits, or the same sequence bit with another tag and payload."""
        return await self.request(self.seq, self.asked[0] if tag is None else tag, payload or self.asked[1],
                                  f"{what} with bit {self.seq}", **wave)

    async def wrong(self, symbols, report, statement, what, bit=None, shake=None, look=False, dip=0):
        """A wrong frame, or none: no answer, and this report byte (None: no report)."""
        bit, shake = self.wave(bit, shake)
        if look:
            cocotb.start_soon(self.look_at(max(self.free, now()) + len(symbols) * bit))
        begin, end = await self.partner.send(symbols, await self.start(), bit, shake)
        what = f"{what} ({us(begin)} to {us(end)})"
        self.quiet(self.judged, end, "R1", what, "that the node drives nothing")
        self.free = end + PAUSE
        if dip:
            what = await self.dip(end + dip, what)
        got = await self.reported([report] if report else [], begin, end, statement, what)
        self.tell(f"{statement}: {what}, reported: {hexs(got) or 'nothing'}")
        self.quiet(end, now(), statement, what, "no answer")
        self.judged = now()

    async def restart(self, length=20 * US, falls=(0, 0), rises=(0, 0), look=False, dip=0):
        if look:
            cocotb.start_soon(self.look_at(max(self.free, now()) + length))
        begin, end = await self.partner.low(length, await self.start(), falls, rises)
        what = f"a restart, both wires low from {us(begin)} to {us(end)}"
        self.free = end + PAUSE
        if dip:
            what = await self.dip(end + dip, what)
        got = await self.reported([0xB0], begin, end, "R25", what)
        self.tell(f"{what}, reported: {hexs(got) or 'nothing'}")
        self.quiet(self.judged, now(), "R1", what, "that the node drives nothing")
        self.judged, self.seq = now(), 1
        if got == [0xB0]:
            self.known = self.said = None

    async def short(self, length=5 * US, falls=(0, 0), rises=(0, 0), rest=0):
        """Both wires low for 5 us or less, somewhere in the pause: nothing may follow. Then `rest` ps of rest."""
        begin, end = await self.partner.low(length, None, falls, rises)
        self.lows += f"{', ' if self.lows else ''}both wires low for {length / US:g} us at {us(begin)}"
        await self.partner.until(end + rest)
        self.free = max(self.free, end + rest)

    async def sleep(self):
        """The computer looks no more; one exchange may follow."""
        await self.pc.lock.acquire()
        self.asleep, self.late = True, now()

    async def wake(self):
        """The computer goes on. It takes the bytes late, so every later time counts that much later (section 9)."""
        self.pc.lock.release()
        self.asleep, woke = False, now()
        for want, begin, end, statement, what in self.owed:
            while len(self.pc.got) - self.reports < len(want) and now() < woke + REPORT:
                await Timer(5, "us")
            self.judge_reports(want, begin, end, woke + REPORT, f"R28, {statement}",
                               f"{what}; the computer took no byte from {us(self.late)} to {us(woke)}")
        self.owed.clear()
        self.free = max(self.free, woke + PAUSE)

    def bytes(self, n=8):
        """Random bytes; often such with long rows of equal bits."""
        r = self.rng
        some = r.choice(([0x00, 0xFF], [0x7F, 0x80, 0xFE, 0x01], [0x00], list(range(256)), list(range(256)), list(range(256))))
        return [r.choice(some) for _ in range(n)]

    async def finish(self):
        """The end of a test: nothing may be left over; then everything that was noted is raised."""
        self.quiet(self.judged, now(), "R1", "after the last exchange", "that the node drives nothing")
        if self.pc.got[self.reports:]:
            self.note("R13, R14", "after the last exchange", "no further report", hexs(self.pc.got[self.reports:]))
        self.partner.task.cancel()
        self.stop()

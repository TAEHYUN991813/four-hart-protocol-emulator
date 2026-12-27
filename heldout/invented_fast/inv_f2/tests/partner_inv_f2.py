# Lamplight(inv_f2) 상대 장치 모형: DOWN 으로 틀을 보내고 UP 의 답과 컴퓨터가 받은 보고를 본문 문장 R1 ~ R28 로 판정
"""The partner of Lamplight, on drive(pin, level or None), line(pin), level(pin) and other(pin) of its side of the wires.

  watch = Watch(bench)                       records UP and looks who drives the two wires, until the test ends
  p = Partner(bench, pc, watch)              the node's program has run for 50 us
  await p.setup(own, group, mask)            the computer sends SETUP
  p.load(d1, d2, d3, d4)                     the computer sends LOAD
  await p.send(frame(address, kind, data))   one frame; judges the answer if one is due
  await p.send(bits, fault=1)                a wrong frame (1 to 4), or bits without a start word (None)
  await p.play(changes, fault=1)             the same for a waveform that is no row of bits
  async with p.slow_computer(): ...          the computer stands still
  await p.lost()                             waits for the LOST that is due
  await p.finish()                           everything that is due has come, and nothing else

What is due is worked out from the changes on DOWN alone, with the rules of the text. Everything else is judged all the
time: a change of UP, a byte of the computer, a driver. Broken names the statement (R1, R2, ...) that the node broke."""
import contextlib
import random
from types import SimpleNamespace

import cocotb
from cocotb.triggers import ReadOnly, Timer
from cocotb.utils import get_sim_time

DOWN, UP = 0, 1                             # P0 and P1: the pins in the order in which the text names the wires
NS, US = 1_000, 1_000_000                   # every time here is a whole number of picoseconds
BIT = 130 * NS
DATA, LIFE, ANSWER, EMPTY = 0x11, 0x22, 0x33, 0x44
NAMES = {DATA: "DATA", LIFE: "LIFE", ANSWER: "ANSWER", EMPTY: "EMPTY"}
START = 0xD8
SETUP, LOAD, GOT, WRONG, LOST = 0xC1, 0xC2, 0xD1, 0xD2, 0xD3
RULE = {1: "R14", 2: "R15", 3: "R16", 4: "R17"}
BENCH = 60 * US                             # a byte needs up to 60 us from the program to pc.got (BENCH.md)
CLOCK = 20 * NS                             # one clock of the chip, granted at both ends of the time of an answer
NORMAL = (BIT, "none")
STYLES = [(bit, how) for how in ("late", "early", "wide", "narrow", "swing", "random") for bit in (129_740, 130_260)]


class Broken(AssertionError):
    """The node broke a statement of the text."""


def now():
    return round(get_sim_time("ps"))


def hexa(data):
    return " ".join(f"{b:02X}" for b in data)


# ---- frames

def header_check(address, kind):
    c = 0x7FF
    for byte in (address, kind):
        for i in range(7, -1, -1):
            x = (byte >> i & 1) ^ (c >> 10)
            c = c << 1 & 0x7FF
            if x:
                c ^= 0x595
    return c


def payload_check(data):
    return sum(data) % 255


def bits_of(*data):
    """Bytes as bits in the order on the wire."""
    return [b >> i & 1 for b in data for i in range(8)]


def bytes_of(bits):
    return [sum(b << i for i, b in enumerate(bits[k:k + 8])) for k in range(0, len(bits), 8)]


def frame(address, kind, data=(0, 0, 0, 0), start=START, head=0, pay=0):
    """The 96 bits of a frame. head and pay are XORed onto the right checks: 0 leaves them right."""
    h = header_check(address, kind) ^ head
    return bits_of(0xAA, 0xAA, start, address, kind, h & 0xFF, h >> 8, *data, payload_check(data) ^ pay)


def wave(bits, style=NORMAL, rng=random):
    """The changes (ps, level) of bits that start and end at rest. Time 0 is the first change, the middle of bit 0."""
    bit, how = style
    off = {"none": lambda k, middle: 0,                         # how far each change is off its time
           "late": lambda k, middle: 5 * NS,
           "early": lambda k, middle: -5 * NS,
           "wide": lambda k, middle: 5 * NS if middle else -5 * NS,
           "narrow": lambda k, middle: -5 * NS if middle else 5 * NS,
           "swing": lambda k, middle: 5 * NS if k & 1 else -5 * NS,
           "random": lambda k, middle: rng.choice((-5 * NS, 5 * NS))}[how]
    out, level = [], 1
    for k, b in enumerate(bits):
        for t, new, middle in ((k * bit - bit // 2, 1 - b, False), (k * bit, b, True)):
            if new != level:
                out.append((t + (off(k, middle) if t else 0), new))
                level = new
    if not level:
        out.append((len(bits) * bit - bit // 2 + off(len(bits), False), 1))
    return out


def verdict(changes):
    """What the text makes of these changes on DOWN: (fault, end, the nine bytes after the start word).
    fault is 0 for a right frame, 1 to 4 as in section 9, None for bits without a start word."""
    def level(t):
        return next((lv for at, lv in reversed(changes) if at <= t), 1)

    bits, last, start = [0], 0, None
    while start is None or len(bits) < start + 72:
        middle = next((t for t, _ in changes if last + 97_500 < t <= last + 165 * NS), None)
        if middle is None:
            return None if start is None else 1, last + 165 * NS, bytes_of(bits[start or len(bits):])
        last = middle
        bits.append(level(last))
        if start is None and bits[-8:] == bits_of(START):
            start = len(bits)
    after = bytes_of(bits[start:])
    looks = [last + 100 * NS] + [t for t, _ in changes if last + 100 * NS < t <= last + 1000 * NS]
    low = next((t for t in looks if not level(t)), None)
    if low is not None:
        return 1, low, after
    address, kind, low_byte, high_byte, *data, pay = after
    fault = (2 if low_byte | high_byte << 8 != header_check(address, kind) else
             3 if pay != payload_check(data) else 4 if kind not in (DATA, LIFE) else 0)
    return fault, last + 65 * NS, after


def read_answer(changes):
    """(kind, data) of a frame of the node, from its changes (ps, level) until 12430 ns after the first one."""
    t0 = changes[0][0]

    def level(t):
        return next((lv for at, lv in reversed(changes) if at - t0 <= t), 1)

    if level(12_430 * NS) != 1:
        raise Broken("R3: UP is low 12430 ns after the first change of the answer")
    halves = [(level(k * BIT - BIT // 4), level(k * BIT + BIT // 4)) for k in range(96)]
    for k, (first, second) in enumerate(halves):
        if {first, second} != {0, 1}:
            raise Broken(f"R2, R3: bit {k} of the answer has no change in its middle, {k * 130} ns after the first change; "
                         f"the bits before it are {hexa(bytes_of([b for _, b in halves[:k]]))}")
    bits = [second for _, second in halves]
    run0, run1, start, address, kind, low, high, *data, pay = got = bytes_of(bits)
    for wrong, what in (((run0, run1) != (0xAA, 0xAA), "its run is not 0 1 0 1 ... 0 1"),
                        (start != START, "its start word is not D8"),
                        (address != 0, "its address is not 00"),
                        (kind not in (LIFE, ANSWER, EMPTY), "its kind is not 22, 33 or 44"),
                        (low | high << 8 != header_check(address, kind),
                         f"its header check is not {header_check(address, kind):03X}"),
                        (pay != payload_check(data), f"its payload check is not {payload_check(data):02X}")):
        if wrong:
            raise Broken(f"R2: the answer has the bytes {hexa(got)}: {what}")
    right = wave(bits)
    for (t, _), (want, _) in zip(changes, right):
        if abs(t - t0 - want) > 15 * NS:
            raise Broken(f"R3: UP changes {(t - t0) / NS:g} ns after the first change of the answer; "
                         f"the change that is due there has its time at {want / NS:g} ns")
    if len(changes) != len(right):
        raise Broken(f"R3: UP changes {len(changes)} times in the answer {hexa(got)}, {len(right)} changes are right")
    return kind, data


# ---- the wires

class Watch:
    """Records the changes of UP and looks who drives the two wires, from the moment it is made until the test ends."""

    def __init__(self, bench, also=(), after=None):
        """also: handles that change with the node's drivers; the drivers are looked at every microsecond as well.
        after: a trigger to wait for first (the end of the reset)."""
        self.bench, self.after = bench, after
        self.changes = []                   # of UP, not judged yet: (ps, level)
        self.trouble = None                 # the first thing that was wrong with a driver
        self.running = self.driven = False  # the program has run for 50 us; UP has been driven
        for job in (self._up(), self._drivers(None), *(self._drivers(handle) for handle in also)):
            cocotb.start_soon(job)

    def _level(self, pin):
        try:
            return self.bench.level(pin)
        except ValueError:
            return None                     # x: both sides drive the wire

    def _bad(self, text):
        self.trouble = self.trouble or f"{text} (at {now() / US:.2f} us of the simulation)"

    async def _up(self):
        if self.after is not None:
            await self.after
        await ReadOnly()
        level = 1
        while True:
            new = self._level(UP)
            if new != level:                # a change back in no time is none
                level = new
                self.changes.append((now(), new))
            await self.bench.line(UP).value_change
            await ReadOnly()

    async def _drivers(self, handle):
        if self.after is not None:
            await self.after
        while True:
            await ReadOnly()
            down, up = self.bench.other(DOWN), self.bench.other(UP)
            if down is not None:
                self._bad(f"section 2: the node drives DOWN ({down}), which only the partner drives")
            if up is not None:
                self.driven = True
            elif self.running:              # until 50 us after the start of its program the node may release UP
                self._bad("section 2, R1: the node releases UP, which it always has to drive" if self.driven else
                          "section 2, R1: the node's program runs and does not drive UP")
            await (Timer(1, "us") if handle is None else handle.value_change)


# ---- the partner

class Partner:
    def __init__(self, bench, pc, watch, seed=0):
        self.bench, self.pc, self.watch, self.rng = bench, pc, watch, random.Random(seed)
        watch.running = True
        bench.drive(DOWN, 1)
        self.born = now()
        # the computer's bytes
        self.given, self.gone = 0, []       # how many it got to send, and when it sent each of them
        self.transfer = 10 * US             # how long one byte takes into the queue of the chip; setup() measures it
        self.loads = []                     # LOADs not used yet: (data, number of its first byte)
        # the reports
        self.read = self.part = 0           # bytes of pc.got judged, and how many of them belong to the report due[0]
        self.due = []                       # GOT and WRONG that have to come
        self.since = None                   # the watch of the node: (earliest, latest time of its start), None: it rests
        self.extra = 0                      # how much later LOST may come because of a slow computer
        self.lost_rule, self.losts, self.lost_at = "R22", 0, None
        self.held = None                    # since when the computer stands still
        # the last frame
        self.turn = seed                    # of the styles
        self.start = self.end = self.born
        self.free = None                    # from when on the next frame may start
        self.what, self.still, self.mute = None, "R1", "R28, section 10"    # and what UP and the reports break when they come
        self.carry = []                     # statements about what came before the next right frame
        cocotb.start_soon(self._sent())

    # -- the computer

    async def _sent(self):
        while True:
            while len(self.gone) < self.given - len(self.pc.out):
                self.gone.append(now())
            await Timer(500, "ns")

    def give(self, *data):
        """Bytes for the computer to send."""
        self.pc.out += data
        self.given += len(data)

    async def sent(self, n, what):
        """Waits until the computer has sent its byte number n. The node must not hold a whole LOAD, or it need not take it."""
        quiet = now()
        while len(self.gone) <= n:
            if now() - max([quiet, self.end, *self.gone[-1:]]) > 1000 * US + BENCH:
                raise Broken(f"{what}: the node has left the computer's bytes in the queue for 1000 us")
            self.look()
            await Timer(500, "ns")

    async def setup(self, own, group, mask, pause=0):
        """SETUP; with a pause (ps) before its last byte."""
        self.own, self.group, self.mask = own, group, mask
        self.look()
        self.give(SETUP, own, group)
        if pause:
            await self.sent(self.given - 1, "SETUP")
            await self.until(now() + pause)
        self.give(mask)
        await self.sent(self.given - 1, "SETUP")
        async with self.pc.lock:            # free when the byte is in the queue
            self.transfer = now() - self.gone[-1] + US
        self.since = self.gone[-1] - US, now()
        self.free = now() + 400 * US
        self.zero = now()                   # time 0 of the examples

    def load(self, *data, only=5):
        """LOAD, or only its first bytes; give() adds the rest."""
        self.loads.append((list(data), self.given))
        self.give(*[LOAD, *data][:only])

    async def load_ready(self):
        """The time from which the next LOAD is ready: 200 us after its last byte came into the queue."""
        last = self.loads[0][1] + 4
        await self.sent(last, "section 10, R6, R26")
        return self.gone[last] + self.transfer + 200 * US

    @contextlib.asynccontextmanager
    async def slow_computer(self):
        """The computer takes and gives nothing until the end of the block."""
        async with self.pc.lock:
            self.held = now()
            yield
            waits_from = self.due[0].cause if self.due else self.since[0] + 2400 * US if self.since else now()
            late = max(0, now() - waits_from)                   # D of section 10
            self.free += late
            self.extra += late
            for d in self.due:
                d.latest += late
            self.held = None

    # -- the judgement that goes on all the time

    def look(self, answering=False):
        """Judges the drivers, UP (unless an answer is due) and the bytes of the computer until now."""
        if self.watch.trouble:
            raise Broken(self.watch.trouble)
        if self.watch.changes and not answering:
            t = self.watch.changes[0][0]
            when = f"{(t - self.end) / US:.3f} us after the end of {self.what}" if self.what else "before the first frame"
            raise Broken(f"{self.still}: UP changes {when}, where it has to stay high")
        got = self.pc.got
        while self.read < len(got):
            b, t = got[self.read], round(got.at[self.read] * US)
            seen = hexa(got[self.read - self.part:])
            if b == LOST and not self.part:
                self._lost(t)
            elif not self.due:
                raise Broken(f"{self.mute}: the computer got {seen} after {self.what or 'SETUP'}, and nothing is due")
            else:
                d = self.due[0]
                if b != d.data[self.part]:
                    raise Broken(f"{d.rule}: {d.what} has to give the report {hexa(d.data)}, the computer got {seen}")
                if t < d.cause:
                    raise Broken(f"R20: byte {self.part} of the report {hexa(d.data)} came before the end of {d.what}")
                if t > d.latest:
                    raise Broken(f"R20: byte {self.part} of the report {hexa(d.data)} came {(t - d.cause) / US:.0f} us after "
                                 f"the end of {d.what}; 320 us are allowed, and 60 us for the way to the computer")
                self.part += 1
                if self.part == len(d.data):
                    self.due.pop(0)
                    self.part = 0
            self.read += 1
        if self.held is None:
            if self.due and now() > self.due[0].latest:
                d = self.due[0]
                raise Broken(f"{d.rule}, R20: {d.what} has to give the report {hexa(d.data)} within 320 us, "
                             f"the computer got {hexa(d.data[:self.part]) or 'nothing'}")
            if self.since and now() > self.since[1] + 2800 * US + BENCH + self.extra:
                raise Broken(f"{self.lost_rule}: no LOST until 2800 us after {self._start_of_watch()}")

    def _start_of_watch(self):
        return "the last byte of SETUP" if self.lost_rule.startswith("R22") else "the end of the last right frame"

    def _lost(self, t):
        if self.since is None:
            raise Broken("R21, R24: LOST came again, without a right frame since the last LOST" if self.losts else
                         "section 10: LOST came before SETUP was complete")
        after = f"{(t - self.since[1]) / US:.0f} us after {self._start_of_watch()}"
        if t < self.since[0] + 2400 * US:
            raise Broken(f"R23, {self.lost_rule}: LOST came {after}, 2400 us is the earliest")
        if t > self.since[1] + 2800 * US + BENCH + self.extra:
            raise Broken(f"{self.lost_rule}: LOST came {after}; 2800 us is the latest, and 60 us for the way to the computer")
        if self.due and self.due[0].cause < self.since[0] + 2400 * US:
            raise Broken(f"R28: LOST came before the report {hexa(self.due[0].data)} of a frame that ended earlier")
        self.since, self.lost_at, self.carry = None, t, ["R25"]
        self.losts += 1

    async def until(self, t):
        while now() < t:
            self.look()
            await Timer(min(t - now(), 5 * US), "ps")
        self.look()

    async def rest(self):
        """Until all that the last frame causes has to be there, just before the next frame may start."""
        await self.until(self.free - 15 * US)

    async def lost(self):
        """Waits for the LOST that is due."""
        n = self.losts
        if self.since is None:
            raise RuntimeError("wrong test: no LOST is due")
        while self.losts == n:
            self.look()
            await Timer(5, "us")

    async def finish(self):
        await self.rest()
        if self.due or self.part:
            raise RuntimeError("wrong test: a report is still due")

    # -- frames

    async def send(self, bits, fault=0, style=None, **more):
        """One frame, or any row of bits. Without a style, the next of STYLES: the ends of the bit time, changes 5 ns off."""
        if style is None:
            style = STYLES[self.turn % len(STYLES)]
            self.turn += 1
        return await self.play(wave(bits, style, self.rng), fault, style=style, **more)

    async def play(self, changes, fault=0, at=None, end=None, what=None, rule=None, style=None):
        """Changes on DOWN, and the answer if one is due. at: time of the first change, or end: time of the end of the
        frame; without them the earliest that the text allows, for DATA to the own address also not before a complete LOAD is
        ready. fault: what the test expects, checked with verdict()."""
        found, stop, after = verdict(changes)
        if found != fault:
            raise RuntimeError(f"wrong test: this is a frame with fault {found}, not {fault}")
        address, kind, *_ = [*after, None, None]
        own = fault == 0 and address == self.own
        taken = own or fault == 0 and (address == 0xFF or address & self.mask == self.group & self.mask)
        if self.held is None:
            await self.rest()
        elif self.due:
            raise RuntimeError("wrong test: the next frame comes too early for a computer that is late")
        t0 = (at if at is not None else end - stop if end is not None else
              max(self.free, now()) + self.rng.randrange(20 * NS))        # any phase of the clock of the chip
        if own and kind == DATA and self.loads and self.loads[0][1] + 4 < self.given:
            t0 = max(t0, await self.load_ready())
        if t0 < self.free or t0 < now():
            raise RuntimeError("wrong test: this frame starts too early")
        await self.until(t0)

        # the frame
        for t, level in changes:
            if t0 + t > now():
                await Timer(t0 + t - now(), "ps")
            self.bench.drive(DOWN, level)
        self.start, self.end = t0, t0 + stop
        self.free = max(self.end, now()) + 400 * US
        self.what = what or self._name(fault, after)
        if style not in (None, NORMAL):
            self.what += f" [bit time {style[0] / NS} ns, changes 5 ns off: {style[1]}]"
        done = SimpleNamespace(start=t0, end=self.end, changes=changes, answer=None)

        # what is due now
        if fault != 0:
            self.carry = self.carry + ["R19"]
            self.lost_rule = self.lost_rule.split(", R24")[0] + ", R24"
        if fault is None:
            self.still = self.mute = "R19, section 9 (no start word: no answer and no report)"
        elif fault:
            rule = rule or RULE[fault]
            self._report([WRONG, fault], rule)
            self.still, self.mute = f"R19, {rule}", f"{rule}, R18, R19 (one WRONG and nothing else)"
        else:
            if self.since and self.end >= self.since[0] + 2400 * US:
                raise RuntimeError("wrong test: a right frame ends where LOST may come")
            more = ([rule] if rule else []) + (["R5"] if style not in (None, NORMAL) else []) + sorted(set(self.carry))
            self.lost_rule = "R25, R21" if "R25" in self.carry else "R21"
            self.since, self.extra, self.carry = (self.end, self.end), 0, []
            if taken and kind == DATA:
                self._report([GOT, address, *after[4:8]], ", ".join(["R9"] + more))
            self.still = "R1" if own else "R10" if taken else "R13"
            self.mute = "R13" if not taken else "R9 (one GOT)" if kind == DATA else "R8" if own else "R10, section 6"
            if own:
                await self._answer(done, kind, more)
        return done

    def _name(self, fault, after):
        if fault is None:
            return "bits without a start word"
        if fault == 1:
            return f"a frame of a wrong length ({hexa(after[:9]) or 'nothing'} after the start word)"
        address, kind, *_ = after
        name = f"{NAMES.get(kind, f'kind {kind:02X}')} to {address:02X} with {hexa(after[4:8])}"
        return name if fault == 0 else f"a frame with fault {fault}: {hexa(after)} after the start word"

    def _report(self, data, rule):
        self.due.append(SimpleNamespace(data=data, rule=rule, what=self.what, cause=self.end,
                                        latest=self.end + 320 * US + BENCH))

    async def _answer(self, done, asked, more):
        """Waits for the answer to the right frame that has just ended, and judges it."""
        waiting = self.loads and self.gone[self.loads[0][1] + 4:self.loads[0][1] + 5]    # when its last byte was sent
        ready = waiting and waiting[0] + self.transfer <= done.start - 200 * US
        rule = ", ".join(["R8" if asked == LIFE else "R6" if ready else "R7"] + more)
        while not self.watch.changes:
            self.look(answering=True)
            if now() > self.end + 50 * US + CLOCK:
                raise Broken(f"{rule}, R4: UP has not changed until 50 us after the end of {self.what}")
            await Timer(1, "us")
        t0 = self.watch.changes[0][0]
        if not 10 * US - CLOCK <= t0 - self.end <= 50 * US + CLOCK:
            raise Broken(f"R4: UP changes {(t0 - self.end) / US:.3f} us after the end of {self.what}; "
                         "the answer has to start 10 to 50 us after it")
        await Timer(t0 + 12_431 * NS - now(), "ps")
        mine = [c for c in self.watch.changes if c[0] <= t0 + 12_430 * NS]
        del self.watch.changes[:len(mine)]
        kind, data = read_answer(mine)
        done.answer = SimpleNamespace(start=t0, kind=kind, data=data, changes=[(t - t0, level) for t, level in mine])
        told = f"{self.what} got {NAMES[kind]} with {hexa(data)}"
        if (kind == LIFE) != (asked == LIFE):
            raise Broken(f"{rule}: {told}")
        if kind == ANSWER:
            load = self.loads[0][0] if self.loads else None
            if load is None or not self.gone[self.loads[0][1] + 4:] or self.gone[self.loads[0][1] + 4] > t0:
                raise Broken(f"R7, R27, R26: {told}, but no LOAD is complete that was not used")
            if data != load:
                raise Broken(f"R6, R26: {told}; the next LOAD is {hexa(load)}")
            self.loads.pop(0)
        elif any(data):
            raise Broken(f"{rule}, section 5: {told}; its data have to be 00")
        elif kind == EMPTY and ready:
            raise Broken(f"{rule}, R26, R27: {told}, but the LOAD {hexa(self.loads[0][0])} was ready")
        self.still = f"R1, {rule.split(',')[0]} (one answer)"

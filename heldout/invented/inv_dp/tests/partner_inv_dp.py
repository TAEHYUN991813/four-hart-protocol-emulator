# inv_dp 상대 장치 모형: 맞는 프레임과 틀린 프레임을 보내고, 노드의 선 동작과 보고를 글의 문장 번호로 판정
"""The partner of inv_dp, and the judge of the node.

Partner   the two wires: plays frames, right and wrong ones, and checks everything the node does on A and B
Desk      the computer: gives commands, follows them as the text wants the node to do it, checks every report
Talk      both together: whole exchanges

Every complaint is an AssertionError that begins with the statement that was broken ("R5: ..."); what section 8 does not
number is named by its section ("section 1: ..."). Inside, all times are whole ns; arguments and messages have us."""
import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

US = 1000
BIT = 26 * US                                                    # the node's bit time
WRITE, ASK, ACK, DATA, NONE = 1, 2, 3, 4, 5
NAME = {WRITE: "WRITE", ASK: "ASK", ACK: "ACK", DATA: "DATA", NONE: "NONE"}
PAIR = {"1": (1, 0), "0": (0, 1), "-": (0, 0), "+": (1, 1)}      # level: (A, B); "+" is both high, as when released
SIGN = {pair: sign for sign, pair in PAIR.items()}

EARLY = 3 * US          # section 4: the node computes E and the causes of its reports with T = M / 7, up to 3 us early
LATE = 365 * US         # 300 us of the text, up to 60 us until the computer looks (BENCH.md), 5 us for rounding
TAKE = 100 * US         # section 7: a command is taken within this time; only then the bytes behind it are first in line


def now():
    return round(get_sim_time("ns"))


async def until(t):
    if t > now():
        await Timer(t - now(), "ns")


def need(ok, text):
    if not ok:
        raise AssertionError(text)


def us(ns):
    return f"{ns / US:.2f} us"


def hexa(data):
    return " ".join(f"{b:02X}" for b in data)


# ---------------------------------------------------------------------------------------------------------- characters
def check_value(head, payload):
    """Section 3: the 12 bits of the header, bit 0 first, then the 8 bits of each payload byte, bit 0 first."""
    r = 0
    for value, bits in [(head, 12)] + [(b, 8) for b in payload]:
        for i in range(bits):
            f = (r >> 11 ^ value >> i) & 1
            r = (r << 1 & 0xFFF) ^ (0xE09 if f else 0)
    return r


class Char:
    """One character: what it is (H header, U urgent byte, P payload byte, C check), its value and its 14 levels."""

    def __init__(self, what, value, bits=None):
        word = format(value | 0xF00 if what == "U" else value, "012b")
        self.what, self.value = what, value
        self.bits = bits or "0" + (word if what == "H" else word[::-1]) + "1"

    def spoil(self, at, level):
        """The same character with another level in bit `at`: 0 the start bit, 1 to 12 the data bits, 13 the stop bit."""
        return Char(self.what, self.value, self.bits[:at] + level + self.bits[at + 1:])


def characters(kind, payload=(), urgent=None, n=None, check=None):
    """The characters of a frame. urgent = {k: byte}: the urgent byte stands right before payload byte k, k from 0."""
    head, urgent = kind << 7 | (len(payload) if n is None else n), urgent or {}
    chars = [Char("H", head)]
    for k, byte in enumerate(payload):
        chars += [Char("U", urgent[k])] if k in urgent else []
        chars.append(Char("P", byte))
    return chars + [Char("C", check_value(head, payload) if check is None else check)]


def as_text(chars):
    """A frame in the way in which section 9 writes it."""
    return ["--", "1", "01010101"] + [f"{c.bits[0]} {c.bits[1:13]} {c.bits[13]}" for c in chars]


# -------------------------------------------------------------------------------------------- one frame of the partner
class Wave:
    """The changes of one frame, in ns from the start of its low gap.

    T       bit time in us                              gap     length of the low gap in T
    mark    error of edge 0 in us                       edges   errors in us of the edges 1 to 7 and of the header's start edge
    inner   error in us of the changes inside characters: a number, or a function of the bit (1 to 13) that the change begins
    space   distances of the start edges in T, taken in turn, again and again
    skew    B moves so many ns after A (below 0: before A)
    For wrong frames: low, high  length of the low gap and of the mark in us;  steps  the 8 distances in us from edge 0 to
    the header's start edge."""

    def __init__(self, chars, T=26.0, gap=2.0, mark=0.0, edges=(0,) * 8, inner=0.0, space=(14,), skew=0, low=None, high=None,
                 steps=None):
        t = self.T = round(T * US)
        self.chars, self.t0 = chars, 0
        error = inner if callable(inner) else lambda k: inner
        plan = [(0, 0, "-")]                                     # (time, time without its error, level)
        rise = self.up = round(gap * t) if low is None else round(low * US)      # up: the end of the low gap
        plan.append((rise, rise, "1"))
        self.e0 = rise + t + round(mark * US) if high is None else rise + round(high * US)
        plan.append((self.e0, self.e0, "0"))
        at = self.e0
        self.edge = [at]                                         # edges 0 to 7, then the header's start edge
        for k in range(1, 9):
            at = at + round(steps[k - 1] * US) if steps else self.e0 + k * t + round(edges[k - 1] * US)
            self.edge.append(at)
            if k < 8:
                plan.append((at, at if steps else self.e0 + k * t, "1" if k % 2 else "0"))
        self.starts, s = [], at
        for i, char in enumerate(chars):
            self.starts.append(s)
            level = char.bits[0]
            plan.append((s, s if i or steps else self.e0 + 8 * t, "0" if level in "+1" else level))
            if level in "+1":                                    # A must fall first, or there is no start edge at all
                plan.append((s + t // 4, s + t // 4, level))
            for k in range(1, 14):
                if char.bits[k] != level:
                    level = char.bits[k]
                    plan.append((s + k * t + round(error(k) * US), s + k * t, level))
            if level != "1":
                plan.append((s + 14 * t, s + 14 * t, "1"))
            s += round(space[i % len(space)] * t)
        self.E = self.starts[-1] + 14 * t if chars else at
        seen = self.starts[-1] + 2 * (self.edge[7] - self.e0) if chars else at      # E for a receiver, which takes T = M / 7
        self.E_last = max(self.E, seen)
        self.last = plan[-1][0]                                  # the last change
        self.end = self.E                                        # where a low gap that follows at once begins
        self.events = []
        for time, ideal, level in plan:
            b = time + skew if abs(time + skew - ideal) <= US else time - skew
            self.events += [(time, 0, PAIR[level][0]), (b, 1, PAIR[level][1])]
        self.events.sort(key=lambda e: e[0])

    def at(self, i, bits):
        """ns in the wave: so many bit times after the start edge of character i (-1: the last one)."""
        return self.starts[i] + round(bits * self.T)

    def cut(self, at):
        """Nothing of the frame comes after `at`, where the next low gap begins."""
        self.events = [e for e in self.events if e[0] < at]
        self.end = at
        return self


def around_the_looks(T, late):
    """Arguments of a Wave in which every change inside a character comes almost 0.3 T too late, or too early. The node looks 0.3 T to
    0.7 T into each bit and does not see it. Left for the node: 0.3 us, and an M that it measures 0.5 us wrong (2 us of the 3 us in
    section 4 are the partner's, 1 us at E is the node's)."""
    return dict(T=T, inner=lambda k: (1 if late else -1) * (0.3 * T - 0.3 - 0.5 / 7 * k))


# ------------------------------------------------------------------------------------------------- one frame of the node
class NodeFrame:
    """What the partner read: kind, n, payload, chars (Char), starts (ns of the start edges), E, released, begun."""


class Partner:
    def __init__(self, side, pins=(0, 1)):
        self.side, self.pins = side, pins
        self.moves = ([], [])                                    # (ns, level) of every change of A and of B
        self.log = [(now(), False, False)]                       # (ns, the node drives A, it drives B), one entry a change
        self.judged = now()                                      # so far the node's driving has been judged
        self.follow = None                                       # the next low gap begins at this time, inside the frame
        self.put("1")                                            # at rest
        self.free = now() + 200 * US                             # the next low gap may begin
        self.tasks = [cocotb.start_soon(t) for t in (self._moves(0), self._moves(1), self._watch())]

    def close(self):
        for t in self.tasks:
            t.cancel()

    def put(self, level):
        """Drives both wires, or releases both (None)."""
        for pin, value in zip(self.pins, PAIR[level] if level else (None, None)):
            self.side.drive(pin, value)

    def drives(self):
        return tuple(self.side.other(p) is not None for p in self.pins)

    async def _moves(self, which):
        pin = self.pins[which]
        while True:
            await self.side.line(pin).value_change
            try:
                level = self.side.level(pin)
            except ValueError:                                   # both sides drive, one high and one low (tb_wires.v)
                level = None
            self.moves[which].append((now(), level))

    async def _watch(self):
        while True:
            on = self.drives()
            if on[0] != on[1]:                                   # in the middle of a change: 100 ns are allowed
                await Timer(101, "ns")
                on = self.drives()
            if on != self.log[-1][1:]:
                self.log.append((now(), *on))
            await Timer(1, "us")

    # ---- the node must be silent
    def quiet(self, rule, to=None, E=None):
        """The node has driven no wire since the last look, until the time `to`."""
        to = now() if to is None else to
        for k, (t, a, b) in enumerate(self.log):
            end = self.log[k + 1][0] if k + 1 < len(self.log) else now() + 1
            if (a or b) and t <= to and end > self.judged:
                raise AssertionError(f"{rule}: the node drives {'A and B' if a and b else 'A' if a else 'B'} at {us(t)}, " + (
                    f"{us(t - E)} after E" if E is not None else "it must release both wires"))
        self.judged = to

    # ---- sending
    async def begin(self, wave, wait=0.0):
        """Waits until the low gap of the wave may begin, and wait us longer. After a frame that was cut it begins at once."""
        if self.follow is not None:
            wave.t0, self.follow = self.follow, None
        else:
            await until(self.free + round(wait * US))
            wave.t0 = now() + 200

    async def play(self, wave, look=lambda: None):
        """Sends the wave. At every change it looks at the node's wires and calls look(), so that a mistake ends the test at once."""
        for t, which, level in wave.events:
            await until(wave.t0 + t)
            self.quiet("R1")
            look()
            self.side.drive(self.pins[which], level)
        self.quiet("R1")

    async def silence(self, wave, rule, broken=False, hold=40.0, again=1000.0):
        """After a frame that the node must not answer: releases the wires hold us (26 to 100) after E, sees that no answer
        comes, and drives level 1 again us (1000 to 2000) after E. broken: the partner broke the frame off, E is its last
        change; level 1 lasts at least to the end of the last character."""
        E = wave.t0 + (wave.last if broken else wave.E)
        await until(max(E + round(hold * US), wave.t0 + wave.E + 2 * US))
        self.put(None)
        await until(E + round(again * US))
        self.quiet(f"{rule}, no answer", E=E)
        self.put("1")
        self.free = now() + 200 * US

    # ---- receiving
    async def answer(self, wave, want, what, hold=40.0, again=200.0):
        """After a good frame: releases the wires hold us (26 to 100) after E, takes and checks the node's frame, drives
        level 1 again us (200 to 600) after the node's E. want() gives {type: (payload, statement)} once the frame is in."""
        def rule():
            return "/".join(sorted({r for _, r in want().values()}))

        E = wave.t0 + wave.E
        await until(E + round(hold * US))
        self.quiet("R5", E=E)
        self.put(None)
        await Timer(1, "ns")
        marks = [len(m) for m in self.moves]
        while all(len(m) == k for m, k in zip(self.moves, marks)):
            if now() > wave.t0 + wave.E_last + 602 * US:
                self.quiet("R5", E=E)
                raise AssertionError(f"R5: no low gap of the node up to 600 us after E, {rule()}: the answer to {what} is missing")
            await Timer(1, "us")
        begun = now()
        most = 3 + 2 * max(len(payload) for payload, _ in want().values())       # characters, with an urgent byte before each byte
        while True:
            still = now() - max(m[-1][0] for m in self.moves if m)
            if still > 500 * US or (still > 1100 and not any(self.drives())):
                break
            need(now() < begun + (1000 + 392 * most) * US, f"{rule()}: the node's frame has not ended {us(now() - begun)} after its start")
            await Timer(1, "us")
        f = self._read(marks, want(), wave)
        self.judged = f.released + 1200
        await until(f.E + round(again * US))
        self.quiet("R1")
        self.put("1")
        self.free = now() + 200 * US
        return f

    async def node_starts(self):
        """The start edge of each character of the next node frame, as soon as it has come: for a test that acts at a certain phase."""
        while not all(self.drives()):
            await Timer(1, "us")
        late = now() + 10 * BIT + BIT // 2                       # between edge 7 and the header
        while True:
            await until(late)
            k = len(self.moves[0])
            while not any(level == 0 for _, level in self.moves[0][k:]):
                await Timer(1, "us")
            start = next(t for t, level in self.moves[0][k:] if level == 0)
            yield start
            late = start + 13 * BIT + BIT // 2

    def _read(self, marks, want, wave):
        E = wave.t0 + wave.E
        rule = "/".join(sorted({r for _, r in want.values()}))
        lv, ch = [1, 1], []                                      # changes: [first ns, last ns, ns at which A moved, level]
        moved = [-US, -US]                                       # when A and B moved last
        for t, which, v in sorted(((t, w, v) for w in (0, 1) for t, v in self.moves[w][marks[w]:]), key=lambda m: m[0]):
            need(not 0 < t - moved[which] <= 100, f"section 1: wire {'AB'[which]} moves twice within 100 ns, {us(t - E)} after E: a glitch")
            lv[which] = v
            moved[which] = t
            if not ch or t - ch[-1][0] > 100:
                ch.append([t, t, None, ""])
            ch[-1][1], ch[-1][3] = t, SIGN.get(tuple(lv), "x")
            if which == 0:
                ch[-1][2] = t
        ch = [c for k, c in enumerate(ch) if c[3] != (ch[k - 1][3] if k else "+")]

        def level(k):
            return ch[k][3] if k < len(ch) else ""

        def apart(j, k, lo, hi, text):
            """Between change j and change k: lo to hi us (the two wires of one change are up to 100 ns apart)."""
            need(ch[k][1] - ch[j][0] >= lo * US and ch[k][0] - ch[j][1] <= hi * US,
                 f"{text} {us(ch[k][0] - ch[j][0])}, allowed are {lo} to {hi} us")

        def near(k, t):
            return min(abs(ch[k][0] - t), abs(ch[k][1] - t)) <= US

        need(ch, "R2: the node moves a wire for less than 100 ns instead of beginning a low gap")
        for k in range(len(ch) - 1):
            need(ch[k + 1][0] - ch[k][0] > 2 * US, f"section 1: a level of only {us(ch[k + 1][0] - ch[k][0])}, {us(ch[k][0] - E)} "
                 "after E: the two wires of one change move more than 100 ns apart, or there is a glitch")
        need(level(0) == "-", f"R2: the node begins with level '{level(0)}' instead of a low gap (both wires low)")
        self.quiet("R1", ch[0][0] - 1, E)
        need(ch[0][1] - E >= 200 * US - EARLY and ch[0][0] - wave.t0 - wave.E_last <= 600 * US,
             f"R5: the node's low gap begins {us(ch[0][0] - E)} after E, allowed are 200 to 600 us (3 us less for a node that computes E)")
        need(level(1) == "1", f"R2: level '{level(1)}' follows the node's low gap instead of the mark (level 1)")
        apart(0, 1, 51, 53, "R2: the node's low gap lasts")
        need(level(2) == "0", f"R2: level '{level(2)}' follows the node's mark instead of edge 0")
        apart(1, 2, 25, 27, "R2: the node's mark lasts")
        e0 = ch[2][2]
        for k in range(1, 9):
            name = f"edge {k}" if k < 8 else "the header's start edge"
            need(level(2 + k) == "01"[k % 2], f"R3: level '{level(2 + k)}' at {name} of the node's preamble")
            need(near(2 + k, e0 + k * BIT), f"R3: {name} of the node comes {us(ch[2 + k][0] - e0)} after edge 0, {k * 26} us are right")

        f = NodeFrame()
        f.begun, f.chars, f.starts, f.payload = ch[0][0], [], [], []
        i, crc = 10, None
        while True:
            s, bits, lv, j = ch[i][2], "0", "0", i + 1
            nr = f"character {len(f.chars) + 1} of the node's frame"
            while j < len(ch) and ch[j][0] < s + 13 * BIT + BIT // 2:
                k = round((ch[j][0] - s) / BIT)
                need(near(j, s + k * BIT), f"R3: a change {us(ch[j][0] - s)} after the start edge of {nr}, off the grid of 26 us")
                need(level(j) in "01", f"section 2: level '{level(j)}' in bit {k} of {nr}")
                bits, lv, j = bits + lv * (k - len(bits)), level(j), j + 1
            bits += lv * (14 - len(bits))
            need(bits[13] == "1", f"section 2: the stop bit of {nr} is 0")
            word, back = int(bits[1:13], 2), int(bits[12:0:-1], 2)              # most, least significant bit first
            if not f.chars:
                f.kind, f.n = word >> 7, word & 0x7F
                f.chars.append(Char("H", word, bits))
                right = {t << 7 | len(p): (p, r) for t, (p, r) in want.items()}
                need(back not in right or word in right, f"R23: the node sends its header 0x{back:03X} least significant bit first")
                need(word in right, f"{rule}: the node answers with the header 0x{word:03X} ({NAME.get(f.kind, 'no known type')}, "
                     f"N = {f.n}), right is " + " or ".join(f"0x{h:03X} ({NAME[h >> 7]})" for h in right))
                payload, rule = right[word]
                crc = check_value(word, payload)
            elif len(f.payload) < f.n:
                if back >> 8 == 15:
                    need(f.chars[-1].what != "U", f"section 5: two urgent characters in a row, {nr}")
                    f.chars.append(Char("U", back & 0xFF, bits))
                else:
                    byte = payload[len(f.payload)]
                    need(back == byte or word != byte, f"R23: the node sends the payload byte {byte:02X} most significant bit first")
                    need(back == byte, f"{rule}: payload byte {len(f.payload) + 1} of the node is 0x{back:03X}, right is 0x{byte:03X}")
                    f.payload.append(byte)
                    f.chars.append(Char("P", byte, bits))
            else:
                need(back == crc or word != crc, f"R23: the node sends its check 0x{crc:03X} most significant bit first")
                need(back == crc, f"{rule}: the check character of the node is 0x{back:03X}, right is 0x{crc:03X}")
                f.chars.append(Char("C", back, bits))
            f.starts.append(s)
            if f.chars[-1].what == "C":
                break
            need(level(j) == "0", f"{rule}: the node's {NAME[f.kind]} frame with N = {f.n} ends after {len(f.chars)} characters")
            apart(i, j, 363, 390, f"R4: the start edge after {nr} comes after")
            i = j
        f.E = s + 14 * BIT
        need(j < len(ch), f"R6: the node still drives level 1 {us(now() - f.E)} after its E, allowed are 100 us")
        need(level(j) != "0", f"{rule}: the node's frame goes on after its check character")
        need(level(j) == "+", f"R6: level '{level(j)}' follows the node's frame instead of released wires")
        f.released = ch[j][1]
        need(ch[j][1] - f.E >= 26 * US - 100 and ch[j][0] - f.E <= 100 * US + 100,          # only B shows that both let go
             f"R6: the node releases the wires {us(ch[j][0] - f.E)} after its E, allowed are 26 to 100 us")
        need(len(ch) == j + 1, "R1: a wire moves again after the node has released both")
        for t, a, b in self.log:
            if f.begun + 1200 < t < ch[j][0]:
                need(a and b, f"section 1: the node drives {'A' if a else 'B' if b else 'no wire'} alone {us(t - f.begun)} after the "
                     "start of its low gap; within its frame it drives both wires")
        return f


# ------------------------------------------------------------------------------------------------------- the computer
SIZE = {0x4B: 1, 0x57: 2, 0x44: 2, 0x55: 2, 0x47: 1, 0x41: 1, 0x56: 1, 0x53: 1, 0x45: 2}


class Due:
    """A report that must come (or may, if free): the spellings, the earliest and the latest time of its cause."""

    def __init__(self, data, lo, hi, rule, free):
        self.data, self.lo, self.hi, self.rule, self.free = data, lo, hi, rule, free

    def __str__(self):
        return " or ".join(hexa(d) for d in self.data)


class Command:
    def __init__(self, kind, value, end):
        self.kind, self.value, self.end, self.lo, self.hi = kind, value, end, None, None


class Desk:
    def __init__(self, pc):
        self.pc, self.seen, self.due, self.held = pc, 0, [], []
        self.latest = now()                                      # the latest cause of the reports that have come
        self.total = self.gone = 0                               # bytes given to the computer, bytes that have left it
        self.moved = now()                                       # the last byte left the computer, or was given to it
        self.todo, self.rest = [], []                            # commands that the node has not taken, bytes kept back
        self.store = self.urgent = None                          # what the node holds: (value, earliest, latest since when)
        self.empty = self.calm = self.turn = (0, 0)              # since when: store empty, no urgent byte, the last command taken
        self.behind = 0                                          # the latest time at which a command that had to wait was taken
        self.task = cocotb.start_soon(self._follow())

    def close(self):
        self.task.cancel()

    # ---- commands
    def _command(self, kind, data, value, keep=0):
        """keep: so many bytes at the end are not given to the computer before send_rest()."""
        need(not self.rest, "the test gives a command inside another one")
        data = list(data)
        self.todo.append(Command(kind, value, self.total + len(data)))
        self.rest = data[len(data) - keep:]
        self._give(data[:len(data) - keep])

    def _give(self, data):
        self.total, self.moved = self.total + len(data), now()
        self.pc.out += data

    def send_rest(self):
        data, self.rest = self.rest, []
        self._give(data)

    def load(self, answer, keep=0):
        self._command("L", [0x4C, len(answer)] + list(answer), list(answer), keep)

    def hurry(self, byte, keep=0):
        self._command("U", [0x55, byte], byte, keep)

    def junk(self, *data):
        """One command that the node must drop with error 06: a wrong first byte, or 4C with a wrong n."""
        self._command("X", data, data)

    async def place(self, give, t):
        """give() hands one byte to the computer, and this byte is with the node at the time t: once pc.lock is let go, the
        computer looks for 17 us and then sends it in 5 us."""
        await until(t - 80 * US)
        async with self.pc.lock:
            hold = self.busy()
            give()
            await until(t - 22 * US)
            hold[1] = now()

    async def _follow(self):
        """Notes when a command has reached the node: a byte needs 5 us once it has left pc.out."""
        while True:
            n = self.total - len(self.pc.out)
            if n > self.gone:
                self.gone, self.moved = n, now()
                for c in self.todo:
                    if c.lo is None and c.end <= n:
                        c.lo, c.hi = now() + 3 * US, now() + 8 * US
                self.advance()
            await Timer(1, "us")

    def advance(self):
        """Takes the commands in order: L while the store is empty, U while no urgent byte waits, anything wrong as soon as it is
        first in line, up to TAKE after the one before it. A command that has to wait holds back everything behind it."""
        while self.todo and self.todo[0].lo is not None:
            c = self.todo[0]
            if (c.kind == "L" and self.store) or (c.kind == "U" and self.urgent):
                return
            free = {"L": self.empty, "U": self.calm}.get(c.kind, (0, 0))
            lo, hi = max(c.lo, self.turn[0], free[0]), max(c.hi, self.behind, free[1])       # complete and allowed
            if c.kind == "L":
                self.store = (c.value, lo, hi)
                self.expect([(0x4B,)], lo, hi, "R21" if lo > c.hi else "section 7")
            elif c.kind == "U":
                self.urgent = (c.value, lo, hi)
            else:
                hi = max(hi, self.turn[1])
                self.expect([(0x45, 6)], lo, hi, "R22" if len(c.value) > 1 else "section 7 (error 06)")
            self.turn = (lo, hi + TAKE)
            if free[1] > c.hi:
                self.behind = hi + TAKE
            self.todo.pop(0)

    async def told(self):
        """Waits until every byte given so far is with the node."""
        while self.gone < self.total:
            need(now() - self.moved < 1000 * US, f"section 7: the node takes no byte of the computer for 1000 us, {len(self.pc.out)} "
                 "wait; it takes a command within 100 us")
            await Timer(1, "us")
        await until(self.moved + 10 * US)

    def busy(self):
        """Call it when the test has taken pc.lock; the test writes the end into [1]. Until then no report can be late."""
        self.held.append([now(), float("inf")])
        return self.held[-1]

    # ---- reports
    def expect(self, data, lo, hi, rule, free=False):
        self.due.append(Due(data, lo, hi, rule, free))

    def _limit(self, d):
        """The latest time for a report. The 300 us stand still while the computer takes no bytes."""
        limit = d.hi + LATE
        for start, end in self.held:
            if start <= limit:
                limit += max(0, end - max(start, d.hi))
        return limit

    def judge(self):
        """Compares the reports that have come with those that were due, their order and their times."""
        got, at = self.pc.got, self.pc.got.at
        while self.seen < len(got):
            size = SIZE.get(got[self.seen])
            need(size, f"section 7: {got[self.seen]:02X} begins no report; came so far: {hexa(got[:self.seen + 1][-24:])}")
            if self.seen + size > len(got):
                break
            data = tuple(got[self.seen:self.seen + size])
            first, last = (round(at[k] * US) for k in (self.seen, self.seen + size - 1))
            self.seen += size
            must = [d for d in self.due if not d.free]
            turn = [d for d in self.due if not any(o.hi < d.lo for o in must if o is not d)]
            d = next((d for d in turn if data in d.data), None)
            if d is None:
                need(must, f"section 7: the report {hexa(data)} came at {us(first)}, but none was due")
                m = min(must, key=lambda d: d.lo)
                turned = any(len(data) == 2 == len(x) and x[0] == data[0] and int(f"{data[1]:08b}"[::-1], 2) == x[1] != data[1] for x in m.data)
                order = ", section 7 (reports keep the order of their causes)" if any(data in d.data for d in self.due) else ""
                raise AssertionError(f"{'R23, ' if turned else ''}{m.rule}{order}: the report {hexa(data)} came at {us(first)}, {m} was due "
                                     f"(cause at {us(m.lo)})")
            need(first >= d.lo - EARLY, f"{d.rule}: the report {hexa(data)} came at {us(first)}, its cause is not before {us(d.lo)}")
            need(last <= self._limit(d), f"{d.rule}: the report {hexa(data)} came {us(last - d.hi)} after its cause, 300 us are allowed "
                 "(and 60 us for the computer)")
            self.latest = max(self.latest, min(d.hi, last))      # no report comes before its cause
            over = data[0] == 0x45 and data[1] != 6              # the frame is refused: no character of it is reported any more
            self.due = [o for o in self.due if o is not d and not (o.free and (o.hi < d.lo or (over and o.lo <= d.hi)))]
        for d in self.due:
            need(d.free or now() <= self._limit(d) + US, f"{d.rule}: the report {d} did not come within 300 us after its cause at "
                 f"{us(d.hi)}; it is {us(now())} now")
        self.due = [d for d in self.due if now() <= self._limit(d) + US]

    async def settle(self):
        """Waits until every report that must come has come."""
        self.judge()
        while any(not d.free for d in self.due):
            await Timer(2, "us")
            self.judge()


# ------------------------------------------------------------------------------------------------------ whole exchanges
class Talk:
    def __init__(self, side, pc, pins=(0, 1)):
        self.partner, self.desk = Partner(side, pins), Desk(pc)

    def close(self):
        self.partner.close()
        self.desk.close()

    def _heard(self, wave, upto=None, rule="R9"):
        """The reports that the characters before number upto cause in the node."""
        for i, c in enumerate(wave.chars[:upto]):
            self._heard_one(wave, i, c, False, rule)

    def _heard_one(self, wave, i, c, free, rule="R9"):
        t = wave.t0 + wave.at(i, 13)
        if c.what == "H" and c.value >> 7 == WRITE:
            self.desk.expect([(0x57, c.value & 0x7F)], t, t, rule, free)
        if c.what in "PU":
            self.desk.expect([({"P": 0x44, "U": 0x55}[c.what], c.value & 0xFF)], t, t, {"P": rule, "U": f"{rule}, R18"}[c.what], free)

    def _during(self, wave, during, exact):
        """during = [(us, action), ...]: calls each action so many us after E of the partner's frame (below 0: before E).
        exact = [(i, us, give), ...]: the byte that give() hands to the computer is with the node so many us after the stop bit of
        character i has begun (below 0: before)."""
        async def later(t, action):
            await until(t)
            action()

        for time, action in during:
            cocotb.start_soon(later(wave.t0 + wave.E + round(time * US), action))
        for i, time, give in exact:
            cocotb.start_soon(self.desk.place(give, wave.t0 + wave.at(i, 13) + round(time * US)))

    async def _answer(self, *args):
        """The node's answer. If there is none, a wrong report says more about the reason."""
        try:
            return await self.partner.answer(*args)
        except AssertionError as missing:
            if "is missing" in str(missing):
                try:
                    self.desk.judge()
                except AssertionError as report:
                    raise AssertionError(f"{report}. And {missing}") from None
            raise

    async def write(self, payload, urgent=None, wait=0.0, hold=40.0, again=200.0, during=(), exact=(), rule="R9", **how):
        """A good WRITE and its ACK. how: the arguments of Wave; rule: the statements that the test is about."""
        wave = Wave(characters(WRITE, payload, urgent), **how)
        await self.partner.begin(wave, wait)
        self._during(wave, during, exact)
        self._heard(wave, rule=rule)
        t = wave.t0 + wave.at(-1, 13)
        self.desk.expect([(0x47,)], t, t, rule)
        await self.partner.play(wave, self.desk.judge)
        f = await self._answer(wave, lambda: {ACK: ([], f"{rule}, R20" if self.desk.urgent else rule)}, "a good WRITE", hold, again)
        self.desk.judge()
        return wave, f

    async def ask(self, wait=0.0, hold=40.0, again=200.0, empty="R10", stored="R11", during=(), exact=(), **how):
        """A good ASK and its answer, DATA or NONE. empty, stored: the statements that the test is about when no answer is stored
        (NONE) and when one is (DATA)."""
        desk = self.desk
        wave = Wave(characters(ASK), **how)
        await self.partner.begin(wave, wait)
        self._during(wave, during, exact)
        t, E = wave.t0 + wave.at(-1, 13), wave.t0 + wave.E
        desk.expect([(0x41,)], t, t, stored if desk.store else empty)

        def want():
            none = {NONE: ([], f"{empty}, R20" if desk.urgent else empty)}
            if not desk.store:
                return none
            data = {DATA: (desk.store[0], stored)}
            return data if desk.store[2] <= E - 200 * US - EARLY else {**data, **none}       # a later answer may be used

        await self.partner.play(wave, desk.judge)
        f = await self._answer(wave, want, "a good ASK", hold, again)
        if f.kind == DATA:
            self._urgents(f)
            t = f.starts[-1] + 13 * BIT
            desk.expect([(0x53,)], t, t, "R11")
            desk.store, desk.empty = None, (t + 1, t + 1)        # the K of a waiting L comes behind S
            desk.advance()
        desk.judge()
        return wave, f

    def _urgents(self, f):
        """Section 5: every waiting urgent byte stands at the first allowed place that it must take."""
        desk, last = self.desk, -1
        final = max(i for i, c in enumerate(f.chars) if c.what == "P")
        places = [i for i, c in enumerate(f.chars) if c.what in "HP" and i < final]          # allowed: right after these

        def due():
            return next((i for i in places if i > last and f.starts[i] + 14 * BIT - 200 * US >= desk.urgent[2]), None)

        for q, c in enumerate(f.chars):
            if c.what != "U":
                continue
            held = any(t.kind == "U" and t.value == c.value for t in desk.todo)
            need(desk.urgent and desk.urgent[1] <= f.starts[q], f"R19: the node sends the urgent byte {c.value:02X}, but none was waiting"
                 + (" (section 7: its U is held back by a command before it)" if held else ""))
            need(c.value == desk.urgent[0], f"R19: the node sends the urgent byte {c.value:02X}, {desk.urgent[0]:02X} was waiting")
            must = due()
            need(must is None or q - 1 <= must, f"R19: the urgent byte {c.value:02X} is character {q + 1} of the node's frame, it had to "
                 f"be character {(must or 0) + 2}: its U was complete {us(f.starts[must or 0] + 14 * BIT - desk.urgent[2])} before the "
                 "character before that ended")
            t = f.starts[q] + 13 * BIT
            desk.expect([(0x56,)], t, t, "R19")
            desk.urgent, desk.calm, last = None, (t, t), q
            desk.advance()
        if desk.urgent:
            must = due()
            need(must is None, f"R19: the waiting urgent byte {desk.urgent[0]:02X} is not in the node's DATA frame, it had to be character "
                 f"{(must or 0) + 2}")

    async def wrong(self, wave, code, first, last, rule, bad=None, loose=False, broken=False, follow=False, wait=0.0, hold=40.0,
                    again=1000.0):
        """A frame that the node must refuse: one error code, no answer, nothing more until the next low gap.

        code           the error code, or several where the text leaves it open
        first, last    ns in the wave: the earliest and the latest moment at which the fault can be seen
        bad            the number of the character with the fault; those before it are reported as always (None: all)
        loose          the report of that character may come as well: its cause lies before the moment of the fault
        broken         the partner breaks the frame off
        follow         the next low gap begins at wave.end, without the wait for an answer that must not come"""
        await self.partner.begin(wave, wait)
        self._heard(wave, bad)
        if loose:
            self._heard_one(wave, bad, wave.chars[bad], True)
        codes = [(0x45, c) for c in ((code,) if isinstance(code, int) else code)]
        self.desk.expect(codes, wave.t0 + first, wave.t0 + last, rule)
        await self.partner.play(wave, self.desk.judge)
        if follow:
            self.partner.follow = wave.t0 + wave.end
        else:
            await self.partner.silence(wave, rule, broken, hold, again)
        self.desk.judge()

    async def unseen(self, wave, rule, wait=0.0):
        """A frame that must leave the node as it is: no report, no answer."""
        await self.partner.begin(wave, wait)
        await self.partner.play(wave)
        await self.partner.silence(wave, rule)
        self.desk.judge()

    async def finish(self, quiet=0.0):
        """The end of a test: every report has come, for 365 us after the last cause no other one comes, and the node leaves the
        wires alone. quiet: it does so for that many us after the partner has driven level 1 again, for it never repeats a frame."""
        await self.desk.settle()
        await until(max(self.desk.latest + LATE, self.partner.free + round((quiet - 200) * US)))
        self.desk.judge()
        self.partner.quiet("R1, section 6 (the node never repeats a frame)" if quiet else "R1")

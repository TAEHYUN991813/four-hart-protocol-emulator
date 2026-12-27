# inv_fd 시험 목록을 씨앗 하나로 만드는 스크립트: 상대의 전송(partner.txt), 컴퓨터가 할 일(computer.txt), 정답(truth.json)
"""python3 lists/fd.py <good|faults> <seed hex> <n> <folder>

One exchange is one transfer (SEL falling to SEL rising) with what follows from it, or one mistake of the computer. Transfers come in
stories of 1 to 4: a request and the transfer that fetches its answer belong together. Before a story the partner waits 20 ms, and in this
time the computer gives its commands. An x line (all numbers decimal, all bytes hexadecimal, first bit = lowest bit):

  x <gap ns> <lead ns> <looks> <pd ticks> <high ticks> <clocks> <tail ns> <back ns> <hold ns> <second ns> <second clocks> <bits> <second bits>
gap      SEL rise of the transfer before (or "go") to SEL fall; lead: SEL fall to the first CK rise
looks    0: exact clocks; PD changes <pd ticks> and CK falls <high ticks> after the CK rise (a tick is 6.94 ns)
         1: the partner looks at ND all the time while CK is high; PD changes 0.2 to 0.35 us after the CK rise
tail     last CK fall to SEL rise; back: SEL rise to PD high
hold     0, or a missing end: SEL rises so long after its fall; from <second ns> after the fall on there are <second clocks> more clocks

Every range of the text is used up to its ends in turn (less 50 ns where an edge of the partner may be late).
"""
import hashlib
import json
import os
import sys

SPECIAL = [0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80, 0x7F, 0xFE]
PAUSE = 20000000                                  # ns between two stories
FINE = 160                                        # transfers with looks = 1; the others have exact clocks


class Rnd:
    """The same numbers for the same text on every version of Python."""

    def __init__(self, text):
        self.text, self.count, self.pool = text, 0, b""

    def byte(self):
        if not self.pool:
            self.pool = hashlib.sha256(("%s/%d" % (self.text, self.count)).encode()).digest()
            self.count += 1
        b, self.pool = self.pool[0], self.pool[1:]
        return b

    def below(self, n):
        v = 0
        for _ in range(6):
            v = v << 8 | self.byte()
        return v % n

    def between(self, a, b):
        return a + self.below(b - a + 1)

    def pick(self, items):
        return items[self.below(len(items))]

    def chance(self, a, b):
        return self.below(b) < a

    def shuffled(self, items):
        items = list(items)
        for i in range(len(items) - 1, 0, -1):
            j = self.below(i + 1)
            items[i], items[j] = items[j], items[i]
        return items


class Deck:
    """Gives every item once in a random order, then starts again. What stands in `first` comes before all others."""

    def __init__(self, rnd, items, first=()):
        self.rnd, self.items, self.left = rnd, list(items), rnd.shuffled(first)

    def draw(self):
        if not self.left:
            self.left = self.rnd.shuffled(self.items)
        return self.left.pop()


class Span:
    """A time from its whole span: every twentieth of it once in 20 draws, both ends included; both ends come first."""

    def __init__(self, rnd, low, high):
        self.rnd, self.low, self.high, self.parts = rnd, low, high, Deck(rnd, range(20), [0, 19])

    def draw(self):
        part = self.parts.draw()
        if part in (0, 19):
            return self.high if part else self.low
        step = (self.high - self.low) // 20
        return self.low + part * step + self.rnd.below(step)


# ---- the text, sections 2, 3, 5, 6 ----

def check(b):
    return sum(b) % 255


def frame(address, payload):
    b = [address] + list(payload)
    assert len(b) == 7
    return b + [check(b)]


def bits_of(f):
    return [b >> i & 1 for b in f for i in range(8)]


def pack(bits):
    """Bytes with the first bit lowest; the last byte is filled up with 0."""
    bits = bits + [0] * (-len(bits) % 8)
    return [sum(bits[i + k] << k for k in range(8)) for i in range(0, len(bits), 8)]


class Node:
    """What the text makes the node do."""

    def __init__(self):
        self.a = self.g = self.m = 0
        self.ans = [0] * 6
        self.pending = None                       # the answer that the next transfer carries

    def kind(self, x):
        if x == 0:
            return 0
        if x == 255:
            return 3
        if x == self.a:
            return 1
        if self.m and x & self.m == self.g & self.m:
            return 2
        return 0

    def command(self, b):
        """Takes one command; returns its report."""
        if b[0] == 1:
            if b[1] in (0, 255):
                return [0xE5, 1]
            self.a, self.g, self.m = b[1:4]
            return [0x81]
        if b[0] == 2:
            self.ans = list(b[1:7])
            return [0x82]
        return [0xE5, b[0]]

    def transfer(self, bits, hold):
        """The bits of ND at the CK falls (None = no answer), whether a mark follows, and the reports."""
        answer, self.pending = self.pending, None
        nd = None if answer is None else (bits_of(answer) + [1] * 128)[:len(bits)]
        if hold:
            return nd, False, [[0xE3]]
        if len(bits) != 64:
            return nd, False, [[0xE2, len(bits)]]
        reports = [[0xA0]] if answer else []
        f = pack(bits)
        if f[7] != check(f[:7]):
            return nd, False, reports + [[0xE1]]
        k = self.kind(f[0])
        if k:
            reports.append([0x90, k] + f[:7])
        if k == 1:
            self.pending = frame(self.a, self.ans)
        return nd, k == 1, reports


def hx(b):
    return "".join("%02x" % v for v in b) or "-"


class Exchange:
    """A transfer (x is its line for the partner) or a mistake of the computer (x is None)."""

    def __init__(self, mistake=""):
        self.mistake = mistake
        self.commands, self.told = [], []         # right commands in front of the transfer, and their reports
        self.x = None
        self.reports = []                         # what the transfer (or the computer's mistake) brings
        self.during = []                          # a command that the computer gives while this transfer or the gap before it lasts
        self.during_told = []
        self.request, self.nd, self.clocks, self.hold, self.gap, self.more = [], None, 0, 0, 0, 0
        self.pending = self.mark = False
        self.looks = 0
        self.wrong = []                           # the bytes of a mistake of the computer


class Maker:
    def __init__(self, rnd):
        self.r = r = rnd
        self.node = Node()
        self.items = []                           # stories: lists of exchanges
        self.lead = Span(r, 5080, 19930)          # with looks the first CK rise is up to 50 ns early or late
        self.tail = Span(r, 2050, 19950)
        self.back = Span(r, 1050, 1950)
        self.fetch_gap = Span(r, 50050, 899900)   # after an own request
        self.short_gap = Span(r, 50050, 400000)
        self.pd = Deck(r, [45, 47, 49, 51])       # play() needs 45 ticks between two changes; it is up to 6 late: 0.31 to 0.4 us
        self.high = Deck(r, [114, 115, 116, 117])                            # and so 743 to 854 ns, high and low
        self.fine = 0
        self.addresses = Deck(r, [1, 254] * 8 + list(range(1, 255)), [1, 254])
        self.keep = False                         # after a refused SETUP: no new values, so that the old ones are seen
        self.wants = Deck(r, [None] * 7 + [0, 0, 254])
        self.turns = {}

    def turn(self, name, items, first=()):
        if name not in self.turns:
            self.turns[name] = Deck(self.r, items, first)
        return self.turns[name].draw()

    # -- frames --

    def six(self):
        r = self.r
        how = self.turn("six", ["any"] * 6 + ["special", "special", "same", "same", "00", "ff"])
        if how in ("00", "ff"):
            return [int(how, 16)] * 6
        if how == "same":
            return [r.pick(SPECIAL)] * 6
        return [r.pick(SPECIAL) if how == "special" and r.chance(1, 2) else r.byte() for _ in range(6)]

    def tuned(self, address, payload):
        """Now and then a payload whose check is 00 (from a sum that is not 0) or FE."""
        want = self.wants.draw()
        if want is not None:
            at = self.r.below(6)
            rest = address + sum(payload) - payload[at]
            v = (want - rest) % 255
            payload[at] = v
        return payload

    def request(self, address):
        return frame(address, self.tuned(address, self.six()))

    def address(self, kind):
        """An address of this kind for the node as it is now; None if there is none."""
        n = self.node
        if kind == 3:
            return 255
        if kind == 1:
            return n.a or None
        fits = [x for x in range(1, 255) if x != n.a and (n.kind(x) == kind)]
        near = [x for x in fits if kind == 0 and (bin(x ^ n.a).count("1") == 1 or x == n.g or bin((x ^ n.g) & n.m).count("1") == 1)]
        return self.r.pick(near if near and self.r.chance(1, 2) else fits) if fits else None

    # -- transfers --

    def transfer(self, bits, gap=None, mistake="", hold=0, second=0, more=(), looks=None, lead=None):
        e, r, n = Exchange(mistake), self.r, len(bits)
        e.gap = PAUSE + r.below(1000000) if gap is None else gap
        e.pending = self.node.pending is not None
        if looks is None:
            looks = self.turn("answer looks", [1, 1, 0]) if e.pending else self.turn("looks", [0, 0, 0, 1])
        if n > 100 or self.fine == FINE:
            looks = 0
        self.fine += looks
        lead, tail = self.lead.draw() if lead is None else lead, self.tail.draw()
        most = 200700 - (1670 if looks else 1600) * n                        # SEL is low for at most 200 us (199.9 with 121 clocks)
        if lead + tail > most and not hold:
            lead = r.between(5080, min(19930, most - 2050))
            tail = r.between(2050, min(19950, most - lead))
        e.request, e.clocks, e.hold, e.looks, e.more = pack(list(bits)), n, hold, looks, len(more)
        nd, e.mark, e.reports = self.node.transfer(list(bits), hold)
        e.nd = None if nd is None else pack(nd)
        e.x = "x %d %d %d %d %d %d %d %d %d %d %d %s %s" % (e.gap, lead, looks, self.pd.draw(), self.high.draw(), n, tail, self.back.draw(),
                                                            hold, second, len(more), hx(e.request), hx(pack(list(more))))
        return e

    def own(self, gap=None):
        return self.transfer(bits_of(self.request(self.node.a)), gap)

    def idle(self, gap):
        if self.turn("idle", [1, 0]):             # eight bytes 00: PD keeps still, so ND can be watched best
            return self.transfer([0] * 64, gap, looks=1)
        return self.transfer(bits_of(self.request(0)), gap)

    def of_kind(self, kind, gap=None):
        x = self.address(kind)
        if x is None:
            x = 255
        f = self.request(x)
        if x == 255 and self.turn("highest sum", [0] * 7 + [1], [0, 1]):
            f = frame(255, [255] * 6)             # the sum is 7 times 255, the check 00
        return self.transfer(bits_of(f), gap)

    def next_gap(self):
        return self.fetch_gap.draw() if self.node.pending else self.short_gap.draw()

    # -- commands --

    def setup(self):
        r, a = self.r, self.addresses.draw()
        m, g = self.turn("mask", [0, 0xF0, 0xFF, 0x0F, 0x80, 1, None, None, None, None]), r.byte()
        m = r.byte() if m is None else m
        how = self.turn("group", ["any", "any", "own too", "ff too", "00 too"])
        if how == "own too":
            g = a & m | r.byte() & ~m & 255       # the own address fits the group as well
        elif how == "ff too":
            g = g | m
        elif how == "00 too":
            g = g & ~m & 255
        return [1, a, g, m]

    def released_late(self):
        """An answer whose last bit is 0: the 65th CK rise can then be seen to let ND go."""
        c = self.answer(self.node.a)
        while check([self.node.a] + c[1:]) > 127:
            c[self.r.between(1, 6)] = self.r.byte()
        return [c]

    def answer(self, a):
        return [2] + self.tuned(a, self.six())

    def give(self, e, commands):
        """Right commands in front of a transfer that is not made yet."""
        for c in commands:
            e.append((c, self.node.command(c)))

    def commands(self):
        if self.keep:
            return []
        how = self.turn("commands", ["both", "both", "answer", "setup", "none", "both", "answer", "none"])
        if how == "both":
            s = self.setup()
            return [s, self.answer(s[1])] if self.r.chance(3, 4) else [self.answer(s[1]), s]
        if how == "setup":
            return [self.setup()]
        if how == "answer":
            return [self.answer(self.node.a)]
        return []

    def story(self, make, commands):
        told = []
        self.give(told, commands)
        out = make()
        out[0].commands, out[0].told = [c for c, _ in told], [t for _, t in told]
        self.items.append(out)
        if any(v[:2] in ([0x90, 1], [0x90, 2]) for e in out for v in e.reports):
            self.keep = False

    # -- right stories; the name says how many transfers --

    def own_1(self):
        return self.own()

    def fetched(self, last):
        first = self.own()
        gap = self.next_gap()
        return [first, last(gap)]

    def lines_setup(self):
        """Values with which several lines of section 3 fit: the group takes FF (or 00) and the own address too."""
        r, ff = self.r, self.turn("lines", [0, 1])
        m = r.pick([v for v in range(1, 256) if bin(v).count("1") <= 4])     # the other bits are free
        a = 0
        while a in (0, 255):
            a, g = [(m if ff else 0) | r.byte() & ~m & 255 for _ in range(2)]
        return [[1, a, g, m], self.answer(a)]

    def good_story(self, name):
        r = self.r
        if name == "lines":                                     # 90 reports in a row: the computer gets time for each
            first = self.of_kind(3) if 255 & self.node.m == self.node.g & self.node.m else self.transfer(bits_of(self.request(0)))
            return [first, self.of_kind(2, r.between(400, 899) * 1000), self.own(r.between(400, 899) * 1000), self.idle(self.next_gap())]
        if name == "own idle":
            return self.fetched(self.idle)
        if name == "own other":
            return self.fetched(lambda g: self.of_kind(0, g))
        if name in ("own broadcast", "own group"):              # two 90 reports: the computer gets time for the first
            first = self.own()
            return [first, self.of_kind(3 if name == "own broadcast" else 2, r.between(400, 899) * 1000)]
        if name.startswith("chain"):                            # an answer transfer carries the next own request
            out = [self.own()]
            for _ in range(int(name[-1]) - 2):
                out.append(self.own(r.between(400, 899) * 1000))
            return out + [self.idle(self.next_gap())]
        if name == "new values":                                # R20: a command comes between a request and the fetch of its answer
            first = self.own()
            c = self.setup() if self.turn("new", ["ANSWER", "ANSWER", "SETUP"], ["ANSWER", "SETUP"]) == "SETUP" else self.answer(self.node.a)
            told = self.node.command(c)
            last = self.idle(r.between(850, 895) * 1000)
            last.during, last.during_told = c, told
            return [first, last]
        kind = 3 if name.startswith("broadcast") else 2
        out = []
        for i in range(int(name[-1])):
            gap = None if i == 0 else self.next_gap()
            last = i == int(name[-1]) - 1
            out.append(self.of_kind(kind, gap) if last else self.idle(gap) if r.chance(1, 3) else self.of_kind(0, gap))
        return out

    def pick_command(self):
        return self.answer(self.node.a) if self.r.chance(2, 3) else self.setup()

    GOOD = {"lines": 4, "own idle": 2, "own other": 2, "own broadcast": 2, "own group": 2, "chain 3": 3, "chain 4": 4, "new values": 2,
            "broadcast 1": 1, "broadcast 2": 2, "broadcast 3": 3, "group 1": 1, "group 2": 2, "group 3": 3}
    WEIGHTS = ["own idle"] * 7 + ["own other"] * 4 + ["own broadcast", "own group", "chain 3", "chain 4", "new values", "new values"] + [
        "lines", "broadcast 1", "broadcast 2", "broadcast 3", "group 1", "group 2", "group 3", "group 1"]
    FIRST = ["own idle", "own other", "new values", "new values", "group 1", "lines", "chain 3"]     # so in every list of 100 or more

    # -- mistakes: each function makes one story; the size is the number of its exchanges --

    def spoiled(self, f):
        """The same frame with a wrong check."""
        r, right = self.r, f[7]
        how = self.turn("check", ["ff for 00", "next", "mod 256", "flip", "any", "ff for 00", "flip"])
        if how == "ff for 00":
            at = r.below(6) + 1
            f[at] = (0 - (sum(f[:7]) - f[at])) % 255
            f[7] = 255
        elif how == "next":
            f[7] = (right + r.pick([1, 254])) % 255
        elif how == "mod 256":
            f[7] = sum(f[:7]) % 256
        elif how == "flip":
            f[r.below(8)] ^= 1 << r.below(8)
        else:
            f[7] = r.byte()
        while f[7] == check(f[:7]):
            f[7] = r.byte()
        return f

    def some_request(self, own=(1, 1, 1, 2, 3, 0)):
        x = self.address(self.turn("some", list(own)))
        return self.request(255 if x is None else x)

    def wrong_check(self):
        if self.turn("released", [0, 0, 0, 1]):
            return [self.transfer([1] * 64, mistake="wrong check")]          # PD is left high
        return [self.transfer(bits_of(self.spoiled(self.some_request())), mistake="wrong check")]

    def count(self, name, items, low, high, first=()):
        n = self.turn(name, items, first)
        return self.r.between(low, high) if n is None else n

    def few_clocks(self):
        n = self.count("few", [0, 1, 63, 8, None, None], 2, 62, [0, 63])
        return [self.transfer(bits_of(self.some_request())[:n], mistake="too few clocks")]

    def long_bits(self, f, n):
        return bits_of(f) + [self.r.below(2) for _ in range(n - 64)]         # PD is free after the 64th bit

    def many_clocks(self):
        r = self.r
        n = self.count("many", [65, 66, 72, 121, None, None], 67, 120, [65, 121])
        f = self.some_request()
        bits = [r.below(2) for _ in range(n - 64)] + bits_of(f) if self.turn("where", [0, 0, 1]) else self.long_bits(f, n)
        return [self.transfer(bits, mistake="too many clocks")]              # the right frame comes first, or last

    def answer_wrong_check(self):
        first = self.own()
        return [first, self.transfer(bits_of(self.spoiled(self.some_request())), self.next_gap(), "answer, wrong check")]

    def bits_for(self, n):
        """n bits of a request, or only bits 0 (then ND can be watched best)."""
        if self.turn("zeros", [0, 1]):
            return [0] * n, 1
        f = self.some_request()
        return (bits_of(f)[:n] if n <= 64 else self.long_bits(f, n)), None

    def answer_few(self):
        first, n = self.own(), self.count("answer few", [0, 1, 63, None, None], 2, 62, [0, 63])
        bits, looks = self.bits_for(n)
        return [first, self.transfer(bits, self.next_gap(), "answer, too few clocks", looks=looks)]

    def answer_many(self):
        first, n = self.own(), self.count("answer many", [65, 66, 121, None, None], 67, 99, [65, 121])
        bits, looks = self.bits_for(n)
        return [first, self.transfer(bits, self.next_gap(), "answer, too many clocks", looks=looks)]

    def endless(self, gap, mistake, last_low):
        """SEL stays low. Often the clocks go on after 400 us: a whole right frame that the node must not look at."""
        r = self.r
        n = self.count("endless " + mistake, [0, 64, 63, 184, None, None], 1, 62, [64, 184])
        f = self.request(self.node.a or 255)
        bits = bits_of(f)[:n] if n <= 64 else self.long_bits(f, n)
        if last_low and n <= 64:                                             # so that the release can be seen
            nd = bits_of(self.node.pending)
            while n and nd[n - 1]:
                n -= 1
        more, second = [], 0
        hold = self.turn("hold", [500100, 500100, 0, 0]) or 10 * r.between(50010, 90000)
        if self.turn("second", [1, 0, 1]):
            more = bits_of(self.request(self.node.a or 255))[:r.pick([64, 64, r.between(1, 63)])]
            second = self.turn("from", [400200, 0]) or 10 * r.between(40200, 60000)
            hold = max(hold, second + 1600 * len(more) + 10 * r.between(210, 1990))
        # 184 clocks end 299 us after SEL fell; from 300 to 400 us no edge is allowed
        return self.transfer(bits[:n], gap, mistake, hold, second, more, lead=5080 if n == 184 else None)

    def after_endless(self):
        """The next transfer is normal, even as soon as the pause allows."""
        return self.of_kind(3, self.turn("after", [50050, 50050, 0]) or self.short_gap.draw())

    def missing_end(self, size):
        e = self.endless(None, "missing end", False)
        if size == 2:
            return [e, self.after_endless()]
        if self.turn("command below", [0, 1]):                               # R21: a command that comes while SEL is low
            w = e.x.split()
            e.hold = 1000 * self.r.between(9000, 11000)
            w[9] = str(e.hold)
            e.x = " ".join(w)
            c = self.pick_command()
            e.during, e.during_told = c, self.node.command(c)
        return [e]

    def answer_missing_end(self, size):
        first = self.own()
        return [first, self.endless(self.next_gap(), "answer, missing end", True)] + ([self.after_endless()] if size == 3 else [])

    def not_taken(self, size):
        """No transfer from 900 us after the request on; the next one comes 1200 us after it at the earliest."""
        e = self.own()
        e.mistake = "answer not taken"
        e.reports.append([0xE4])
        self.node.pending = None
        return [e, self.idle(self.turn("not taken", [1200100, 0]) or 1200 * 1000 + self.r.between(1, 800) * 1000)][:size]

    def setup_refused(self):
        e = Exchange("SETUP with 00 or FF")
        e.wrong = [1, self.turn("refused", [0, 255])] + [self.r.pick([1, 2, self.r.byte()]) for _ in range(2)]
        e.reports = [self.node.command(e.wrong)]
        return [e]

    def unknown_command(self):
        e = Exchange("unknown command")
        for _ in range(self.turn("unknown", [1, 1, 2, 3])):
            c = self.r.pick([0, 3, 0xFF, 0x81, 0x90, self.r.between(3, 255)])
            e.wrong.append(c)
            e.reports.append(self.node.command([c]))
        if self.turn("then", [0, 1]):                                        # a right command follows at once
            c = self.answer(self.node.a) if self.keep else self.pick_command()
            e.wrong += c
            e.reports.append(self.node.command(c))
        return [e]

    BAD = ["wrong_check", "answer_wrong_check", "few_clocks", "many_clocks", "answer_few", "answer_many", "missing_end", "answer_missing_end",
           "not_taken", "setup_refused", "unknown_command"]
    SIZES = {"answer_wrong_check": [2], "answer_few": [2], "answer_many": [2], "missing_end": [2, 1, 1], "answer_missing_end": [3, 2, 2],
             "not_taken": [2, 1, 2]}

    def power_up(self):
        """R2: before any SETUP only a broadcast is accepted, and address 00 is an idle frame."""
        self.items.append([self.transfer(bits_of(self.request(self.r.between(1, 254))), 1000000), self.idle(self.short_gap.draw()),
                           self.of_kind(3, self.short_gap.draw())])

    def make(self, kind, n):
        r = self.r
        self.power_up()
        plan = []
        if kind == "faults":
            mistakes = max(n // 2, 5 * len(self.BAD)) if n >= 100 else n // 2
            names = r.shuffled(self.BAD) if n < 100 else self.BAD
            names = [names[i % len(names)] for i in range(mistakes)]
            sizes = {name: v if n >= 200 else [max(v)] + [min(v)] * 4 if n >= 100 else [min(v)] for name, v in self.SIZES.items()}
            plan = [(name, self.turn(name + " size", sizes.get(name, [1]))) for name in names]
        left = n - 3 - 2 - sum(size for _, size in plan)
        deck = Deck(r, self.WEIGHTS, self.FIRST)
        while left > 0:
            name = deck.draw()
            if self.GOOD[name] <= left:
                plan.append((name, self.GOOD[name]))
                left -= self.GOOD[name]
        plan = r.shuffled(plan)
        # R19: the first SETUP comes without ANSWER, so the first answer is six times 00.
        self.story(lambda: self.fetched(self.idle), [self.setup()])
        count = 5
        for name, size in plan:
            if name in self.GOOD:
                name = "chain 4" if name == "lines" and self.keep else name
                self.story(lambda: self.good_story(name), self.lines_setup() if name == "lines" else self.commands())
            else:
                make = getattr(self, name)
                if name in ("setup_refused", "unknown_command"):
                    self.items.append(make())
                    self.keep = self.keep or name == "setup_refused"
                else:
                    self.story(lambda: make(size) if name in ("missing_end", "answer_missing_end", "not_taken") else make(),
                               self.released_late() if name == "answer_many" else self.commands())
            count += len(self.items[-1])
        assert count == n
        return self.items


def computer(rnd, stories):
    """The computer's steps. A story: its commands and their reports, then all reports of its transfers. Also returns for every R the
    number of S steps before it and the reports that it brings: [exchange, what it follows from, hexadecimal]."""
    out, reads = ["L 3000"], []
    pieces = Deck(rnd, [0, 0, 0, 1])
    gave = 0
    silent = seen = False                                                     # silent: transfers without a report since the last R

    def say(op, arg):
        out.append("%s %s" % (op, arg))

    def read(items):
        if items:
            say("R", sum(len(b) for _, _, b in items))
            reads.append([gave, [[k, why, hx(b)] for k, why, b in items]])

    k = 0
    for story in stories:
        first = story[0]
        data = [b for c in first.commands for b in c] or first.wrong
        if data:
            if silent:
                say("W", 3)                                                   # the computer cannot see them: let them end
            if pieces.draw() and len(data) > 1:
                cut = rnd.between(1, len(data) - 1)
                say("S", hx(data[:cut]))
                say("W", rnd.pick([1, 2, 8]))
                say("S", hx(data[cut:]))
                gave += 2
            else:
                say("S", hx(data))
                gave += 1
            read([[k, "command", b] for b in (first.told if first.commands else first.reports)])
            silent = False
        if first.x is None:
            k += 1
            continue
        if seen:
            say("W", 6)
        wait = []
        for e in story:
            items = [[k, "transfer", b] for b in e.reports]
            if e.during:                                                      # first what came before the command
                read(wait + items if e.hold else wait)                        # E3 comes while SEL is low, then the command
                say("S", hx(e.during))
                gave += 1
                wait = [[k, "command below" if e.hold else "command between", e.during_told]] + ([] if e.hold else items)
            else:
                wait += items
            k += 1
        silent = not story[-1].reports
        read(wait)
        if not seen:
            say("L", 25)
            seen = True
    return out, reads


def main():
    kind, seed, n, folder = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3]), sys.argv[4]
    if kind not in ("good", "faults"):
        sys.exit("kind is good or faults")
    if n < 20:
        sys.exit("at least 20 exchanges")
    rnd = Rnd("inv fd %s %x" % (kind, seed))
    stories = Maker(rnd).make(kind, n)
    script, reads = computer(rnd, stories)
    os.makedirs(folder, exist_ok=True)
    lines, truth, last = [], [], None
    for story in stories:
        for e in story:
            t = {"k": len(truth), "mistake": e.mistake, "x": -1 if e.x is None else len(lines), "request": hx(e.request), "clocks": e.clocks,
                 "more": e.more, "looks": e.looks, "hold_ns": e.hold, "gap_ns": e.gap, "pending": int(e.pending), "nd": hx(e.nd or []),
                 "mark": int(e.mark), "taken": 1}
            if e.x is not None:
                if last and last["mark"] and e.gap > 1000000:
                    last["taken"] = 0
                last = t
                lines.append(e.x)
            truth.append(t)
    if last and last["mark"]:
        last["taken"] = 0
    with open(os.path.join(folder, "partner.txt"), "w") as f:
        f.write("".join(v + "\n" for v in lines))
    with open(os.path.join(folder, "computer.txt"), "w") as f:
        f.write("".join(v + "\n" for v in script))
    with open(os.path.join(folder, "truth.json"), "w") as f:
        json.dump({"id": "fd", "kind": kind, "seed": "%x" % seed, "n": n, "exchanges": truth, "reads": reads}, f, indent=0)
        f.write("\n")


if __name__ == "__main__":
    main()

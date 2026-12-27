# inv_ds 시험 목록을 씨앗 하나로 만드는 스크립트: 상대가 할 일(partner.txt), 컴퓨터가 할 일(computer.txt), 정답(truth.json)
"""python3 lists/ds.py <good|faults> <seed hex> <n> <folder>

An x line (all numbers decimal, all bytes hexadecimal):
  x <kind> <start ns> <pattern> <amp> <bits> <pause bit> <pause ns> <return> <tail> <data>
kind     0 = no answer, 1 = the partner codes the payload in <data>, 2 = <data> is the whole frame of 16 bytes
start    first change of the answer, counted from the change of bit 127 of the request
pattern  0 to 15, how the partner spreads its changes around their right times; amp = how far, in ticks (6.94 ns)
bits     how many bits it sends (128 = all); before bit <pause bit> it waits <pause ns> longer (0 = never)
return   1 = a pair left high goes low as section 2 says
tail     further changes, two bytes each: top bit 0 = PD, 1 = PS, the other 15 bits = time since the change before, in 10 ns
"""
import hashlib
import json
import os
import sys

MARK = 0xB7
FIELD = 13
AMP = 7                                   # ticks; with the errors of play() a change is up to 94 ns off its right time
FIRST, LAST = 10010, 49870                # start of an answer in time, ns (the partner sees Z up to 0.1 us late, play() adds up to 0.03)
SPECIAL = [0x00, 0xFF, MARK, 0x01, 0x7F, 0x80, 0x55, 0xAA, 0x51, 0x15, 0x06, 0xB6, 0x37, 0x03, 0x40]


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
    """Gives every item once in a random order, then starts again."""

    def __init__(self, rnd, items):
        self.rnd, self.items, self.left = rnd, list(items), []

    def draw(self):
        if not self.left:
            self.left = self.rnd.shuffled(self.items)
        return self.left.pop()


# ---- the text, sections 2 to 4 ----

def code(payload):
    out, i = [], 0
    while i < len(payload):
        j = i
        while j < len(payload) and payload[j] == payload[i]:
            j += 1
        run, value = j - i, payload[i]
        out += [MARK, run, value] if run > 2 or value == MARK else [value] * run
        i = j
    return out


def decode(coded):
    """The payload, or None if the coding is wrong."""
    out, i = [], 0
    while i < len(coded):
        if coded[i] != MARK:
            out.append(coded[i])
            i += 1
            continue
        if i + 3 > len(coded) or not 1 <= coded[i + 1] <= 64:
            return None
        out += [coded[i + 2]] * coded[i + 1]
        i += 3
    return out if len(out) <= 64 else None


def check(body):
    return sum(body) % 255


def frame(h0, coded):
    body = [h0, len(coded)] + coded + [0] * (FIELD - len(coded))
    assert len(body) == 15
    return body + [check(body)]


def bits_of(f):
    out = []
    for k, b in enumerate(f):
        order = range(8) if 2 <= k <= 14 else range(7, -1, -1)
        out += [b >> i & 1 for i in order]
    return out


def levels_after(f, n):
    """Data and strobe after the first n bits of the frame."""
    d = s = 0
    for b in bits_of(f)[:n]:
        if b != d:
            d = b
        else:
            s ^= 1
    return d, s


# ---- payloads ----

def value(rnd):
    return rnd.pick(SPECIAL) if rnd.chance(2, 5) else rnd.byte()


def payload(rnd, length):
    """A payload of this length whose coded form fits into the field."""
    while True:
        triples = rnd.between(0 if length <= FIELD else 1, 4)
        room = FIELD - 3 * triples
        singles = rnd.between(0, min(room, length)) if triples else length
        rest = length - singles
        if triples and rest < triples or triples == 0 and singles > FIELD:
            continue
        cuts = sorted(rnd.shuffled(range(1, rest))[:triples - 1]) if triples else []
        sizes = [b - a for a, b in zip([0] + cuts, cuts + [rest])] if triples else []
        parts = [[MARK if size < 3 else value(rnd)] * size for size in sizes]
        while singles:
            size = min(singles, rnd.pick([1, 1, 1, 2]))
            parts.append([value(rnd)] * size)
            singles -= size
        out = [b for part in rnd.shuffled(parts) for b in part]
        if len(code(out)) <= FIELD:
            return out


def edge_payload(rnd, which):
    """Payloads at the ends of the ranges of section 4: runs of 1, 2, 3, 63 and 64, 64 bytes in all, 13 coded bytes in all ways."""
    v, w = value(rnd), value(rnd)
    while w == v or w == MARK:
        w = rnd.byte()
    u = v if v != MARK else 0x40
    while u == w:
        u = rnd.byte()
    single = [b for b in rnd.shuffled(range(256)) if b != MARK]
    return {
        "none": [], "one": [w], "two": [w] * 2, "three": [w] * 3, "63": [v] * 63, "64": [w] * 64,
        "mark": [MARK], "two marks": [MARK] * 2, "three marks": [MARK] * 3, "64 marks": [MARK] * 64, "00": [0] * 64, "FF": [255] * 64,
        "13 singles": single[:13], "6 pairs and 1": [b for b in single[:6] for _ in range(2)] + [single[6]],
        "32 and 32": [v] * 32 + [w] * 32, "63 and 1": [v] * 63 + [w], "1 and 63": [w] + [v] * 63, "61 and 3": [v] * 61 + [w] * 3,
        "4 runs": [u] * 16 + [w] * 16 + [u] * 16 + [w] * 16, "4 runs and 1": [w] * 3 + [u] * 40 + [w] * 17 + [u] * 3 + [w],
        "marks between": [MARK, w, MARK, w, MARK, w, w], "54 and 10": [u] * 54 + single[20:30] if u not in single[20:30] else [u] * 64,
    }[which]


EDGES = ["none", "one", "two", "three", "63", "64", "mark", "two marks", "three marks", "64 marks", "00", "FF", "13 singles", "6 pairs and 1",
         "32 and 32", "63 and 1", "1 and 63", "61 and 3", "4 runs", "4 runs and 1", "marks between", "54 and 10"]


def tuned(rnd, h0, data, want):
    """The same payload with one byte changed so that the check of its frame is `want`; the payload itself if that cannot be."""
    for at in rnd.shuffled(range(len(data))):
        for v in rnd.shuffled(range(256)):
            p = data[:at] + [v] + data[at + 1:]
            if len(code(p)) <= FIELD and frame(h0, code(p))[15] == want:
                return p
    return data


class Source:
    """Everything that is drawn: codes, lengths, times, patterns."""

    def __init__(self, rnd):
        self.rnd = rnd
        self.codes = Deck(rnd, range(128))
        self.asked = Deck(rnd, range(65))
        self.answered = Deck(rnd, range(65))
        self.starts = Deck(rnd, range(40))
        self.patterns = Deck(rnd, range(16))
        self.wants = Deck(rnd, [None] * 8 + [0, 0, 254])
        self.answer_wants = Deck(rnd, [None] * 8 + [0, 0, 254])
        self.edge, self.answer_edge = Deck(rnd, [1, 0, 0]), Deck(rnd, [1, 0, 0])
        self.edges, self.answer_edges = Deck(rnd, EDGES), Deck(rnd, EDGES)

    def request(self):
        c = self.codes.draw()
        if self.edge.draw():
            return c, edge_payload(self.rnd, self.edges.draw())
        p = payload(self.rnd, self.asked.draw())
        want = self.wants.draw()
        return c, p if want is None else tuned(self.rnd, c, p, want)

    def answer(self, c):
        if self.answer_edge.draw():
            return edge_payload(self.rnd, self.answer_edges.draw())
        p = payload(self.rnd, self.answered.draw())
        want = self.answer_wants.draw()
        return p if want is None else tuned(self.rnd, c | 0x80, p, want)

    def start(self):
        """Every fortieth part of the span once in 40 answers, both ends included."""
        part = self.starts.draw()
        if part == 0:
            return FIRST
        if part == 39:
            return LAST
        step = (LAST - FIRST) // 40
        return FIRST + part * step + self.rnd.below(step)


def hx(b):
    return "".join("%02x" % v for v in b) or "-"


def x_line(kind, start=0, pattern=0, bits=128, pause_bit=0, pause=0, back=1, tail=(), data=()):
    t = []
    for wire, gap in tail:
        assert gap % 10 == 0 and 0 < gap // 10 < 32768
        t += [(0x80 if wire == "S" else 0) | gap // 10 >> 8, gap // 10 & 255]
    return "x %d %d %d %d %d %d %d %d %s %s" % (kind, start, pattern, AMP, bits, pause_bit, pause, back, hx(t), hx(data))


def to_low(rnd, f, bits):
    """5.2: a partner that stops takes its wires low 5 to 20 us after its last bit, one at a time, at least 200 ns apart."""
    d, s = levels_after(f, bits)
    names = rnd.shuffled([w for w, level in (("D", d), ("S", s)) if level])
    gaps = [10 * rnd.pick([503, rnd.between(503, 1700), 1700]), 10 * rnd.pick([23, rnd.between(23, 290), 290])]    # in all at most 20 us
    return list(zip(names, gaps))


class Exchange:
    def __init__(self, mistake, computer, report, x=None, request=(), answer=(), bits=0, start=0, alone=False):
        self.mistake = mistake
        self.computer = computer                  # bytes from the computer
        self.report = report                      # bytes to the computer
        self.x = x                                # the line for the partner, None if no frame comes
        self.request, self.answer, self.bits, self.start = list(request), list(answer), bits, start
        self.alone = alone                        # the next command must wait 1 ms
        self.follow = False                       # the next command must be there at once
        self.step = 0                             # the S step that brings the last byte of its command
        self.pause_bit = int(x.split()[6]) if x else 0


def good(src, mistake="", kind=1, coded=None, fill=None, tail=(), back=1):
    """An exchange that ends with a good report. The odd ones have their own coding, fill bytes or later changes."""
    c, asked = src.request()
    if coded is None:
        data = src.answer(c)
        f = frame(c | 0x80, code(data))
    else:
        data = decode(coded)
        f = frame(c | 0x80, coded)
    if fill:
        kind = 2
        f = f[:2 + f[1]] + fill(FIELD - f[1])
        f.append(check(f))
    if callable(tail):
        back, tail = tail(f)
    start = src.start()
    x = x_line(kind, start, src.patterns.draw(), back=back, tail=tail, data=data if kind == 1 else f)
    return Exchange(mistake, [0x51, c, len(asked)] + asked, [6, c, len(data)] + data, x, frame(c, code(asked)), f, 128, start)


def bad_answer(src, mistake, error, make, **how):
    """An exchange whose answer the partner spoils: make(code) gives the 16 bytes that it sends."""
    c, asked = src.request()
    f = make(c)
    bits = how.pop("bits", 128)
    alone = how.pop("alone", False)
    start = how.pop("start", None)
    start = src.start() if start is None else start
    pattern = how.pop("pattern", None)
    pattern = src.patterns.draw() if pattern is None else pattern
    if callable(how.get("tail")):
        how["tail"] = how["tail"](f)
    x = x_line(2, start, pattern, bits=bits, data=f, **how)
    return Exchange(mistake, [0x51, c, len(asked)] + asked, [0x15, error], x, frame(c, code(asked)), f, bits, start, alone)


class Faults:
    """One function for each mistake. The number in the name of a group is the error that the text gives for it."""

    def __init__(self, src):
        self.src, self.rnd = src, src.rnd
        r = self.rnd
        self.turns = {}
        self.groups = [
            [self.start_byte], [self.code_range, self.len_range], [self.too_long], [self.silent, self.late], [self.early],
            [self.stops, self.pauses], [self.wrong_check, self.flipped_bit, self.check_first],
            [self.wrong_h0, self.wrong_h1, self.header_first], [self.triple_cut, self.bad_count, self.over_64],
            [self.odd_coding, self.odd_fill], [self.later_changes], [self.goes_on]]
        self.r = r

    def turn(self, name, items, first=()):
        """The next item of a deck that belongs to this mistake. The items of `first`, the nearest to a limit, come before all others."""
        if name not in self.turns:
            d = self.turns[name] = Deck(self.rnd, items)
            d.left = self.rnd.shuffled(items) + self.rnd.shuffled(first)
        return self.turns[name].draw()

    # -- the computer's mistakes --

    def start_byte(self):
        """R13: every byte that is not 51 is dropped and gives 15 01."""
        n = self.turn("start", [1, 1, 1, 2, 3])
        out = []
        while len(out) < n:
            b = self.r.pick([0x00, 0xFF, 0x50, 0x52, 0xD1, 0x15, 0x06, self.r.byte()])
            if b != 0x51:
                out.append(b)
        return Exchange("start byte", out, [0x15, 1] * n)

    def code_range(self):
        c = self.turn("code", [0x80, 0xFF, self.r.between(0x81, 0xFE), 0xD1], [0x80])
        n = self.r.pick([0, 1, 64, self.r.between(2, 63)])
        body = [self.r.pick([0x51, self.r.byte()]) for _ in range(n)]
        return Exchange("code above 7F", [0x51, c, n] + body, [0x15, 2])

    def len_range(self):
        n = self.turn("len", [65, 255, self.r.between(66, 254), 128], [65, 255])
        c = self.r.pick([self.r.below(128), self.r.below(128), self.r.between(128, 255)])
        body = [self.r.pick([0x51, self.r.byte(), 7])for _ in range(n)]
        return Exchange("len above 40", [0x51, c, n] + body, [0x15, 2])

    def too_long(self):
        """R11: a coded length of 14 is the smallest that does not fit."""
        r, how = self.r, self.turn("long", ["just", "just", "marks", "all", "any"], ["just", "just"])
        while True:
            if how == "just":
                p = payload(r, r.between(0, 50)) + [r.byte() for _ in range(r.between(1, 6))]
                p = r.shuffled(p) if r.chance(1, 4) else p
                fits = len(code(p)) == 14
            elif how == "marks":
                p = [v for _ in range(r.between(5, 32)) for v in (MARK, r.byte())]
                fits = len(code(p)) > 14
            elif how == "all":
                p = [r.byte() for _ in range(64)]
                fits = len(code(p)) > 40
            else:
                p = [r.byte() for _ in range(r.between(14, 63))]
                fits = len(code(p)) > 13
            if fits and len(p) <= 64:
                return Exchange("coded above 13", [0x51, self.src.codes.draw(), len(p)] + p, [0x15, 3])

    # -- when the answer comes --

    def silent(self):
        c, asked = self.src.request()
        return Exchange("no answer", [0x51, c, len(asked)] + asked, [0x15, 4], x_line(0), frame(c, code(asked)))

    def answer_frame(self, c):
        return frame(c | 0x80, code(self.src.answer(c)))

    def late(self):
        """A right answer, but its first change comes after Z + 52 us. The computer then waits 1 ms, so that no request has started."""
        a, b = self.turn("late", [(5220, 5400), (5400, 8000), (8000, 20000), (20000, 60000), (60000, 90000)], [(5201, 5206)])
        return bad_answer(self.src, "late answer", 4, self.answer_frame, start=10 * self.r.between(a, b), alone=True)

    def early(self):
        a, b = self.turn("early", [(30, 100), (100, 250), (250, 400), (400, 640), (640, 860), (860, 887)], [(30, 45), (884, 887)])
        n = self.turn("early bits", [128, 128, 128, self.r.between(1, 3), self.r.between(4, 127)])
        tail = (lambda f: to_low(self.r, f, n)) if n < 128 else ()
        strobe = self.turn("early wire", [0, 0, 1], [0, 1])

        def make(c):                              # H0 without the 80 begins with a bit 0: then PS changes first, not PD
            f = self.answer_frame(c)
            return frame(c, f[2:2 + f[1]]) if strobe else f
        return bad_answer(self.src, "early answer", 5, make, start=10 * self.r.between(a, b), bits=n, back=int(n == 128), tail=tail)

    def stops(self):
        n = self.turn("stops", [1, 127, 2, self.r.between(3, 60), self.r.between(61, 126), 120], [1, 127])
        return bad_answer(self.src, "stops short", 6, self.answer_frame, bits=n, back=0, tail=lambda f: to_low(self.r, f, n))

    def pauses(self):
        """More than 4 us without a change, then the rest of the frame."""
        at = self.turn("pause at", [1, 127, 8, self.r.between(2, 126), self.r.between(2, 126)], [1, 127])
        a, b = self.turn("pause", [(415, 500), (500, 1000), (1000, 3000), (3000, 8000)], [(403, 405)] * 2)
        return bad_answer(self.src, "pauses", 6, self.answer_frame, pause_bit=at, pause=10 * self.r.between(a, b) - 1600,
                          pattern=0 if a == 403 else None)                     # pattern 0: every other bit is on time

    # -- what the answer says --

    def bad_code(self):
        """A coding that is wrong, at most 13 bytes, and which rule it breaks."""
        return self.r.pick([self.cut_code, self.count_code, self.sum_code])()

    def head(self, longest):
        """Right coded bytes in front of a wrong triple."""
        while True:
            c = code(payload(self.r, self.r.between(0, 40)))
            if len(c) <= longest:
                return c

    def cut_code(self):
        """The last triple is cut after its mark or after its count."""
        n = self.turn("cut", [1, 2, 1, 2])
        long = self.turn("cut long", [0, 1])
        while True:
            c = self.head(FIELD - n)
            if not long or len(c) == FIELD - n:
                return c + [MARK, self.r.between(1, 60)][:n]

    def count_code(self):
        v = self.turn("count", [0, 65, 255, 0, MARK, self.r.between(66, 254)], [0, 65])
        h = self.head(FIELD - 3)
        tail = [b for b in (self.r.byte() for _ in range(self.r.between(0, FIELD - 3 - len(h)))) if b != MARK]
        return h + [MARK, v, value(self.r)] + tail

    def sum_code(self):
        how = self.turn("sum", ["65", "256", "257", "any", "128"], ["65", "256"])
        r = self.r
        if how == "65":
            while True:
                c = code(payload(r, r.between(50, 64)))
                more = 65 - len(decode(c))
                if len(c) + more <= FIELD:
                    return c + [r.between(1, 100) for _ in range(more)]
        if how == "any":
            while True:
                c = [b for _ in range(r.between(2, 4)) for b in (MARK, r.between(1, 64), r.byte())]
                if sum(c[1::3]) > 64:
                    return c
        full = [b for _ in range(4 if how != "128" else 2) for b in (MARK, 64, r.byte())]
        return full + ([r.between(1, 100)] if how == "257" else [])

    def wrong_check(self):
        how = self.turn("check", ["ff for 00", "next", "mod 256", "ff for 00", "any", "ff"], ["ff for 00", "mod 256"])
        r = self.r

        def make(c):
            while True:
                p = self.src.answer(c)
                if how == "ff for 00":
                    p = tuned(r, c | 0x80, p, 0)
                f = frame(c | 0x80, code(p))
                right = f[15]
                if how == "ff for 00" and right != 0:
                    continue
                f[15] = {"ff for 00": 255, "next": (right + r.pick([1, 254])) % 255, "mod 256": sum(f[:15]) % 256,
                         "any": r.byte(), "ff": 255}[how]
                if f[15] != right:
                    return f
        return bad_answer(self.src, "wrong check", 7, make)

    def flipped_bit(self):
        at = self.turn("flip", range(15))

        def make(c):
            f = self.answer_frame(c)
            f[at] ^= 1 << self.r.below(8)
            return f
        return bad_answer(self.src, "flipped bit", 7, make)

    def h0_wrong(self, c):
        how = self.turn("h0", ["no 80", "bit", "any", "next"], ["no 80"])
        while True:
            h = {"no 80": c, "bit": c | 0x80, "any": self.r.byte(), "next": (c + 1) & 127 | 0x80}[how]
            if how == "bit":
                h ^= 1 << self.r.below(7)
            if h != c | 0x80:
                return h

    def h1_wrong(self):
        return self.turn("h1", [14, 255, 16, 0x8D, self.r.between(15, 254)], [14])

    def check_first(self):
        """R20: a wrong check gives 07, whatever else is wrong."""
        how = self.turn("check first", ["h0", "h1", "coding", "h0"])

        def make(c):
            f = self.answer_frame(c)
            if how == "h0":
                f[0] = self.h0_wrong(c)
            elif how == "h1":
                f[1] = self.h1_wrong()
            else:
                f = frame(c | 0x80, self.bad_code())
            right = check(f[:15])
            while f[15] == right:
                f[15] = self.r.byte()
            return f
        return bad_answer(self.src, "check and more wrong", 7, make)

    def wrong_h0(self):
        def make(c):
            f = self.answer_frame(c)
            f[0] = self.h0_wrong(c)
            return f[:15] + [check(f[:15])]
        return bad_answer(self.src, "wrong H0", 8, make)

    def wrong_h1(self):
        def make(c):
            f = self.answer_frame(c)
            f[1] = self.h1_wrong()
            return f[:15] + [check(f[:15])]
        return bad_answer(self.src, "wrong H1", 8, make)

    def header_first(self):
        """5.5: the header is tested before the coding."""
        def make(c):
            f = frame(c | 0x80, self.bad_code())
            f[0] = self.h0_wrong(c)
            return f[:15] + [check(f[:15])]
        return bad_answer(self.src, "header and coding wrong", 8, make)

    def coding(self, name, make):
        def whole(c):
            coded = make()
            assert decode(coded) is None and len(coded) <= FIELD
            return frame(c | 0x80, coded)
        return bad_answer(self.src, name, 9, whole)

    def triple_cut(self):
        return self.coding("triple cut", self.cut_code)

    def bad_count(self):
        return self.coding("count 00 or above 40", self.count_code)

    def over_64(self):
        return self.coding("decoded above 64", self.sum_code)

    # -- odd, but the node takes it --

    def odd_coding(self):
        """Section 4: three equal bytes sent singly, or a triple with count 01, are accepted."""
        how = self.turn("odd", ["singly", "count 1", "count 2", "split run", "mixed"])
        r = self.r
        while True:
            c = []
            while len(c) < FIELD and not (c and r.chance(1, 6)):
                v = value(r)
                if how == "singly":
                    c += [v if v != MARK else 0] * r.between(3, 6)
                elif how == "count 1":
                    c += [MARK, 1, v]
                elif how == "count 2":
                    c += [MARK, 2, v]
                elif how == "split run":
                    c += [MARK, r.between(1, 20), v, MARK, r.between(1, 20), v]
                else:
                    c += r.pick([[MARK, r.between(1, 64), v], [v if v != MARK else 0] * r.between(1, 4)])
            p = decode(c) if len(c) <= FIELD else None
            if p is not None and code(p) != c:
                return good(self.src, "odd coding", 2, coded=c)

    def odd_fill(self):
        """Section 4: fill byte values matter only for the check."""
        while True:
            c = code(payload(self.r, self.r.between(0, 64)))
            if len(c) < FIELD:
                break
        how = self.turn("fill", ["any", "marks", "last"])

        def fill(n):
            if how == "marks":
                return [self.r.pick([MARK, 3, 65]) for _ in range(n - 1)] + [MARK]
            if how == "last":
                return [0] * (n - 1) + [self.r.between(1, 255)]
            return [self.r.byte() for _ in range(n - 1)] + [self.r.between(1, 255)]
        return good(self.src, "fill not 00", coded=c, fill=fill)

    def later_changes(self):
        """Section 2: changes after bit 127 are not looked at, but they break the quiet."""
        how = self.turn("later", ["bits", "pulses", "slow", "bits", "pulses"])
        r = self.r

        def tail(f):
            d, s = levels_after(f, 128)
            back, out = 1, []
            if how == "bits":                     # more bits at the same pace, 1 to 16
                back = 0
                for _ in range(r.between(1, 16)):
                    out.append([r.pick("DS"), 1600])
            elif how == "pulses":                 # after the end of the frame, up to 90 us apart
                d = s = 0
                for _ in range(r.between(1, 6)):
                    out.append([r.pick("DS"), 10 * r.between(150, 9000)])
            else:                                 # the pair goes low late, or a pair that is low goes high once more
                back = 0
                if not d:
                    out = [["S", 10 * r.between(200, 9000)], ["D", 10 * r.between(150, 9000)]]
            for wire, _ in out:
                if wire == "D":
                    d ^= 1
                else:
                    s ^= 1
            step = 1600 if how == "bits" else None
            for wire, level in (("S", s), ("D", d)):
                if level:
                    out.append([wire, step or 10 * r.between(300, 9000)])
            return back, out
        return good(self.src, "later changes", 2, tail=tail)

    def goes_on(self):
        """2, 5.1, 5.4: the wires go on changing for 3 to 6 ms, never quiet for 100 us, while the next command waits already. So only the
        quiet holds back the next request."""
        r, how = self.r, self.turn("goes on", ["early", "short", "good"])
        n = self.turn("goes on bits", [1, 2, 127, r.between(3, 126)]) if how == "short" else 128

        def tail(f):
            out = to_low(r, f, n) if how == "short" else []
            gap, wires = self.turn("goes on gap", ["near", "near", "mixed"]), self.turn("goes on wires", ["DS", "D", "S"], ["D", "S"])
            d = s = 0
            for _ in range(2 * r.between(17, 29)):
                w = r.pick(wires)
                d, s = d ^ (w == "D"), s ^ (w == "S")
                out.append((w, 10 * (r.between(9900, 9990) if gap == "near" or r.chance(1, 2) else r.between(150, 9900))))
            out += [(w, 10 * r.between(300, 9990)) for w, level in (("S", s), ("D", d)) if level]
            return out
        if how == "good":
            c = self.src.codes.draw()
            asked, data = payload(r, r.below(8)), payload(r, r.below(8))
            f = frame(c | 0x80, code(data))
            start = self.src.start()
            x = x_line(2, start, self.src.patterns.draw(), tail=tail(f), data=f)
            e = Exchange("goes on changing", [0x51, c, len(asked)] + asked, [6, c, len(data)] + data, x, frame(c, code(asked)), f, 128, start)
        else:
            start = 10 * r.between(30, 880) if how == "early" else None
            e = bad_answer(self.src, "goes on changing", 5 if how == "early" else 6, self.answer_frame, start=start, bits=n, back=int(n == 128),
                           tail=tail)
        e.follow = True
        return e


def exchanges(kind, seed, n):
    rnd = Rnd("inv ds %s %x" % (kind, seed))
    src = Source(rnd)
    if kind == "good":
        return rnd, [good(src) for _ in range(n)]
    faults = Faults(src)
    # Five of every group first (its mistakes take turns), then the rarest mistake again until half of the list is full.
    count = {m: 0 for g in faults.groups for m in g}
    order = {m: i for i, m in enumerate(count)}
    out = []
    enough = max(n // 2, 5 * len(faults.groups)) if n >= 100 else n // 2
    if n >= 200:
        enough = max(enough, 5 * len(count))

    def add(m):
        count[m] += 1
        out.append(m())
    for turn in range(5):
        for g in faults.groups if n >= 100 or turn else rnd.shuffled(faults.groups):
            if len(out) < enough:
                add(min(g, key=lambda m: (count[m], order[m])))
    while len(out) < enough:
        add(min(count, key=lambda m: (count[m], order[m])))
    out += [good(src) for _ in range(n - len(out))]
    out = rnd.shuffled(out)
    if out[-1].follow:                            # it needs an exchange behind it, one whose request can be seen
        out.insert(0, out.pop())
    for i, e in enumerate(out):
        if e.follow and not out[i + 1].request:
            j = next(j for j, o in enumerate(out) if o.request and not o.follow and j not in (i, i + 1) and not (j and out[j - 1].follow))
            out[i + 1], out[j] = out[j], out[i + 1]
    return rnd, out


def computer(rnd, items):
    """The computer's steps: a command alone, in pieces, or several at once."""
    how = Deck(rnd, ["one"] * 4 + ["pieces"] * 2 + ["two"] * 3 + ["three"])
    out, i, steps = ["L 300"], 0, 0
    while i < len(items):
        way = how.draw()
        group = items[i:i + {"two": 2, "three": 3}.get(way, 1)]
        while group[-1].follow:
            group.append(items[i + len(group)])
            way = "two"
        for at, e in enumerate(group):
            if e.alone:
                group = group[:at + 1]
                break
        data = [b for e in group for b in e.computer]
        if way == "pieces" and len(data) > 1:
            cut = rnd.between(1, len(data) - 1)
            out += ["S " + hx(data[:cut]), "W %d" % rnd.pick([1, 2, 3, 25]), "S " + hx(data[cut:])]
            steps += 1
        else:
            out.append("S " + hx(data))
        for e in group:
            e.step = steps
        steps += 1
        out += ["R %d" % len(e.report) for e in group]
        if group[-1].alone:
            out.append("W 1")
        elif rnd.chance(1, 8):
            out.append("W %d" % rnd.between(1, 5))
        i += len(group)
    return out


def main():
    kind, seed, n, folder = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3]), sys.argv[4]
    if kind not in ("good", "faults"):
        sys.exit("kind is good or faults")
    rnd, items = exchanges(kind, seed, n)
    script = computer(rnd, items)
    os.makedirs(folder, exist_ok=True)
    lines, truth = [], []
    for k, e in enumerate(items):
        truth.append({"k": k, "mistake": e.mistake, "x": -1 if e.x is None else len(lines), "request": hx(e.request), "answer": hx(e.answer),
                      "bits": e.bits, "pause_bit": e.pause_bit, "start_ns": e.start, "step": e.step, "computer": hx(e.computer), "report": hx(e.report)})
        if e.x is not None:
            lines.append(e.x)
    with open(os.path.join(folder, "partner.txt"), "w") as f:
        f.write("".join(v + "\n" for v in lines))
    with open(os.path.join(folder, "computer.txt"), "w") as f:
        f.write("".join(v + "\n" for v in script))
    with open(os.path.join(folder, "truth.json"), "w") as f:
        json.dump({"id": "ds", "kind": kind, "seed": "%x" % seed, "n": n, "exchanges": truth}, f, indent=0)
        f.write("\n")


if __name__ == "__main__":
    main()

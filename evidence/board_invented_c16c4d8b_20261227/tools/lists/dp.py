# inv_dp 교환 목록을 만드는 스크립트: 상대편 x 줄, 컴퓨터 명령 줄, 판정기용 정답
"""python3 lists/dp.py <good|faults> <seed hex> <n> <folder>

Writes partner.txt, computer.txt and truth.json. Everything comes from the seed. The numbers in brackets
are sections of specs/dp/spec.md. notes/dp.md explains the x line and the choices.
"""
import hashlib
import json
import os
import sys

US = 144                                   # ticks
T_LOW, T_HIGH = 3183, 4305                 # ticks: 22.1 to 29.9 us (1)
LOADED = 20000                             # us: time for the computer to load something
HELD = 18000                               # us: the computer may look so late (15.1 ms seen on the board)
NONE, STOP, WAIT, LOOK, VALUE, EDGE, SPEED, PSTOP, HALT, MOVE, PULSE = range(11)      # faults, as in inv_dp.c
WRITE, ASK = 1, 2
NEAR = 8                                   # ticks: the time between two changes of the partner is within 8 ticks of the plan
SHIFT = US - NEAR                          # ticks: a change may be 1 us off its place (4)
# Bit time, how the changes are moved (5: the node's T long and the later changes early, 6: the opposite), time between
# characters (14 T or 17 T) and low gap (1.9 T or 2.1 T): every combination of the ends
CORNERS = [(T, mode, space, g) for T in (T_LOW, T_HIGH) for mode in (5, 6) for space in (0, 2) for g in (0, 1)]


class Rng:
    """Random numbers from SHA-256, the same in every version of Python."""

    def __init__(self, text):
        self.text, self.count, self.cards = text, 0, {}

    def u32(self):
        self.count += 1
        return int.from_bytes(hashlib.sha256(("%s/%d" % (self.text, self.count)).encode()).digest()[:4], "big")

    def below(self, n):
        return (self.u32() * n) >> 32

    def between(self, a, b):
        return a + self.below(b - a + 1)

    def chance(self, percent):
        return self.below(100) < percent

    def pick(self, items):
        return items[self.below(len(items))]

    def shuffle(self, items):
        items = list(items)
        for i in range(len(items) - 1, 0, -1):
            j = self.below(i + 1)
            items[i], items[j] = items[j], items[i]
        return items

    def deck(self, items, n, first=()):
        """n cards: every item comes equally often; those of `first` come even if n is small."""
        rest = list(items)
        for f in first:
            rest.remove(f)
        out = self.shuffle((list(first) + self.shuffle(rest))[:n])
        while len(out) < n:
            out += self.shuffle(items)
        return out[:n]

    def turn(self, name, items):
        """One of the items; each comes once before one comes again."""
        if not self.cards.get(name):
            self.cards[name] = self.shuffle(items)
        return self.cards[name].pop()

    def length(self, name, low, high, others=8):
        """A length from low to high: in every block the four at the ends and some others, these in turn as well."""
        if not self.cards.get(name):
            some = [self.turn(name + " others", range(low, high + 1)) for _ in range(others)]
            self.cards[name] = self.shuffle([low, low + 1, high - 1, high] + some)
        return self.cards[name].pop()

    def data(self, n):
        style = self.below(8)
        if style == 0:
            return [self.pick([0x00, 0xFF, 0x55, 0xAA])] * n
        if style == 1:
            return [self.pick([0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80, 0x4C]) for _ in range(n)]
        return [self.below(256) for _ in range(n)]


def hexs(b):
    return "".join("%02x" % x for x in b) if b else "-"


def crc(head, payload):
    """12-bit check (3)."""
    r = 0
    for v, n in [(head, 12)] + [(b, 8) for b in payload]:
        for i in range(n):
            f = (r >> 11) ^ ((v >> i) & 1)
            r = (r << 1) & 0xFFF
            if f:
                r ^= 0xE09
    return r


# ---------------------------------------------------------------- one frame of the partner

def bit_time(e, T, high):
    """Sets T, and with it the low gap (high = 0: 1.9 T, 1: 2.1 T, None: 2 T) and the mark (2, 4)."""
    e["T"], e["mark"] = T, T
    e["gap"] = 2 * T if high is None else (21 * T) // 10 - NEAR if high else (19 * T + 9) // 10 + NEAR


def frame(rng, kind, payload=(), urgents=(), cards="right"):
    """A right frame. urgents = [(index of the payload byte behind it, byte)]. Two of three frames have their times at a corner."""
    e = {"kind": kind, "payload": list(payload), "urgents": list(urgents), "head": kind << 7 | len(payload),
         "jitter": SHIFT, "rel": rng.turn("rel", [26 * US + NEAR, 100 * US - 26, rng.between(26 * US + NEAR, 100 * US - 26)]),
         "back": rng.turn("back", [200 * US + NEAR, 600 * US - 30, rng.between(200 * US + NEAR, 600 * US - 30)]),
         "fail": rng.turn("fail", [1000 * US + 12, 2000 * US - 12, rng.between(1000 * US + 12, 2000 * US - 12)]),
         "seed": rng.u32() | 1, "cx": 0, "fault": NONE, "a": 0, "b": 0, "chain": 0, "cat": "good", "pause": 0}
    card = rng.turn(cards + " corners", CORNERS + [None] * 8)
    if card:
        bit_time(e, card[0], card[3])
        e["mode"], e["space"] = card[1], card[2]
    else:
        bit_time(e, rng.between(T_LOW, T_HIGH), None)
        e["gap"] = rng.between((19 * e["T"] + 9) // 10 + NEAR, (21 * e["T"]) // 10 - NEAR)
        e["mode"], e["space"], e["jitter"] = rng.below(7), rng.below(4), SHIFT if rng.chance(70) else rng.below(SHIFT + 1)
    e["mark"] += rng.turn("mark", [0, SHIFT, -SHIFT, SHIFT, -SHIFT, rng.between(-SHIFT, SHIFT)])
    return e


def sequence(e):
    """The characters in the order on the wire: (value, what it is meant to be)."""
    out, p = [(e["head"], "head")], e["payload"]
    for i in range(len(p) + 1):
        out += [(0xF00 | b, "urgent") for at, b in e["urgents"] if at == i]
        if i < len(p):
            out.append((p[i], "byte"))
    return out + [(crc(e["head"], p) ^ e["cx"], "check")]


def expect(e):
    """What the node reports for this frame (6, 7): tokens (reports as hex digits), optional tokens before the last one,
    another last token that is right as well, whether the frame is good, and the character at which it was decided."""
    fault, a, b, chain = e["fault"], e["a"], e["b"], e["chain"]
    out = []

    def bad(code, c, optional=(), other=None):
        return out + ["45%02x" % code], list(optional), other, False, c

    if fault in (EDGE, SPEED, PSTOP) or (fault == STOP and a == 0) or e["mark"] >= 130 * US:
        return bad(5, -1)
    if 0 < chain < 16:
        return bad(2, -1, other="4505")            # a low gap in mark or preamble may be 02 or 05
    cut, bit = (chain // 16 - 1, chain % 16) if chain else (None, 0)
    kind, n, at, urgent, seen = None, 0, 0, False, []
    chars = sequence(e)
    for c, (v, _) in enumerate(chars):
        if (fault in (STOP, WAIT) and c == a) or (c == cut and bit < 14):
            return bad(2, c - 1)                   # no start edge in time, or a low gap inside the character
        stop_ok = True
        if fault == VALUE and c == a:
            v = b
        if fault == LOOK and c == a:
            if b & 15 != 13:
                return bad(3, c)
            stop_ok = False
        if fault == HALT and c == a:               # the level stays what it was at bit b
            place = [11 - k if c == 0 else k for k in range(12)]
            bits = [0] + [v >> k & 1 for k in place] + [1]
            bits = bits[:b + 1] + [bits[b]] * (13 - b)
            stop_ok = bits[13] == 1
            v = sum(bits[1 + i] << k for i, k in enumerate(place))
        token, code = None, 0
        if c == 0:
            kind, n = v >> 7, v & 127
            if kind not in (WRITE, ASK) or n > 64 or (kind == ASK and n):
                code = 4
            elif kind == WRITE:
                token = "57%02x" % n
        elif at == n:                              # the first character after the N-th payload character is the check (2)
            code = 0 if v == crc(kind << 7 | n, seen) else 1
            if stop_ok and not code:
                return out + ["47" if kind == WRITE else "41"], [], None, True, c
        elif v >> 8 == 0:
            token, at, urgent = "44%02x" % v, at + 1, False
            seen.append(v)
        elif v >> 8 == 15 and not urgent:
            token, urgent = "55%02x" % (v & 255), True
        else:
            code = 3
        if not stop_ok:                            # its report is optional; the text gives no order for two faults at one look
            return bad(3, c, [token] if token else [], "45%02x" % code if code in (1, 4) else None)
        if code:
            return bad(code, c)
        out.append(token) if token else None
        if c == cut or (fault == HALT and c == a):
            return bad(2, c)
    return bad(2, len(chars) - 1)                  # the check was taken for a payload character, and nothing follows


def times(e):
    """Shortest and longest time from the low gap of this frame to the end of the exchange, in us."""
    chars = len(sequence(e))
    if e["fault"] in (STOP, HALT):
        chars = e["a"] + (e["fault"] == HALT)
    if e["chain"]:
        chars = min(chars, e["chain"] // 16)
    head = e["gap"] + e["mark"] + 8 * e["T"] + (e["b"] if e["fault"] == WAIT else e["b"] + 200 * US if e["fault"] == PULSE else 0)
    answer = 26000 if e.get("tail") else 0         # a DATA frame may need so long
    return (head + 14 * e["T"] * chars) // US, (head + 17 * e["T"] * chars) // US + 3000 + answer


# ---------------------------------------------------------------- wrong frames (6)

FAULTS = ["check", "stop", "wait", "gap", "look", "stopbit", "value", "header", "preamble", "atonce"]


def bad_frame(rng, cat, turn):
    """A wrong frame of category cat; turn = 0, 1, 2 .. goes through its forms."""
    if cat == "atonce":                            # a wrong character, and the next low gap right at its end (6)
        e = bad_frame(rng, ["check", "value", "header", "stopbit"][turn % 4], turn // 4 % 2 if turn % 4 < 3 else 1)
        e["cat"], e["chain"] = cat, 16 * (expect(e)[4] + 1) + 14
        return e
    n = rng.pick([0, 1, 2, 3, 5, 8, 16]) if rng.chance(80) else rng.between(0, 64)
    if cat not in ("check", "header", "preamble"):
        n = max(n, 1)
    if cat in ("stopbit", "stop"):
        n = min(n, 8)
    kind = ASK if n == 0 and rng.chance(50) else WRITE
    payload = rng.data(n)
    urgents = [(i, rng.below(256)) for i in range(n) if rng.chance(25)]
    e = frame(rng, kind, payload, urgents, "wrong")
    chars = len(sequence(e))
    e["cat"] = cat
    if cat == "check":                             # 01
        how = turn % 4
        if how == 0:
            e["cx"] = 1 << rng.turn("check bit", range(12))
        elif how == 1:
            e["cx"] = rng.between(1, 4095)
        elif how == 2:                             # an urgent character before the check is taken for the check (5)
            u = rng.below(256)
            while crc(e["head"], payload) == 0xF00 | u:
                u = rng.below(256)
            e["urgents"].append((n, u))
        else:                                      # N one too small: the last byte is taken for the check
            e["payload"] = payload = rng.data(rng.between(1, 12))
            e["urgents"], e["head"] = [], WRITE << 7 | (len(payload) - 1)
            while expect(e)[3]:
                payload[-1] = rng.below(256)
    elif cat == "stop":                            # 02: the partner stops
        how = turn % 4
        e["fault"], e["a"] = STOP, [1, chars - 1, rng.between(1, chars - 1), 0][how]
        if how == 3:                               # inside a character: what the node then sees decides (4)
            e["fault"] = HALT
            while True:
                e["a"], e["b"] = rng.below(chars), rng.between(0, 12)
                if not expect(e)[3]:
                    break
    elif cat == "wait":                            # 02: the next start edge comes much too late, then the frame goes on
        e["fault"], e["a"], e["space"] = WAIT, rng.between(1, chars - 1), 0
        # 19 T, and 3 us more because the node's T may be 1/7 us longer: the first time that is wrong for certain
        e["a"] = [1, chars - 1, rng.between(1, chars - 1)][turn % 3]
        e["b"] = 5 * e["T"] + 430 if turn % 2 else rng.between(5 * e["T"] + 430, 20 * e["T"])
    elif cat == "gap":                             # 02: a low gap inside; the next frame begins with it
        how = turn % 6
        if how == 0:                               # right after a character that is not the check
            e["chain"], e["b"] = 16 * (rng.below(chars - 1) + 1) + 14, rng.turn("gap after", [0, rng.below(2 * e["T"])])
        elif how == 1:                             # inside the check
            e["chain"], e["b"] = 16 * chars + rng.between(0, 12), rng.pick([0, rng.below(e["T"])])
        elif how == 2:                             # in the stop bit of the check, from its beginning
            e["chain"] = 16 * chars + 13
        elif how == 3:                             # the same, just before the first time at which the node may look at it (0.3 T)
            e["chain"], e["b"], e["mode"] = 16 * chars + 13, 3 * e["T"] // 10 - 290, 0
        elif how == 4:
            e["chain"], e["b"] = 16 * (rng.below(chars) + 1) + rng.between(0, 12), rng.pick([0, rng.below(e["T"])])
        else:                                      # in the mark or the preamble: 02 or 05
            e["chain"] = rng.turn("preamble gap", range(1, 9))
    elif cat == "look":                            # 03
        how = turn % 3
        if how == 0:                               # both wires high for one bit (not the start bit: it would have no edge)
            b = 16 + rng.between(1, 13)
        elif how == 1:                             # both wires low for one bit, never longer than 30 us
            b = 32 + rng.between(0, 13)
            e["mode"] = 0
            if turn // 3 % 2:
                bit_time(e, T_HIGH, None)          # 29.9 us, and 30 us are no low gap (6)
        else:                                      # the start bit is over before 0.3 T
            b = 48
        e["fault"], e["a"], e["b"] = LOOK, rng.below(chars), b
    elif cat == "stopbit":                         # 03
        e["fault"], e["a"], e["b"] = LOOK, [0, chars - 1, rng.below(chars)][turn % 3], 13
    elif cat == "value":                           # 03
        if turn % 5 == 0:                          # two urgent characters in a row
            i = rng.below(n)
            e["urgents"] = [u for u in urgents if u[0] != i] + [(i, rng.below(256)), (i, rng.below(256))]
        else:                                      # bits 11..8 neither 0000 nor 1111: mostly one bit away from them
            places = [c for c, (_, what) in enumerate(sequence(e)) if what == "byte"]
            e["fault"], e["a"] = VALUE, rng.pick(places)
            e["b"] = rng.turn("bits 11..8", [1, 2, 4, 8, 7, 11, 13, 14]) << 8 | rng.below(256)
    elif cat == "header":                          # 04; the last form is an urgent character where the header should be
        e["head"] = [n, WRITE << 7 | 65, ASK << 7 | 1, 3 << 7 | n, WRITE << 7 | 127, ASK << 7 | 64,
                     rng.pick([rng.between(4, 31) << 7 | n, WRITE << 7 | rng.between(66, 126), ASK << 7 | rng.between(2, 63)]),
                     0xF00 | rng.below(256)][turn % 8]
    elif cat == "preamble":                        # 05
        how = turn % 8
        if how == 0:                               # edge 0 comes 130 us after the low gap, or later
            e["mark"] = 130 * US + NEAR if turn // 8 % 2 == 0 else rng.between(131, 300) * US
        elif how in (1, 2):                        # one interval of 18 us or 35 us
            e["fault"], e["a"], e["b"] = EDGE, rng.turn("wrong edge", range(1, 9)), 18 * US - NEAR if how == 1 else 35 * US + NEAR
        elif how in (3, 4):                        # each interval in its limits, but M = 145 us or 224 us
            e["fault"], e["b"] = SPEED, 2981 if how == 3 else 4610
        elif how == 5:                             # any of these, farther away
            e["fault"], e["a"], e["b"] = rng.pick([(EDGE, rng.between(1, 8), rng.between(8 * US, 18 * US)),
                                                   (EDGE, rng.between(1, 8), rng.between(35 * US + NEAR, 60 * US)),
                                                   (SPEED, 0, rng.between(2895, 2981)), (SPEED, 0, rng.between(4610, 4735))])
        elif how == 6:
            e["fault"], e["a"] = PSTOP, rng.turn("last edge", range(8))
        else:
            e["fault"], e["a"] = STOP, 0
    return e


def accepted(rng, cat, turn):
    """A WRITE that no right partner sends, but that the node must take: "values inside the limits above are right" (6)."""
    n = rng.turn("accepted length", [0, 1, 2, 5, 9, 16])
    e = frame(rng, WRITE, rng.data(n), [(i, rng.below(256)) for i in range(n) if rng.chance(25)])
    e["cat"] = cat
    if cat == "pulse":                             # both wires low for up to 30 us at rest: no low gap
        e["fault"], e["b"] = PULSE, 30 * US - NEAR if turn % 2 else rng.between(US, 30 * US - NEAR)
        return e
    how, e["mode"] = turn % 7, 0
    if how == 0:                                   # edge 0 comes 100 us after the low gap
        e["mark"] = 100 * US - NEAR
    elif how == 1:                                 # one interval of 20 us, the next one up to 33 us
        bit_time(e, 3808, turn // 7 % 2)
        e["fault"], e["a"], e["b"] = MOVE, rng.turn("short interval", range(1, 7)), 20 * US + NEAR
    elif how == 2:                                 # one interval of 33 us, the next one down to 20 us
        bit_time(e, 3824, turn // 7 % 2)
        e["fault"], e["a"], e["b"] = MOVE, rng.turn("long interval", range(1, 7)), 33 * US - NEAR
    elif how in (3, 4):                            # the same for the header's start edge
        e["fault"], e["a"], e["b"] = MOVE, 8, 20 * US + NEAR if how == 3 else 33 * US - NEAR
    elif how == 5:                                 # M = 150 us, and the characters fit to it
        bit_time(e, 3087, 1)
    else:                                          # M = 217 us
        bit_time(e, 4462, turn // 7 % 2)
    return e


# ---------------------------------------------------------------- right exchanges, in blocks with their commands (7)

def load(data):
    return [0x4C, len(data)] + data


class Maker:
    """Collects exchanges. Each has the script lines of the computer and what must come of it."""

    def __init__(self, rng, others):
        self.rng, self.items, self.others = rng, [], others

    def add(self, e, before=(), group=1, script=None, alts=None, floats=(), answer=None, pause=None, held=False):
        """before = commands: (bytes, reports that they cause now); held = some of them wait, so nothing may be put behind them;
        group = how many exchanges share one reading of reports (0: this one belongs to the exchange before)."""
        self.items.append({"e": e, "before": list(before), "script": script, "alts": alts, "floats": list(floats),
                           "answer": answer, "pause": pause, "group": group, "held": held})

    def write(self, before=(), pause=None, script=None, floats=(), n=None):
        rng = self.rng
        if n is None:
            n = rng.length("WRITE", 0, 64, self.others)
        payload = rng.data(n)
        urgents = []
        if n and rng.chance(45):
            share = rng.pick([5, 20, 50, 100])
            urgents = [(i, rng.pick([0, 255, rng.below(256)])) for i in range(n) if rng.chance(share)][:64]
        self.add(frame(rng, WRITE, payload, urgents), before, answer=["ack"], pause=pause, script=script, floats=floats)

    def ask(self, data=None, urgents=(), before=(), post=(), pause=None, held=False):
        """data = the answer that must come, None = NONE; urgents = the node's bytes, one before each of the first payload bytes"""
        e = frame(self.rng, ASK)
        if data is None:
            self.add(e, before, answer=["none"], pause=pause)
        else:
            e["tail"] = ["56"] * len(urgents) + ["53"] + list(post)
            self.add(e, before, answer=["data", hexs(data), [[i, u] for i, u in enumerate(urgents)]], pause=pause, held=held)


def good_block(m, rng, left, what):
    """Adds at most `left` right exchanges."""
    size = lambda: rng.length("DATA", 1, 64, m.others)
    if what == "write" or left < 2:
        m.write()
    elif what == "none":
        m.ask()
    elif what == "data":                           # a loaded answer is sent once (6)
        d = rng.data(size())
        m.ask(d, before=[(load(d), ["4b"])])
        if rng.chance(50):
            m.ask()
    elif what == "keep":                           # the answer stays while a WRITE comes
        d = rng.data(size())
        m.write(before=[(load(d), ["4b"])])
        m.ask(d)
    elif what == "urgent":                         # one to four urgent bytes: one waits, the others are held back (7)
        d = rng.data(max(size(), 1))
        u = [rng.below(256) for _ in range(min(len(d), rng.pick([1, 1, 2, 3, 4])))]
        m.ask(d, u, before=[(load(d) + [x for b in u for x in (0x55, b)], ["4b"])], held=True)
    elif what == "two":                            # the second answer waits until the first is sent
        d, d2 = rng.data(size()), rng.data(rng.between(1, 20))
        u = [rng.below(256)] if rng.chance(50) else []
        m.ask(d, before=[(load(d) + load(d2) + [x for b in u for x in (0x55, b)], ["4b"])], post=["4b"], held=True)
        m.items[-1]["pair"] = True
        m.ask(d2, u)
    elif what == "waits" and left >= 4:            # an urgent byte changes nothing in ACK and NONE
        d, u = rng.data(size()), rng.below(256)
        m.write(before=[([0x55, u], [])])
        m.ask()
        m.ask(d, [u], before=[(load(d), ["4b"])])
    elif what == "during":                         # the computer loads while the partner writes
        d = rng.data(rng.between(1, 30))
        m.write(script=["R 2", "S " + hexs(load(d)), "R rest"], floats=["4b"], n=rng.between(12, 40))
        m.ask(d)
    elif what == "race":                           # the computer loads at about the time of an ASK (6)
        d = rng.data(rng.between(1, 20))
        w = rng.between(5, 9)
        a, b = frame(rng, ASK), frame(rng, ASK)
        yes, no = ["data", hexs(d), []], ["none"]
        alts = [[["4b", "41", "53", "41"], [yes, no]], [["41", "4b", "53", "41"], [yes, no]],
                [["4b", "41", "41", "53"], [no, yes]], [["41", "4b", "41", "53"], [no, yes]]]
        m.add(a, group=2, script=["W %d" % w, "S " + hexs(load(d)), "R 4"], alts=alts, pause=1000 * w + rng.between(-4000, 500))
        m.add(b, group=0, pause=LOADED)
    elif what == "late":                           # an urgent byte that comes when the ASK is over (5)
        d, d2, u = rng.data(rng.between(2, 30)), rng.data(rng.between(1, 20)), rng.below(256)
        a, b = frame(rng, ASK), frame(rng, ASK)
        alts = [[["41", "56", "53", "4b", "41", "53"], [["data", hexs(d), [[-1, u]]], ["data", hexs(d2), []]]],
                [["41", "53", "4b", "41", "56", "53"], [["data", hexs(d), []], ["data", hexs(d2), [[0, u]]]]]]
        m.add(a, before=[(load(d), ["4b"])], group=2, script=["R 1", "S " + hexs([0x55, u] + load(d2)), "R 5"], alts=alts)
        m.add(b, group=0, pause=LOADED)
    else:
        m.write()


def wrong_commands(rng, m, k):
    """Puts bytes that are no command into the bytes that the computer sends before exchange k (error 06)."""
    it = m.items[k]
    how = rng.turn("wrong command", range(4))
    if how == 0:
        b, r = [rng.turn("unknown byte", [0x00, 0x4B, 0x4D, 0x54, 0x56, 0xFF])], ["4506"]
    elif how == 1:
        b, r = [0x4C, 0x00], ["4506"]
    elif how == 2:
        b, r = [0x4C, rng.turn("n too large", [65, 255, rng.between(66, 254)])], ["4506"]
    else:
        b, r = [0x4C, 0x00, 0x03, 0x4C, 0xFF], ["4506"] * 3
    if it["before"] and not it["held"] and rng.chance(50):
        it["before"].append((b, r))
    else:
        it["before"].insert(0, (b, r))


def script_of(items):
    """The script of the computer (INTERFACE 6)."""
    out, k = [], 0
    for it in items:
        e = it["e"]
        if it["group"]:
            if k and it["before"] and items[k - 1]["e"]["kind"] == ASK:
                out.append("W 2")                  # an answer that is given right after `A` may still go into this frame (6)
            for b, r in it["before"]:
                out.append("S " + hexs(b))
                if r:
                    out.append("R %d" % (sum(len(x) for x in r) // 2))
            total = sum(len(x) for x in it["tokens"] + it["floats"] + it["opt"]) // 2
            out.append("L %d" % (it["wait"] + (3000 if k == 0 else 0)))
            for line in it["script"] or ["R rest"]:
                if line == "R rest":
                    line = "R %d" % total
                elif line.startswith("R "):
                    total -= int(line[2:])
                out.append(line)
        k += 1
    return out + ["W 20"]


BLOCKS = ["write"] * 5 + ["none", "data", "data", "data", "keep", "urgent", "urgent", "two", "waits", "during", "race", "late"]


def build(rng, kind, n):
    m = Maker(rng, 12 if kind == "good" else 8)
    want = n if kind == "good" else n - n // 2
    special = [] if kind == "good" else ["limits"] * max(1, 7 * n // 100) + ["pulse"] * max(1, 5 * n // 100)
    blocks = rng.deck(BLOCKS, n, ("write", "none", "data", "urgent", "two", "during", "race", "late", "keep"))
    while len(m.items) < want - len(special):
        good_block(m, rng, want - len(special) - len(m.items), blocks.pop() if blocks else "write")
    turns = {"limits": rng.below(14), "pulse": rng.below(2)}
    for cat in special:
        e = accepted(rng, cat, turns[cat])
        turns[cat] += 1
        places = [k for k, it in enumerate(m.items) if it["group"]]
        m.items.insert(rng.pick(places), {"e": e, "before": [], "script": None, "alts": None, "floats": [],
                                          "answer": ["ack"], "pause": None, "group": 1, "held": False})
    if kind == "faults":
        turns = dict((c, rng.below(12)) for c in FAULTS)
        for cat in rng.deck(FAULTS, n - want):
            e = bad_frame(rng, cat, turns[cat])
            turns[cat] += 1
            free = lambda it: not it["before"] and it["script"] is None and it["pause"] is None and it["e"]["fault"] != PULSE
            alone = e["chain"] or expect(e)[1]     # nothing of the computer may lie between this one and the next
            places = [k for k, it in enumerate(m.items) if it["group"] and (not alone or (k and free(it)))]
            if not places:
                e = frame(rng, WRITE, [rng.below(256)])
                e["cat"], e["cx"], places = "check", 0xFFF, [0]
            m.items.insert(rng.pick(places), {"e": e, "before": [], "script": None, "alts": None, "floats": [],
                                              "answer": ["nothing"], "pause": None, "group": 1, "held": False})
        close = [k > 0 and (m.items[k - 1]["e"]["chain"] > 0 or expect(m.items[k - 1]["e"])[1] != []) for k in range(len(m.items))]
        for k in rng.shuffle([k for k, it in enumerate(m.items) if it["group"] and it["script"] is None and not close[k]]
                             )[:max(2, n // 9)]:
            wrong_commands(rng, m, k)
    late = HELD                                    # us from the end of an exchange to the latest end of the reading of its reports
    for k, it in enumerate(m.items):
        e = it["e"]
        tokens, opt, other, right, _ = expect(e)
        it["tokens"], it["opt"], it["other"] = tokens + e.get("tail", []), opt, other
        assert right == (it["answer"] != ["nothing"])
        how = rng.below(10)
        p = 200 if how < 4 else rng.between(200, 1500) if how < 8 else rng.between(1500, 12000)
        if it["before"]:
            p = LOADED + rng.below(5000)
        if k % 15 == 14:                           # a long pause: a computer that waits for a lost report is back in step
            p = 60000
        if late > HELD:                            # the computer may still wait for a report that does not come: let it end that
            p = max(p, late)
        if k and m.items[k - 1].get("pair"):       # the node takes the second answer only now, and the computer may be held just then
            p = max(p, HELD + 1000)
        if k and m.items[k - 1]["e"]["chain"]:     # not used: this frame begins inside the one before
            p = 200
        e["pause"] = p if it["pause"] is None else it["pause"]
        if it["group"]:
            mates = m.items[k + 1:k + it["group"]]
            low, high = [e["pause"] + times(e)[i] + sum(x["pause"] + times(x["e"])[i] for x in mates) for i in (0, 1)]
            early = times(m.items[k - 1]["e"])[1] if k else 0         # a report may come so long before the end of a frame
            it["wait"] = (early + high + HELD) // 1000 + (1 if opt else 25)
            late = late + 1000 * it["wait"] - low if opt else HELD
    return m.items


def main():
    kind, seed, n, folder = sys.argv[1], sys.argv[2].lower(), int(sys.argv[3]), sys.argv[4]
    if kind not in ("good", "faults") or n < 1:
        sys.exit("usage: dp.py <good|faults> <seed hex> <n> <folder>")
    int(seed, 16)
    items = build(Rng("dp/%s/%s/%d" % (kind, seed, n)), kind, n)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "partner.txt"), "w") as f:
        for it in items:
            e = it["e"]
            f.write("x %d %d %d %d %d %d %d %d %d %d %08x %03x %03x %d %d %d %d %s %s\n" % (
                e["pause"], e["T"], e["gap"], e["mark"], e["mode"], e["jitter"], e["space"], e["rel"], e["back"], e["fail"],
                e["seed"], e["head"], e["cx"], e["fault"], e["a"], e["b"], e["chain"], hexs(e["payload"]),
                hexs([x for i in range(len(e["payload"]) + 1) for u in e["urgents"] if u[0] == i for x in u])))
    with open(os.path.join(folder, "computer.txt"), "w") as f:
        f.write("\n".join(script_of(items)) + "\n")
    ex = []
    for it in items:
        e = it["e"]
        ex.append({"cat": e["cat"], "T": e["T"], "chain": e["chain"], "group": it["group"], "answer": it["answer"],
                   "tokens": [x for _, r in it["before"] for x in r] + it["tokens"], "opt": it["opt"], "other": it["other"],
                   "floats": it["floats"], "alts": it["alts"], "before": [x for _, r in it["before"] for x in r],
                   "frame": "%03x %s %s fault %d %d %d" % (e["head"], hexs(e["payload"]), e["urgents"], e["fault"], e["a"], e["b"])})
    with open(os.path.join(folder, "truth.json"), "w") as f:
        json.dump({"id": "dp", "kind": kind, "seed": seed, "n": n, "ex": ex}, f, indent=0, sort_keys=True)
        f.write("\n")


if __name__ == "__main__":
    main()

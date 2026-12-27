# inv_w1 시험의 목록을 씨앗에서 만드는 프로그램: 파트너의 x 줄, 컴퓨터가 할 일, 판정용 정답 (규격서만 보고 씀)
"""python3 lists/w1.py <good|faults> <seed hex> <n> <folder>

Writes partner.txt, computer.txt and truth.json. The meaning of the x lines is told at the top of g474/inv_w1.c, the kinds of
mistakes and their sorts in notes/w1.md. Every range of the text is used with both ends in turn, and so are the first wrong values.
"""
import json
import os
import random
import sys

END, RUN = 0x0F, 0xF0

# The partner's own times in ns. Where the text allows a little more, the rest is for the looks of the microcontroller (notes/w1.md).
LOOK = (10000, 15900)           # into a bit; the text: 10 to 16 us
STEP = (286350, 299850)         # start edge to start edge; the text: 286.2 to 300 us
DEV = (-340, 340)               # lateness of a change; the text: within 500 of 26 x k
DELAY = (100100, 999800)        # E to the answer; the text: 100 to 1000 us
JOIN = (260, 640)               # the node's start edge to ours; the text: 0.2 to 0.8 us
# Outside of the partner's own rules, but the text says what the node makes of it. The end that matters most stands first.
EARLY = (2000, 95000)           # E to the answer: the first falling edge after E counts
SLOW = (1099500, 1005000)       # E to the answer: up to E + 1100 us counts
WIDE = (399500, 300500)         # start edge to start edge: up to 400 us counts
SHIFT = 11000                   # lateness of a change: only the node's look 12 to 14 us after the bit begins counts
LATE = (1106000, 1400000)       # E to the answer: too late, the node decides at E + 1105 us at the latest
GAP = (406000, 900000)          # start edge to start edge: a missing end, the node decides at 405 us at the latest
GLITCH = (11300, 3000)          # a start bit so short that the node reads a 1 at 12 to 14 us
PULSE = (1497, 1400)            # us from the last rise to a short low: the 1500 us start again
# us from the last rise of a won frame to the free wire. The node's 100 ms begin 12 to 14 us after that rise, and W has to be high for 1500 us
IN_TIME = (98450, 95000)        # high for 1500 us at 99.950 ms: it starts
TOO_LATE = (98580, 99400)       # high for 1500 us at 100.080 ms: code 07

NONE, CUT, STOP, SHORT, WAIT = range(5)         # mistakes in a frame, as in g474/inv_w1.c

GOOD = ("answer", "win", "answer", "lose", "answer", "answer", "win", "answer", "lose", "four")
MISTAKES = {"check": 5, "end": 5, "bit": 7, "format": 16, "frame": 13, "silent": 1, "late": 1, "loose": 12, "clash": 9, "stuck": 4,
            "bad command": 8}                                   # and how many sorts of each there are
BUSY = ("stuck", "loose")       # W may be made busy in the pause before these, so the exchange before them has to be one of FIRM:
FIRM = ("answer", "win", "lose", "check", "bit", "format")      # after these W is let go for good, and the node knows it
CORNERS = 18                    # sorts of payloads in Maker.corner


class Dice:
    """The same numbers from the same seed in every version of Python: only getrandbits is used."""

    def __init__(self, seed):
        self.r = random.Random(seed)

    def below(self, n):
        return self.r.getrandbits(48) % n

    def pick(self, seq):
        return seq[self.below(len(seq))]

    def mixed(self, seq):
        seq = list(seq)
        for i in range(len(seq) - 1, 0, -1):
            j = self.below(i + 1)
            seq[i], seq[j] = seq[j], seq[i]
        return seq

    def cycle(self, seq):
        """Every value once in a mixed order, then all again in a new order."""
        while True:
            for v in self.mixed(seq):
                yield v

    def ends(self, first_other):
        """A range: first its two ends, then two values between, and so on."""
        lo, hi = sorted(first_other)
        while True:
            for v in first_other + (lo + self.below(hi - lo + 1), lo + self.below(hi - lo + 1)):
                yield v

    def lengths(self, most):
        """0 to most: of every six values three are 0, most and one next to them, the others take every value in turn."""
        each, near = self.cycle(range(most + 1)), self.cycle((1, most - 1))
        while True:
            for v in self.mixed([0, most, next(near), next(each), next(each), next(each)]):
                yield v


def rotl(b, n):
    n %= 8
    return ((b << n) | (b >> (8 - n))) & 0xFF


def check(h, data):
    c = 0
    for i, b in enumerate([h] + data):
        c ^= rotl(b, i)
    return c


def groups(data):
    """[length, value] of the longest groups of equal neighbours"""
    out = []
    for b in data:
        if out and out[-1][1] == b:
            out[-1][0] += 1
        else:
            out.append([1, b])
    return out


def chars(h, data, chkx=0, packs=None):
    """Section 4: the characters of a frame as pairs (K, byte). packs: other lengths of runs and single bytes than the longest groups."""
    out = [(0, h)]
    for n, b in packs or groups(data):
        out += [(1, RUN), (0, n), (0, b)] if n >= 3 else [(0, b)] * n
    return out + [(0, check(h, data) ^ chkx), (1, END)]


def bits(k, b, header, stop=1):
    """The eleven bits of a character in the order of the wire."""
    order = range(7, -1, -1) if header else range(8)
    return [0, k] + [(b >> i) & 1 for i in order] + [stop]


def reads(cs, mistake=NONE, at=0, sender=1):
    """What a receiver makes of a frame (sections 4 and 9): (0, header, payload) or (code, None, None)."""
    held, data, i = None, [], 0
    need = None                                                 # after RUN: "count", then "value"
    for i, (k, b) in enumerate(cs):
        if i == at and mistake in (CUT, WAIT):
            return 2, None, None
        if i == at and mistake in (STOP, SHORT):
            return 3, None, None
        if i == 0:
            if k or (b >> 5) & 1 != sender:
                return 4, None, None
        elif need == "count":
            if k or not 3 <= b <= 64:
                return 4, None, None
            count, need = b, "value"
        elif need == "value":
            if k:
                return 4, None, None
            data += [b] * count
            need = None
        elif k and b == END:
            if held is None:
                return 4, None, None
            return (1, None, None) if held != check(cs[0][1], data) else (0, cs[0][1], data)
        else:
            if held is not None:
                data.append(held)
                held = None
            if k and b != RUN:
                return 4, None, None
            if k:
                need = "count"
            else:
                held = b
        if len(data) > 64:
            return 4, None, None
    return 2, None, None


def fight(node, partner):
    """Section 6: two headers on the wire. (who loses, at which bit); who is None if both send the same bits."""
    for i in range(1, 11):
        if node[i] != partner[i]:
            return ("node" if node[i] else "partner"), i
    return None, 0


def hx(values):
    return "".join("%02x" % v for v in values)


class Frame:
    """One frame of the partner: its characters, its mistake, and its text in an x line."""

    def __init__(self, cs, text, mistake=NONE, at=0, value=0):
        self.cs, self.mistake, self.at = cs, mistake, at
        self.text = "%s %d %d %d" % (text, mistake, at, value)

    def header(self):
        k, b = self.cs[0]
        return bits(k, b, True, 0 if self.mistake == STOP and self.at == 0 else 1)

    def report(self, good):
        code, h, data = reads(self.cs, self.mistake, self.at)
        return [0x21 if good == 0x11 else 0x20, code] if code else [good, h, len(data)] + data


def right(h, data):
    return Frame(chars(h, data), "f %02x 00 %s" % (h, hx(data) or "-"))


def raw(cs, mistake=NONE, at=0, value=0):
    return Frame(cs, "c " + hx([v for c in cs for v in c]), mistake, at, value)


class Maker:
    def __init__(self, dice):
        d = self.d = dice
        self.lens, self.a_lens, self.j_lens = d.lengths(62), d.lengths(64), d.lengths(64)
        self.j_short = d.cycle(range(17))
        self.tags, self.a_heads, self.j_tags = d.cycle(range(128)), d.cycle(range(128)), d.cycle(range(32))     # P and T, or T alone
        self.shapes, self.a_shapes, self.j_shapes = [d.cycle(list(range(CORNERS)) + [CORNERS] * CORNERS) for _ in range(3)]
        self.time = {k: d.ends(r) for k, r in (("look", LOOK), ("step", STEP), ("dev", DEV), ("delay", DELAY), ("join", JOIN),
                                               ("early", EARLY), ("slow", SLOW), ("late", LATE), ("gap", GAP), ("glitch", GLITCH),
                                               ("pulse", PULSE), ("in time", IN_TIME), ("too late", TOO_LATE))}
        self.sort = {k: d.cycle(range(n)) for k, n in MISTAKES.items()}
        # A joined frame has a right header: the header alone decides who sends on.
        self.sort.update({k: d.cycle(v) for k, v in (("j check", range(5)), ("j end", range(5)), ("j bit", (1, 2, 3, 5, 6)),
                                                     ("j format", range(1, 16)), ("wins", range(5)), ("second", range(3)),
                                                     ("mark", range(7)), ("rest", range(2)), ("pull", range(2)))})
        self.lines, self.exchanges = [], []

    # -- payloads

    def unlike(self, n):
        """n bytes without equal neighbours"""
        out = [self.d.below(256)]
        while len(out) < n:
            out.append((out[-1] + 1 + self.d.below(255)) & 0xFF)
        return out[:n]

    def with_check(self, h, n, last, want=None):
        """n bytes that end with a group of `last` equal ones. The check has the value of this group, or the value `want`."""
        while True:
            out = self.unlike(n - last + 1)
            out += out[-1:] * (last - 1)
            value = out[-1] if want is None else want
            out[0] = 0
            out[0] = rotl(value ^ check(h, out), 7)             # position 1: turned back by one place
            if check(h, out) == value and groups(out)[-1][0] == last:
                return out

    def corner(self, way, h, most):
        """The ends of all ranges of section 4, and bytes that could be mixed up with the header, the check, a count or a mark."""
        d = self.d
        x, y = self.unlike(2)
        few = 4 + d.below(5)
        return [
            lambda: [],
            lambda: [x],
            lambda: [x] * 2,                                    # the longest group that is no run
            lambda: [x] * 3,                                    # the shortest run
            lambda: [x] * most,                                 # the longest run
            lambda: self.unlike(most),                          # the most characters
            lambda: [x] * (most - 1) + [y],
            lambda: [x] + [y] * (most - 1),
            lambda: [v for v in self.unlike(most) for _ in range(2)][:most],            # pairs only: no run at all
            lambda: [v for v in self.unlike(most) for _ in range(3)][:most],            # the most runs
            lambda: [x] * 3 + self.unlike(most - 6) + [y] * 3,  # a run first and last
            lambda: [h] * 2 + self.unlike(few),                 # together with the header three equal bytes
            lambda: self.with_check(h, few, 2),                 # together with the check three equal bytes
            lambda: self.with_check(h, few + 3, 3 + d.below(3)),                        # a run, then the check with its value
            lambda: self.with_check(h, few, 1, (END, RUN)[d.below(2)]),                 # the check looks like a mark
            lambda: [(END, RUN)[(i + x) & 1] for i in range(few)],                      # data that looks like marks
            lambda: [RUN] * 3 + [END] * 3 + [3] * 3,            # runs of them, and a count that is its value
            lambda: self.with_check(h, few, 1),                 # together with the check two equal bytes
        ][way]()

    def mixture(self, n):
        """n bytes in groups of any length"""
        d, out = self.d, []
        while len(out) < n:
            m = d.pick((1, 1, 2, 2, 3, 3, 4, 15, 5 + d.below(12), 1 + d.below(64)))
            out += [d.pick((0x00, 0xFF, END, RUN, d.below(256), d.below(256), d.below(256), d.below(256)))] * m
        return out[:n]

    def payload(self, h, lengths, shapes, most):
        """For a frame with the header h that is read to its end: every corner in turn, between them mixtures of every length."""
        way = next(shapes)
        return self.corner(way, h, most) if way < CORNERS else self.mixture(next(lengths))

    def command(self, least=0, seen=True):
        """Header and data of a command. The header has a P of `least` or more. seen: the partner reads the frame to its end."""
        v = next(self.tags)
        while v >> 5 < least:
            v = next(self.tags)
        h = (v >> 5) << 6 | (v & 31)
        return h, self.payload(h, self.lens, self.shapes, 62) if seen else self.mixture(4 + self.d.below(20))

    def answer_head(self):
        v = next(self.a_heads)
        return (v >> 5) << 6 | 0x20 | (v & 31)

    def answer(self):
        h = self.answer_head()
        return right(h, self.payload(h, self.a_lens, self.a_shapes, 64))

    def joint(self, h, win, alone=False):
        """A right partner frame that wins or loses against the node's header h. alone: the only one in its exchange, so it may be long."""
        p = self.d.below(h >> 6) if win else (h >> 6) + self.d.below(4 - (h >> 6))
        head = p << 6 | 0x20 | next(self.j_tags)
        if not win:
            return right(head, [])                              # nobody gets to see what follows the header
        return right(head, self.payload(head, self.j_lens, self.j_shapes, 64) if alone else self.mixture(next(self.j_short)))

    def odd_packs(self, h, way):
        """Runs that are not the longest groups: a receiver does not test how runs were packed."""
        d = self.d
        x, y = d.below(256), d.below(255)
        y += y >= x
        packs = [[[1, x]] * 5 + [[3, y]], [[3, x], [3, x], [1, y]], [[3, x], [1, x], [1, x], [2, y]], [[1, x], [4, x], [1, x], [30, y], [28, y]]][way]
        data = [b for n, b in packs for _ in range(n)]
        f = raw(chars(h, data, packs=packs))
        assert reads(f.cs) == (0, h, data)
        return f

    # -- wrong frames

    def bad_format(self, way, h):
        """Each kind of bad format of section 9."""
        d = self.d
        data = d.mixed(range(256))[:1 + d.below(8)]
        cs = chars(h, data)
        at = 1 + d.below(len(cs) - 1)                           # before this character something wrong is put in
        single = d.mixed(range(256))
        if way == 0:
            cs[0] = (1, h)                                      # K = 1 in the header
        elif way == 1:
            cs[0] = (0, h & 0xDF)                               # S = 0
        elif way == 2:                                          # an unknown mark, at any place
            cs.insert(at, (1, (0x0E, 0xF1, 0x00, 0xFF, 0x8F, 0x70, 0x1F)[next(self.sort["mark"])]))
        elif way in (3, 4):                                     # a mark where the count belongs
            cs[at:at] = [(1, RUN), (1, RUN if way == 3 else END)]
        elif way in (5, 6):                                     # a mark where the value belongs
            cs[at:at] = [(1, RUN), (0, d.pick((3, 64))), (1, RUN if way == 5 else END)]
        elif way in (7, 8, 9, 10):                              # a wrong count
            cs[at:at] = [(1, RUN), (0, (2, 65, d.below(2), d.pick((255, 66 + d.below(190))))[way - 7]), (0, d.below(256))]
        elif way == 11:                                         # 65 bytes, one by one
            data = single[:65]
            cs = [(0, h)] + [(0, b) for b in data] + [(0, check(h, data)), (1, END)]
        elif way == 12:                                         # 65 bytes, the run comes last
            data = single[:1] + [single[1]] * 64
            cs = chars(h, data)
        elif way == 13:                                         # 65 bytes, the single one comes last: found at the check
            data = [single[1]] * 64 + single[:1]
            cs = chars(h, data)
        elif way == 14:                                         # END without a check byte, after the header
            cs = [(0, h), (1, END)]
        else:                                                   # END without a check byte, after a run
            cs = [(0, h), (1, RUN), (0, d.pick((3, 64))), (0, d.below(256)), (1, END)]
        assert reads(cs)[0] == 4
        if next(self.sort["rest"]):                             # sometimes nothing comes after the wrong place
            cs = next(cs[:m] for m in range(1, len(cs) + 1) if reads(cs[:m])[0] == 4)
        return raw(cs)

    def bad_frame(self, kind, way, h):
        """A frame with the header h and one mistake that gives the code of kind."""
        d = self.d
        data = self.mixture(d.below(20))
        cs = chars(h, data)
        last = len(cs) - 1
        text = "f %02x 00 %s" % (h, hx(data) or "-")
        if kind == "check":
            x = (0x01, 0x80, 0xFF, 1 << d.below(8), 1 + d.below(255))[way]
            return Frame(chars(h, data, x), "f %02x %02x %s" % (h, x, hx(data) or "-"))
        if kind == "end":
            at = (last, 1, 1 + d.below(last), last, 1 + d.below(last))[way]
            return Frame(cs, text, CUT, at) if way < 3 else Frame(cs, text, WAIT, at, next(self.time["gap"]))
        if kind == "bit":
            if way == 6:                                        # an unknown mark with a low stop bit: 03 goes before 04
                at = 1 + d.below(last)
                cs.insert(at, (1, d.pick((0x00, 0x8F, 0x55))))
                return raw(cs, STOP, at)
            if way in (4, 5):
                return Frame(cs, text, SHORT, 0 if way == 4 else 1 + d.below(last), next(self.time["glitch"]))
            return Frame(cs, text, STOP, (0, last, last - 1, 1 + d.below(last))[way])
        return self.bad_format(way, h)

    # -- x lines and what has to come of them

    def line(self, h, joins, answer, **k):
        """k: look, delay, steps, dev, hold (us, kind, at, before, last), clash (character, bit, from, to, on)"""
        t = self.time
        words = [k["look"] if "look" in k else next(t["look"])]
        words += k["steps"] if "steps" in k else [next(t["step"]), next(t["step"])]
        words += [20000 + v for v in (k["dev"] if "dev" in k else (next(t["dev"]), next(t["dev"])))]
        words.append(k["delay"] if "delay" in k else next(t["delay"]))
        words += k.get("hold", (0, 0, 0, 0, 0)) + k.get("clash", (0, 0, 0, 0, 0)) + (len(joins),)
        text = "x " + " ".join(map(str, words))
        for f in joins:
            who, at = fight(bits(0, h, True), f.header())
            text += " %d %d %s" % (next(t["join"]), at if who == "node" and at < 10 else 11, f.text)
        self.lines.append(text + (" 1 " + answer.text if answer else " 0"))
        return len(self.lines) - 1

    def add(self, kind, cmd, x, starts, seen, reports, waits=False, after=1600):
        """starts: for each start of the node 'won', 'alone' or the bit at which we lose; seen: the characters of the node's frame that
        the partner reads to their end; waits: the command has to be at the node before the exchange before it is over; after: the
        longest pause in us from the last rise to the next start, if its command waits. It is None if we do not know it.
        1600: W has been high for 1500 us after the final report (section 8)."""
        self.exchanges.append({"kind": kind, "cmd": hx(cmd), "x": x, "starts": starts, "seen": ["%d%02x" % c for c in seen],
                               "reports": [hx(r) for r in reports], "waits": waits, "after": after})

    def play(self, kind, h, data, joins, answer, last=None, waits=False, **k):
        """What both sides have to do: section 6 for each start, then the node's frame and the report `last` (none: that of the answer)."""
        starts, reports, node = [], [], chars(h, data)
        if last is None and answer is not None:
            last = answer.report(0x10)
        for f in joins:
            who, at = fight(bits(0, h, True), f.header())
            if who == "node":
                starts.append("won")
                reports.append(f.report(0x11))
                assert at != 10 or reports[-1] == [0x21, 3]
            else:
                assert who == "partner"
                starts.append(at)
                break
        seen = node
        if len(starts) == 4 and starts[-1] == "won":
            seen, last = [], [0x20, 6]
        elif not starts or starts[-1] == "won":
            starts.append("alone")
        # After code 05 the report comes up to E + 1605 us, the start 100 us later; W has been high since E - 26 us.
        self.add(kind, [1, h, len(data)] + data, self.line(h, joins, answer, **k), starts, seen, reports + [last], waits,
                 1731 if kind == "silent" else 1600)

    # -- whole exchanges

    def make(self, kind):
        d = self.d
        sort = next(self.sort[kind]) if kind in MISTAKES else 0
        if kind == "bad command":
            self.bad_command(sort)
        elif kind == "answer":
            h, data = self.command()
            self.play(kind, h, data, [], self.answer())
        elif kind == "lose":                                    # our frame starts with the node's and loses
            h, data = self.command()
            self.play(kind, h, data, [self.joint(h, False)], self.answer())
        elif kind == "win":                                     # one to three partner frames win, sometimes a later one loses
            h, data = self.command(1)
            wins = (1, 1, 2, 3, 3)[next(self.sort["wins"])]
            joins = [self.joint(h, True, wins == 1) for _ in range(wins)]
            if next(self.sort["second"]) == 0:
                joins.append(self.joint(h, False))
            self.play(kind, h, data, joins, self.answer())
        elif kind == "four":                                    # the node loses four times and gives up
            h, data = self.command(1, False)
            self.play(kind, h, data, [self.joint(h, True) for _ in range(4)], None)
        elif kind in ("check", "end", "bit", "format"):
            h, data = self.command()
            self.play(kind, h, data, [], self.bad_frame(kind, sort, self.answer_head()))
        elif kind == "frame":
            self.wrong_partner_frame(sort)
        elif kind == "silent":
            h, data = self.command()
            self.play(kind, h, data, [], None, [0x20, 5])
        elif kind == "late":
            h, data = self.command()
            self.play(kind, h, data, [], right(self.answer_head(), self.unlike(d.below(9))), [0x20, 5], delay=next(self.time["late"]))
        elif kind == "loose":
            self.loose(sort)
        elif kind == "clash":                                   # we pull a 1 of the node low, after its header
            h, data = self.command(0, False)
            at, bit = self.one_bit(h, data, sort % 3, sort // 3)
            pull = (11600, 14600) if next(self.sort["pull"]) else (1000 + d.below(9500), 15500 + d.below(9000))     # its look, or more
            line = self.line(h, [], None, clash=(at, bit) + pull + (0,))
            self.add(kind, [1, h, len(data)] + data, line, ["alone"], chars(h, data)[:at], [[0x20, 8]])
        else:                                                   # stuck: W is never high for 1.5 ms within 100 ms
            h, data = self.command(sort & 1, False)
            joins = [self.joint(h, True)] if sort & 1 else []   # odd: the repeat after a lost start finds W stuck
            at, after = 100 + d.below(1100), 1600
            hold = 125000 + d.below(5000)                       # we do not see when the 100 ms begin: the computer may be late
            if sort == 1:                                       # they begin with the end of our frame. Report and start: 600 us more
                free = next(self.time["too late"])
                hold, after = free - at, max(1600, 100614 - free)
            line = self.line(h, joins, None, hold=(hold, 1 + (sort >> 1), at, len(joins), 1))
            self.add(kind, [1, h, len(data)] + data, line, ["won"] * len(joins), [], [f.report(0x11) for f in joins] + [[0x20, 7]], True,
                     after)

    def wrong_partner_frame(self, sort):
        """A partner frame wins and has a mistake. Then the node repeats its frame."""
        d = self.d
        h, data = self.command(1, sort != 10)
        if sort in (11, 12):                                    # it wins without a smaller P, because it has S = 0 as well
            while not h & 31:
                h, data = self.command(1)
        if sort == 11:                                          # the same header as the node's, but a low stop bit
            joins = [raw(chars(h, self.unlike(3)), STOP, 0)]
        elif sort == 12:                                        # one 1 of T is missing: the node loses there, and S = 0 is bad format
            joins = [raw(chars(h ^ d.pick([1 << i for i in range(5) if h >> i & 1]), self.unlike(3)))]
        else:
            which = ("check", "end", "bit", "format", "format", "bit", "end", "check", "format", "format", "format")[sort]
            joins = [self.bad_frame(which, next(self.sort["j " + which]), d.below(h >> 6) << 6 | 0x20 | next(self.j_tags))]
            if sort == 10:                                      # four lost starts, wrong and right frames mixed
                joins = d.mixed(joins + [self.joint(h, True) for _ in range(3)])
        self.play("frame", h, data, joins, None if len(joins) == 4 else self.answer())

    def one_bit(self, h, data, where, which):
        """A 1 of the node's frame after the header: in its first character, in END or anywhere; the first 1, the stop bit or any."""
        d, node = self.d, chars(h, data)
        at = (1, len(node) - 1, 1 + d.below(len(node) - 1))[where]
        sent = bits(node[at][0], node[at][1], False)
        ones = [i for i in range(1, 11) if sent[i]]
        return at, (ones[0], 10, d.pick(ones))[which]

    def loose(self, sort):
        """The partner leaves its own rules, but the text says that the node takes it: a right report."""
        d = self.d
        again = sort in (9, 11)
        h, data = self.command(1 if again else 0)
        joins, answer, waits, k = [self.joint(h, True)] if again else [], self.answer(), False, {}
        if sort == 0:
            k["delay"] = next(self.time["early"])
        elif sort == 1:
            k["delay"] = next(self.time["slow"])
        elif sort == 2:                                         # gaps up to 400 us
            k["steps"] = d.mixed((WIDE[0], WIDE[1] + d.below(WIDE[0] - WIDE[1])))
        elif sort == 3:                                         # each bit is steady around the node's look only
            k["look"], k["dev"] = 13000, d.pick(((SHIFT, -SHIFT), (-SHIFT, SHIFT)))
        elif sort in (4, 5):                                    # the runs are not the longest groups
            answer = self.odd_packs(self.answer_head(), (sort - 4) * 2 + d.below(2))
        elif sort in (6, 7):                                    # we pull a 1 of the node low, but not when it looks
            at, bit = self.one_bit(h, data, d.below(3), d.below(3))
            k["look"], pull = (13500, (1000, 11300)) if sort == 6 else (13000, (14600, 20000))
            k["clash"] = (at, bit) + pull + (1,)
        elif sort in (8, 9):                                    # a short low just before the 1500 us are over
            k["hold"], waits = (3 + d.below(28), 1, next(self.time["pulse"]), len(joins), 0), True
        elif sort == 10:                                        # W is busy for a while
            k["hold"], waits = (2000 + d.below(58000), 1 + d.below(2), 100 + d.below(1100), 0, 0), True
        else:                                                   # W gets free just before the 100 ms are over
            at = 100 + d.below(1100)
            k["hold"], waits = (next(self.time["in time"]) - at, 1, at, 1, 0), True
        self.play("loose", h, data, joins, answer, None, waits, **k)

    def bad_command(self, sort):
        """Section 10: a first byte other than 01, S = 1, or N above 62."""
        d = self.d
        if sort < 3:
            cmd = [(0x00, 0x02, d.pick((0xFF, 0x10, 0x81, 3 + d.below(253))))[sort]]
        else:
            n = (0, 62, 63, 255, 63 + d.below(193))[sort - 3]
            h = d.below(256)
            h = h | 0x20 if sort < 5 or (sort == 7 and d.below(2)) else h & 0xDF
            cmd = [1, h, n] + self.mixture(n)
        self.add("bad command", cmd, None, [], [], [[0x20, 9]], after=None)


def kinds(d, kind, n):
    """Which exchanges come, in their order."""
    if kind == "good":
        return d.mixed([GOOD[i % 10] for i in range(n)])
    names = d.mixed(MISTAKES)
    if n < 100:
        wrong = [names[i % len(names)] for i in range(n // 2)]
    else:                                                       # five of each mistake, then one of each sort, then those with many sorts
        sorts = d.mixed([name for name in names for _ in range(MISTAKES[name] - 5)])
        many = d.cycle([name for name in names if MISTAKES[name] > 5])
        wrong = (names * 5 + sorts)[:max(5 * len(names), n // 2)]
        wrong += [next(many) for _ in range(n // 2 - len(wrong))]
    rest = d.mixed([k for k in wrong if k not in BUSY] + [GOOD[i % 10] for i in range(n - len(wrong))])
    firm = [k for k in rest if k in FIRM]
    out = [[firm.pop(), k] for k in wrong if k in BUSY]
    out += [[k] for k in firm] + [[k] for k in rest if k not in FIRM]
    return [k for block in d.mixed(out) for k in block]


def computer(d, exchanges):
    """The computer's steps: one command at a time, or up to three ahead, or a command in two parts."""
    out = ["L 250"]
    i = 0
    while i < len(exchanges):
        ahead = d.pick((1, 1, 2, 3))
        while i + ahead < len(exchanges) and exchanges[i + ahead]["waits"]:
            ahead += 1                                          # its command has to be there before W gets busy
        group = exchanges[i:i + ahead]
        if d.below(4) == 0:
            out.append("W %d" % (1 + d.below(4)))
        for j, e in enumerate(group):
            cmd = e["cmd"]
            e["early"] = j > 0
            if len(group) == 1 and len(cmd) > 2 and d.below(4) == 0:
                cut = 2 * (1 + d.below(len(cmd) // 2 - 1))
                out += ["S " + cmd[:cut], "W %d" % (1 + d.below(4)), "S " + cmd[cut:]]
            else:
                out.append("S " + cmd)
        for e in group:
            out.append("R %d" % (sum(len(r) for r in e["reports"]) // 2))
        i += len(group)
    return out


def main():
    kind, seed, n, folder = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3]), sys.argv[4]
    if kind not in ("good", "faults"):
        sys.exit("good or faults")
    d = Dice(seed * 4 + ("good", "faults").index(kind))
    m = Maker(d)
    for name in kinds(d, kind, n):
        m.make(name)
    steps = computer(d, m.exchanges)
    os.makedirs(folder, exist_ok=True)
    for name, text in (("partner.txt", "\n".join(m.lines) + "\n"), ("computer.txt", "\n".join(steps) + "\n"),
                       ("truth.json", json.dumps({"id": "w1", "kind": kind, "seed": sys.argv[2], "n": n,
                                                  "exchanges": m.exchanges}, indent=0) + "\n")):
        with open(os.path.join(folder, name), "w") as f:
            f.write(text)


if __name__ == "__main__":
    main()

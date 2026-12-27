# inv_cb 시험의 목록을 씨앗에서 만드는 프로그램: 파트너의 x 줄, 컴퓨터가 할 일, 판정용 정답 (규격서만 보고 씀)
"""python3 lists/cb.py <good|faults> <seed hex> <n> <folder>

Writes partner.txt, computer.txt and truth.json. The meaning of the x lines is told at the top of g474/inv_cb.c, the kinds of
mistakes and their sorts in notes/cb.md. One exchange is one request of the partner, together with the commands that act before it.
Every range of the text is used with both of its ends in turn, and so are the first wrong values.
"""
import json
import os
import random
import sys

ZERO, ONE, END = 12, 24, 48

# The partner's own times in ns. Where the text allows a little more, the rest is for the microcontroller and the slow rise (notes/cb.md).
PERIOD = (27640, 27960)         # fall to fall; the text: 27.5 to 28.1 us
LOW = (13450, 14050)            # the text: 13.4 to 14.4 us
SPACE = (330400, 369800)        # last rise to next fall; the text: 330 to 370 us
# Outside of the partner's own limits, but the text says that the node takes it or must not notice it. The end that matters most first.
WIDE_PERIOD = (39850, 27640)    # up to 40 us belong to the same burst (section 1)
WIDE_SPACE = (96650, 984900)    # with the low time before it: 110 us or more, less than 1.0 ms (section 1)
NOISE = (102, 995)              # falling edges on REQ that the node ignores: from 100 us after the request, and from there until 1.0 ms
                                # after the last falling edge of the answer, or of the request if there is no answer (section 5)
STILL_LOW = 1500                # us after the answer: REQ is still low when the node becomes idle, and that is no falling edge
QUICK = (1005, 1500)            # the next request: the node is idle after 1.0 ms
# Pauses in us, from the last falling edge of the exchange before
AFTER_ANSWER = (2001, 3000)     # the text: at least 2 ms
NO_ANSWER = (4001, 5000)        # the text: at least 4 ms
QUEUED = (2250, 12000)          # a short command that waits in the queue acts at most 1.0 + 1.2 ms after the answer (section 6) ...
NEXT_QUEUED = 1200              # ... and each one behind it 1.2 ms later
HELD = 18000                    # the computer may be held so long (15.1 ms seen on the board)
QUEUE = 4                       # bytes that wait at the node; the rest waits with the computer until the node takes some
COMMAND = (26000, 33000)        # the computer needs time for its next command, also if it is held
EACH_BYTE = 150                 # and 1.2 ms more for every eight bytes of it
STUCK = (2, 21)                 # ms for which REQ stays low

# kinds of mistakes, and how many sorts of each there are
MISTAKES = {"burst": 12, "no end": 4, "odd bits": 4, "size": 7, "check": 4, "control": 9, "stuck": 2, "bad command": 15, "loose": 5,
            "noise": 8, "wrong T": 4, "quick": 6}
BEFORE_QUICK = ("answer", "none", "half", "burst", "no end", "check")   # the exchange before a quick request, in turn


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

    def cycle(self, seq, early=()):
        """Every value once in a mixed order, then all again in a new order; the values of early come first."""
        values = list(early) + [v for v in self.mixed(seq) if v not in early]
        while True:
            for v in values:
                yield v
            values = self.mixed(seq)

    def ends(self, first_other):
        """A range: first its two ends, then two values between, and so on."""
        lo, hi = sorted(first_other)
        while True:
            for v in first_other + (lo + self.below(hi - lo + 1), lo + self.below(hi - lo + 1)):
                yield v

    def pairs(self, first_other):
        """Two values of a range that come in turn on the wire: one end, the other end, both ends, two values between."""
        a, b = first_other
        between = self.ends(first_other)
        while True:
            for pair in ((a, a), (b, b), (a, b)):
                yield pair
            next(between), next(between)
            yield next(between), next(between)

    def long(self):
        """4 to 60: every second value is 60, the others come in turn."""
        for v in self.cycle(range(4, 60), (59,)):
            yield 60
            yield v

    def data(self, n):
        style = self.below(8)
        if style == 0:
            return [self.pick((0x00, 0xFF, 0x80, 0x01, 0x55, 0xAA))] * n
        return [self.pick((0x00, 0xFF, 0x41, 0x46, self.below(256), self.below(256), self.below(256), self.below(256))) for _ in range(n)]


def check(body):
    k = 0
    for i, b in enumerate(body):
        k ^= ((b << (i % 8)) | (b >> (8 - i % 8))) & 0xFF
    return k


def hx(values):
    return "".join("%02x" % v for v in values)


class Request:
    """One frame on REQ, right in everything until something is changed."""

    def __init__(self, c, data, own_t=None):
        self.c, self.data, self.t, self.kx = c, data, own_t, 0          # own_t: None = the partner's count
        self.raw, self.bits = None, 0
        self.end, self.zero, self.one = END, (ZERO, ZERO), (ONE, ONE)
        self.odd = self.length = self.hold = 0
        self.noise, self.late = (0, 0), (0, 0)          # falling edges that are no request, after it and after the answer: when, how many
                                                        # (255: REQ stays low, 254: REQ repeats the answer)
        self.wide = ""
        self.error = 0                                  # what the node has to find (section 7)

    def size(self):
        return 8 * (len(self.raw) if self.raw is not None else len(self.data) + 4)

    def words(self, time, wait):
        period, space = time[self.wide + "period"], time[self.wide + "space"]
        words = (wait, 3000) + next(period) + (next(time["low"]),) + next(space)
        words += self.zero + self.one + (self.end, self.odd, self.length, self.hold) + self.noise + self.late
        return list(words) + [1 if self.c == 0x80 and not self.error else 0]

    def frame(self):
        frame = "b " + (hx(self.raw) or "-") if self.raw is not None else "f %02x %s %02x %s" % (
            self.c, "-" if self.t is None else "%04x" % self.t, self.kx, hx(self.data) or "-")
        return frame + " %d" % self.bits


class Maker:
    """Follows the node by the text: what is loaded, which fault is armed. Makes one exchange after the other."""

    def __init__(self, dice, n):
        d = self.d = dice
        self.loaded, self.fault = None, 0
        self.short, self.a_short, self.long, self.a_long = d.cycle(range(4)), d.cycle(range(4)), d.long(), d.long()
        self.want_long = ["answer", "request"]                          # 60 data bytes have to come early in every list
        self.faults, self.second = d.cycle((1, 2, 3), (3,)), d.cycle(range(4), (0,))
        self.time = {k: d.ends(r) for k, r in (
            ("low", LOW), ("quick", QUICK), ("after answer", AFTER_ANSWER), ("no answer", NO_ANSWER), ("queued", QUEUED),
            ("command", COMMAND), ("stuck", STUCK))}
        self.time.update({k: d.pairs(r) for k, r in (
            ("period", PERIOD), ("space", SPACE), ("wide period", WIDE_PERIOD), ("wide space", WIDE_SPACE))})
        self.sort = {k: d.cycle(range(m)) for k, m in MISTAKES.items()}
        self.sort["burst"] = d.cycle(range(12), d.mixed(range(6)))      # the lengths that R6 names come first
        self.sort.update({k: d.cycle(range(m)) for k, m in (
            ("place", 4), ("early", 3), ("follow", 3), ("flip", 2), ("load", 2), ("arm", 4), ("again", 3), ("half", 5))})
        self.resets = {}                                                # for each kind of exchange: one of four asks for a new count
        self.lines, self.exchanges = [], []                             # a line: [its numbers, its frame]
        self.half = None                                                # the rest of a command that a request has interrupted
        self.quiet_from = n - n // 4                                    # no new reference event from here on: T gets large

    # -- the computer's commands

    def command(self, cmd, reply):
        return {"cmd": hx(cmd), "reply": hx(reply)}

    def load(self, data):
        self.loaded = data
        return self.command([0x41, len(data)] + data, [0x61, len(data)])

    def arm(self, k):
        self.fault = k
        return self.command([0x46, k], [0x66, k])

    def answer_data(self):
        return self.d.data(next(self.a_long if self.d.below(25) == 0 else self.a_short))

    def request(self, kind):
        """A right request. The first two come before the first reference event."""
        d, i = self.d, len(self.exchanges)
        turn = next(self.resets.setdefault(kind, d.cycle(range(4), (0,)))) if 2 <= i < self.quiet_from else 1
        return Request(0x00 if turn else 0x80, d.data(next(self.long if d.below(25) == 0 else self.short)))

    # -- one exchange

    def add(self, kind, cmds, q, mistake=False):
        """q: the request. Works out what has to come and how long the partner waits before it."""
        ex, t = self.exchanges, self.time
        before = ex[-1] if ex else None
        length = sum(len(c["cmd"]) for c in cmds) // 2
        given = None                                                    # when the computer gives the commands: when the node is idle ...
        if cmds and before is not None and before["answer"] is not None and length <= 8:
            way = next(self.sort["early"])                              # ... or while the answer before is on the wires ...
            if way == 0 and len(ex) > 1 and not before["cmds"] and not ex[-2]["hold"]:
                given = "request"                                       # ... or already the request before it
            elif way < 2:
                given = "answer"
        if before is None:
            wait = 22000
        elif kind == "quick":
            wait = next(t["quick"])
            if before["answer"] is None:                                # nobody waits 3 ms for an answer
                self.lines[-1][0][1] = 500
        elif given:
            wait = next(t["queued"]) + NEXT_QUEUED * (len(cmds) - 1)
            if length > QUEUE:                                          # the rest comes only after the answer, and the computer may be held then
                wait = max(wait, HELD + QUEUED[0] + NEXT_QUEUED * (len(cmds) - 1))
        elif cmds:
            wait = next(t["command"]) + EACH_BYTE * length
        else:
            wait = next(t["after answer" if before["answer"] is not None else "no answer"])
        if before is not None:
            wait += before["hold"]
        e = {"kind": kind, "mistake": mistake, "cmds": cmds, "given": given, "hold": q.hold, "x": len(self.lines),
             "t": "own" if q.t is None and q.raw is None else q.t, "error": q.error, "ref": q.c == 0x80 and not q.error, "answer": None}
        if q.error:
            e["reports"] = ["45%02x" % q.error]
        else:
            e["reports"] = ["52%02xTTTT%02x%s" % (q.c, len(q.data), hx(q.data))]
            if self.loaded is None:
                e["reports"].append("4e")
            else:
                e["answer"] = {"c": q.c, "data": hx(self.loaded), "fault": self.fault}
                e["reports"].append("53%02xTTTT" % self.fault)
                if not self.fault:
                    self.loaded = None
                self.fault = 0
        self.lines.append([q.words(t, wait), q.frame()])
        ex.append(e)

    def rest(self):
        """The rest of the command that the request before has interrupted, if any."""
        if self.half is None:
            return []
        (rest, reply, data, k), self.half = self.half, None
        if data is not None:
            self.loaded = data
        else:
            self.fault = k
        return [self.command(rest, reply)]

    def ready(self):
        """Commands after which an answer is loaded."""
        cmds = self.rest()
        return cmds if self.loaded is not None else cmds + [self.load(self.answer_data())]

    def with_end(self, cmds):
        """The next answer needs its end mark, so that the partner knows at once when it is over."""
        return cmds + [self.arm(self.d.pick((0, 1, 3)))] if self.fault == 2 else cmds

    def good(self, kind, plain):
        """plain: a quick request comes next"""
        d, long = self.d, False
        if kind == "answer":                                            # also the repeat after a faulty answer
            if "answer" in self.want_long and self.half is None and len(self.exchanges) > 1:
                cmds, long = [self.load(d.data(60))], True
                self.want_long.remove("answer")
            else:
                cmds = self.ready()
            cmds = self.with_end(cmds) if plain else cmds
        elif kind == "none":                                            # no answer is loaded, or the one that is left
            cmds = self.rest()
            if d.below(3) == 0:                                         # without an answer the armed fault has to wait
                cmds.append(self.arm(next(self.faults)))
            cmds = self.with_end(cmds) if plain else cmds
        elif kind == "fault":                                           # the answer gets a fault that the computer wants
            cmds, new = self.rest(), self.ready()                       # the rest of an interrupted command has to come first
            new.insert(d.below(len(new) + 1), self.arm(next(self.faults)))
            cmds += new
            if next(self.sort["again"]) == 0:                           # a second 46 replaces the first; 0 disarms
                cmds.append(self.arm(next(self.second)))
        elif kind == "again":                                           # a second load replaces the first
            cmds = self.ready() + [self.load(self.answer_data())]
        else:                                                           # half: the request comes in the middle of a command
            cmds, sort = self.rest(), 0 if plain else next(self.sort["half"])
            if sort == 4:                                               # 46 is taken, k is not: the answer and its fault stay as they are
                cmds += self.ready()
                k = next(self.faults)
                cmd, cut, self.half = [0x46], 1, ([k], [0x66, k], None, k)
            else:                                                       # 41 is taken: no answer is loaded any more
                data = d.data(2 + d.below(6))
                cmd = [0x41, len(data)] + data
                cut = (1 + d.below(len(cmd) - 1), 1, 2, len(cmd) - 1)[sort]
                self.loaded, self.half = None, (cmd[cut:], [0x61, len(data)], data, 0)
            cmds.append(self.command(cmd[:cut], []))
        q = self.request(kind)
        if kind == "answer" and not long and "request" in self.want_long and len(self.exchanges) > 1:
            q.data = d.data(60)
            self.want_long.remove("request")
        self.add(kind, cmds, q)

    def edges(self, end, most):
        """Up to `most` falling edges, 28 us apart: the first of them at one end of NOISE, or the last one at the other end."""
        n = 1 + self.d.below(most)
        return (NOISE[1] - 28 * (n - 1) if end else NOISE[0]), n

    def wrong_request(self, kind, sort, plain):
        """Section 7. Nothing may change by it: the next right requests show that. plain: nothing comes after it"""
        d = self.d
        q = self.request(kind)
        q.c = 0x80 * next(self.sort["flip"])                            # half of them ask for a new reference event
        bits = q.size()
        if kind == "burst":
            n = (9, 15, 21, 27, 45, 51, 1, 18, 36, 52 + d.below(20), 1 + d.below(9), 27 + d.below(19))[sort]
            place = (1, bits, bits + 1, 1 + d.below(bits))[next(self.sort["place"])]
            q.odd = bits + 1 if sort in (4, 5) else place
            q.length, q.error = n, 1
        elif kind == "no end":                                          # after all bits, after some whole bytes, or after any bit
            q.end, q.error = 0, 2
            q.bits = (0, 8 * (1 + d.below(bits // 8 - 1)), 1, 1 + d.below(bits - 1))[sort]
        elif kind == "odd bits":
            if sort < 2:                                                # one bit more, or one bit less than the shortest frame
                q.raw = [q.c, 0, 0]
                q.raw += [check(q.raw), 0xFF * d.below(2)]
                q.bits = 33 - 2 * sort
            else:
                q.bits = 1 + d.below(bits - 1 if sort == 2 else 31)
                q.bits -= q.bits % 8 == 0
            q.error = 3
        elif kind == "size":
            if sort == 0:                                               # an end mark alone
                q.raw = []
            elif sort == 1:                                             # 65 bytes: found at the 513th bit
                q.raw = [q.c, 0, 0] + d.data(61)
                q.raw.append(check(q.raw))
            else:                                                       # 3, 2, 1 bytes with a right check, 3 with a wrong one, 3 with a wrong C
                q.raw = [0x55 if sort == 6 else q.c, 0][:{3: 1, 4: 0}.get(sort, 2)]
                q.raw.append(check(q.raw) ^ (0x10 if sort == 5 else 0))
            q.error = 4
        elif kind == "check":
            q.kx = (0xFF, 0x01, 0x80, 1 + d.below(255))[sort]
            q.error = 5
        elif kind == "control":
            q.c = (0x01, 0x82, 0x04, 0x88, 0x10, 0xA0, 0x40, 1 + d.below(127) + 128 * d.below(2), 1 + d.below(127))[sort]
            q.error = 6
            if sort == 8:                                               # two mistakes: the lower number counts
                q.kx, q.error = 1 + d.below(255), 5
        else:                                                           # stuck: REQ stays low
            q.end, q.hold = 1 - sort, 1000 * next(self.time["stuck"])
            if sort == 0:                                               # one falling edge
                q.raw, q.error = [], 1
            else:                                                       # in the last pulse of a bit: its burst is right, but no end comes
                q.bits, q.error = 1 + d.below(bits), 2
        if kind not in ("no end", "stuck") and not plain and next(self.sort["follow"]) == 0:
            q.noise = self.edges(1, 8)                                  # the node ignores what follows within 1.0 ms
        cmds = [] if plain else self.ready() if next(self.sort["load"]) else self.rest()
        if not plain and next(self.sort["arm"]) == 0:                   # the armed fault stays as well
            cmds.append(self.arm(next(self.faults)))
        self.add(kind, cmds, q, True)

    def bad_command(self, sort):
        """The command is wrong; the request after it shows what is loaded and armed."""
        d = self.d
        if sort < 3:                                                    # more than 60 bytes: all taken, nothing loaded
            n = (61, 255, 61 + d.below(195))[sort]
            cmds = (self.ready() if next(self.sort["load"]) else self.rest()) + [self.command([0x41, n] + d.data(n), [0x3F, 0x41])]
            self.loaded = None
        elif sort < 7:                                                  # a fault above 3: the armed one stays
            cmds = self.ready()
            if next(self.sort["load"]):
                cmds.append(self.arm(next(self.faults)))
            cmds.append(self.command([0x46, (4, 0x41, 0xFF, 4 + d.below(252))[sort - 3]], [0x3F, 0x46]))
        else:                                                           # an unknown first byte in front of a right command
            x = (0x00, 0x40, 0x42, 0x45, 0x47, 0x61, 0xFF, d.pick((d.below(0x41), 0x47 + d.below(0xB9))))[sort - 7]
            cmds = self.rest() + [self.command([x], [0x3F, x])] + self.ready()
        self.add("bad command", cmds, self.request("bad command"), True)

    def beside_the_rules(self, kind, sort):
        """The partner leaves its own rules, but the node has to take the request as a good one."""
        d = self.d
        q = self.request(kind)
        cmds = [] if kind == "quick" else self.ready() if kind == "noise" or d.below(3) else self.rest()
        if kind == "loose":                                             # what a receiver accepts, but no sender makes
            if sort < 2:
                q.zero, q.one, q.end = (((10, 14), (22, 26), 46), ((14, 10), (26, 22), 50))[sort]
            elif sort > 2:
                q.zero, q.one = (10 + d.below(5), 10 + d.below(5)), (22 + d.below(5), 22 + d.below(5))
                q.end = 46 + d.below(5)
            q.wide = "wide " if sort in (2, 3) else ""
            q.data = q.data[:8]
        elif kind == "noise":                                           # REQ moves while the node must not look at it
            if sort < 6:
                cmds = self.with_end(cmds)
            else:                                                       # no answer: a load of 61 bytes has removed it
                cmds.append(self.command([0x41, 61] + d.data(61), [0x3F, 0x41]))
                self.loaded = None
            if sort == 0:                                               # one falling edge; REQ stays low until the node is idle again
                q.noise, q.late = (NOISE[0], 255), (STILL_LOW, 0)
            elif sort == 1:                                             # REQ repeats the answer, edge by edge
                q.noise = (0, 254)
            elif sort in (2, 3):                                        # after the answer
                q.late = self.edges(sort - 2, 12)
            else:                                                       # after the request; 6 and 7: no answer comes
                q.noise = self.edges(sort % 2, 24)
        elif kind == "wrong T":                                         # the node does not check it
            q.t = (0x0000, 0xFFFF, 0x8000, d.below(65536))[sort]
        self.add(kind, cmds, q, True)

    def make(self, kind, plain):
        sort = next(self.sort[kind]) if kind in MISTAKES else 0
        if kind in GOOD:
            self.good(kind, plain)
        elif kind == "bad command":
            self.bad_command(sort)
        elif kind in ("loose", "noise", "wrong T", "quick"):
            self.beside_the_rules(kind, sort)
        else:
            self.wrong_request(kind, sort, plain)


GOOD = ("answer", "answer", "fault", "answer", "answer", "none", "answer", "fault", "again", "half")


def kinds(d, kind, n):
    """Which exchanges come, in their order: (kind, does a quick request follow)"""
    turn, names = d.cycle(range(len(GOOD))), d.mixed(MISTAKES)
    start = ["none", "answer", "answer", "fault"] if kind == "good" else ["answer", "answer"]
    if kind == "good":
        wrong = []
    elif n < 100:
        wrong = [names[i % len(names)] for i in range(n // 2)]
    else:                                                       # five of each mistake, then one of each sort, then those with many sorts
        sorts = d.mixed([name for name in names for _ in range(MISTAKES[name] - 5)])
        many = d.cycle([name for name in names if MISTAKES[name] > 5])
        wrong = (names * 5 + sorts)[:max(5 * len(names), n // 2)]
        wrong += [next(many) for _ in range(n // 2 - len(wrong))]
    rest = d.mixed([k for k in wrong if k != "quick"] + [GOOD[next(turn)] for _ in range(n - len(wrong) - len(start))])
    before, blocks = d.cycle(BEFORE_QUICK), []
    for _ in range(wrong.count("quick")):
        first = next(before)
        if first not in rest:                                   # short lists only
            first = ([k for k in rest if k in BEFORE_QUICK] + ["answer"])[0]
        if first in rest:
            rest.remove(first)
        blocks.append([(first, True), ("quick", False)])
    order = d.mixed(blocks + [[(k, False)] for k in rest])
    return ([(k, False) for k in start] + [e for block in order for e in block])[:n]


def computer(exchanges):
    """The computer's steps. Commands may be given while the node is busy: they wait in the queue until the answer is over."""
    out = ["L 1500"]
    pending = 0                                                         # report bytes that nobody has asked for yet

    def give(e):
        out.append("S " + "".join(c["cmd"] for c in e["cmds"]))
        return sum(len(c["reply"]) for c in e["cmds"]) // 2

    for i, e in enumerate(exchanges):
        if e["cmds"] and not e["given"]:
            if pending:
                out.append("R %d" % pending)
            pending = give(e)
        if pending:
            out.append("R %d" % pending)
        first = len(e["reports"][0]) // 2
        pending = sum(len(r) for r in e["reports"][1:]) // 2
        follows = exchanges[i + 1]["given"] if i + 1 < len(exchanges) else None
        if follows == "request":                                        # this request begins 1 to 5 ms after the exchange before and needs
            out.append("W 8")                                           # 23 ms or more, its answer as well: now one of them is on the wires
            pending += give(exchanges[i + 1])
            out.append("R %d" % first)
        elif follows:                                                   # the request has come: the answer needs 23 ms or more
            out.append("R %d" % first)
            pending += give(exchanges[i + 1])
        else:
            pending += first
    out.append("R %d" % pending)
    return out


def main():
    kind, seed, n, folder = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3]), sys.argv[4]
    if kind not in ("good", "faults"):
        sys.exit("good or faults")
    d = Dice(seed * 4 + ("good", "faults").index(kind))
    m = Maker(d, n)
    for name, plain in kinds(d, kind, n):
        m.make(name, plain)
    lines = ["x " + " ".join(map(str, words)) + " " + frame for words, frame in m.lines]
    os.makedirs(folder, exist_ok=True)
    for name, text in (("partner.txt", "\n".join(lines) + "\n"), ("computer.txt", "\n".join(computer(m.exchanges)) + "\n"),
                       ("truth.json", json.dumps({"id": "cb", "kind": kind, "seed": sys.argv[2], "n": n,
                                                  "exchanges": m.exchanges}, indent=0) + "\n")):
        with open(os.path.join(folder, name), "w") as f:
            f.write(text)


if __name__ == "__main__":
    main()

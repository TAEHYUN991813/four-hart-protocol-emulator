# inv_cd 시험의 목록을 씨앗에서 만드는 프로그램: 파트너의 x 줄, 컴퓨터가 할 일, 판정용 정답 (규격서만 보고 씀)
"""python3 lists/cd.py <good|faults> <seed hex> <n> <folder>

Writes partner.txt, computer.txt and truth.json. The meaning of the x lines is told at the top of g474/inv_cd.c, the kinds of
mistakes and their sorts in notes/cd.md. Every range of the text is used with both ends in turn, and so are the first wrong values.
"""
import json
import os
import random
import sys

# The partner's own times in ns. The text allows more only where the looks of the microcontroller need the rest (notes/cd.md).
READY = (15000, 99700)          # after R; the text: 15 to 100 us
GIVEUP = (50000, 59700)         # after the ready, without a clock; the text: 50 to 60 us
BIT = (300, 480)                # after a rise; the text: 300 to 700; up to 215 ns come from the looks
STOP = (2500, 9600)             # after the last rise, if the node stops early; the text: at most 10 us
# Outside of the partner's own rules, but the text says what the node makes of it. The end that matters most stands first.
LATE = (120500, 190000)         # a ready after the node has given up at R + 120 us
HOLD = (10000, 1500000)         # DATA low from the last bit on up to this time after the last rise: missing end
LOOK = (4700, 9800)             # the node looks for the end once, 5 to 9.5 us after the last rise
WIDTH = (2000, 10000)           # of a short low in the pause, which ends 1 us before the 200 us are over or earlier
PAUSE = (199000, 150000)

# kinds of mistakes, and how many sorts of each there are
MISTAKES = {"no ready": 1, "late ready": 4, "length": 8, "parity": 10, "check": 6, "other length": 4, "header": 2, "end": 4,
            "ready for a fault": 3, "bad byte": 4, "bad field": 12, "loose": 4}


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


def parity(b):
    return bin(b).count("1") & 1


def mix(data, start):
    """Section 4: stage[1] to stage[7]; the same step mixes and unmixes."""
    stage = [0] + [(start >> i) & 1 for i in range(7)]
    out = []
    for byte in data:
        sent = 0
        for i in range(8):
            sent |= (((byte >> i) & 1) ^ stage[7]) << i
            new = stage[7] ^ stage[4]
            stage[2:8] = stage[1:7]
            stage[1] = new
        out.append(sent)
    return out


def xor(values):
    x = 0
    for v in values:
        x ^= v
    return x


def frame(hdr, data, length=None, chkx=0):
    body = [hdr, len(data) if length is None else length] + mix(data, hdr & 0x7F)
    return body + [xor(body) ^ chkx]


def wire_bits(fr, wrong=()):
    """Nine bits for each byte; wrong: the numbers of the bytes with a wrong parity bit."""
    bits = []
    for i, b in enumerate(fr):
        bits += [(b >> k) & 1 for k in range(8)]
        bits.append(parity(b) ^ (i in wrong))
    return bits


def node_reads(bits, low_at_end):
    """What the node has to make of an answer (sections 6 and 7): its report and the number of its clock pulses."""
    def byte(i):                                                # behind the partner's last bit the wire is let go: ones
        nine = [bits[j] if j < len(bits) else 1 for j in range(9 * i, 9 * i + 9)]
        return sum(b << k for k, b in enumerate(nine[:8])), sum(nine) & 1

    got = [byte(0), byte(1)]
    length = got[1][0]
    n = length if length <= 64 else 0
    got += [byte(2 + i) for i in range(n + 1)]
    pulses = 1 + 9 * (n + 3)
    values = [v for v, _ in got]
    if length > 64:
        return [0x02], pulses
    if any(odd for _, odd in got):
        return [0x03], pulses
    if xor(values):
        return [0x04], pulses
    if not values[0] & 0x80:
        return [0x05], pulses
    if low_at_end:
        return [0x06], pulses
    return [0x00, length] + mix(values[2:-1], values[0] & 0x7F), pulses


def hx(values):
    return "".join("%02x" % v for v in values)


class Maker:
    def __init__(self, dice):
        d = self.d = dice
        self.seeds, self.a_seeds = [d.cycle(list(range(128)) + [0, 127] * 4) for _ in range(2)]
        self.lens, self.a_lens = d.lengths(64), d.lengths(64)
        self.shapes, self.a_shapes = d.cycle(range(6)), d.cycle(range(6))
        self.time = {k: d.ends(r) for k, r in (("ready", READY), ("giveup", GIVEUP), ("bit 0", BIT), ("bit 1", BIT), ("stop", STOP),
                                               ("late", LATE), ("hold", HOLD), ("width", WIDTH), ("pause", PAUSE))}
        self.sort = {k: d.cycle(range(n)) for k, n in MISTAKES.items()}
        self.sort.update({k: d.cycle(range(n)) for k, n in (("too", 3), ("fault", 3))})
        self.lines, self.exchanges = [], []

    def data(self, n, shapes):
        d, way = self.d, next(shapes)
        if way == 0:
            return [d.pick((0x00, 0xFF))] * n
        if way == 1:
            return [d.pick((0x55, 0xAA, 0x01, 0x80, 0x7F, 0xFE)) for _ in range(n)]
        return [d.below(256) for _ in range(n)]

    def command(self, fault=0):
        seed, data = next(self.seeds), self.data(next(self.lens), self.shapes)
        cmd = ([0x02, fault] if fault else [0x01]) + [seed, len(data)] + data
        return cmd, frame(seed, data, chkx=1 if fault == 1 else 0)

    def line(self, mode, ready, hdr, length, data, wrong=(), chkx=0, low=(0, 0), pulse=(0, 0)):
        """wrong: up to two bytes with a wrong parity bit; low: from and to ns after the last rise; pulse: its begin and width in ns"""
        t = self.time
        stop = 2500 if low[1] else next(t["stop"])
        odd = [i + 1 for i in wrong] + [0, 0]
        self.lines.append("x %d %d %d %d %d %d %d %d %d %d %02x %02x %d %d %02x %s" % (
            (mode, ready, next(t["giveup"]), next(t["bit 0"]), next(t["bit 1"]), stop) + tuple(low) + tuple(pulse)
            + (hdr, length, odd[0], odd[1], chkx, hx(data) or "-")))
        return len(self.lines) - 1

    def add(self, kind, cmd, req, fault, line, taken, pulses, report, wait=False):
        """taken: does the partner give a ready between R + 15 and R + 100 us; pulses: clock pulses of the answer; wait: the next
        command should be at the node early, because the pause after this exchange is a special one"""
        self.exchanges.append({"kind": kind, "cmd": hx(cmd), "req": hx(req) if req else None, "fault": fault, "x": line,
                               "ready": taken, "pulses": pulses, "report": hx(report), "wait": wait})

    def answer(self, kind, cmd, req, sort=0):
        """An exchange with a ready in time and an answer; the kind says what is wrong in the answer."""
        d = self.d
        data, hdr = self.data(next(self.a_lens), self.a_shapes), 0x80 | next(self.a_seeds)
        length, wrong, chkx, low, pulse = None, (), 0, (0, 0), (0, 0)
        last = len(data) + 2                                    # the number of the byte CHK
        too = next(self.sort["too"]) if kind in ("length", "parity", "check", "header") else 0  # a later error of section 7 as well
        if kind == "length":                                    # 02 goes before all others
            length = (65, 255, 128, 65, 192, 66 + d.below(190), 65, 255)[sort]
            wrong = ((), (), (), (1,), (0,), (), (2,), (1,))[sort]
            chkx = 0 if sort < 3 else 1 + d.below(255)
        elif kind == "parity":                                  # 03 even if CHK is wrong too (R14)
            wrong = ((0,), (1,), (last,), (2,), (last - 1,), (d.below(last + 1),), (0, 1), (0, last), (last - 1, last),
                     d.mixed(range(last + 1))[:2])[sort]
            wrong = tuple(sorted(set(wrong)))
            chkx = 1 + d.below(255) if too == 1 else 0
        elif kind == "check":
            chkx = (0x01, 0x80, 0xFF, 1 << d.below(8), 1 + d.below(255), 1 + d.below(255))[sort]
        elif kind == "other length":                            # LEN is one too small or too big, or anything else up to 64
            length = max(0, len(data) - 1) if sort == 0 else min(64, len(data) + 1) if sort == 1 else d.below(65)
            if length == len(data):
                length = 1 if len(data) == 0 else len(data) - 1
        elif kind == "end":                                     # DATA is low at the node's look: from the last bit on, or just around the look
            low = LOOK if sort == 0 else (0, next(self.time["hold"]))
        elif kind == "loose" and sort == 0:                     # low from the last bit on, but not any more when the node looks
            low = (0, 4600)
        elif kind == "loose" and sort == 1:                     # low only after the look
            low = (9900, 11900 + d.below(300000))
        elif kind == "loose":                                   # a short low in the pause: the 50 us of high wires begin again
            width = next(self.time["width"])
            pulse = (next(self.time["pause"]) - width, width)
        if too == 2 or kind == "header":
            hdr &= 0x7F
        if kind in ("check", "header") and too == 1:
            low = (0, next(self.time["hold"]))
        fr = frame(hdr, data, length, chkx)
        report, pulses = node_reads(wire_bits(fr, wrong), low[1] and kind != "loose")
        want = {"exchange": (0,), "loose": (0,), "length": (2,), "parity": (3,), "check": (4,), "other length": (3, 4), "header": (5,),
                "end": (6,)}[kind]
        if report[0] not in want:                               # by chance another length fits as well: take another answer
            return self.answer(kind, cmd, req, sort)
        line = self.line(0, next(self.time["ready"]), hdr, fr[1], data, wrong, chkx, low, pulse)
        self.add(kind, cmd, req, 0, line, True, pulses, report, kind in ("loose", "end"))

    def silent(self, kind, fault, mode, ready, taken, report):
        """An exchange without an answer frame. The answer in the x line would be a right one."""
        cmd, req = self.command(fault)
        line = self.line(mode, ready, 0x80 | next(self.a_seeds), 1, [self.d.below(256)])
        self.add(kind, cmd, req, fault, line, taken, 0, [report], kind == "late ready")

    def make(self, kind):
        d = self.d
        sort = next(self.sort[kind]) if kind in MISTAKES else 0
        if kind.startswith("fault "):                           # a faulty request on command; the partner is right: no ready
            self.silent(kind, int(kind[-1]), 0, next(self.time["ready"]), False, 0x07)
        elif kind == "no ready":
            self.silent(kind, 0, 1, 0, False, 0x01)
        elif kind == "late ready":                              # one of four after a faulty request
            fault = 1 + next(self.sort["fault"]) if sort == 3 else 0
            self.silent(kind, fault, 2, next(self.time["late"]), False, 0x07 if fault else 0x01)
        elif kind == "ready for a fault":
            self.silent(kind, 1 + sort, 2, next(self.time["ready"]), True, 0x08)
        elif kind == "bad byte":
            self.add(kind, [(0x00, 0x03, 0xFF, 3 + d.below(253))[sort]], None, 0, None, False, 0, [0x09])
        elif kind == "bad field":                               # the first wrong value of each field, the last one, or any
            first = (1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2, 2)[sort]
            fault = (0, 4, 255, 4 + d.below(252))[sort - 8] if sort >= 8 else 1 + d.below(3)
            seed = (128, 255)[sort % 4] if sort in (0, 1, 4, 5) else d.below(128)
            n = (65, 255)[sort % 2] if sort in (2, 3, 6, 7) else next(self.lens)
            self.add(kind, ([2, fault] if first == 2 else [1]) + [seed, n] + [d.below(256) for _ in range(n)], None, 0, None, False, 0,
                     [0x09])
        else:
            self.answer(kind, *self.command(), sort)


def kinds(d, kind, n):
    """Which exchanges come, in their order."""
    def right(m):                                               # four of five are full exchanges
        names = d.mixed(("fault 01", "fault 02", "fault 03"))
        return [names[i // 5 % 3] if i % 5 == 4 else "exchange" for i in range(m)]
    if kind == "good":
        return d.mixed(right(n))
    names = d.mixed(MISTAKES)
    if n < 100:
        wrong = [names[i % len(names)] for i in range(n // 2)]
    else:                                                       # five of each mistake, then one of each sort, then those with many sorts
        sorts = d.mixed([name for name in names for _ in range(MISTAKES[name] - 5)])
        many = d.cycle([name for name in names if MISTAKES[name] > 5])
        wrong = (names * 5 + sorts)[:max(5 * len(names), n // 2)]
        wrong += [next(many) for _ in range(n // 2 - len(wrong))]
    return d.mixed(wrong + right(n - len(wrong)))


def computer(d, exchanges):
    """The computer's steps: one command at a time, or up to four ahead, or a command in two parts."""
    out = ["L 300"]
    i = 0
    while i < len(exchanges):
        ahead = d.pick((1, 1, 1, 2, 3, 4))
        while i + ahead < len(exchanges) and ahead < 5 and exchanges[i + ahead - 1]["wait"]:
            ahead += 1
        group = exchanges[i:i + ahead]
        if d.below(4) == 0:
            out.append("W %d" % (1 + d.below(3)))
        for j, e in enumerate(group):
            cmd = e["cmd"]
            e["early"] = j > 0
            if len(group) == 1 and len(cmd) > 2 and d.below(4) == 0:
                cut = 2 * (1 + d.below(len(cmd) // 2 - 1))      # the node waits without limit for the rest
                out += ["S " + cmd[:cut], "W %d" % (1 + d.below(4)), "S " + cmd[cut:]]
            else:
                out.append("S " + cmd)
        for e in group:
            out.append("R %d" % (len(e["report"]) // 2))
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
                       ("truth.json", json.dumps({"id": "cd", "kind": kind, "seed": sys.argv[2], "n": n,
                                                  "exchanges": m.exchanges}, indent=0) + "\n")):
        with open(os.path.join(folder, name), "w") as f:
            f.write(text)


if __name__ == "__main__":
    main()

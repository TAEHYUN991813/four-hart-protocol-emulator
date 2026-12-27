# Slowtail(w2) 교환 목록을 만드는 스크립트: 상대편 x 줄, 컴퓨터 명령 줄, 판정기용 정답
"""python3 lists/w2.py <good|faults> <seed hex> <n> <folder>

Writes partner.txt, computer.txt and truth.json. Everything comes from the seed. The numbers in brackets
are sections of specs/w2/spec.md. notes/w2.md explains the x line and the choices.
"""
import hashlib
import json
import os
import sys

WHOLE = 999                # "send the whole frame"
JITTER = 2                 # ns, the most that a list adds to a change: play() sets each change within 4 ticks (28 ns) of its
                           # time, so two changes may be 56 ns off by themselves, and the text allows 60 (2)
QUICK = 5000               # us, the shortest pause of the text (5)
LOADED = 22000             # us, the pause that leaves the computer time to load data, also if it is held for 18 ms (15.1 seen on the board)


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
        out = (list(first) + self.shuffle(rest))[:n]
        out = self.shuffle(out)
        while len(out) < n:
            out += self.shuffle(items)
        return out[:n]

    def turn(self, name, items):
        """One of the items; each comes once before one comes again."""
        if not self.cards.get(name):
            self.cards[name] = self.shuffle(items)
        return self.cards[name].pop()

    def data(self, n):
        """n bytes: mostly random, sometimes a pattern with few or many changes on the wire."""
        style = self.below(8)
        if style == 0:
            return [self.pick([0x00, 0xFF, 0x55, 0xAA])] * n
        if style == 1:
            return [self.pick([0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80]) for _ in range(n)]
        return [self.below(256) for _ in range(n)]


def hexs(b):
    return "".join("%02x" % x for x in b) if b else "-"


# ---------------------------------------------------------------- the partner's exchanges

def request(rng, kind, payload, pause):
    """One right request; the fault makers below change it."""
    return {"pause": pause, "kind": kind, "payload": list(payload), "cx": 0, "nbits": WHOLE, "hold": 0,
            "mode": rng.below(7), "jit": JITTER if rng.chance(70) else rng.below(JITTER + 1), "drop": 0,
            "seed": rng.u32() | 1, "code": 0, "cat": "good",
            "cmd": [], "finish": None, "part": None, "race": [], "race_wait": 0, "race_cut": 0}


def total(e):
    return 8 * (4 + len(e["payload"]))


def low_time(rng):
    return 100 if rng.chance(30) else rng.between(101, 1500)


def bad(rng, e, cat, turn):
    """Turns a right request into the wrong one of category cat (6); turn = 0, 1, 2 .. goes through its forms."""
    p = e["payload"]
    if turn % 2:
        e["kind"] = 1                              # a bad frame of this kind must not move the zero point (6)
    wrong_kind = lambda: rng.turn("wrong kind", [2, 0x80, 0x81, 0xFF, 3, 4, 0x10, 0x40, 0x7F] + [rng.between(2, 255) for _ in range(3)])
    if cat == "long":                              # code 02
        how = turn // 2 % 4
        if how == 0:
            e["payload"], e["nbits"] = rng.data(25), 225
        elif how == 1:
            e["payload"] = rng.data(25)
        elif how == 2:
            e["payload"] = rng.data(rng.between(26, 40))
        else:
            e["payload"] = rng.data(rng.between(26, 40))[:-1] + [0x11]
            e["hold"] = low_time(rng)
        e["code"] = 2
    elif cat == "low":                             # code 05
        how = turn % 5
        if how == 0:
            e["nbits"] = 0
        elif how == 1:
            e["nbits"] = min(rng.turn("low bits", [1, 8, 24, 31, 32, 223, rng.between(1, 223), rng.between(1, 223)]), total(e) - 1)
        elif how == 3:                             # low end and wrong check or kind: 05 goes first
            e["cx"] = rng.between(1, 255)
        elif how == 4:
            e["kind"] = wrong_kind()
        e["hold"] = low_time(rng)
        e["code"] = 5
    elif cat == "start":                           # a start bit with no data, code 01
        e["nbits"] = 0
        e["code"] = 1
    elif cat == "short":                           # fewer than 32 data bits, code 01
        e["nbits"] = rng.turn("short bits", [1, 31, 8, 24, 16, 25, 7, rng.between(1, 31), rng.between(1, 31)])
        e["code"] = 1
    elif cat == "odd":                             # not a multiple of 8, code 01
        if turn // 2 % 2 or not p:
            if len(p) > 23:
                del p[23:]
            e["nbits"] = total(e) + rng.turn("odd bits", [1, 7, rng.between(1, 7)])
        else:
            e["nbits"] = 32 + 8 * rng.below(len(p)) + rng.turn("odd bits", [1, 7, rng.between(1, 7)])
        e["code"] = 1
    elif cat == "cut":                             # whole bytes missing: the check cannot fit, code 03
        if not p:
            p += rng.data(rng.between(1, 24))
        e["nbits"] = 32 + 8 * rng.below(len(p))
        e["code"] = 3
    elif cat == "check":                           # code 03
        e["cx"] = 1 << rng.turn("check bit", range(8)) if turn // 2 % 2 else rng.between(1, 255)
        e["code"] = 3
    elif cat == "kind":                            # right check, code 04
        e["kind"] = wrong_kind()
        e["code"] = 4
    elif cat == "two":                             # two faults without a low end: the first of 01, 03, 04 counts
        e["kind"] = wrong_kind()
        if turn % 2 == 0:
            e["cx"], e["code"] = rng.between(1, 255), 3
        else:
            if len(p) > 23:
                del p[23:]
            e["nbits"], e["code"] = total(e) + rng.between(1, 7), 1
    e["cat"] = cat
    return e


FAULTS = ["long", "low", "start", "short", "odd", "cut", "check", "kind", "two"]


# ---------------------------------------------------------------- the computer's commands

def give_load(rng, ex, k, n_data, style):
    """Lets the computer load n_data bytes for exchange k in one of several ways (7)."""
    e = ex[k]
    if style == "part" and k + 1 < len(ex) and ex[k]["part"] is None:
        where = rng.turn("cut", ["behind 01", "behind N", "behind the first byte", "before the last byte", "between", "between"])
        if where[-1] != "1" and where[-1] != "N" and n_data < 3:
            n_data = rng.between(3, 24)
        data = rng.data(n_data)
        whole = [1, n_data] + data
        most = len(whole) - 1
        cut = {"1": 1, "N": min(2, most)}.get(where[-1]) or {"behind the first byte": 3, "before the last byte": most}.get(where) \
            or rng.between(4, most)
        e["part"] = whole[:cut]
        ex[k + 1]["finish"] = whole[cut:]
        ex[k + 1]["cmd"].insert(0, ["load", hexs(data)])
        ex[k + 1]["pause"] = max(ex[k + 1]["pause"], LOADED)
        e["pause"] = max(e["pause"], LOADED)
        return
    data = rng.data(n_data)
    if style == "race":
        e["race"].append(["load", hexs(data)])
        e["race_wait"] = rng.between(5, 12)
        e["race_cut"] = min(rng.turn("race cut", [0, 0, 0, 1, 2, n_data + 1, rng.between(1, n_data + 1)]), n_data + 1)
        e["pause"] = max(QUICK, 1000 * e["race_wait"] + rng.between(-200, 900) + (1000 if e["race_cut"] else 0))
        if k + 1 < len(ex):
            ex[k + 1]["pause"] = max(ex[k + 1]["pause"], LOADED)
        return
    else:
        if style == "double":
            e["cmd"].append(["load", hexs(rng.data(rng.below(25)))])
        e["cmd"].append(["load", hexs(data)])
        e["slow"] = style == "slow"
    e["pause"] = max(e["pause"], LOADED + (8000 if style == "slow" else 0))


def command_bytes(c):
    if c[0] == "load":
        data = bytes.fromhex(c[1].replace("-", ""))
        return [1, len(data)] + list(data)
    if c[0] == "E0":
        return [c[1]]
    return [1, c[1]]                                # "E1": a length above 24


def report_size(e):
    return 2 if e["code"] else 8 + len(e["payload"])


def computer(rng, ex):
    """The script of the computer (INTERFACE 6)."""
    out = []
    for k, e in enumerate(ex):
        if e["finish"] is not None:
            out += ["S " + hexs(e["finish"]), "R 2"]
        cmds = e["cmd"][1:] if e["finish"] is not None else e["cmd"]
        if cmds:
            b = [x for c in cmds for x in command_bytes(c)]
            if e.get("slow") and len(b) > 1:
                a = 0
                for _ in range(rng.between(1, 3)):
                    if a < len(b) - 1:
                        c = rng.between(a + 1, len(b) - 1)
                        out += ["S " + hexs(b[a:c]), "W %d" % rng.between(1, 3)]
                        a = c
                b = b[a:]
            out += ["S " + hexs(b), "R %d" % (2 * len(cmds))]
        if e["part"] is not None:
            out.append("S " + hexs(e["part"]))
        wait = 3000 if k == 0 else 0
        out.append("L %d" % (wait + e["pause"] // 1000 + 15))
        if e["race"]:
            b = [x for c in e["race"] for x in command_bytes(c)]
            out.append("W %d" % e["race_wait"])
            if e["race_cut"]:
                out += ["S " + hexs(b[:e["race_cut"]]), "W 1"]
            out.append("S " + hexs(b[e["race_cut"]:]))
        out.append("R %d" % (report_size(e) + 2 * len(e["race"])))
    out.append("W 20")
    return out


# ---------------------------------------------------------------- the two kinds of list

def pauses(rng, ex):
    for k, e in enumerate(ex):
        how = rng.below(10)
        if how < 3:
            e["pause"] = QUICK
        elif how < 6:
            e["pause"] = rng.between(QUICK, 6000)
        else:
            e["pause"] = rng.between(6000, 12000)
        if k % 20 == 19:                           # a long pause: a computer that waits for a lost report is back in step
            e["pause"] = 40000


def resets(rng, n):
    """The kinds: no reset in the first two exchanges, then about every fifth (4)."""
    kinds = [1 if k == 2 or (k > 2 and rng.chance(20)) else 0 for k in range(n)]
    return kinds


def loads(rng, ex, sizes, styles):
    n, free = len(ex), 0
    for k in range(n):
        if sizes[k] is None or k < free:
            continue
        style = styles[k]
        busy = ex[k]["finish"] is not None or (k > 0 and ex[k - 1]["race"]) or k % 20 == 19
        if (k == 0 and style in ("race", "part")) or (style == "race" and busy):
            style = "plain"
        if style == "part" and ex[k]["code"] and rng.chance(67):       # mostly over a right exchange
            style = "plain"
        give_load(rng, ex, k, sizes[k], style)
        if ex[k]["part"] or ex[k]["race"]:         # no other load before this one is used: it would hide it
            free = min([u for u in range(k + 1, n) if not ex[u]["code"]] + [n]) + 1


def length(e):
    """us from the start change of this request to the last change of its answer, to about 8 us (2, 5)."""
    given = [len(c[1].replace("-", "")) // 2 for c in e["cmd"] if c[0] == "load"]
    return int(2 * 19.6 + 12.8 * (len(e["payload"]) + 1 + (given[-1] if given else 0) + 1) + 15)


def good(rng, n):
    lengths = rng.deck(range(25), n, (0, 24, 1, 23))
    kinds = resets(rng, n)
    ex = [request(rng, kinds[k], rng.data(lengths[k]), 0) for k in range(n)]
    pauses(rng, ex)
    sizes = rng.deck([None] * 6 + list(range(25)), n, (None, None, 0, 24, 1, 23))
    styles = rng.deck(["plain"] * 9 + ["slow"] * 2 + ["double"] * 2 + ["part"] * 4 + ["race"] * 3, n,
                      ("plain", "slow", "double", "part", "race"))
    loads(rng, ex, sizes, styles)
    if n >= 100:                                    # the count at its half, just below and just above its end, and a reset there (4)
        a = (2 * n) // 3
        for k in range(a, a + 24):
            ex[k]["kind"] = 1 if k in (a, a + 20) else 0
        for k in range(a, a + 4):                   # no races here: the loads come before
            ex[k]["cmd"] += ex[k]["race"]
            ex[k]["race"] = []
        before = 0
        for k, steps in ((a + 1, 32790), (a + 2, 65460), (a + 3, 65610)):       # 65460: not yet FFFF; 65610: FFFF for certain
            ex[k]["pause"] = 100 * (steps - before) - length(ex[k - 1])
            before = steps
        ex[a + 3]["slow"] = False
    return ex


def faults(rng, n):
    lengths = rng.deck(range(25), n, (0, 24, 1, 23))
    kinds = resets(rng, n)
    ex = [request(rng, kinds[k], rng.data(lengths[k]), 0) for k in range(n)]
    pauses(rng, ex)
    wrong = rng.deck(FAULTS, n // 2)
    places = rng.shuffle(range(n))[:n // 2]
    turns = dict((cat, rng.below(5)) for cat in FAULTS)
    for k, cat in zip(places, wrong):
        bad(rng, ex[k], cat, turns[cat])
        turns[cat] += 1
    sizes = rng.deck([None] * 5 + [0, 1, 2, 3, 5, 8, 12, 24], n)
    styles = rng.deck(["plain"] * 4 + ["slow", "double", "part", "part", "part", "race", "race"], n)
    loads(rng, ex, sizes, styles)
    right = [k for k in range(n) if ex[k]["code"] == 0]
    for i, k in enumerate(rng.shuffle(right)[:max(2, n // 10)]):   # the partner takes a good answer for a lost one (4, 5)
        ex[k]["drop"] = 1
        if i % 2 == 0:
            ex[k]["kind"] = 1
    for what in ("E0", "E1"):                              # wrong commands of the computer (7)
        for k in rng.shuffle(range(n))[:max(1, n // 12)]:
            e = ex[k]
            if e["race"] and rng.chance(50):
                where = e["race"]
            else:
                where = e["cmd"]
                e["pause"] = max(e["pause"], LOADED)
            c = ["E0", rng.turn("E0", [0, 2, 0x81, 0xFF, rng.between(3, 254)])] if what == "E0" else \
                ["E1", rng.turn("E1", [25, 255, rng.between(26, 254)])]
            low = 1 if e["finish"] is not None and where is e["cmd"] else 0
            where.insert(rng.between(low, len(where)), c)
    return ex


def main():
    kind, seed, n, folder = sys.argv[1], sys.argv[2].lower(), int(sys.argv[3]), sys.argv[4]
    if kind not in ("good", "faults") or n < 1:
        sys.exit("usage: w2.py <good|faults> <seed hex> <n> <folder>")
    int(seed, 16)
    rng = Rng("w2/%s/%s/%d" % (kind, seed, n))
    ex = good(rng, n) if kind == "good" else faults(rng, n)
    script = computer(rng, ex)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "partner.txt"), "w") as f:
        for e in ex:
            f.write("x %d %02x %02x %d %d %d %d %d %08x %s\n" % (
                e["pause"], e["kind"], e["cx"], e["nbits"], e["hold"], e["mode"], e["jit"], e["drop"], e["seed"],
                hexs(e["payload"])))
    with open(os.path.join(folder, "computer.txt"), "w") as f:
        f.write("\n".join(script) + "\n")
    keep = ("pause", "kind", "cx", "nbits", "hold", "drop", "code", "cat", "cmd", "race")
    truth = {"id": "w2", "kind": kind, "seed": seed, "n": n,
             "ex": [dict([(x, e[x]) for x in keep] + [("payload", hexs(e["payload"])), ("part", e["part"] is not None)])
                    for e in ex]}
    with open(os.path.join(folder, "truth.json"), "w") as f:
        json.dump(truth, f, indent=0, sort_keys=True)
        f.write("\n")


main()

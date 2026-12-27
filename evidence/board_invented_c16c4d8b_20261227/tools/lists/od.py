# inv_od 교환 목록을 만드는 스크립트: 상대편 x 줄, 컴퓨터 명령 줄, 판정기용 정답
"""python3 lists/od.py <good|faults> <seed hex> <n> <folder>

Writes partner.txt, computer.txt and truth.json. Everything comes from the seed. The numbers in brackets
are sections of specs/od/spec.md. notes/od.md explains the x line and the choices.
"""
import hashlib
import json
import os
import sys

MARK = 0x7D
WHOLE, STOP, LOW, SLOW_HIGH, SLOW_LOW, REST, NOISE = range(7)       # how the request is sent, as in inv_od.c
SERVED = (281, 12916)      # ticks from a fall to our release, so that the wire is let go 2 to 90 us after the fall (5.4)
ABORT = (17280, 60000)     # the same for a hold of 120 us and more
PULL = (22, 42)            # ticks from a fall to our pull, so that it comes 200 to 600 ns after the fall
LATE_OK = 1144             # ticks between two rises: 8 us less 8 ticks, the node must accept up to 8 us (6)
FIRST_OK = 1129            # the same after the start mark: the rise needs up to 0.2 us, 0.1 us are counted
LATE_BAD = 2312            # 16 us and 8 ticks, it must reject after 16 us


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

    def byte(self):
        return self.pick([0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80, 0x7C, 0x7E]) if self.chance(25) else self.below(256)


def hexs(b):
    return "".join("%02x" % x for x in b) if b else "-"


# ---------------------------------------------------------------- the frame and the run coding (3, 4)

def encode(p):
    out, i = [], 0
    while i < len(p):
        n = 1
        while i + n < len(p) and p[i + n] == p[i]:
            n += 1
        out += [MARK, n, p[i]] if n >= 3 or p[i] == MARK else [p[i]] * n
        i += n
    return out


def decode(c):
    """The payload, or None for a wrong run code."""
    out, i = [], 0
    while i < len(c):
        if c[i] != MARK:
            out.append(c[i])
            i += 1
            continue
        if i + 2 >= len(c):
            return None
        n, v = c[i + 1], c[i + 2]
        if n == 0 or n > 64 or (n < 3 and v != MARK):
            return None
        out += [v] * n
        i += 3
    return out if len(out) <= 64 else None


def whole(head, field):
    """Bytes 1 to 15 of a frame; padding is 00."""
    return [head] + list(field) + [0] * (14 - len(field))


def payload(rng, size=None, coded=None):
    """A random payload that fits into 14 coded bytes, with `size` bytes or with `coded` coded bytes if that is asked for."""
    while True:
        runs, marks = rng.below(5), [rng.between(1, 2) for _ in range(rng.pick([0, 0, 0, 1, 1, 2]))]
        room = 14 - 3 * (runs + len(marks))
        single = coded - 3 * (runs + len(marks)) if coded is not None else rng.between(0, max(room, 0))
        if not 0 <= single <= room:
            continue
        most = 64 - single - sum(marks)
        rest = size - single - sum(marks) if size is not None else rng.between(3 * runs, max(most, 3 * runs)) if runs else 0
        if rest > most or rest < 3 * runs or (not runs and rest):
            continue
        cuts = sorted(rng.between(0, rest - 3 * runs) for _ in range(runs - 1))
        cuts = [0] + cuts + [rest - 3 * runs]
        parts = [(3 + b - a, None) for a, b in zip(cuts, cuts[1:])] if runs else []
        parts += [(m, MARK) for m in marks]
        while single:
            n = 2 if single > 1 and rng.chance(30) else 1
            parts.append((n, None))
            single -= n
        out, last = [], None
        for n, v in rng.shuffle(parts):
            if v is None:
                v = MARK if n >= 3 and rng.chance(15) else rng.byte()
            if v == last or (n < 3 and v == MARK and (n, v) not in parts):
                break
            out += [v] * n
            last = v
        else:
            c = encode(out)
            if len(c) <= 14 and decode(c) == out and size in (None, len(out)) and coded in (None, len(c)):
                return out


def corner(rng):
    """Payloads at the ends of the run coding (4), in turn: runs of 1, 2, 3 and 64 of the mark and of other values, 14 coded bytes."""
    v, w = rng.shuffle([x for x in range(256) if x != MARK])[:2]
    some = rng.shuffle([x for x in range(256) if x != MARK])
    return rng.turn("corner payload", [
        [v] * 2, [v] * 3, [v] * 64, [MARK], [MARK] * 2, [MARK] * 3, [MARK] * 64, [v] * 63 + [w], [w] + [MARK] * 63, some[:14],
        [x for x in some[:7] for _ in (0, 1)], [x for x in some[:4] for _ in range(16)], [x for x in some[:4] for _ in range(3)] + some[4:6],
        [MARK, v, MARK, w, MARK, v, w], [v] * 2 + [MARK] * 2 + [v] * 2 + [w] * 3 + [MARK] * 3])


def right_check(b15):
    return sum(b15) % 255


def with_check(rng, first, want):
    """A payload of one byte or more whose frame has this right check; first = bit 7 of the header."""
    while True:
        p = payload(rng)
        c = encode(p)
        if p and right_check(whole(first | len(c), c)) == want:
            return p


# ---------------------------------------------------------------- one request

def request(rng, data):
    """A right request; the fault makers below change it."""
    how = rng.below(10)
    pause = 5 if how < 4 else rng.between(5, 20) if how < 6 else rng.between(20, 500) if how < 9 else rng.between(500, 3000)
    first, off = rng.turn("own times", [(a, b) for a in (174, 186) for b in (80, 100, 0)] + [(rng.between(174, 186), rng.between(80, 100))])
    return {"cat": "good", "payload": list(data), "pause": pause, "first": first,
            "data": off, "seed": rng.u32() | 1, "how": WHOLE, "stop": 0, "wait": 0,
            "more": 0, "check": 0x100, "form": 0, "bytes": list(data), "holds": [], "code": 0, "abort": 0, "keep": False,
            "low_after": False}


def raw(e, b15):
    """Sends these 15 bytes as they are."""
    e["form"], e["bytes"] = 1, list(b15)


def bad_run(rng, turn):
    """A coded field with a wrong run code (4): (LEN, 14 bytes)."""
    how = turn % 6
    v = rng.pick([x for x in range(256) if x != MARK])
    front = [x for x in payload(rng, coded=rng.between(0, 8))]
    front = encode(front)
    if how == 0:                                   # nothing behind the mark within LEN; the padding would make it right
        c, pad = front + [MARK], [rng.between(3, 20), v] if turn // 6 % 2 else []
    elif how == 1:                                 # one byte behind it
        c, pad = front + [MARK, rng.between(3, 20)], [v] if turn // 6 % 2 else []
    elif how == 2:
        c, pad = front + [MARK, 0, MARK if turn // 6 % 2 else v] + [rng.below(100)] * rng.below(2), []
    elif how == 3:
        c, pad = front + [MARK, rng.turn("count", [65, 255, rng.between(66, 254)]), v], []
    elif how == 4:
        c, pad = front + [MARK, rng.turn("short count", [1, 2]), v], []
    else:                                          # every run is right, but there are more than 64 bytes
        c, pad = [MARK, 64, v, v ^ 1] if turn // 6 % 2 else [MARK, rng.between(20, 64), v, MARK, rng.between(45, 64), v ^ 1], []
    assert decode(c) is None and len(c + pad) <= 14
    return len(c), c + pad + [0] * (14 - len(c + pad))


def bad(rng, e, cat, turn):
    """Turns a right request into one with a mistake; turn = 0, 1, 2 .. goes through its forms (6)."""
    e["cat"] = cat
    if cat == "stop":                              # missing end: the partner stops, CLK is high
        e["how"], e["code"] = STOP, 1
        e["stop"] = [0, 127, 120, rng.between(1, 126), rng.between(1, 7), rng.between(1, 126)][turn % 6]
        e["wait"] = rng.turn("let go", [180, 2160, rng.between(180, 2160)])
    elif cat == "low":                             # missing end: CLK stays low, before or after the pull of the node
        e["how"], e["code"] = LOW, 1
        e["stop"] = [rng.between(1, 126), 0, 127, rng.between(1, 126)][turn % 4]
        e["wait"] = rng.turn("low", [LATE_BAD, rng.between(LATE_BAD, 2730)]) if turn % 2 else rng.between(3750, 5470)
    elif cat == "gap":                             # missing end: too late a rise, and the frame goes on for some bits
        e["how"], e["code"] = REST, 1
        e["stop"] = [rng.between(1, 120), 0, rng.between(1, 120), 120][turn % 4]
        e["wait"], e["more"] = rng.turn("gap", [LATE_BAD, rng.between(LATE_BAD, 2600)]), 1 if turn % 2 else rng.between(2, 6)
    elif cat == "check":
        e["code"], b = 2, whole(len(encode(e["payload"])), encode(e["payload"]))
        if turn % 4 == 3:                          # the right check is 00, and FF is sent: always wrong (3)
            while right_check(b) or not e["payload"]:
                e["payload"] = payload(rng)
                b = whole(len(encode(e["payload"])), encode(e["payload"]))
            e["bytes"], e["check"] = list(e["payload"]), 0xFF
        else:
            c = right_check(b)
            e["check"] = [(c + 1) % 255, c ^ 1 << rng.below(8), (c + rng.between(1, 254)) % 255][turn % 4]
    elif cat == "header":
        e["code"], c = 3, encode(e["payload"])
        head = [0x80 | len(c), rng.turn("bits 6..4", [1, 2, 4]) << 4 | len(c), 15, rng.between(1, 15) << 4 | len(c)][turn % 4]
        raw(e, whole(head, c))
    elif cat == "run":
        e["code"] = 4
        n, field = bad_run(rng, turn)
        raw(e, [n] + field)
    elif cat == "order":                           # two faults: check goes before header, header before run code
        n, field = bad_run(rng, rng.below(12))
        how = turn % 3
        if how:
            raw(e, [n] + field)
        else:
            raw(e, whole(0, encode(e["payload"])))
            e["bytes"][0] = len(encode(e["payload"]))
        if how != 1:
            e["bytes"][0] |= rng.between(1, 15) << 4
        if how != 2:
            e["check"] = (right_check(e["bytes"]) + rng.between(1, 254)) % 255
        e["code"] = [2, 2, 3][how]
    elif cat == "abort":                           # a hold of 120 us or more (5.4); see holds()
        e["abort"] = [rng.between(1, 128), 1, 128, 13, 12, rng.between(9, 120)][turn % 6]
    elif cat == "slow":                            # a late rise that the node must accept
        e["how"] = SLOW_LOW if turn % 2 else SLOW_HIGH
        e["stop"] = [rng.between(1, 126), 0, 127, rng.between(1, 126)][turn // 2 % 4]
        most = LATE_OK if e["stop"] else FIRST_OK
        e["wait"] = most if turn % 3 else rng.between(500, most)
    elif cat == "noise":                           # changes on a ready bus that are no start mark (5.2)
        e["how"], e["wait"], e["more"] = NOISE, rng.between(72, 720), turn % 2
    elif cat == "padding":                         # it counts in the check, its values are ignored (3)
        while len(encode(e["payload"])) > 13:
            e["payload"] = payload(rng)
        c = encode(e["payload"])
        raw(e, [len(c)] + c + [rng.pick([MARK, 0xFF, rng.below(256)]) for _ in range(14 - len(c))])
    elif cat == "coding":                          # another coding than that of a right sender is decoded as it stands (4)
        v, w = rng.byte(), rng.pick([x for x in range(256) if x != MARK])
        a, b = rng.between(3, 30), rng.between(3, 30)
        c = [[MARK, a, v, MARK, b, v], [w] * rng.between(3, 14), [MARK, 1, MARK, MARK, 2, MARK, MARK, a, MARK],
             [w, w, MARK, a, w, w]][turn % 4]
        e["payload"] = decode(c)
        raw(e, whole(len(c), c))
    if cat in ("stop", "low", "gap", "check", "header", "run", "order"):
        e["keep"] = True                           # the loaded answer stays (6)
    return e


REJECTED = ["stop", "low", "gap", "check", "header", "run", "order", "abort"]
ACCEPTED = ["slow", "noise", "padding", "coding"]  # mistakes of the partner that the node must take


def holds(rng, e, fault):
    """The holds of the partner during this answer (5.4)."""
    last = 120 if fault == 2 else 128
    out = []
    time = lambda: rng.turn("hold", [SERVED[0], SERVED[1], SERVED[1], rng.between(*SERVED), rng.between(SERVED[0], 1500)])
    pull = lambda: rng.turn("pull", [PULL[0], PULL[1], rng.between(*PULL)])
    how = rng.below(36 if fault == 3 else 100)
    if e["abort"]:
        e["abort"] = min(e["abort"], last)
        if how < 30 and e["abort"] > 1:
            out = [(rng.between(1, e["abort"] - 1), pull(), time())]
        out.append((e["abort"], pull(), rng.turn("abort", [ABORT[0], ABORT[0], rng.between(*ABORT)])))
    elif how < 18:
        some = [12, 12, 13, rng.between(1, last)] if fault == 3 else [1, 8, 9, last - 1, last, rng.between(1, last), rng.between(1, last)]
        out = [(rng.turn("held bit %d" % fault, some), pull(), time())]
    elif how < 31:
        bits = sorted(rng.shuffle(range(1, last + 1))[:rng.between(2, 8)])
        out = [(b, pull(), time()) for b in bits]
    elif how < 36:                                 # every bit
        out = [(0, pull(), rng.pick([SERVED[0], rng.between(SERVED[0], 1500), rng.between(SERVED[0], 5000)]))]
    e["holds"] = out


# ---------------------------------------------------------------- the computer (7)

def load(data, fault):
    return ([2, fault] if fault else [1]) + [len(data)] + list(data)


def too_long(rng):
    """A payload of at most 64 bytes that needs more than 14 coded bytes, often just 15."""
    some = rng.shuffle([x for x in range(256) if x != MARK])
    p = rng.turn("too long", [some[:15], some[:64], [x for x in some[:5] for _ in range(3)], [MARK, 1, MARK, 2, MARK, 3, MARK, 4, 4],
                              some[:12] + [some[12]] * 52, [rng.byte() for _ in range(40)] + some[:15]])
    assert len(encode(p)) > 14 and len(p) <= 64
    return p


def wrong_command(rng, kind):
    """(bytes, code): commands that the node must report and drop (7.1, 7.3)."""
    many = lambda: [rng.below(256) for _ in range(rng.turn("N", [65, 255, rng.between(66, 254)]))]
    bad_f = rng.turn("F", [0, 4, 0x81, 0xFF, rng.between(5, 255)])
    front = [1] if rng.chance(50) else [2, rng.between(1, 3)]
    if kind == 1:
        return [rng.turn("unknown", [0, 3, 0x81, 0xFF, rng.between(3, 255)])], 1
    if kind == 2:
        d = many()
        return front + [len(d)] + d, 2
    if kind == 3:
        d = payload(rng)
        return [2, bad_f, len(d)] + d, 3
    if kind == 4:
        d = too_long(rng)
        return front + [len(d)] + d, 4
    if rng.chance(50):                             # two things wrong: the lowest code
        d = many()
        return [2, bad_f, len(d)] + d, 2
    d = too_long(rng)
    return [2, bad_f, len(d)] + d, 3


def computer(rng, ex):
    """The script of the computer (INTERFACE 6)."""
    out = ["W 30"]                                 # the partner must see CLK low before the first command
    for k, e in enumerate(ex):
        e["given"] = None
        if e["load"] is not None and e["load"]["style"] != "early":
            b = list(e["load"]["bytes"])
            for f in ex[k + 1:]:                   # the next commands go with it and wait in the queue
                if f["load"] is not None:
                    if f["load"]["style"] != "early":
                        break
                    b += f["load"]["bytes"]
            if e["load"]["style"] in ("late", "slow"):
                out.append("W 1")                  # then the partner waits already when CLK rises
            if e["load"]["style"] == "slow":       # the node must hold CLK low until it has the last byte (5.2)
                for _ in range(rng.between(1, 2)):
                    if len(b) > 1:
                        i = rng.pick([1, len(b) - 1, rng.between(1, len(b) - 1)])
                        out += ["S " + hexs(b[:i]), "W %d" % rng.between(1, 2)]
                        b = b[i:]
            out.append("S " + hexs(b))
            e["given"] = len([x for x in out if x[0] == "S"]) - 1       # the step that gives the last byte of this load
        busy = e["pause"] + 8000 + sum((128 if h[0] == 0 else 1) * h[2] // 144 for h in e["holds"])
        out.append("L %d" % (busy // 1000 + (3000 if k == 0 else 60)))
        out.append("R %d" % (len(e["reports"]) // 2))
    return out + ["W 5"]


# ---------------------------------------------------------------- the lists

def build(rng, kind, n):
    sizes = rng.deck(range(65), 2 * n, (0, 64))
    lengths = rng.deck(range(15), 2 * n, (0, 14))

    def data():
        how = rng.below(10)
        return corner(rng) if how < 3 else payload(rng, size=sizes.pop()) if how < 7 else payload(rng, coded=lengths.pop())

    ex = [request(rng, data()) for _ in range(n)]
    for want in (0, 254) * max(1, n // 100):       # the edges of the sum modulo 255
        ex[rng.below(n)] = request(rng, with_check(rng, 0, want))
    edges = {0: [0] * max(1, n // 100), 1: [254, 0] * max(1, n // 100)}
    if kind == "faults":
        wrong = rng.deck(REJECTED, n // 2)
        places = rng.shuffle(range(n - 1))[:n // 2]                    # the last exchange is right: then nothing stays loaded
        rest = [k for k in rng.shuffle(range(n)) if k not in places]
        wrong += rng.deck(ACCEPTED, min(len(rest), max(4, 22 * n // 100)))
        turns = dict((c, rng.below(12)) for c in REJECTED + ACCEPTED)
        for k, cat in zip(places + rest, wrong):
            bad(rng, ex[k], cat, turns[cat])
            turns[cat] += 1
    faults = rng.deck([0] * 5 + [1, 2, 3], n, (0, 1, 2, 3))
    styles = rng.deck(["late"] * 4 + ["plain"] * 2 + ["early"] * 2 + ["slow"] * 2, n)
    now, before = None, 0
    for e in ex:
        e["load"] = None
        if now is None:
            fault = faults.pop()
            left = edges.get(fault)
            now = (with_check(rng, 0x80, left.pop()) if left and rng.chance(60) else data(), fault)
            e["load"] = {"bytes": load(*now), "style": styles.pop(), "bad": []}
            size = len(e["load"]["bytes"])
            after = e is not ex[0] and last["abort"] and last["holds"][-1][2] == ABORT[0]
            if e is ex[0] or after or (e["load"]["style"] == "early" and before + size > 100):
                e["load"]["style"] = "late"        # after a hold of just 120 us the partner sees that the node pulls CLK (5.4)
            if after:
                last["low_after"] = True
            before = size + (before if e["load"]["style"] == "early" else 0)
        e["answer"] = now
        if not e["code"]:
            holds(rng, e, now[1])
        if not e["keep"]:
            now = None
        last = e
    if kind == "faults":
        loads = [e["load"] for e in ex if e["load"] is not None]
        for what in range(1, 6):
            for i in range(max(1, 6 * n // 100)):
                it = rng.pick(loads)
                b, code = wrong_command(rng, what)
                it["bytes"] = b + it["bytes"]
                it["bad"].insert(0, code)
    for e in ex:                                   # what must come of it
        d, fault = e["answer"]
        c = encode(d)
        b = whole(0x80 | len(c), c)
        b.append((right_check(b) + (fault == 1)) % 255)
        e["frame"], e["bits"] = b, 120 if fault == 2 else 128
        reports = "".join("e1%02x" % x for x in (e["load"]["bad"] if e["load"] else []))
        if e["code"]:
            reports += "e0%02x" % e["code"]
        else:
            reports += "81%02x%s82%02x" % (len(e["payload"]), "".join("%02x" % x for x in e["payload"]), 4 if e["abort"] else fault)
        e["reports"] = reports
    return ex


def main():
    kind, seed, n, folder = sys.argv[1], sys.argv[2].lower(), int(sys.argv[3]), sys.argv[4]
    if kind not in ("good", "faults") or n < 1:
        sys.exit("usage: od.py <good|faults> <seed hex> <n> <folder>")
    int(seed, 16)
    rng = Rng("od/%s/%s/%d" % (kind, seed, n))
    ex = build(rng, kind, n)
    script = computer(rng, ex)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "partner.txt"), "w") as f:
        for e in ex:
            f.write("x %d %d %d %08x %d %d %d %d %x %d %s %s\n" % (
                e["pause"], e["first"], e["data"], e["seed"], e["how"], e["stop"], e["wait"], e["more"], e["check"], e["form"],
                hexs(e["bytes"]), hexs([x for h in e["holds"] for x in (h[0], h[1], h[2] >> 8, h[2] & 255)])))
    with open(os.path.join(folder, "computer.txt"), "w") as f:
        f.write("\n".join(script) + "\n")
    out = [{"cat": e["cat"], "code": e["code"], "given": e["given"], "abort": e["abort"], "how": e["how"], "stop": e["stop"], "wait": e["wait"],
            "fault": e["answer"][1], "frame": hexs(e["frame"]), "bits": e["bits"], "holds": [h[0] for h in e["holds"]],
            "reports": e["reports"], "bad_commands": len(e["load"]["bad"]) if e["load"] else 0, "low_after": e["low_after"]}
           for e in ex]
    with open(os.path.join(folder, "truth.json"), "w") as f:
        json.dump({"id": "od", "kind": kind, "seed": seed, "n": n, "ex": out}, f, indent=0, sort_keys=True)
        f.write("\n")


if __name__ == "__main__":
    main()

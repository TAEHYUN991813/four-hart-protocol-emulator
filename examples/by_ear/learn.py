# 칩이 기록한 여덟 메시지와 그 내용만으로 처음 보는 프로토콜의 규칙(sheet)을 알아내는 도구
# SPDX-License-Identifier: Apache-2.0
"""learn(hear, payloads) -> (sheet, notes), or (None, reason) if it is not sure.

hear(i, prescale) makes the device send message i again and returns the chip's record (chip.Record).

The way from the record to the sheet:
  1. listen    every message is heard once in full, with the finest time step that fits the record
  2. grids     the longest slot that divides all times between two changes
  3. wires     every way of rules.md to read the levels as bits that fits all messages: start, tail, stuffing
  4. bytes     bit order and parity; the known payload shows where it sits and which mask it has
  5. check     the sums and all CRCs that give the check bytes of all messages
  6. signal    every sheet that is left must give the eight messages again, change by change
  7. measure   the slot is measured until the end of the longest message is known to 1/33 of a slot

More than one sheet can be left. If they give the same signal for other payloads too, they are the same
protocol in other words, and the simplest one is taken. If they do not, the lesson has not settled the
question: for example no run was long enough to show after how many bits a bit is stuffed. The answer is
then "not sure", also when the draw makes one of them much more likely: a wrong sheet is worse than none.
"""
import itertools
import math
import random

TICK = 20               # ns, one clock of the chip
ROOM = 440              # entries of the record that a message may take (it holds 448 after the first change)
SKEW = 6                # clocks: on real wires the changes of one instant can come 100 ns apart; one more for the sampling
SLOT = 600, 30000       # ns, the range of the rules


class Unsure(Exception):
    """The reason why there is no sheet."""


# ------------------------------------------------------------------------------------ 1. the record

def heard(record):
    """The changes [(clock, pins)], the first pair is the rest before them; whether the end is in the record;
    and the entries that one change takes.

    A tick of dt is 2**prescale clocks. A change that falls on a tick is not counted in dt, which adds
    one clock on average; a filler stands for 256 ticks (docs/capture.md).
    """
    e, step = record.entries, 2 ** record.prescale
    if record.trigger is None:
        raise Unsure("nothing changed on the wires")
    t, last = 0, e[record.trigger - 1][0] if record.trigger else e[-1][0]
    rest, alone = last, []                                # [(clock, wire)]
    entries = 0
    for i, (pins, dt) in enumerate(e[record.trigger:]):
        filler = dt == 255 and pins == last
        t += 0 if i == 0 else 256 * step if filler else dt * step + 1
        if not filler:
            entries += 1
            alone += [(t, w) for w in range(8) if (pins ^ last) >> w & 1]
            last = pins
    # changes of different wires that can be SKEW clocks apart belong to one instant
    count = [sum(w == v for _, w in alone) for v in range(8)]
    instants = []
    for t0, w in alone:
        if instants and t0 - instants[-1][0][0] < SKEW + step and all(w != v for _, v in instants[-1]):
            instants[-1].append((t0, w))
        else:
            instants.append([(t0, w)])
    if len(instants) < 3:
        raise Unsure("too few changes on the wires")
    out = [(0, rest)]
    for together in instants:                             # its time is that of the wire that changes most: the clock
        at = max(together, key=lambda one: count[one[1]])[0]
        out.append((at, out[-1][1] ^ sum(1 << w for _, w in together)))
    gaps = [b[0] - a[0] for a, b in zip(out[1:], out[2:])]
    return out, not record.full or bool(gaps) and t - out[-1][0] >= 20 * min(gaps), entries / len(instants)


def steady(changes):
    """The places in changes[1:] where the wire that changes most often does: always, or the clock.
    Only their times are compared, because another wire can come later."""
    turns = [a[1] ^ b[1] for a, b in zip(changes, changes[1:])]
    wire = max(range(8), key=lambda w: sum(v >> w & 1 for v in turns))
    return [k for k, v in enumerate(turns) if v >> wire & 1]


def fitting(gaps, crowd, prescale):
    """How many of these gaps, in clocks, fit the record at a time step. crowd: the entries of one change."""
    used = 1
    for k, g in enumerate(gaps):
        used += crowd + int(g) // (256 << prescale)
        if used > ROOM:
            return k
    return len(gaps)


def listen(hear, payloads):
    """All messages in full, all records as (message, prescale, changes), and the entries of one change."""
    messages, records, crowd = [None] * len(payloads), [], 1

    def take(i, prescale):
        nonlocal crowd
        changes, whole, each = heard(hear(i, prescale))
        records.append((i, prescale, changes))
        crowd = max(crowd, each)
        if whole:
            messages[i] = changes
        return whole

    order = sorted(range(len(payloads)), key=lambda i: -len(payloads[i]))
    for used in (2, 4, 6):                                # the longest message sets the time step
        if take(order[0], used):
            break
    else:
        raise Unsure("the longest message does not fit the record")
    gaps = [b[0] - a[0] for a, b in zip(messages[order[0]][1:], messages[order[0]][2:])]
    gaps.append(20 * min(gaps))                           # and the silence that shows the end
    best = next((p for p in range(used) if fitting(gaps, crowd, p) == len(gaps)), used)
    for i in order[1:]:
        if not any(take(i, p) for p in (best, best + 1, best + 2)):
            raise Unsure(f"message {i} does not fit the record")
    return messages, records, crowd


# ------------------------------------------------------------------------------------ 2. the slot

def grids(gaps):
    """Slots, in clocks and longest first, of which all gaps are whole multiples. gaps: [(clocks, time step)].

    A change may be 0.05 slots off, so a gap 0.1, and every entry of the record adds a step of its clock.
    The mean of all gaps of the same number of slots is much closer; it tells 3 and 5 slots from 2 and 3
    longer ones."""
    low, found = min(gaps), []
    for parts in range(1, 7):                            # the shortest gap is this many slots
        near = [g for g, step in gaps if g <= low[0] * (1 + 0.2 / parts) + low[1] + step]
        slot = sum(near) / len(near) / parts
        for _ in range(5):
            k = [max(1, round(g / slot)) for g, _ in gaps]
            slot = sum(a * g for a, (g, _) in zip(k, gaps)) / sum(a * a for a in k)
        fits = SLOT[0] * 0.99 <= slot * TICK <= SLOT[1] * 1.01 and all(abs(slot / s - 1) > 0.01 for s in found)
        for a in set(k):                                 # all gaps of a slots, each alone and their mean
            off = [g - a * slot for b, (g, _) in zip(k, gaps) if b == a]
            bound = 0.1 * slot + max(step for b, (_, step) in zip(k, gaps) if b == a)
            fits &= max(map(abs, off)) <= bound + 0.02 * slot
            fits &= abs(sum(off)) / len(off) <= 2 * bound / len(off) ** 0.5 + 0.01 * slot
        if fits:
            found.append(slot)
    return found


def doubt(x, crowd, slot, prescale, jitter):
    """The variance of the slot, as a part of itself, from one record with changes at the slots x.

    jitter is the least and the most that it can be, in slots. Three things blur a record:
    noise  the jitter and the time step of every change
    walk   a change on a tick of dt is not counted, which loses a tick: 1 clock per change on average
    bias   with little jitter all changes can lie on a tick, or none does; then the average is wrong
    """
    n, step = len(x), 2 ** prescale
    if n < 3:
        return math.inf
    low, high = jitter
    noise = 4 * high ** 2 + (step / slot) ** 2
    walk = 1.2 * n * crowd * (step - 1) / slot ** 2
    ticks = step / max(1, 2 * low * slot)                 # the width of the jitter fits this often in a step
    bias = (n * crowd / slot) ** 2 * min(step - 1, ticks - 1 if ticks > 2 else ticks ** 2 / 4)
    return (noise / n + walk + bias) / (x[-1] - x[0]) ** 2


def measure(hear, messages, records, crowd, slots, slot, end):
    """The slot in clocks. Every record gives one value by least squares; they count by their doubt.

    The end of a message is off by the number of its slots (at most end) times the error of the slot. A
    record that is full before the end can still be the better ruler: it has the finer time step."""
    used = [sum(r[0] == i for r in records) for i in range(len(slots))]

    def alike(record):
        """The changes are those of the message, so that they can be counted."""
        return all(a[1] == b[1] for a, b in zip(record[2], messages[record[0]]))

    records = list(filter(alike, records))

    def ruler(i, changes):
        """The steady changes of a record: their slots, and their times in clocks."""
        places = [k for k in steady(changes) if k < len(slots[i])]
        return [slots[i][k] for k in places], [changes[k + 1][0] for k in places]

    def jitter():
        """The least and the most jitter that explains the gaps of the records with the finest time step."""
        finest = min(p for _, p, _ in records)
        off = []
        for i, p, changes in records:
            if p == finest:
                x, t = ruler(i, changes)
                off += [((t[k + 1] - t[k]) / slot - (x[k + 1] - x[k])) ** 2 for k in range(len(x) - 1)]
        mean = sum(off) / len(off)
        return [min(0.05, (1.5 * max(0, v)) ** 0.5) for v in (mean - (2 ** finest / slot) ** 2, mean)]

    def reach(i, prescale):
        """The slots of the changes of message i that fit the record at this time step."""
        x = slots[i]
        return x[:fitting([(b - a) * slot for a, b in zip(x, x[1:])], crowd, prescale) + 1]

    def result(jitter):
        over = under = 0
        for i, prescale, changes in records:
            x, t = ruler(i, changes)
            mx, mt = sum(x) / len(x), sum(t) / len(t)
            if len(x) > 2:
                weight = 1 / doubt(x, crowd, slot, prescale, jitter)
                over += weight * sum((a - mx) * (b - mt) for a, b in zip(x, t)) / sum((a - mx) ** 2 for a in x)
                under += weight
        return over / under, under ** -0.5

    for i in sorted(range(len(slots)), key=lambda i: -slots[i][-1]) * 3:
        known = jitter()
        if result(known)[1] * end < 0.03:
            break
        if used[i] < 4:
            used[i] += 1
            prescale = min(range(8), key=lambda p: doubt(reach(i, p), crowd, slot, p, known))
            records += filter(alike, [(i, prescale, heard(hear(i, prescale))[0])])
    return result(jitter())[0]


# ------------------------------------------------------------------------------ 3. levels and bits

def unstuffed(bits, stuff):
    """The bits without the ones that were put in; None if the rule does not hold."""
    if stuff == "none":
        return bits
    n, equal = stuff["after"], stuff["of"] == "equal"
    out, run, last = [], 0, None
    for b in bits:
        if run == n:
            if b == last:
                return None
            run = 1 if equal else 0
        else:
            out.append(b)
            run = (run + 1 if b == last else 1) if equal else (run + 1 if b else 0)
        last = b
    return None if run == n else out


def starts(runs, code):
    """The start patterns that all messages can begin with."""
    out = [[]] if code in ("edges", "pulse") else []
    first = runs[0]
    second = min(r[1] if len(r) > 1 else 0 for r in runs)
    if all(r[0] == first[0] for r in runs) and 4 <= first[0] <= 16:
        out += [[first[0], k] for k in range(2, min(8, second) + 1)]
    ones = next((i for i, r in enumerate(first) if r != 1), 0)
    same = all(r[:ones + 1] == first[:ones + 1] and len(r) > ones + 1 for r in runs)
    if same and ones in (4, 6, 8, 10, 12) and 2 <= first[ones] <= 4:
        out += [[1] * ones + [first[ones], y] for y in range(2, min(4, min(r[ones + 1] for r in runs)) + 1)]
    return out


def body(runs, start, tail):
    """The levels between start and tail, one character per slot, 1 = active."""
    s = "".join("10"[i & 1] * r for i, r in enumerate(runs))
    return s[sum(start):len(s) - tail]


def split(s, n):
    return [s[i:i + n] for i in range(0, len(s), n)]


def toggles(s):
    """1 where the level changes; the level before the first slot is idle."""
    return [int(a != b) for a, b in zip("0" + s, s)]


def one_wire(runs, idle):
    """All readings of one wire: (fields of the sheet, bits of every message, bits per byte or None)."""
    nothing = {"start": [], "tail": 0, "stuff": "none"}

    def level(c):
        return int(c) ^ idle

    # word: every byte brings its own start and stop
    for per_byte, stop in itertools.product((8, 9), (1, 2)):
        size = 1 + per_byte + stop
        cut = [split(body(r, [], 0), size) for r in runs]
        for m in cut:
            m[-1] = m[-1].ljust(size, "0")
        if all(w[0] == "1" and w[-stop:] == "0" * stop for m in cut for w in m):
            for one in (0, 1):
                yield ({"code": "word", "one": one, "stop": stop, **nothing},
                       [[int(level(c) == one) for w in m for c in w[1:-stop]] for m in cut], per_byte)

    least = min(r[-1] for r in runs)                      # the last run is active and holds the tail
    for start in starts(runs, "level"):
        for tail in range(0, min(4, least) + 1):
            bodies = [body(r, start, tail) for r in runs]
            both = {"start": start, "tail": tail}
            if tail:
                for n in range(3, 8):
                    stuff = {"after": n, "of": "equal"}
                    for one in (0, 1):
                        yield ({"code": "level", "one": one, "stuff": stuff, **both},
                               [unstuffed([int(level(c) == one) for c in s], stuff) for s in bodies], None)
                        yield ({"code": "toggle", "on": one, "stuff": stuff, **both},
                               [unstuffed([int(c == one) for c in toggles(s)], stuff) for s in bodies], None)
                    ones = {"after": n, "of": "ones"}
                    yield ({"code": "toggle", "on": 0, "stuff": ones, **both},
                           [unstuffed([1 - c for c in toggles(s)], ones) for s in bodies], None)
                if all(len(s) % 2 == 0 and set(split(s, 2)) <= {"10", "01"} for s in bodies):
                    for one in ("10", "01"):
                        yield ({"code": "halves", "one": one, "stuff": "none", **both},
                               [[int(level(h[0]) == int(one[0])) for h in split(s, 2)] for s in bodies], None)
            places = [split(s, 4) for s in bodies]
            if not tail:
                for m in places:
                    m[-1] = m[-1].ljust(4, "0")
            if all(len(g) == 4 and g.count("1") == 1 for m in places for g in m):
                yield ({"code": "pairs", "stuff": "none", **both},
                       [[b for g in m for b in (g.index("1") >> 1, g.index("1") & 1)] for m in places], 8)

    for start in starts(runs, "edges"):
        for tail in range(1, min(4, least) + 1):
            bodies = [toggles(body(r, start, tail)) for r in runs]
            if all(len(s) % 2 == 0 and all(s[::2]) for s in bodies):
                for on in (0, 1):
                    yield ({"code": "edges", "on": on, "start": start, "tail": tail, "stuff": "none"},
                           [[int(c == on) for c in s[1::2]] for s in bodies], None)

        # pulse: pairs of an active and an idle run
        rest = [r[len(start):] if sum(start) == sum(r[:len(start)]) else [] for r in runs]
        for tail in range(0, 5):
            if not all(rest) or tail and any(r[-1] != tail for r in rest):
                continue
            cut = [split(r[:-1] if tail else r, 2) for r in rest]
            kinds = sorted({tuple(p) for m in cut for p in m if len(p) == 2})
            if len(kinds) != 2 or max(map(max, kinds)) > 6 or not tail and kinds[0][0] == kinds[1][0]:
                continue
            if tail:
                symbols = [[tuple(p) for p in m] for m in cut]
            else:                                         # the idle time of the last bit is part of the silence
                symbols = [[next((k for k in kinds if k[0] == p[0]), None) for p in m] for m in cut]
            for zero, one in (kinds, kinds[::-1]):
                yield ({"code": "pulse", "zero": list(zero), "one": list(one), "start": start, "tail": tail, "stuff": "none"},
                       [[{zero: 0, one: 1}.get(p, 2) for p in m] for m in symbols], None)


def clocked(messages, slots, pins, rest):
    """All readings of a clock beside the data, with or without a select wire."""
    for order in itertools.permutations(pins):
        data, clock = order[:2]
        fields = {"code": "clocked", "idle": rest >> data & 1, "select": "none"}
        ends = []
        for m, x in zip(messages, slots):
            state, seen = rest, []
            for (_, p), at in zip(m[1:], x):
                seen += [(at, w, p >> w & 1) for w in order if (p ^ state) >> w & 1]
                state = p
            c = [at for at, w, _ in seen if w == clock]
            ends.append((seen, c))
        if any(not c or len(c) % 2 or any(b - a != 1 for a, b in zip(c, c[1:])) for _, c in ends):
            continue                                      # a clock changes in every slot from the first change on
        for late in (True, False):
            bits = []
            leads = set()
            for seen, c in ends:
                begin = c[0] - late
                changes = [(at, v) for at, w, v in seen if w == data]
                if any((at - begin) % 2 for at, _ in changes):
                    break                                 # the data changes only where a bit begins
                level = [rest >> data & 1] + [v for _, v in changes]
                bits.append([level[sum(at <= begin + 2 * k for at, _ in changes)] for k in range(len(c) // 2)])
                if len(order) == 3:
                    sel = [at for at, w, _ in seen if w == order[2]]
                    leads.add((begin - sel[0], sel[-1] - begin - len(c)) if len(sel) == 2 else None)
            else:
                f = {**fields, "clock": {"idle": rest >> clock & 1, "edge": "late" if late else "early"}, "pins": list(order)}
                if len(order) == 3:
                    if len(leads) != 1 or None in leads or not all(1 <= v <= 4 for v in list(leads)[0]):
                        continue
                    lead, trail = leads.pop()
                    f["select"] = {"active": 1 - (rest >> order[2] & 1), "lead": lead, "trail": trail}
                for one in (0, 1):
                    yield {**f, "one": one}, [[int(b == one) for b in m] for m in bits], None


# ----------------------------------------------------------------------------------- 4. the bytes

def bytes_of(bits, payloads, per_byte):
    """All ways to read the bits as bytes that hold the payloads: fields of the sheet."""
    if any(m is None or 2 in m for m in bits):
        return
    for size in (8, 9) if per_byte is None else (per_byte,):
        extra = {len(m) / size - len(p) for m, p in zip(bits, payloads)}
        if len(extra) != 1 or list(extra)[0] not in (0, 1, 2, 3, 4, 5):
            continue
        extra = int(extra.pop())
        groups = [split(m, size) for m in bits]
        parity = "none"
        if size == 9:
            sums = {sum(g) & 1 for m in groups for g in m}
            if len(sums) != 1:
                continue
            parity = "odd" if sums.pop() else "even"
        for order in ("msb", "lsb"):
            data = [[int("".join(map(str, g[:8] if order == "msb" else g[7::-1])), 2) for g in m] for m in groups]
            for head, length, check in itertools.product((0, 1, 2), (0, 1), (0, 1, 2)):
                at = head + length
                if at + check != extra:
                    continue
                masks = {b ^ c for m, p in zip(data, payloads) for b, c in zip(m[at:], p)}
                if len(masks) != 1 or len({tuple(m[:head]) for m in data}) != 1:
                    continue
                kind = "none"
                if length:
                    more = {m[head] - len(p) for m, p in zip(data, payloads)}
                    kind = "payload" if more == {0} else "rest" if more == {check} else None
                if kind is None:
                    continue
                fields = {"order": order, "parity": parity, "head": data[0][:head], "length": kind, "mask": masks.pop()}
                if not check:
                    yield {**fields, "check": "none"}
                    continue
                for cover in ("all", "payload"):
                    covered = [m[0 if cover == "all" else at:len(m) - check] for m in data]
                    for c in checks(covered, [m[-check:] for m in data]):
                        yield {**fields, "check": {**c, "cover": cover}}


# ----------------------------------------------------------------------------------- 5. the check

def mirrored(v, width):
    return int(f"{v:0{width}b}"[::-1], 2)


def times(a, b):
    """Product of two polynomials over GF(2), bit i of the number is the coefficient of x^i."""
    out = 0
    while b:
        out ^= a * (b & -b)
        b &= b - 1
    return out


def divide(a, b):
    q = 0
    while a.bit_length() >= b.bit_length():
        s = a.bit_length() - b.bit_length()
        q |= 1 << s
        a ^= b << s
    return q, a


def common(a, b):
    while b:
        a, b = b, divide(a, b)[1]
    return a


def checks(covered, sent):
    """All rules that give the check bytes of every message."""
    if len(sent[0]) == 1:
        values = [s[0] for s in sent]
        xors = []
        for data in covered:
            x = 0
            for b in data:
                x ^= b
            xors.append(x)
        for kind, start in (("sum", {(v - sum(d)) & 255 for v, d in zip(values, covered)}),
                            ("negsum", {(-v - sum(d)) & 255 for v, d in zip(values, covered)}),
                            ("xor", {v ^ x for v, x in zip(values, xors)})):
            if len(start) == 1:
                yield {"kind": kind, "start": start.pop()}
        for c in crcs(covered, values, 8):
            yield {"kind": "crc8", **c}
    else:
        for first in ("high", "low"):
            values = [s[0] << 8 | s[1] if first == "high" else s[1] << 8 | s[0] for s in sent]
            for c in crcs(covered, values, 16):
                yield {"kind": "crc16", **c, "first": first}


def crcs(covered, values, width):
    """All CRCs with these values. A CRC is the rest of a division by the polynomial G = x^width + poly:

        value + xorout = data * x^width + init * x^bits   (mod G)

    The sum of two messages loses xorout, and two such sums together lose init. What is left is a multiple
    of G, so G is found as a common divisor and not by trying all polynomials.
    """
    for mirror in (False, True):
        data = [int("".join(f"{mirrored(b, 8) if mirror else b:08b}" for b in m), 2) for m in covered]
        value = [mirrored(v, width) if mirror else v for v in values]
        sums = [((d ^ data[0]) << width ^ v ^ value[0], (1 << 8 * len(m)) ^ (1 << 8 * len(covered[0])))
                for d, v, m in zip(data[1:], value[1:], covered[1:])]        # e = init * f (mod G)
        multiple = 0
        for (e, f), (e2, f2) in itertools.combinations(sums, 2):
            shared = common(f, f2)
            if shared:
                multiple = common(multiple, times(e, divide(f2, shared)[0]) ^ times(e2, divide(f, shared)[0]))
        for e, f in sums:
            if not f:
                multiple = common(multiple, e)
        while multiple and not multiple & 1:
            multiple >>= 1                                # poly is odd, so x does not divide G
        spare = multiple.bit_length() - 1 - width
        if not 0 <= spare <= 12:
            continue
        for h in range(1 << spare, 2 << spare):
            g, left = divide(multiple, h)
            if left or g.bit_length() != width + 1:
                continue
            for init, xorout in init_and_xorout(g, sums, data[0], value[0], len(covered[0]), width):
                yield {"poly": g ^ 1 << width, "init": init, "mirror": mirror,
                       "xorout": mirrored(xorout, width) if mirror else xorout}


def init_and_xorout(g, sums, data, value, length, width):
    """Pairs that fit all messages: the simplest one of every group that is the same for all lengths."""
    f, e = g, 0
    for e2, f2 in sums:                                   # Euclid on init * f = e and init * f2 = e2
        while f2:
            q, left = divide(f, f2)
            f, f2, e, e2 = f2, left, e2, divide(e ^ times(q, e2), g)[1]
        if divide(e2, g)[1]:
            return
    init, left = divide(e, f)
    if left:
        return
    free = divide(g, f)[0]
    best = {}
    for h in range(1 << min(f.bit_length() - 1, 12)):
        i = divide(init ^ times(free, h), g)[1]
        x = divide(data << width ^ i << 8 * length, g)[1] ^ value
        group = divide(times(i, 0x101), g)[1]             # equal if the inits differ by the same amount after any byte
        plain = (sum(v not in (0, (1 << width) - 1) for v in (i, x)), i, x)
        best[group] = min(best.get(group, plain), plain)
    for _, i, x in best.values():
        yield i, x


# ------------------------------------------------------------------------- 6. from a sheet to a signal

def check_of(c, data):
    if c["kind"] in ("sum", "negsum"):
        s = c["start"] + sum(data)
        return [(s if c["kind"] == "sum" else -s) & 255]
    if c["kind"] == "xor":
        x = c["start"]
        for b in data:
            x ^= b
        return [x]
    width = 8 if c["kind"] == "crc8" else 16
    r = c["init"]
    for b in data:
        r ^= (mirrored(b, 8) if c["mirror"] else b) << (width - 8)
        for _ in range(8):
            r = r << 1 ^ (c["poly"] | 1 << width if r >> (width - 1) else 0)
    r = (mirrored(r, width) if c["mirror"] else r) ^ c["xorout"]
    return [r] if width == 8 else [r >> 8, r & 255] if c["first"] == "high" else [r & 255, r >> 8]


def signal(sheet, payload):
    """The message as [(slot, levels of the wires)], one pair per change, counted from the first change."""
    data = [b ^ sheet["mask"] for b in payload]
    check, tail = sheet["check"], 0 if sheet["check"] == "none" else 2 if sheet["check"]["kind"] == "crc16" else 1
    front = sheet["head"] + ([] if sheet["length"] == "none" else [len(data) + (tail if sheet["length"] == "rest" else 0)])
    if tail:
        data = data + check_of(check, front + data if check["cover"] == "all" else data)
    bits = []
    for b in front + data:
        eight = [b >> k & 1 for k in range(8)]
        bits += eight if sheet["order"] == "lsb" else eight[::-1]
        if sheet["parity"] != "none":
            bits.append(sum(eight) & 1 ^ (sheet["parity"] == "odd"))
    if sheet["stuff"] != "none":
        n, equal = sheet["stuff"]["after"], sheet["stuff"]["of"] == "equal"
        out, run = [], 0
        for b in bits:
            run = (run + 1 if out and b == out[-1] else 1) if equal else (run + 1 if b else 0)
            out.append(b)
            if run == n:
                out.append(1 - b)
                run = 1 if equal else 0
        bits = out
    idle, code = sheet["idle"], sheet["code"]
    rest = (idle,)
    if code == "clocked":
        early = sheet["clock"]["edge"] == "early"
        low = sheet["clock"]["idle"]
        rest = (idle, low)
        wire = [(b ^ 1 ^ sheet["one"], low ^ half ^ early) for b in bits for half in (0, 1)]
        if sheet["select"] != "none":
            on = sheet["select"]["active"]
            rest, alone = (idle, low, 1 - on), [(idle, low, on)]
            wire = alone * sheet["select"]["lead"] + [w + (on,) for w in wire] + alone * sheet["select"]["trail"]
    else:
        wire = [idle ^ 1 ^ (k & 1) for k, r in enumerate(sheet["start"]) for _ in range(r)]
        if code == "word":
            size = 8 if sheet["parity"] == "none" else 9
            for w in split(bits, size):
                wire += [1 - idle] + [b ^ 1 ^ sheet["one"] for b in w] + [idle] * sheet["stop"]
        elif code == "level":
            wire += [b ^ 1 ^ sheet["one"] for b in bits]
        elif code == "halves":
            wire += [b ^ 1 ^ int(h) for b in bits for h in sheet["one"]]
        elif code == "pulse":
            for b in bits:
                on, off = sheet["one"] if b else sheet["zero"]
                wire += [1 - idle] * on + [idle] * off
        elif code == "pairs":
            for a, b in split(bits, 2):
                wire += [idle ^ (k == 2 * a + b) for k in range(4)]
        else:                                             # toggle and edges
            v = idle
            for b in bits:
                if code == "edges":
                    v ^= 1
                    wire.append(v)
                v ^= b == sheet["on"]
                wire.append(v)
        wire = [(v,) for v in wire + [1 - idle] * sheet["tail"]]
    changes = [(k, b) for k, (a, b) in enumerate(zip([rest] + wire, wire + [rest])) if a != b]
    return [(k - changes[0][0], b) for k, b in changes]


# --------------------------------------------------------------------------------------- the lesson

def plainness(sheet):
    """Small for a sheet that needs few words: this decides between sheets that mean the same signal."""
    c = sheet["check"]
    odd = [] if c == "none" else [v for k, v in c.items() if k in ("start", "init", "xorout")]
    full = 0xFFFF if c != "none" and c["kind"] == "crc16" else 0xFF
    return (c != "none" and c["kind"].startswith("crc"), sum(v not in (0, full) for v in odd), len(sheet["head"]),
            sheet["mask"] != 0, sum(v != 0 for v in odd), sheet["length"] == "rest",
            c != "none" and c["cover"] == "payload", len(sheet["start"]), str(sheet))


def probes(sheets):
    """Payloads that tell sheets apart: all lengths, any bytes, and long runs of equal bits behind every mask."""
    rng = random.Random(1)
    out = [bytes(rng.randrange(256) for _ in range(n)) for n in range(1, 11) for _ in range(5)]
    for m in sorted({s["mask"] for s in sheets}):
        out += [bytes([v ^ m] * n) for v in (0, 255) for n in (1, 4, 10)]
        out += [bytes(rng.choice((0, 255, 1, 128, 127, 254)) ^ m for _ in range(10)) for _ in range(10)]
    return out


def read(messages, slot, payloads):
    """All sheets, with this slot, that give exactly these messages; and the slots of the changes."""
    rest = messages[0][0][1]
    moved = 0
    for m in messages:
        if m[0][1] != rest or m[-1][1] != rest:
            raise Unsure("the wires do not rest at the same levels")
        for _, p in m:
            moved |= p ^ rest
    pins = [p for p in range(8) if moved >> p & 1]
    slots = []
    for m in messages:
        x = [0]
        for (a, _), (b, _) in zip(m[1:], m[2:]):
            x.append(x[-1] + max(1, round((b - a) / slot)))
        slots.append(x)
    if len(pins) == 1:
        runs = [[b - a for a, b in zip(x, x[1:])] for x in slots]
        ways = (({"pins": pins, "idle": rest >> pins[0] & 1, **f}, b, n) for f, b, n in one_wire(runs, rest >> pins[0] & 1))
    elif len(pins) <= 3:
        ways = (({"start": [], "tail": 0, "stuff": "none", **f}, b, n) for f, b, n in clocked(messages, slots, pins, rest))
    else:
        raise Unsure(f"{len(pins)} wires change")
    found = []
    for fields, bits, per_byte in ways:
        for more in bytes_of(bits, payloads, per_byte):
            sheet = {**fields, **more}
            if all(signal(sheet, p) == [(k, tuple(v >> w & 1 for w in sheet["pins"])) for k, (_, v) in zip(x, m[1:])]
                   for p, m, x in zip(payloads, messages, slots)):
                found.append(sheet)
    return found, slots


def choose(sheets):
    """The simplest sheet, if all of them give the same signal for any payload."""
    sheets.sort(key=plainness)
    first = sheets[0]
    tests = probes(sheets)
    for other in sheets[1:]:
        if any(signal(first, p) != signal(other, p) for p in tests):
            raise Unsure("two rules explain all messages: " + "; ".join(
                f"{k} {v} or {other[k]}" for k, v in first.items() if v != other.get(k, v)))
    return first


def learn(hear, payloads):
    """The sheet of the protocol and what was learned in words, or None and the reason."""
    try:
        messages, records, crowd = listen(hear, payloads)
        gaps = [(m[b + 1][0] - m[a + 1][0], 2 ** p * math.ceil(crowd))
                for _, p, m in records for a, b in itertools.pairwise(steady(m))]
        for slot in grids(gaps):
            sheets, slots = read(messages, slot, payloads)
            if sheets:
                break
        else:
            raise Unsure("no rule of the page explains all messages")
        sheet = choose(sheets)
        end = max(signal(sheet, bytes([v] * 10))[-1][0] for v in (0, 85, 170, 255))
        sheet["slot_ns"] = round(measure(hear, messages, records, crowd, slots, slot, end) * TICK, 1)
        return sheet, describe(sheet)
    except Unsure as why:
        return None, str(why)


def describe(sheet):
    """What was learned, in plain words, one line per thing."""
    s, code, pins = sheet, sheet["code"], sheet["pins"]
    hl = ("low", "high")
    rest, active = hl[s["idle"]], hl[1 - s["idle"]]

    def us(slots):
        return f"{slots * s['slot_ns'] / 1000:.4g} us"

    if code == "clocked":
        clock, select = s["clock"], s["select"]
        out = [f"{('two', 'three')[len(pins) - 2]} wires: data on P{pins[0]}, a clock on P{pins[1]}, which rests {hl[clock['idle']]}",
               f"one bit lasts {us(2)} and is read in the middle, where the clock goes {hl[clock['idle'] ^ (clock['edge'] == 'late')]}",
               f"a 1 is {hl[s['one']]}; the data wire rests {rest}"]
        if select != "none":
            out[0] += f", and a select on P{pins[2]}"
            out.append(f"select goes {hl[select['active']]} {us(select['lead'])} before the first bit"
                       f" and back {us(select['trail'])} after the last")
    else:
        out = [f"one wire, P{pins[0]}, rests {rest}"]
        if code == "word":
            out += [f"one bit lasts {us(1)}; a 1 is {hl[s['one']]}",
                    f"every byte begins with one {active} bit and ends with {s['stop']} {rest}"]
        elif code == "level":
            out.append(f"one bit lasts {us(1)}; a 1 is {hl[s['one']]}")
        elif code == "toggle":
            out.append(f"one bit lasts {us(1)}; a {s['on']} changes the level, a {1 - s['on']} keeps it")
        elif code == "halves":
            first = int(s["one"][0])
            out.append(f"one bit lasts {us(2)}; a 1 is {hl[first]} and then {hl[1 - first]}, a 0 is the other way round")
        elif code == "edges":
            out.append(f"one bit lasts {us(2)}; every bit begins with a change, and a {s['on']} has one more in the middle")
        elif code == "pulse":
            out += [f"a {n} is {us(on)} {active} and {us(off)} {rest}" for n, (on, off) in enumerate((s["zero"], s["one"]))]
        elif code == "pairs":
            out.append(f"two bits last {us(4)}: one {active} pulse of {us(1)} in one of four places")
        if s["start"]:
            pulses, (on, off) = len(s["start"]) // 2 - 1, s["start"][-2:]
            out.append("a message begins with " + (f"{pulses} short pulses, then " if pulses else "") + f"{us(on)} {active} and {us(off)} {rest}")
        if s["tail"]:
            out.append(f"it ends with {us(s['tail'])} {active}")
        if s["stuff"] != "none":
            what = "equal bits in a row one other bit" if s["stuff"]["of"] == "equal" else "ones in a row a zero"
            out.append(f"after {s['stuff']['after']} {what} is put in")
    out.append(f"{'high' if s['order'] == 'msb' else 'low'} bit first")
    if s["parity"] != "none":
        out.append(f"every byte is followed by a bit for {s['parity']} parity")
    if s["head"]:
        out.append("the message starts with " + " ".join(f"0x{b:02X}" for b in s["head"]))
    if s["length"] != "none":
        out.append("a length byte counts the " + ("payload bytes" if s["length"] == "payload" else "bytes behind it"))
    if s["mask"]:
        out.append(f"every payload byte is XORed with 0x{s['mask']:02X}")
    c = s["check"]
    if c == "none":
        return out + ["there is no check"]
    over = "all bytes" if c["cover"] == "all" else "the payload"
    if "poly" in c:
        digits = 2 * (1 + (c["kind"] == "crc16"))
        out.append(f"the last {'byte is' if digits == 2 else 'two bytes are'} a CRC-{4 * digits} of {over} with polynomial 0x{c['poly']:0{digits}X}")
        out.append(f"it starts at 0x{c['init']:0{digits}X}" + (", takes the low bit first" if c["mirror"] else "")
                   + (f", is XORed with 0x{c['xorout']:0{digits}X} at the end" if c["xorout"] else "")
                   + (f", {c['first']} byte first" if digits == 4 else ""))
    else:
        what = {"sum": "the sum", "negsum": "minus the sum", "xor": "the XOR"}[c["kind"]]
        out.append(f"the last byte is {what} of {over}" + (f" and 0x{c['start']:02X}" if c["start"] else ""))
    return out

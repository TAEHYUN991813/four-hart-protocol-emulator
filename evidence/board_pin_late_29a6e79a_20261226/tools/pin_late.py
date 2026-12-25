#!/usr/bin/env python3
# 칩이 핀 하나를 번갈아 구동한 ILA 기록에서 핀이 칩의 출력을 몇 표본 뒤에 따르는지 세어, 설정 비트가 손상된 핀(J55-8)이 정상 핀 둘(J87-2, J87-4)보다 늦는지 판정하는 도구
"""usage: pin_late.py <result folder> | --selftest
reads 04_capture_data/r<1..3>_<pin>.csv; one sample is 20 ns. The program drives the pin to 1 and 0 eight times slowly
(320 ns, 280 ns) and sixteen times fast (80 ns each). The first change to 1 comes with the output enable and is left out.
lag = samples from the chip's change to the pin's change. Verdict:
  INVALID   a capture is missing, does not hold the 23 rises and 24 falls the program makes, or a healthy pin misses an edge
            or follows later than one sample
  LATE      in every round at least half of the rises of J55-8, slow or fast, come later than the slowest rise of the two
            healthy pins of that round
  NOT_LATE  in no round a rise of J55-8 comes later than that
  MIXED     anything else
exit 0 for LATE, NOT_LATE and MIXED (measurements), 1 for INVALID"""
import collections, csv, os, sys, tempfile

PINS = {"J87_4": (4, 3), "J55_8": (7, 2), "J87_2": (2, 0)}          # header pin: (pad, chip output bit)
HEALTHY = ("J87_2", "J87_4"); DAMAGED = "J55_8"; ROUNDS = (1, 2, 3)


def load(p):
    r = list(csv.reader(open(p))); h, rows = r[0], [x for x in r[2:] if len(x) == len(r[0])]
    col = [next(i for i, n in enumerate(h) if n.startswith(k + "[")) for k in ("pad_in", "pad_oe", "uio_out")]
    return [tuple(int(x[i], 16) for i in col) for x in rows]


def edges(s, pin):
    """[(slow or fast, level, lag or None)] of the changes the chip makes while it drives the pin"""
    pad, bit = PINS[pin]
    d = [(u >> bit & 1) if o >> pad & 1 else None for _, o, u in s]
    at = [i for i in range(1, len(s)) if d[i] is not None and d[i - 1] is not None and d[i] != d[i - 1]]
    end = next((i for i in range(at[-1], len(s)) if d[i] is None), len(s)) if at else 0
    out = []
    for n, (i, e) in enumerate(zip(at, at[1:] + [end])):
        lag = next((k for k in range(e - i) if s[i + k][0] >> pad & 1 == d[i]), None)
        out.append(("slow" if n < 16 else "fast", d[i], lag))       # 8 falls and 8 rises (the last one opens the fast part), then the rest
    return out


def shape(e):
    return sum(1 for x in e if x[1] == 1) == 23 and sum(1 for x in e if x[1] == 0) == 24


def table(e, part, y):
    c = collections.Counter(x[2] for x in e if x[0] == part and x[1] == y)
    return "{" + " ".join("%s:%d" % (k, c[k]) for k in sorted(c, key=lambda v: 99 if v is None else v)) + "}"


def judge(cap):
    """cap: {(round, pin): samples} -> (verdict, lines)"""
    lines, late, any_late = [], [], False
    for r in ROUNDS:
        e = {}
        for p in PINS:
            if (r, p) not in cap:
                return "INVALID", lines + ["round %d %s: no capture" % (r, p)]
            e[p] = edges(cap[r, p], p)
            lines.append("round %d %s rise slow %s fast %s, fall slow %s fast %s" % (r, p, table(e[p], "slow", 1), table(e[p], "fast", 1), table(e[p], "slow", 0), table(e[p], "fast", 0)))
            if not shape(e[p]):
                return "INVALID", lines + ["round %d %s: %d rises and %d falls, want 23 and 24" % (r, p, sum(x[1] for x in e[p]), sum(1 - x[1] for x in e[p]))]
        h = [x[2] for p in HEALTHY for x in e[p]]
        if None in h or max(h) > 1:
            return "INVALID", lines + ["round %d: a healthy pin misses an edge or is later than one sample" % r]
        lim = max(x[2] for p in HEALTHY for x in e[p] if x[1] == 1)
        frac = [sum(1 for x in q if x[2] is None or x[2] > lim) / len(q) for q in ([x for x in e[DAMAGED] if x[1] == 1 and x[0] == part] for part in ("slow", "fast"))]
        lines.append("round %d: rises of J55-8 later than the slowest healthy rise (%d samples): slow %.0f %%, fast %.0f %%" % (r, lim, 100 * frac[0], 100 * frac[1]))
        late.append(max(frac) >= 0.5); any_late |= max(frac) > 0
    return ("LATE" if all(late) else "MIXED" if any_late else "NOT_LATE"), lines


def wave(pin, rise=0, fall=0, slow=8, fast=16, n=4096):
    """what the capture looks like when the pin follows rise and fall samples later"""
    pad, bit = PINS[pin]; d = [None] * 64 + ([1] * 16 + [0] * 14) * slow + [0] + ([1] * 4 + [0] * 4) * fast; d += [None] * (n - len(d)); s = []; lv = 1
    for i in range(n):
        if d[i] is None: lv = 1                                     # the pull-up
        elif d[i] == 1 and all(d[i - j] == 1 for j in range(rise + 1)): lv = 1
        elif d[i] == 0 and all(d[i - j] == 0 for j in range(fall + 1)): lv = 0
        s.append((lv << pad, 0 if d[i] is None else 1 << pad, (d[i] or 0) << bit))
    return s


def selftest():
    base = lambda **k: {(r, p): wave(p, **(k if p == DAMAGED else {})) for r in ROUNDS for p in PINS}
    def chg(c, key, v):
        c = dict(c)
        if v is None: del c[key]
        else: c[key] = v
        return c
    cases = [("all alike", base(), "NOT_LATE"), ("J55-8 rises one sample late", base(rise=1), "LATE"), ("J55-8 rises two samples late", base(rise=2), "LATE"),
             ("J55-8 never rises in the fast part", base(rise=5), "LATE"), ("J55-8 falls late, rises in time", base(fall=1), "NOT_LATE"),
             ("late in one round only", chg(base(), (2, DAMAGED), wave(DAMAGED, rise=1)), "MIXED"),
             ("everything one sample late, the healthy pins too", {(r, p): wave(p, rise=1, fall=1) for r in ROUNDS for p in PINS}, "NOT_LATE"),
             ("a healthy pin two samples late", chg(base(rise=2), (1, "J87_4"), wave("J87_4", rise=2)), "INVALID"),
             ("a healthy pin misses edges", chg(base(), (3, "J87_2"), wave("J87_2", rise=9)), "INVALID"),
             ("a capture is missing", chg(base(rise=1), (3, DAMAGED), None), "INVALID"),
             ("seven slow pulses", chg(base(), (1, "J87_2"), wave("J87_2", slow=7)), "INVALID"),
             ("the pin was not driven", chg(base(), (1, DAMAGED), [(0x80, 0, 0)] * 4096), "INVALID")]
    bad = 0
    for name, c, want in cases:
        v, l = judge(c); bad += v != want
        print("%-5s %-52s %-9s %s" % ("ok" if v == want else "WRONG", name, v, l[-1] if l else ""))
    print("PIN_LATE_SELFTEST %s (%d cases)" % ("PASS" if not bad else "FAIL", len(cases)))
    return bad


if __name__ == "__main__":
    if sys.argv[1] == "--selftest":
        sys.exit(1 if selftest() else 0)
    d = os.path.join(sys.argv[1], "04_capture_data"); f = lambda r, p: os.path.join(d, "r%d_%s.csv" % (r, p))
    v, l = judge({(r, p): load(f(r, p)) for r in ROUNDS for p in PINS if os.path.exists(f(r, p)) and os.path.getsize(f(r, p))})
    print("\n".join(l)); print("PIN_LATE_JUDGE " + v); sys.exit(1 if v == "INVALID" else 0)

#!/usr/bin/env python3
# 찾기 시험의 판정기: 칩이 OpenOCD 의 접속만 보고 찾은 창의 두 끝을, 마이크로컨트롤러가 칩 없이 스스로 잰 읽는 때와 견줌
"""usage: python3 -B judge_find.py <plan.tsv> <run folder with run_main/<row>/>

Times are clocks of the microcontroller (144 MHz, 6.94 ns) from a fall of SWCLK to the fall of SWDIO behind it, noted by its timer TIM2.
Truth (rows moment*, the chip is silent): the microcontroller makes the fall itself, one clock later each time, and ARM's code says what it read.
Search (all other rows): the chip counts its places in steps of 20 ns = 2.88 clocks. One constant for the whole run turns them into the timer's
clocks: the mean of (time of the fall - 2.88 x place) over all falls of the searches. The truth is not used for it."""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.dont_write_bytecode = True
import judge_dap as J  # noqa: E402
from find_run import STARTS, clock_of  # noqa: E402

NS = 1000 / 144         # one clock of the microcontroller
STEP = 0.020 * 144      # clocks in one step of the chip
LIMIT = 3               # steps between an end that the chip found and the truth, by the chip's own numbers
NOTED = int(LIMIT * STEP + 1) + 0.5     # the same in the timer's notes, in clocks: 3 steps are 8.64 clocks, a note can be one clock off, and it lies n + 0.5 clocks from the reading
CLEAR = 2               # clocks between the last fall before a reading and the first one after it
PLACES = 97             # places of the pulse around each reading
NOTHING = 1023          # the timer noted no fall
HINT = "set 16 0,1,1,0,0,0,1,0"       # the bytes that the chip gets before every search


def truth(run, names, count, khz):
    """for the readings of ACK[0] and ACK[1]: (latest fall that was read as fallen, earliest one that was not), or None"""
    ends = []
    for end in (0, 1):
        seen, missed, n = [], [], 0
        for name in names:
            f = os.path.join(run, "run_main", name, "moment.txt")
            for l in open(f) if os.path.exists(f) else []:
                v = l.split()
                if v[0] == str(khz) and v[2] == str(end):
                    n += 1
                    t, a = int(v[4]), int(v[5])
                    if a in ((0,), (1, 8))[end]:
                        seen.append(t)
                    if a in ((1, 8), (3,))[end]:
                        missed.append(t)
        if not seen or not missed or len(seen) + len(missed) != n or n != PLACES * count * len(names) or abs(min(missed) - max(seen)) > CLEAR:
            return None
        ends.append((max(seen), min(missed)))
    return ends


def searches(d):
    """per search: clock of the list, what the PC noted after each start of OpenOCD, (time, acknowledge) of all reads of DPIDR, clocks that OpenOCD asked for"""
    if not os.path.exists(d + "/found.txt"):                            # the runner stopped before this row
        return [], 0
    logs, broken = J.parts(d + "/dap.log")
    log, out = {n: x for part, _, n, x in logs if part == "ocd"}, {}
    for l in open(d + "/found.txt"):
        if l[0] == "#":
            continue
        v = [int(x) for x in l.split()]
        s = out.setdefault(v[0], (v[1], [], [], set()))
        s[1].append(v[4:])
        for q, a, n in log.get(STARTS * v[0] + v[3], []):
            if q[:1] == b"\x05" and q[2:] == b"\x01\x02" and len(a) > 2:
                s[2].append((n >> 22, a[2]))
            if q[0] == 0x11:
                s[3].add(struct.unpack("<I", q[1:5])[0] // 1000)
    return [out[k] for k in sorted(out)], broken


def places(s):
    """the chip's place at each read of DPIDR, from its two ends and the order of its steps; None if they do not fit together or a note is missing"""
    _, starts, tries, _ = s
    _, _, cycle, _, _, early, late, _, refused = starts[-1]
    yes = [i for i, (_, a) in enumerate(tries) if a == 1]
    if any(t == NOTHING for t, _ in tries) or cycle or not early or not late or len(yes) != 2 or yes[1] != len(tries) - 1 or refused != len(tries) - 2:
        return None
    p = [early - yes[0] + i for i in range(yes[0] + 1)] + [early + 8 - i for i in range(yes[1] - yes[0])]
    return p if p[-1] == late else None


def distances(s, constant, moments):
    """ns from ARM's reading of ACK[0] to the early end, and from the late end to ARM's reading of ACK[1]: by the chip's own numbers, and by the timer in the
    two reads of DPIDR that the host accepted"""
    early, late = s[1][-1][5:7]
    a0, a1 = (sum(m) / 2 for m in moments)
    t = [t for t, a in s[2] if a == 1]
    return [NS * x for x in (STEP * early + constant - a0, a1 - STEP * late - constant, t[0] - a0, a1 - t[1])]


def verdict(s, constant, m):
    """is the search right, and its four distances (None: no two ends, or no truth)"""
    d, last = distances(s, constant, m[s[0]]) if places(s) and m[s[0]] else None, s[1][-1]
    return d is not None and max(abs(x) for x in d[:2]) <= LIMIT * STEP * NS and max(abs(x) for x in d[2:]) <= NOTED * NS and last[0] == 1 and last[7] == (last[5] + last[6]) // 4 + 1, d


def span(v, digits=0):
    return "%.*f to %.*f" % (digits, min(v), digits, max(v)) if v else "-"


def load(plan, run):
    """rows of the plan, clocks, {clock: the two moments}, {row: (searches, broken frames)}, the constant in clocks, once from each fall of the searches"""
    rows = [l.rstrip("\n").split("\t") for l in open(plan) if l.strip() and l[0] != "#"]
    clocks = [int(c) for c in rows[0][3].split(",")]
    first = [r for r in rows if r[0].startswith("moment")]
    m = {khz: truth(run, [r[0] for r in first], int(first[0][4]), khz) for khz in clocks}
    all_rows = {r[0]: searches(os.path.join(run, "run_main", r[0])) for r in rows if not r[0].startswith("moment")}
    part = [t - STEP * p for name, (ss, _) in all_rows.items() if not name.startswith("ctl") for s in ss for (t, _), p in zip(s[2], places(s) or [])]
    return rows, clocks, m, all_rows, part


def main():
    plan, run = sys.argv[1], sys.argv[2]
    rows, clocks, m, all_rows, part = load(plan, run)
    good, total, worst = all(m.values()), 0, []
    for khz in clocks:
        print("TRUTH asked %d kHz: %s" % (khz, "ARM's code reads ACK[0] between %d and %d clocks after the fall of SWCLK, ACK[1] between %d and %d (%.0f ns, %.0f ns)" % (
            *m[khz][0], *m[khz][1], *(NS * sum(x) / 2 for x in m[khz])) if m[khz] else "NO CLEAR MOMENTS"))
    constant = sum(part) / max(1, len(part))
    print("CONSTANT %.1f ns from the chip's place 0 to the fall on the wire: mean of %d falls, single ones %s ns" % (NS * constant, len(part), span([NS * x for x in part])))
    for name, key, _, listed, count, frozen, _, seed, _ in rows:
        if name.startswith("moment"):
            continue
        (ss, broken), count, wrong = all_rows[name], int(count), []
        board = os.path.join(run, "run_main", name, "board.log")
        sets = [t.split(None, 1)[1].strip() for w, t in J.states(board) if w == "SET"] if os.path.exists(board) else []
        right_list = [s[0] for s in ss] == [clock_of(seed, name, k, clocks) for k in range(count)]
        for k, s in enumerate(ss):
            right, d = verdict(s, constant, m)
            if not right:
                wrong.append(k)
            elif not name.startswith("ctl"):
                worst += [abs(x) for x in d]
        fair = right_list and len(ss) == count and sets == [HINT] * count and broken == 0
        if name.startswith("ctl"):
            must = [k for k, s in enumerate(ss) if s[0] != clocks[0]] if frozen == "1" else list(range(count))
            ok = fair and bool(must) and wrong == must
            print("%s: %d searches, %d wrong%s: %s" % (name, len(ss), len(wrong), " (the clock stood still at %d kHz; the list has another one in %d of them)" % (clocks[0], len(must)) if frozen == "1" else "",
                                                       "the mistake is noticed" if ok else "NOT AS EXPECTED"))
        else:
            ok = fair and not wrong and all(s[3] == {s[0]} for s in ss)
            total += len(ss)
            for khz in clocks:
                g = [s for s in ss if s[0] == khz and places(s)]
                d = [distances(s, constant, m[khz]) for s in g] if m[khz] else []
                print("%s asked %d kHz: %d searches; early end at place %s, %s ns after the reading of ACK[0]; late end at place %s, %s ns before the reading of ACK[1]; %d reads of DPIDR, %d of them refused" % (
                    name, khz, len(g), span([s[1][-1][5] for s in g]), span([x[0] for x in d]), span([s[1][-1][6] for s in g]), span([x[1] for x in d]),
                    sum(len(s[2]) for s in g), sum(s[1][-1][8] for s in g)))
            print("%s: %d of %d searches right%s, %d starts of OpenOCD" % (name, len(ss) - len(wrong), count, "" if ok else " (NOT ALL, or a list, a clock or the start bytes are wrong)", sum(len(s[1]) for s in ss)))
        print("ROW %s %s" % (name, "PASS" if ok else "FAIL"))
        good &= ok
    print("FIND_JUDGE %s %d rows: %d searches with an unchanged OpenOCD, largest distance between an end that the chip found and ARM's reading %.0f ns (limit %.0f ns by the chip's own numbers, %.0f ns in the timer's notes)" % (
        "PASS" if good else "FAIL", len(rows), total, max(worst, default=0), LIMIT * STEP * NS, NOTED * NS))


if __name__ == "__main__":
    main()

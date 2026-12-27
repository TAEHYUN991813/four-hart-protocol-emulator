#!/usr/bin/env python3
# JTAG 찾기 시험의 판정기: 칩이 OpenOCD 의 접속만 보고 찾은 창의 두 끝을 ARM 코드가 자리마다 읽은 결과와 견주고, 프로그램마다 되는 접속 수를 셈
"""usage: python3 -B judge_jfind.py <plan.tsv> <run folder with board.log and run_main/<row>/>

A place is the number of ticks of the chip (40 ns) from a falling edge of TCK to the change of TDO behind it, in the check scan of OpenOCD.
Truth (rows map*): the places are set by hand, one after the other, and ARM's code says at each one what it read. No search runs then.
Search (rows find*, long): the chip walks through the places by itself. OpenOCD's own commands say what it thought of each place.
Connections and scans are counted by ../judge_dap.py, unchanged."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.dont_write_bytecode = True
import judge_dap as J  # noqa: E402
from jfind_run import CHECK, RESET  # noqa: E402

LIMIT = 2               # places between an end that the chip found and the end that ARM's code saw
FEW = 0.1               # share of connections that may be right where a program is said to fail
RIGHT = "1101"          # the check scan as the host must read it: 1,0,0,0 and two ones from TDI


def sections(path):
    """what the chip's side said, from one LOADED to the next; the first one is the start of the board script"""
    out = []
    for w, t in J.states(path) if os.path.exists(path) else []:
        if w == "LOADED":
            out.append([])
        if out:
            out[-1].append((w, t))
    return out[1:]


def truth(run, names):
    """{kHz: {place: [right answers, tests]}} for every map row"""
    maps = []
    for name in names:
        m, f = {}, os.path.join(run, "run_main", name, "map.txt")
        for l in open(f) if os.path.exists(f) else []:
            v = l.split()
            m.setdefault(int(v[0]), {})[int(v[1])] = [v[6:].count(RIGHT), len(v) - 6]
        maps.append(m)
    return maps


def ends(m):
    """first and last place that ARM's code read right in half of the tests or more, if all places between them are of that kind too"""
    good = [p for p in sorted(m) if 2 * m[p][0] >= m[p][1]]
    return (good[0], good[-1]) if good and good == list(range(good[0], good[-1] + 1)) and min(m) < good[0] and good[-1] < max(m) else None


def against(p, yes, m):
    """OpenOCD's answer at a place is the opposite of every test that ARM's code made there and at the two places beside it"""
    return p in m and all(m[q][0] == (0 if yes else m[q][1]) for q in (p - 1, p, p + 1) if q in m)


def search(d):
    """places tried with OpenOCD's verdict from its own commands, what the chip noted at the end, and whether both sides agree on every start"""
    f = os.path.join(d, "found.txt")
    notes = [[int(x) for x in l.split()] for l in open(f) if l[0] != "#"] if os.path.exists(f) else []
    logs, broken = J.parts(d + "/find.log") if notes else ([], 0)
    logs, tries, agree = {k: x for part, _, k, x in logs if part == "find"}, [], broken == 0
    for k, ok, *n in notes:
        q = [c for c, _, _ in logs.get(k, [])]
        i = q.index(CHECK) if CHECK in q else -1
        if i < 0 or i + 1 == len(q):                    # no check scan in this start: the setting is already so wrong that the data scan failed
            agree = False
            continue
        yes = q[i + 1] != RESET
        place = n[2] if yes else n[2] + 1 if n[0] else n[7] - 1
        agree &= yes == (n[5] == 5) and (ok == 1) == yes
        tries.append((place, yes))
    return tries, notes[-1][2:] if notes else None, agree


def span(v):
    return "%d" % v[0] if v and min(v) == max(v) else "%d to %d" % (min(v), max(v)) if v else "-"


def load(plan, run):
    """rows of the plan, {kHz: (ends of all map rows together or None, {place: [right, tests]}, ends of each map row)}, the counts of every kind of block, and
    the rows that ran with another program than the plan has, or in which somebody wrote to the chip (only the map rows may do that)"""
    rows = [l.rstrip("\n").split("\t") for l in open(plan) if l.strip() and l[0] != "#"]
    side = sections(os.path.join(run, "board.log"))
    side = {r[0]: side[i] if i < len(side) else [] for i, r in enumerate(rows)}
    J.states = lambda path: side[os.path.basename(os.path.dirname(path))]
    maps, true = truth(run, [r[0] for r in rows if r[0].startswith("map")]), {}
    for khz in [int(c) for c in rows[0][3].split(",")]:
        each, whole = [ends(m.get(khz, {})) for m in maps], {}
        for m in maps:
            for p, (right, n) in m.get(khz, {}).items():
                a = whole.setdefault(p, [0, 0])
                a[0], a[1] = a[0] + right, a[1] + n
        same = bool(each) and all(each) and max(abs(a - b) for x in each for y in each for a, b in zip(x, y)) <= 1
        true[khz] = (ends(whole) if same else None, whole, each)
    groups, odd = {}, []
    for name, key, _, khz, connects, amount, exchanges, seed, _ in rows:
        if [t.split()[0] for w, t in side[name] if w == "LOADED"] != [key] or not name.startswith("map") and any(w == "SET" for w, _ in side[name]):
            odd.append(name)
        if name.startswith("map"):
            continue
        khz, kind, d, text = int(khz), name.rstrip("0123456789"), os.path.join(run, "run_main", name), []
        g = groups.setdefault((kind, khz), {"blocks": 0, "right": 0, "asked": 0, "answers": 0, "lists": 0, "scans": 0, "full": 0, "bad": [], "found": []})
        try:
            good = J.jtag_row((name, [khz], int(connects), int(amount), seed), d, text.append, int(exchanges))
        except (OSError, IndexError, ValueError, TypeError) as x:
            good, text = False, ["no verdict, %s: %s" % (type(x).__name__, x)]
        c = re.search(r"OpenOCD (\d+) of (\d+)", " ".join(text))
        a = re.search(r"(\d+) scans in (\d+) commands, (-?\d+) answers right", " ".join(text))
        for k, v in (("blocks", 1), ("right", int(c[1]) if c else 0), ("asked", int(connects)), ("scans", int(a[1]) if a else 0), ("lists", int(a[2]) if a else 0), ("answers", max(0, int(a[3])) if a else 0)):
            g[k] += v
        if key in ("find", "swap", "ignore"):
            tries, n, agree = search(d)
            t = true.get(khz, (None, {}, []))
            walk = bool(tries) and [p for p, _ in tries] == list(range(tries[0][0], tries[0][0] - len(tries), -1))
            seen = bool(tries) and not tries[-1][1]         # OpenOCD refused the last place, so the early end was found and is not only the earliest place of the program
            f = {"row": name, "tries": tries, "early": n[7] if n else 0, "late": n[6] if n else 0, "setting": n[1] if n else 0, "against": [p for p, yes in tries if against(p, yes, t[1])],
                 "near": bool(n) and t[0] is not None and abs(n[7] - t[0][0]) <= LIMIT and abs(n[6] - t[0][1]) <= LIMIT}
            g["found"].append(f)
            if key == "find":
                good &= bool(agree and walk and seen and f["near"] and not f["against"] and n[0] == 0 and n[1] == (n[6] + n[7]) // 2 - 2)
        g["full"] += good
        g["bad"] += [] if good else [name]
    return rows, true, groups, odd


def main():
    rows, true, groups, odd = load(sys.argv[1], sys.argv[2])
    verdicts, fast = [], max(true)

    def say(ok, text):
        verdicts.append(ok)
        print("%s  %s" % ("PASS" if ok else "FAIL", text))

    for khz, (both, m, each) in true.items():
        sure, some = [p for p in sorted(m) if m[p][0] == m[p][1]], [p for p in sorted(m) if 0 < m[p][0] < m[p][1]]
        say(both is not None, "truth, asked %d kHz: ARM's code reads the check scan right in all tests at the places %s%s, never at the others from %s (%s tests at each); %s" % (
            khz, span(sure), "".join(", in %d of %d at %d" % (*m[p], p) for p in some), span(sorted(m)), span([n for _, n in m.values()]),
            "ends by the half: %d and %d, in the single rows %s" % (*both, " ".join("%d..%d" % x for x in each)) if both else "NO CLEAR ENDS"))
    for (kind, khz), g in sorted(groups.items(), key=lambda x: (x[0][0].startswith("ctl"), x[0])):
        f = g["found"]
        text = "%s, asked %d kHz: %d blocks, %d of %d connections of OpenOCD right, %d of %d answers to ARM's commands right" % (kind, khz, g["blocks"], g["right"], g["asked"], g["answers"], g["lists"])
        if f:
            text += "; the search: %s starts of OpenOCD, early end at place %s, late end at %s, setting %s, %d of %d searches with both ends near the truth, %d answers against the truth" % (
                span([len(x["tries"]) for x in f]), span([x["early"] for x in f]), span([x["late"] for x in f]), span([x["setting"] for x in f]), sum(x["near"] for x in f), len(f), sum(len(x["against"]) for x in f))
        if kind.startswith("ctl"):
            ok = g["right"] == 0 and 2 * g["answers"] < g["lists"] and not any(x["near"] for x in f) and len(f) == g["blocks"] and all(x["tries"] for x in f)
            say(ok, text + (": the mistake is noticed" if ok else ""))
        elif kind == "plain" and khz == fast:
            ok = g["right"] <= FEW * g["asked"] and g["full"] == 0
            say(ok, text + (": this clock is too fast for it" if ok else ""))
        elif kind == "fixed":
            print("      %s (no claim)" % text)
        else:
            say(g["full"] == g["blocks"], text + ("; not right: " + " ".join(g["bad"]) if g["bad"] else ""))
    say(not odd, "%d of %d rows ran with the program of the plan, and nobody wrote to the chip in them, except in the map rows%s" % (len(rows) - len(odd), len(rows), "; not: " + " ".join(odd) if odd else ""))
    print("JFIND_JUDGE %s %d rows, %d verdicts" % ("PASS" if all(verdicts) else "FAIL", len(rows), len(verdicts)))
    return all(verdicts)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)

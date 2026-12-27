#!/usr/bin/env python3
# 스펙 본문에 인쇄된 예제의 비트를 그대로 선의 시각표로 바꾸고, 칩이 낸 변화와 컴퓨터가 받은 바이트를 같은 예제와 견주는 자체 시험 도구
"""replay.py make <f2|fs|fp> <folder> [<bit time, ns>]       partner.txt, computer.txt, truth.json
replay.py judge <folder>                                   one line REPLAY

The bits on the wires are read from the tables of specs/<id>/spec.md. Nothing here can make or read a frame: a wrong byte is only seen as a wrong bit."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
T0 = 2000                                                           # ns from the start of an exchange to its first change
TICK = 1000 / 170
B8 = r"((?:[01] ){7}[01])"


def f2(bit):
    blocks = {}
    for part in re.split(r"\n(?=\w+ on (?:DOWN|UP)\.)", (ROOT / "specs/f2/spec.md").read_text())[1:]:
        rows = re.findall(r"^ ?\d+- ?\d+ .*?" + B8 + "  [HL]", part, re.M)
        blocks.setdefault(part.split(".")[0], []).append([int(c) for r in rows for c in r.split()])
    data1, data2 = blocks["DATA on DOWN"]
    life, answer, alive = blocks["LIFE on DOWN"][0], blocks["ANSWER on UP"][0], blocks["LIFE on UP"][0]
    assert all(len(b) == 96 for b in (data1, data2, life, answer, alive))

    def changes(bits, bit):
        out, was = [], 1
        for k, b in enumerate(bits):
            for t, v in ((k * bit - bit / 2, 1 - b), (k * bit, b)):
                if v != was:
                    out.append((t, v))
                    was = v
        return out + ([(95.5 * bit, 1)] if not was else [])
    ex, want = [], []
    for at, down, up in ((1000, data1, answer), (2000, data2, None), (3000, life, alive)):
        ex.append((1, at, 100, 0, 0, [(T0 + t, v) for t, v in changes(down, bit)]))
        end = T0 + 95.5 * bit
        want.append({"first": [end + 10000, end + 50000], "edges": [[], changes(up, 130) if up else []], "tol": 15})
    return "1 0 1", ex, want, "S c13564e7\nS c212345678\nR 14\n", "d3" "d135a1b2c3d4" "d16cf00f807f" "d3"


def fs(bit):
    ex, want = [], []
    for part in (ROOT / "specs/fs/spec.md").read_text().split("**Exchange ")[1:]:
        falls, clk, sel = [float(x) for x in re.search(r"SEL falls at ([\d.]+), CLK rises for the first time at ([\d.]+), .*?SEL rises at (\d+\.\d+)", part).groups()]
        pd, nd = [], []
        for a, b, p, n in re.findall(r"^(\d+)(?:-(\d+))? +[\d.]+ +[0-9A-F]{2} +" + B8 + r" .*? [0-9A-F]{2} +" + B8, part, re.M):
            k = int(b or a) - int(a) + 1
            pd += [int(c) for c in p.split()] * k
            nd += [int(c) for c in n.split()] * k
        first = T0 + (clk - falls) * 1000
        rises = [first + k * bit for k in range(len(pd))]
        steps = [(T0, 4)]
        for t, d in zip(rises, pd):
            steps += [(t, 1 | d << 2), (t + bit / 2, d << 2)]
        steps.append((T0 + (sel - falls) * 1000, 12))
        ex.append((13, round(falls), 80, 0, 0, steps))
        want.append({"rises": rises, "bits": nd, "half": bit / 2, "end": steps[-1][0]})
    assert len(ex) == 7
    ex[5:] = [(m, at + 1800, *rest) for m, at, *rest in ex[5:]]       # the simulated computer may be held for some ms before its second command
    return "13 0 12", ex, want, "R 4\nW 1\nS 0210f7\nR 1\nS 035aa5ff\nR 5\n", "e4" "d1013c" "a1" "d10201ff" "a1" "e4"                 # e4 at both ends: the partner is silent


def fp(bit):
    lines = [[int(c) for c in s] for s in re.findall(r"^([01]{130,})$", (ROOT / "specs/fp/spec.md").read_text(), re.M)]
    assert [len(x) for x in lines] == [140, 145, 143, 147]
    ex, want = [], []
    for at, request, answer in ((1000, lines[0], lines[1]), (1700, lines[2], lines[3]), (2270, lines[2], lines[3])):
        steps = [(T0 + k * bit, b | (1 - b) << 1) for k, b in enumerate(request)] + [(T0 + len(request) * bit, 3)]
        end = steps[-1][0]
        ex.append((3, at, 100, T0, end - 130, steps))
        own, edges = answer + [None], []
        for wire in (0, 1):
            was, e = 1, []
            for k, b in enumerate(own):
                v = 1 if b is None else b ^ wire
                if v != was:
                    e.append((k * 150, v))
                    was = v
            edges.append(e)
        want.append({"first": [end + 10000, end + 20000], "edges": edges, "tol": 15, "after": end + 5000, "slow": len(answer) * 150})
    return "0 3 0", ex, want, "S 5aff00ff0000000080\nR 20\n", "613c0123456789abcdef" "603d1020304050" "0f0000"


def make(name, folder, bit):
    setup, ex, want, script, report = {"f2": f2, "fs": fs, "fp": fp}[name](bit)
    out = ["x s " + setup]
    for mask, at, end, a, b, steps in ex:
        out.append("x n %d %d %d %d %d" % (mask, at, end, round(a), round(b)))
        words = ["%d %d" % (round(t), v) for t, v in steps]
        out += ["x e " + " ".join(words[i:i + 60]) for i in range(0, len(words), 60)]
    (folder / "partner.txt").write_text("\n".join(out) + "\n")
    (folder / "computer.txt").write_text("L 100\n" + script)
    (folder / "truth.json").write_text(json.dumps({"id": name, "want": want, "report": report}))


def judge(folder):
    truth = json.loads((folder / "truth.json").read_text())
    faults, times, starts, slow, own = [], [], [], [], []
    rows = [l.split() for l in (folder / "partner.log").read_text().splitlines() if l.startswith("r ")]
    if len(rows) != len(truth["want"]):
        faults.append("%d of %d exchanges" % (len(rows), len(truth["want"])))
    for r, w in zip(rows, truth["want"]):
        load, wait, s0, s1, n_own, worst, n0, n1 = map(int, r[2:10])
        own.append(worst)
        if load or wait or s0 or s1:
            faults.append("exchange %s: load %d wait %d strays %d %d worst %d" % (r[1], load, wait, s0, s1, worst))
        e = [(int(t) * TICK, int(v)) for t, v in (x.split(":") for x in r[10:])]
        wire = [e[:n0], e[n0:]]
        if "bits" in w:                                             # fs: a level at every falling edge, changes after every rise
            got = []
            for t in w["rises"]:
                got.append(([1] + [v for u, v in wire[1] if u <= t + w["half"]])[-1])
            if got != w["bits"]:
                faults.append("exchange %s: ND %s" % (r[1], "".join(map(str, got))))
            for u, v in wire[1]:
                before = [t for t in w["rises"] if t <= u]
                if before and u < w["end"]:
                    times.append(u - before[-1])
            continue
        if not any(w["edges"]):
            if wire[1]:
                faults.append("exchange %s: an answer that nobody wants" % r[1])
            continue
        if "after" in w:                                            # fp: the partner's own frame is in the record of W0 too
            wire[0] = [x for x in wire[0] if x[0] > w["after"]]
        heard = wire[0] if w["edges"][0] else wire[1]
        if not heard:
            faults.append("exchange %s: no answer" % r[1])
            continue
        zero = heard[0][0]
        starts.append(zero - w["first"][0])
        if not w["first"][0] - TICK <= zero <= w["first"][1] + TICK:
            faults.append("exchange %s: the answer starts at %.0f ns" % (r[1], zero))
        for k in (0, 1):
            if not w["edges"][k]:
                continue
            if [v for _, v in wire[k]] != [v for _, v in w["edges"][k]]:
                faults.append("exchange %s: W%d has %d changes, not %d" % (r[1], k, len(wire[k]), len(w["edges"][k])))
                continue
            for (u, _), (t, _) in zip(wire[k], w["edges"][k]):
                (slow if t == w.get("slow") else times).append(u - zero - t)
    low, high = (40, 125) if truth["id"] == "fs" else (-15, 15)
    out = [t for t in times if not low - TICK <= t <= high + TICK]
    if out:
        faults.append("%d of %d node times outside: %s" % (len(out), len(times), " ".join("%.0f" % t for t in out[:8])))
    got = "".join(l.split()[2] for l in (folder / "computer.log").read_text().splitlines() if l[0] in "RTZ" and l.split()[2] != "-")
    if got != truth["report"]:
        faults.append("the computer got %s, not %s" % (got, truth["report"]))
    sim = (folder / "fwsim.out").read_text() if (folder / "fwsim.out").exists() else ""
    faults += [l for l in sim.splitlines() if re.match("CLASH|FLOAT|SIM_ERROR|SIM_TIMEOUT|LATE [1-9]", l)]
    print("REPLAY %s %s exchanges=%d node_times=%d from %.0f to %.0f ns, own edges off by at most %s ticks%s%s" % (
        truth["id"], "FAIL" if faults or not times else "PASS", len(rows), len(times), min(times, default=0), max(times, default=0), max(own, default="?"),
        ", answer starts %.1f to %.1f us after the earliest" % (min(starts) / 1000, max(starts) / 1000) if starts else "",
        ", slow last rise %.0f to %.0f ns" % (min(slow), max(slow)) if slow else ""))
    for f in faults[:6]:
        print("   ", f[:230])
    return 1 if faults or not times else 0


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make(sys.argv[2], Path(sys.argv[3]), float(sys.argv[4]) if len(sys.argv) > 4 else {"f2": 130, "fs": 340, "fp": 150}[sys.argv[2]])
    else:
        sys.exit(judge(Path(sys.argv[2])))

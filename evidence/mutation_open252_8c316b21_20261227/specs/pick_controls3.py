# 증명 도구의 대조군을 정해진 차례로 다시 채우는 스크립트: 핀만 쓰는 칩 시험이 잡았고 같은 입력에서 핀이 0 과 1 로 갈리는 변이만 씀
"""usage: pick_controls3.py <home> <work dir> <cores>      env: VENV (the bin folder of cocotb), PATH (iverilog)
Condition for a control: the test that caught it runs on the bench of the whole chip and touches no name inside the chip; it passes on the
original and fails on the mutant; in these two runs an output pin is 0 in one and 1 in the other at some time after the first rising clock
edge with the reset on, and everything the test drives was the same up to that time (run/pin_diff.py).
Controls of the first lists (controls.json, controls2.json) that meet it stay. In the place of every other one comes the first mutant that
meets it and is not a control yet, in the order of the campaign's registered list (mutants.json, drawn with seed 7): for controls.json from
the same file and module, since the masks name registers of that module, and from the whole list if that module has none; for
controls2.json from the whole list. The four of controls2.json that are no caught mutants (one of the 35 with a needed mask taken away)
stay. killers.tsv: every caught mutant with the test that caught it. No result of step_equiv.py is read here.
Writes controls3.json, controls3.ids (in the place of controls.*), controls4.json, controls4.ids (of controls2.*), controls34.tsv and
dropped.tsv into the work dir."""
import json
import os
import sys

sys.dont_write_bytecode = True
SP = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(SP) + "/run")
from pin_diff import Runner                        # noqa: E402

spec, fin = json.load(open(SP + "/spec.json")), open(SP + "/final.ids").read().split()
old = {"1": json.load(open(SP + "/controls.json")), "2": json.load(open(SP + "/controls2.json"))}
kill = dict(l.rstrip("\n").split("\t") for l in open(SP + "/killers.tsv"))


def why_not(r, c):
    """"" if c meets the condition, else the reason; the run that is missing as a pair (original or mutant, test)."""
    case = kill[c]
    if not r.chip_bench(case):
        return "caught by a test of the module alone" if ":" in case else "caught by a test of two chips"
    if case not in r.orig:
        return ("original", case)
    x = r.rows.get((c, case))
    n = (x[9] if x else r.orig[case][2]).split()
    if n[0] != "0":
        return f"its test touches names inside the chip ({', '.join(n[1:3])}{', ..' if int(n[0]) > 2 else ''})"
    if not x:
        return (c, case)
    if x[2] != "pass" or x[3] != "fail":
        return f"original {x[2]}, mutant {x[3]}"
    if x[4] == "none":
        return "no pin is 0 in one run and 1 in the other" + (f" (x against 0 or 1 from {x[8]} ns on)" if x[8] != "none" else "")
    return "" if x[7] == "same" else "the inputs of the two runs differ before the pins do"


def choose(r, ask):
    """The rule in its order. ask: collects the runs that are still missing."""
    first = {"1": dict(zip(fin, old["1"])), "2": {c: c for c in old["2"] if c not in fin}}
    out, gone, used, L = {}, [], set(), [i for i in r.m if i in kill]
    for k, d in first.items():
        for m, c in d.items():
            w = why_not(r, c)
            if isinstance(w, tuple):
                ask.append(w)
            elif w:
                gone.append((k, m, c, w))
            else:
                out[(k, m)] = c
                used.add(c)
    if ask:
        return None
    for k, m, c, w in gone:
        same = [i for i in L if r.m[i]["file"] == r.m[m]["file"] and r.m[i]["module"] == r.m[m]["module"]] if k == "1" else []
        for i in [x for x in same if x not in used] + [x for x in L if x not in used and x not in same]:
            w2 = why_not(r, i)
            if isinstance(w2, tuple):
                ask.append(w2)
                if len(ask) >= 3 * len(r.cores):
                    return None
                used.add(i)                        # only for this round: the next one starts again
                break
            if not w2:
                out[(k, m)] = i
                used.add(i)
                break
    return None if ask else (first, out, gone)


if __name__ == "__main__":
    os.nice(19)
    W = os.path.abspath(sys.argv[2])
    r = Runner(sys.argv[1], W, [int(c) for c in sys.argv[3].split(",")])
    while True:
        ask = []
        res = choose(r, ask)
        if res:
            break
        r.measure(ask)
    first, out, gone = res
    new = {"1": {}, "2": {}}
    with open(W + "/controls34.tsv", "w") as fh:
        fh.write("list\tmasks of\tcontrol\ttest\tfirst difference at a pin (ns)\tuo_out/uio_out/uio_oe of the original\tof the control\tsince\n")
        for k in first:
            for m in first[k]:
                c = out[(k, m)]
                new[k][c] = spec.get(m, {}) if k == "1" else old["2"][c] if c in old["2"] else {}
                x = r.rows[(c, kill[c])]
                fh.write("\t".join((k, m if k == "1" and spec.get(m) else "-", c, kill[c], x[4], x[5], x[6], "first list" if first[k][m] == c else "new")) + "\n")
        for m in old["2"]:
            if m in fin:
                new["2"][m] = old["2"][m]
                fh.write(f"2\tnone: a needed mask is taken away\t{m}\t-\t-\t-\t-\tfirst list\n")
    with open(W + "/dropped.tsv", "w") as fh:
        fh.write("list\tcontrol\ttest that caught it\tno control any more because\tin its place\n")
        fh.writelines(f"{k}\t{c}\t{kill[c]}\t{w}\t{out[(k, m)]}\n" for k, m, c, w in gone)
    for k, n in (("1", "controls3"), ("2", "controls4")):
        json.dump(new[k], open(f"{W}/{n}.json", "w"), indent=1)
        open(f"{W}/{n}.ids", "w").write("\n".join(new[k]) + "\n")
    print("END", len(new["1"]), len(new["2"]), "dropped", len(gone), flush=True)

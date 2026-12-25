#!/usr/bin/env python3
# GitHub 전체 회귀의 결과 파일을 로컬 회귀(evidence/regression_r6_...)와 시험 하나마다 대조하는 도구: 결과와 시뮬레이션 시각이 같은지
"""Compare every test of a `test_all` run on GitHub with the regression of record of this repository.

usage: compare.py <repository> <folder> [--tsv file]
  <folder>: this evidence folder (results_xml.tar.xz) or the unpacked artifacts of the run (shards/test-all-<nn>/)
Compares the outcome (pass, fail, skip) and, for each test that ran, the simulated time of its end.
Ends with TEST_ALL_COMPARE SAME, INCOMPLETE (runs missing, nothing else wrong) or DIFFERENT.
"""
import glob, io, json, os, sys, tarfile, xml.etree.ElementTree as ET
repo, R = sys.argv[1], sys.argv[2]; tsv = sys.argv[sys.argv.index("--tsv") + 1] if "--tsv" in sys.argv else None
LOCAL = f"{repo}/evidence/regression_r6_8c316b21_20261225"
def tests(b):
    o = {}
    for t in ET.fromstring(b).iter("testcase"):
        k = "skip" if t.find("skipped") is not None else "fail" if t.find("failure") is not None or t.find("error") is not None else "pass"
        assert t.get("name") not in o, t.get("name"); o[t.get("name")] = (k, float(t.get("sim_time_ns") or 0), float(t.get("time") or 0))
    return o
def tar(p):
    with tarfile.open(p) as t: return {os.path.basename(m.name)[:-4]: tests(t.extractfile(m).read()) for m in t if m.isfile() and m.name.endswith(".xml")}
sys.path.insert(0, f"{repo}/tools"); sys.dont_write_bytecode = True
import ci_shards
plan = [(s["shard"], r) for s in json.load(open(f"{repo}/.github/ci_shards.json"))["include"] for m in s["modules"].split() for r, _ in ci_shards.runs(m)]
loc = tar(f"{LOCAL}/results_xml.tar.xz")
hub = tar(f"{R}/results_xml.tar.xz") if os.path.exists(f"{R}/results_xml.tar.xz") else {os.path.basename(p)[:-4]: tests(open(p, "rb").read()) for p in glob.glob(f"{R}/shards/test-all-*/*.xml")}
rows, miss, diff, tdiff, uniq = [], [], [], [], {}
for sh, r in plan:
    g, l = hub.get(r), loc.get(r)
    if g is None: miss.append(r); continue
    if l is None or set(g) != set(l): diff.append(f"{r}: the names of the tests differ"); l = l or {}
    same = same_t = n = 0
    for k, (o, st, w) in g.items():
        u = (r.split(".")[0] if r.split(".")[0] in ci_shards.SPLIT else r, k); uniq[u] = o if uniq.get(u, "skip") == "skip" else uniq[u]   # a part of a split module skips the tests of the other parts
        lo = l.get(k); n += o != "skip"
        if lo and lo[0] == o: same += 1
        elif lo: diff.append(f"{r}.{k}: here {lo[0]}, GitHub {o}")
        if o != "skip" and lo:
            if lo[1] == st: same_t += 1
            else: tdiff.append(f"{r}.{k}: simulated time here {lo[1]:.0f} ns, GitHub {st:.0f} ns")
    c = lambda q: sum(v[0] == q for v in g.values()); rows.append((r, sh, len(g), c("pass"), c("fail"), c("skip"), same, n, same_t, round(sum(v[2] for v in g.values()))))
if tsv:
    with open(tsv, "w") as f:
        f.write("run\tshard\ttests_in_file\tpass\tfail\tskip\tsame_outcome\ttests_that_ran\tsame_simulated_time\ttest_time_s\n"); [f.write("\t".join(map(str, x)) + "\n") for x in rows]
S = lambda i: sum(x[i] for x in rows); U = lambda q: sum(v == q for v in uniq.values())
print(f"runs: planned {len(plan)}, gathered {len(rows)}, missing {len(miss)}"); print(f"tests: {len(uniq)}, pass {U('pass')}, fail {U('fail')}, skipped {U('skip')}; {S(9) / 3600:.1f} h of test time")
print(f"outcome against the run of record: {S(6)} of {S(2)} rows of the result files the same; simulated time: {S(8)} of {S(7)} tests that ran the same")
for x in diff[:40]: print("DIFFERENT", x)
for x in tdiff[:40]: print("SIMULATED_TIME", x)
if miss: print("missing:", " ".join(miss))
print("runs of record that the plan leaves out:", " ".join(sorted(set(loc) - {r for _, r in plan})) or "none")
print("TEST_ALL_COMPARE", "DIFFERENT" if diff or S(4) else "INCOMPLETE" if miss else "SAME")

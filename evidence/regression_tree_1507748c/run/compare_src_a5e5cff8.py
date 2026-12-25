#!/usr/bin/env python3
# regression_tree_1507748c 의 187 행을 regression_src_a5e5cff8 과 모듈별(tests, pass, fail, skip, make_rc)로 대조하는 도구
"""Compare each row of this run's summary.tsv with evidence/regression_src_a5e5cff8/summary.tsv.
usage (from evidence/regression_tree_1507748c): python3 run/compare_src_a5e5cff8.py > run/compare_src_a5e5cff8.tsv"""
import os, sys
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
K = ["tests", "pass", "fail", "skip", "make_rc"]
def load(p):
    L = [l.rstrip("\n").split("\t") for l in open(p)]
    h = L[0]; rows = {}
    for f in L[1:]:
        assert f[0] not in rows, f"duplicate row {f[0]} in {p}"
        rows[f[0]] = {k: f[h.index(k)] for k in K}
    return rows
a = load(os.path.join(here, "summary.tsv"))
b = load(os.path.join(here, "..", "regression_src_a5e5cff8", "summary.tsv"))
hosts = {l.split("\t")[0]: l.split("\t")[1] for l in open(os.path.join(here, "run", "hosts.tsv")) if not l.startswith("module\t")}
print("module\t" + "\t".join(f"{k}_tree\t{k}_src" for k in K) + "\thost_tree\tsame")
diff = 0
for m in sorted(set(a) | set(b)):
    ra, rb = a.get(m), b.get(m)
    same = ra is not None and rb is not None and ra == rb
    diff += not same
    print(m + "\t" + "\t".join(f"{(ra or {}).get(k, '-')}\t{(rb or {}).get(k, '-')}" for k in K) + f"\t{hosts.get(m, '-')}\t{'yes' if same else 'NO'}")
print(f"# {len(a)} rows here, {len(b)} rows in regression_src_a5e5cff8, {len(hosts)} rows in run/hosts.tsv, {diff} rows differ", file=sys.stderr)
sys.exit(1 if diff else 0)

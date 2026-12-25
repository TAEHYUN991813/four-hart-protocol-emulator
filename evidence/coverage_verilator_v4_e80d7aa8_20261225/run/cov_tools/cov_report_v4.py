#!/usr/bin/env python3
# coverage.dat 들을 (A) 11-20 과 같은 방법과 (B) 같은 소스 점을 한 번만 세는 방법으로 세고, run 표와 합친 dat 를 쓰는 도구
"""cov_report_v4.py OUT OLD_COV_SUMMARY

A: 옛 cov_summary.py 를 그대로 부른다. 점의 이름에 계층(h)이 들어 있어 bench 가 tb 인 run 과
   tb2(test_can_j7) 인 run 의 같은 소스 점을 두 점으로 센다 (11-20 의 1,118 = 559 x 2, 42,968 = 21,484 x 2).
B: 계층을 뺀 이름으로 합친 뒤 센다. 종류(line, toggle, branch)를 가르는 규칙은 A 와 같다."""
import collections, glob, lzma, os, re, subprocess, sys
out, old = sys.argv[1:3]
dats = sorted(glob.glob(out + "/out/*.dat"))
rows = [l.rstrip("\n").split("\t") for l in open(out + "/results.tsv")]
queue = [l.split("\t")[0] for l in open(out + "/runs_chip.tsv")]
names = [r[0] for r in rows]
assert len(set(names)) == len(names), "같은 run 이 두 번 적혔습니다"
missing = [q for q in queue if q not in names]
tot = collections.Counter()
with open(out + "/runs.tsv", "w") as fh:
    fh.write("run\trc\tseconds\ttests\tpass\tfail\tskip\n")
    for r in sorted(rows):
        m = re.search(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+) SKIP=(\d+)", r[3] if len(r) > 3 else "")
        v = m.groups() if m else ("", "", "", "")
        for k, x in zip(("tests", "pass", "fail", "skip"), v):
            tot[k] += int(x or 0)
        tot["no_result"] += m is None
        fh.write("\t".join([r[0], r[1][3:], r[2].split()[0], *v]) + "\n")
print(f"runs {len(rows)} of {len(queue)} (missing {len(missing)}), rc!=0 {sum(r[1] != 'rc=0' for r in rows)}, "
      f"no TESTS line {tot['no_result']}, no .dat {len(rows) - len(dats)}, tests {tot['tests']} pass {tot['pass']} fail {tot['fail']} skip {tot['skip']}")
if not dats:
    sys.exit("coverage.dat 가 없습니다")

a = subprocess.run([sys.executable, old] + dats, capture_output=True, text=True, check=True).stdout
open(out + "/coverage_A_as_1120.tsv", "w").write(a)
print("A", a.strip().splitlines()[-1])

pts = {}
for fn in dats:
    for ln in open(fn, encoding="latin-1"):
        if ln.startswith("C '"):
            key, cnt = ln[3:].rstrip("\n").rsplit("' ", 1)
            key = re.sub(r"(^|\x01)f(\x02)?[^\x01]*/(src|macro|test)/", lambda m: m.group(1) + "f" + (m.group(2) or "") + m.group(3) + "/", key)
            pts[key] = pts.get(key, 0) + int(cnt)
with lzma.open(out + "/merged_coverage.dat.xz", "wt", encoding="latin-1") as b:
    b.write("# SystemC::Coverage-3\n")
    for key in sorted(pts):
        b.write("C '%s' %d\n" % (key, pts[key]))


def kind(key):
    f = {}
    for p in key.split("\x01"):
        if p:
            f[p[0]] = p[2:] if p[1:2] == "\x02" else p[1:]
    m = re.search(r"(?:^|/)src/(\w+\.v)$", f.get("f", ""))
    if not m:
        return None
    page, typ = f.get("p", ""), (f.get("t") or "").strip()
    k = "toggle" if "toggle" in page or typ == "toggle" else (
        "line" if typ in ("line", "block", "if", "else", "case", "elsif") or "v_line" in page else typ or page)
    return m.group(1), k


ded = {}
for key, cnt in pts.items():
    k = kind(key)
    if k:
        k = k + (re.sub(r"\x01h\x02[^\x01]*", "", key),)
        ded[k] = ded.get(k, 0) + cnt
agg = collections.defaultdict(lambda: [0, 0])
for (f, k, _), cnt in ded.items():
    for name in (f, "ALL src/"):
        agg[(name, k)][0] += cnt > 0
        agg[(name, k)][1] += 1
with open(out + "/coverage_B_dedup.tsv", "w") as fh:
    fh.write("file\t" + "\t".join(f"{k}_hit\t{k}_pts\t{k}_%" for k in ("line", "toggle", "branch")) + "\n")
    for f in sorted({n for n, _ in agg} - {"ALL src/"}) + ["ALL src/"]:
        row = [f]
        for k in ("line", "toggle", "branch"):
            h, n = agg.get((f, k), [0, 0])
            row += [str(h), str(n), f"{100.0 * h / n:.1f}" if n else "-"]
        fh.write("\t".join(row) + "\n")
print("B", "\t".join(row))
with open(out + "/uncovered_B.txt", "w") as fh:
    for (f, k, key), cnt in sorted(ded.items()):
        if cnt == 0:
            fh.write(f"{f}\t{k}\t" + key.replace("\x01", " ").replace("\x02", "=") + "\n")

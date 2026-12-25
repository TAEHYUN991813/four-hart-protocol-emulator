#!/usr/bin/env python3
# v4 전체 회귀 189 모듈의 최종 합산 판정: 네 PC 의 results.xml 을 직접 읽어 모든 실행을 적고, v2 의 시험 이름과 건너뛴 시험까지 대조
"""한 모듈에 결과가 여럿이면 모두 적고 하나라도 FAIL 이면 FAIL. v2 보다 시험이 적거나 skip 이 많아도 FAIL, 시험이 더 많으면 표시만."""
import os, re, sys
J = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102"; R = J + "/GATE/v3v4_20261222/regress_v4/full"
V2 = J + "/07_WT/v2_docs_wip_20261222/evidence/regression_src_a3aca5e2"
def read(p):
    s = open(p, errors="replace").read()
    if "</testsuites>" not in s: return None
    out = {}
    for m in re.finditer(r'<testcase name="([^"]+)" classname="([^"]+)"[^>]*?(/>|>(.*?)</testcase>)', s, re.S):
        b = m[4] or ""; out[m[2] + "." + m[1]] = "FAIL" if re.search("<failure|<error", b) else "SKIP" if "<skipped" in b else "PASS"
    return out
order = [l.split("\t")[0] for l in open(R + "/order.txt") if l.strip()]
v2 = {l.split("\t")[0]: l.rstrip("\n").split("\t") for l in open(V2 + "/summary.tsv")}
src = {"pc": R + "/results", "mini": R + "/mini/results", "taehyun": R + "/th/results", "window-mini": R + "/wm/results"}
bad = []; tot = {"PASS": 0, "FAIL": 0, "SKIP": 0}; rows = []; multi = 0; new = []
for m in order:
    runs = {}
    for h, d in src.items():
        p = f"{d}/{m}.xml"
        if os.path.exists(p):
            r = read(p); runs[h] = r if r else {}
    runs = {h: r for h, r in runs.items() if r}
    if not runs: bad.append(m + " NO_RESULT"); continue
    multi += len(runs) > 1
    if any("FAIL" in r.values() for r in runs.values()): bad.append(m + " FAIL")
    if len({tuple(sorted(r.items())) for r in runs.values()}) > 1: bad.append(m + " runs differ")
    r = next(iter(runs.values())); c = {k: sum(v == k for v in r.values()) for k in tot}
    for k in tot: tot[k] += c[k]
    o = v2.get(m)
    if o is None: new.append(f"{m}({len(r)})")
    elif len(r) < int(o[1]) or c["SKIP"] > int(o[4]): bad.append(f"{m} tests {len(r)} skip {c['SKIP']} but v2 {o[1]} skip {o[4]}")
    elif len(r) > int(o[1]): new.append(f"{m} +{len(r) - int(o[1])}")
    rows.append(f"{m}\t{len(r)}\t{c['PASS']}\t{c['FAIL']}\t{c['SKIP']}\t{','.join(runs)}")
miss = [m for m in v2 if m not in order and m not in ("module", "name", "test")]
open(R + "/FINAL_summary.tsv", "w").write("module\ttests\tpass\tfail\tskip\truns\n" + "\n".join(rows) + "\n")
print(f"modules {len(rows)}/{len(order)} tests {sum(tot.values())} {tot} modules with more than one run {multi}")
print("more tests than v2:", new or "none", "| in v2 but not run:", miss or "none"); print("DIFFERENCES", bad if bad else "none"); print("REGRESS_FINAL", "PASS" if not bad and not miss and len(rows) == len(order) else "FAIL")

#!/usr/bin/env python3
# 698c6c5 (int5b) 전 모듈 회귀의 결과 XML 과 시간 표를 모아 모듈별 시험 수, PASS/FAIL, 시간 합계를 출력하는 요약 스크립트
# Written after the run, from summarize.py of regression_31851bb_20261113 (queue.txt here has
# one module name per line). Run in the run folder, beside mods.tsv, queue.txt and results/.
import os, xml.etree.ElementTree as ET
R = os.path.dirname(os.path.abspath(__file__))
wall = {}
for line in open(os.path.join(R, "mods.tsv")):
    f = line.rstrip("\n").split("\t")
    wall[f[0]] = (int(f[4]), int(f[5]))
queued = [l.strip() for l in open(os.path.join(R, "queue.txt")) if l.strip()]
rows = []; tot = dict(n=0, p=0, f=0, s=0, sim=0.0)
for m in sorted(queued, key=lambda x: (x != "test", x)):
    x = os.path.join(R, "results", m + ".xml")
    if not os.path.exists(x):
        rows.append((m, None)); continue
    n = p = f = s = 0; sim = 0.0; failed = []
    for tc in ET.parse(x).getroot().iter("testcase"):
        n += 1; sim += float(tc.get("time", 0))
        if tc.find("skipped") is not None: s += 1
        elif tc.find("failure") is not None or tc.find("error") is not None: f += 1; failed.append(tc.get("name"))
        else: p += 1
    rows.append((m, (n, p, f, s, sim, wall.get(m, (None, None)), failed)))
    tot["n"] += n; tot["p"] += p; tot["f"] += f; tot["s"] += s; tot["sim"] += sim
done = [r for r in rows if r[1]]
for m, v in rows:
    if v is None: print(f"{m}\tNOT_DONE"); continue
    n, p, f, s, sim, (rc, w), failed = v
    print(f"{m}\t{n}\t{p}\t{f}\t{s}\trc={rc}\twall={w}\tsim_s={sim:.0f}\t{','.join(failed)}")
print(f"MODULES done={len(done)} of {len(queued)}; tests={tot['n']} pass={tot['p']} fail={tot['f']} skip={tot['s']}; test time summed {tot['sim']:.0f} s")

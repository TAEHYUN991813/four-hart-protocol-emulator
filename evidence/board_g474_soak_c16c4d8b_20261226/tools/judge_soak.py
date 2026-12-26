#!/usr/bin/env python3
# 8시간 반복 시험의 판정기: 라운드마다 등록된 판정기를 다시 부르고, 시간과 끝나지 않은 라운드의 수를 규칙에 견줌
"""usage: judge_soak.py <folder with SOAK_lines.txt, plans/ and judge_units.py>

Rules
  1. The last round ends at least eight hours after the start.
  2. The judge of the registered list says PASS for every round that finished: every row right, every control noticed.
  3. At most one round did not finish. A round that did not finish because a tool failed is named, and it counts for nothing.
A line a round, then SOAK_JUDGE PASS|FAIL with the counts."""
import os, re, subprocess, sys

F = sys.argv[1]
lines = open(os.path.join(F, "SOAK_lines.txt"), encoding="utf8").read().splitlines()
done, stopped, wrong, rows, controls, last = 0, 0, 0, 0, 0, 0
for l in lines:
    m = re.match(r"SOAK_ROUND (round_\d+) from_s (\d+) to_s (\d+) folder (\S+)", l)
    if not m:
        continue
    name, a, b, folder = m[1], int(m[2]), int(m[3]), m[4]
    if folder == "-":
        stopped += 1
        print("%s not finished: %s" % (name, l.split("NOT_FINISHED", 1)[-1].strip() or "no reason recorded"))
        continue
    r = subprocess.run([sys.executable, "-B", os.path.join(F, "judge_units.py"), os.path.join(F, "plans", name + ".tsv"), folder], capture_output=True, text=True)
    j = ([x for x in r.stdout.splitlines() if x.startswith("UNITS_JUDGE ")] or ["UNITS_JUDGE NONE"])[-1]
    ok = j.startswith("UNITS_JUDGE PASS ") and r.returncode == 0
    n = dict(x.split("=") for x in j.split()[2:])
    done += 1; wrong += not ok; rows += int(n.get("rows", 0)); controls += int(n.get("controls", 0)); last = max(last, b)
    print("%s %.2f h to %.2f h: %s" % (name, a / 3600, b / 3600, j))
    for x in r.stdout.splitlines():
        if x.startswith("ROW ") and x.split()[2] != "PASS":
            print("  " + x[:300])
ok = last >= 28800 and done > 0 and wrong == 0 and stopped <= 1
print("SOAK_JUDGE %s rounds finished %d, with a wrong row %d, not finished %d; rows %d, controls %d; %.2f hours" % ("PASS" if ok else "FAIL", done, wrong, stopped, rows, controls, last / 3600))
sys.exit(0 if ok else 1)

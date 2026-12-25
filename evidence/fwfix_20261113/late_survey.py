#!/usr/bin/env python3
# test/ 의 시험 선언마다 STATUS 의 late flag 를 읽는지 text 로 세는 조사 스크립트
"""Usage: late_survey.py <repository root> [petime JSON of setting A]

Counts, by the text of test/test.py and test/test_*.py, the @cocotb.test declarations whose
body reads the late flag (a call of a late helper, a mask of STATUS byte 3 with 0x08, 0x80
or 0x88, late0/late1, no_late) or calls a module-level helper that does. A text count: a
module that checks the flag inside a library (test_host_bringup through host/pehost) or
only compares it between two runs (test_symmetry) is counted as not reading it.
With the JSON of tools/petime.py it lists, for each file with the verdict PASS, the modules
that name the file."""
import glob
import json
import os
import re
import sys

root = sys.argv[1]
pat = re.compile(r'(\blate\(|late_flag|no_late|& ?0x88|late0|late1|\[3\] ?>> ?[37]\) ?& ?1|'
                 r'\[3\] ?& ?0x(08|80)|\[4\] ?>> ?[37]\) ?& ?1)')
info = {}
for m in sorted(glob.glob(os.path.join(root, 'test', 'test.py')) + glob.glob(os.path.join(root, 'test', 'test_*.py'))):
    s = open(m, encoding='utf8').read()
    parts = re.split(r'(?m)^(?=@cocotb\.test)', s)
    head, tests = parts[0], parts[1:]
    helpers = set()
    for fm in re.finditer(r'(?m)^(?:async )?def (\w+)\(.*?(?=^(?:async )?def |^class |^@|\Z)', head, re.S):
        if pat.search(fm.group(0)):
            helpers.add(fm.group(1))
    n = sum(1 for t in tests if pat.search(t) or any(re.search(r'\b' + h + r'\(', t)
                                                     for h in helpers if h not in ('late', 'late_flag')))
    info[os.path.basename(m)[:-3]] = (len(tests), n, s)
tot = sum(v[0] for v in info.values())
w = sum(v[1] for v in info.values())
print(f"modules {len(info)}")
print(f"declarations {tot}")
print(f"declarations_reading_late {w}")
print(f"modules_all {sum(1 for t, n, _ in info.values() if t and n == t)}")
print(f"modules_some {sum(1 for t, n, _ in info.values() if 0 < n < t)}")
print(f"modules_none {sum(1 for t, n, _ in info.values() if n == 0)}")
for m, (t, n, _) in info.items():
    print(f"module {m} {n}/{t}")
if len(sys.argv) > 2:
    d = json.load(open(sys.argv[2]))
    for f in sorted(os.path.basename(f) for f, r in d.items() if r['verdict'] == 'PASS'):
        users = [(m, t, n) for m, (t, n, s) in info.items() if re.search(r'["\'/ ]' + re.escape(f) + r'\b', s)
                 or (f == 'dali_tx.pe' and 'spec("dali_tx"' in s)]
        print(f"pass_firmware {f}: " + '; '.join(f"{m} {n}/{t}" for m, t, n in users))

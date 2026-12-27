#!/usr/bin/env python3
# 보드 개발 실행의 결과 줄에서 등록문에 넣을 두 문단을 만드는 도구: 줄마다의 판정, 두 선의 상승 시간, 컴퓨터가 가장 오래 멈춘 시간(목록이 허용하는 5 ms 와 견줌)
"""usage: python3 -B dev_notes.py <folder of the development run>             two paragraphs for prereg_notes.txt (add them with >>)
Exit 1 with a line CAUTION on the screen when a number is missing, or when the board held the computer longer than the lists allow.
Run it when no file changes any more: it compares the files that the development run used with the files of now."""
import filecmp
import os
import re
import sys

ALLOWED = 5000                             # us: the simulation holds the computer for up to 5 ms, and the lists are made for that
HERE = os.path.dirname(os.path.abspath(__file__))
run = sys.argv[1].rstrip("/")
text = open(run + "/RESULT_lines.txt", encoding="utf8", errors="replace").read()
caution = []
rows = list(dict.fromkeys(re.findall(r"^ROW (\S+) (PASS|FAIL)", text, re.M)))
bad = [n for n, v in rows if v != "PASS"]
rise = {k: (int(a), int(b)) for k, a, b in re.findall(r"^RISE (W[01]) last_low=(\d+) first_high=(\d+)", text, re.M)}
pause = [(int(us), name) for name, us in re.findall(r"^BOARD (\S+) .*\bPUMP looks=.* longest_pause_us=(\d+)", text, re.M)]
used = [os.path.relpath(os.path.join(d, f), run + "/05_scripts") for d, _, fs in os.walk(run + "/05_scripts") for f in fs]
used = sorted(f for f in used if os.path.exists(os.path.join(HERE, f)) and not f.startswith("plan_"))
other = [f for f in used if not filecmp.cmp(os.path.join(run, "05_scripts", f), os.path.join(HERE, f), shallow=False)]
if not used:
    caution.append("no files in 05_scripts")
if not rows:
    caution.append("no line ROW: did the run end?")
if len(rise) != 2:
    caution.append("no two lines RISE")
if len(pause) != len(rows):
    caution.append("%d lines PUMP for %d rows" % (len(pause), len(rows)))
s = "The development run on the board (`%s`): %d rows, %d of them as they must be" % (os.path.basename(run), len(rows), len(rows) - len(bad))
s += "; not as they must be: %s." % ", ".join(bad) if bad else "."
s += " It used the files of this registration" + (", except these, which were changed after it: %s." % ", ".join("`%s`" % f for f in other) if other else ".")
if len(rise) == 2:
    s += " After they had been let go, W0 was still seen low after up to %d ns and high after %d ns at the earliest, W1 after up to %d ns and after %d ns (`g474/rise.c`)." % (*rise["W0"], *rise["W1"])
print(s)
if pause:
    us, name = max(pause)
    print("The program on the FPGA board that plays the computer looks at the chip every 20 us, but Linux can hold it. The longest time between two of its looks in the development run was %.2f ms "
          "(row %s, the largest `longest_pause_us` of %d rows). The simulation holds it for up to %d ms now and then, and the lists are made for that." % (us / 1000, name, len(pause), ALLOWED // 1000))
    if us > ALLOWED:
        caution.append("the board held the computer for %.2f ms (row %s), more than the %d ms of the lists: the waits must grow before the registration" % (us / 1000, name, ALLOWED // 1000))
for c in caution:
    print("CAUTION " + c, file=sys.stderr)
sys.exit(1 if caution else 0)

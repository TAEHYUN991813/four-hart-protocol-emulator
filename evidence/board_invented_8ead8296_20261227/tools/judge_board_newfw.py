#!/usr/bin/env python3
# 새 펌웨어 보드 실행 하나(RESULT_lines.txt)를 사전 등록 규칙으로 판정하는 도구(judge_board_v4.py 와 같은 규칙, 행 이름은 행 표에서 읽음)
"""usage: judge_board_newfw.py <run dir> <rows.tsv>     prints NEWFW_RUN PASS|FAIL|INVALID|INCOMPLETE and one line per row; exit 0 only for PASS
PASS: both controls PASS, every own row BOARD_OWN_JUDGE:PASS with mismatch=0 and at least 98 % of the states seen, their expected-value
controls FAIL, every input control CONTROL_OK, no *_INVALID line.
FAIL: an own row says FAIL. INCOMPLETE: a row is NOTRUN / NOJUDGE / missing. INVALID: anything else (a control did not do its part)."""
import re, sys
L = [l.rstrip("\n") for l in open(sys.argv[1] + "/RESULT_lines.txt")]
R = [l.split("\t") for l in open(sys.argv[2]) if l[0] != "#" and not l.startswith("job\t")]
OWN = tuple(r[0] for r in R if r[2] == "own")
INP = tuple(r[0] for r in R if r[2] == "ownin")
assert OWN and INP, "no own or ownin row in the row table"
row = {}
for l in L:
    m = re.match(r"ALLPROTO (\S+) (\S+) .*?run=(\S+)", l)
    if m:
        row[m.group(3)] = (m.group(2), l)
bad, inc, fail = [], [], []
for j in ("055_jtag_idcode", "000_abz") + OWN:
    v, l = row.get(j, ("MISSING", ""))
    print("ROW %s %s" % (j, v))
    if v in ("MISSING", "NOTRUN", "NOJUDGE"):
        inc.append(j)
    elif j in OWN:
        s = re.search(r"states=(\d+)/(\d+) judged=(\d+) mismatch=(\d+)", l)
        if v == "BOARD_OWN_JUDGE:FAIL" or v == "FAIL":
            fail.append(j)
        elif not (v == "BOARD_OWN_JUDGE:PASS" and s and int(s.group(1)) >= 0.98 * int(s.group(2)) and s.group(4) == "0"):
            bad.append(j + ":" + v)
    elif v != "PASS":
        bad.append("control %s %s" % (j, v))
for j in OWN:
    n = [l for l in L if l.startswith("OWN_NEG %s " % j)]
    print("NEG %s %s" % (j, n[-1].split()[2] if n else "none"))
    if j in row and row[j][0].startswith("BOARD_OWN_JUDGE") and not (n and n[-1].split()[2] == "BOARD_OWN_JUDGE:FAIL"):
        bad.append("expected-value control " + j)
for j in INP:
    i = [l for l in L if l.startswith("OWN_IN %s " % j)]
    print("NEG_IN %s %s" % (j, i[-1].split(" run=")[0] if i else row.get(j, ("none",))[0]))
    if not i:
        inc.append(j)
    elif " CONTROL_OK " not in i[-1]:
        bad.append("input control " + j)
bad += [l[:100] for l in L if "_INVALID" in l.split(" ")[0]] if not inc else []
v = "FAIL" if fail else "INCOMPLETE" if inc else "INVALID" if bad else "PASS"
print("NEWFW_RUN %s fail %s incomplete %s invalid %s" % (v, fail, inc, bad))
sys.exit(0 if v == "PASS" else 1)

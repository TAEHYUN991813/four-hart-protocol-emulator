#!/usr/bin/env python3
# 추첨 프로토콜과 PS/2 의 G474 시험 판정기: 줄마다 judge_lottery5.judge 를 불러 PASS/FAIL/MISSING 을 냄
"""usage: python3 -B judge_units.py <plan.tsv> <evidence folder>
One line a row: ROW <name> PASS|FAIL|MISSING <what was counted>. Last line: UNITS_JUDGE PASS|FAIL|INCOMPLETE rows=.. controls=..
The rules are in the docstring of judge_lottery5.py."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge_lottery5 as m


def main(plan, ev):
    rows = [l.rstrip("\n").split("\t") for l in open(plan, encoding="utf8") if l.strip() and not l.startswith("#")]
    n, ctl = {"PASS": 0, "FAIL": 0, "MISSING": 0}, 0
    for name, _, _, _, _, _, ba, _, pa in rows:
        ok, text = m.judge(name, "" if ba == "-" else ba, "" if pa == "-" else pa, m.read("%s/run_main/%s.txt" % (ev, name)), m.read("%s/03_logs/board_%s.txt" % (ev, name)))
        v = "MISSING" if ok is None else "PASS" if ok else "FAIL"
        n[v] += 1
        ctl += name.startswith("ctl_")
        print("ROW %s %s %s" % (name, v, text[:700]))
    v = "INCOMPLETE" if n["MISSING"] else "FAIL" if n["FAIL"] else "PASS"
    print("UNITS_JUDGE %s rows=%d controls=%d pass=%d fail=%d missing=%d" % (v, len(rows) - ctl, ctl, n["PASS"], n["FAIL"], n["MISSING"]))
    return 0 if v == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))

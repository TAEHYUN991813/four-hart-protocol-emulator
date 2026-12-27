#!/usr/bin/env python3
# 보드 실행 폴더의 줄마다 그 프로토콜의 판정기(judge/<id>.py)를 돌리고, 기록이 온전한지와 LATE 를 함께 보아 줄, 프로토콜, 전체의 판정을 적는 스크립트
"""usage: python3 -B judge_inv.py <plan.tsv> <run folder>

Rules
1. Each row of the plan has a folder run_main/<row> with the lists that the row used, the log of the microcontroller, the log of the computer behind
   the chip and the lines of the board script. The judge of the protocol, judge/<id>.py, sees truth.json and the two logs, nothing else.
2. A row is complete when the microcontroller wrote its last line "end <n>", the computer's program ended because the row was over (end=file) with
   exit code 0, no error in its script and no impossible status byte, and its log is not empty. In a control the script may have errors: they are
   commands that the chip did not take, and a chip with a planted mistake may do that (inv_dp number 3 does, in the simulation as well).
3. A row "good" or "faults" passes when it is complete, the judge says PASS for all n exchanges (exchanges = right = n, outside = 0), and the late
   flags of both cores of the chip are 0 at the end.
4. A control (its name begins with ctl_) runs a version of the chip's program with one planted mistake. It passes when the row is complete and the
   judge says FAIL. A row that is not complete is not a control that noticed something: it fails.
5. A protocol counts as shown only if all of its rows pass. The whole run is PASS only if every row passes. A row without its files fails.
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def text(path):
    try:
        return open(path, errors="replace").read()
    except OSError:
        return ""


def not_complete(d, control):
    """Why the row is not complete, or an empty string."""
    p, b, c = (text(os.path.join(d, n)) for n in ("partner.log", "board.txt", "computer.log"))
    if not re.search(r"^end \d+\s*\Z", p, re.M):
        return "the microcontroller wrote no end line"
    m = re.search(r" PUMP looks=.* script_errors=(\d+) bad_status=(\d+) .* end=(\w+) ", b)
    if not m or not re.search(r" PUMP_EXIT 0$", b, re.M):
        return "the computer's program did not end well"
    if m.groups()[1:] != ("0", "file") or m.group(1) != "0" and not control:
        return "the computer's program: script_errors=%s bad_status=%s end=%s" % m.groups()
    return "" if c.strip() else "the computer's log is empty"


def judge(row, folder):
    """(passed, the judge's INV line or "", its fields, lines to print)"""
    name, pid, key, kind, seed, n = row[:6]
    d = os.path.join(folder, "run_main", name)
    lost = [f for f in ("truth.json", "partner.log", "computer.log", "board.txt") if not os.path.exists(os.path.join(d, f))]
    if lost:
        return False, "", {}, ["missing: " + ", ".join(lost)]
    try:
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "judge", pid + ".py")] + [os.path.join(d, f) for f in ("truth.json", "partner.log", "computer.log")],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=300)
        out = r.stdout.splitlines()
    except subprocess.TimeoutExpired:
        out = ["the judge did not end in 300 s"]
    inv = next((l for l in out if re.match(r"INV %s %s (PASS|FAIL)\b" % (pid, kind), l)), "")
    f = dict(x.split("=", 1) for x in inv.split() if "=" in x)
    why = not_complete(d, name.startswith("ctl_"))
    if not inv:
        why = "; ".join(x for x in (why, "the judge wrote no INV line") if x)
    said = inv.split()[3] if inv else "-"
    if name.startswith("ctl_"):
        return not why and said == "FAIL", inv, f, [why] if why else [] if said == "FAIL" else ["the planted mistake was not noticed"]
    late = re.search(r" LATE (\d+ \d+ \d+ \d+)$", text(os.path.join(d, "board.txt")), re.M)
    if not why and (not late or late.group(1) != "0 0 0 0"):
        why = "late flags of the chip: %s" % (late.group(1) if late else "not read")
    ok = not why and said == "PASS" and f.get("exchanges") == f.get("right") == n and f.get("outside") == "0"
    return ok, inv, f, ([why] if why else []) + ([] if ok else [l for l in out if l != inv][:5])


def main():
    plan, folder = sys.argv[1:3]
    rows = [l.rstrip("\n").split("\t") for l in open(plan, encoding="utf8") if l.strip() and l[0] != "#"]
    done, ids = [], []
    for row in rows:
        ok, inv, f, more = judge(row, folder)
        done.append((row, ok, inv, f))
        if row[1] not in ids:
            ids.append(row[1])
        print("ROW %s %s %s" % (row[0], "PASS" if ok else "FAIL", inv or "-"))
        for l in more:
            print("  " + l.strip())
    num = lambda f, k: int(f[k]) if re.match(r"\d+$", f.get(k, "")) else 0
    for i in ids:
        mine = [x for x in done if x[0][1] == i]
        part = lambda kind: [x for x in mine if not x[0][0].startswith("ctl_") and x[0][3] == kind]
        ctl = [x for x in mine if x[0][0].startswith("ctl_")]
        of = lambda xs: "%d/%d" % (sum(num(x[3], "right") for x in xs), sum(int(x[0][5]) for x in xs))
        both = part("good") + part("faults")
        print("PROTOCOL %s %s good=%s faults=%s controls=%d/%d times=%d outside=%d" % (
            i, "PASS" if all(x[1] for x in mine) else "FAIL", of(part("good")), of(part("faults")), sum(x[1] for x in ctl), len(ctl),
            sum(num(x[3], "node_times_checked") for x in both), sum(num(x[3], "outside") for x in both)))
    ok = sum(x[1] for x in done)
    print("INV_JUDGE %s rows=%d controls=%d pass=%d fail=%d" % ("PASS" if done and ok == len(done) else "FAIL", len(done),
                                                             sum(x[0][0].startswith("ctl_") for x in done), ok, len(done) - ok))
    sys.exit(0 if done and ok == len(done) else 1)


if __name__ == "__main__":
    main()

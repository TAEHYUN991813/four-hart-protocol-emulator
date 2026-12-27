#!/usr/bin/env python3
# 찾기 시험 판정기의 대조 시험: 모사 원자료의 사본에 한 군데씩 틀린 값을 넣고 판정이 FAIL 로 바뀌는지 봄 (원본은 고치지 않음)
"""usage: python3 -B judge_controls.py        the raw data of the simulated development plan (sim/dev), one planted mistake at a time in a copy"""
import os
import shutil
import subprocess
import sys
import tempfile

W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, X = W + "/sim/dev", tempfile.mkdtemp() + "/run"


def judge():
    r = subprocess.run([sys.executable, "-B", W + "/judge_find.py", W + "/plan_find_dev.tsv", X], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return r.stdout.strip().split("\n")[-1][:60]


def words(path, pick, change):
    """change(list of words) on the lines that pick chooses"""
    L, n = open(path).read().split("\n"), 0
    for i, l in enumerate(L):
        w = l.split(" ")
        if l and l[0] != "#" and pick(w, i, L):
            L[i] = " ".join(change(w))
            n += 1
    open(path, "w").write("\n".join(L))
    return n


def last(k):
    return lambda w, i, L: w[0] == str(k) and not any(x.startswith(str(k) + " ") for x in L[i + 1:])


def setw(j, f):
    return lambda w: w[:j] + [str(f(int(w[j])))] + w[j + 1:]


F, M, D, B = "/run_main/find/found.txt", "/run_main/moment1/moment.txt", "/run_main/find/dap.log", "/run_main/find/board.log"


def dpidr(w, i, L):
    return w[0] == "Q" and w[2] == "05000102"


def late_fall(w):
    return w[:4] + [str(int(w[4]) + (10 << 22))] + w[5:]


TESTS = [
    ("nothing changed", None),
    ("one early end 4 steps later", lambda: words(X + F, last(5), setw(9, lambda v: v + 4))),
    ("one late end 4 steps earlier", lambda: words(X + F, last(5), setw(10, lambda v: v - 4))),
    ("one count of refused replies one higher", lambda: words(X + F, last(5), setw(12, lambda v: v + 1))),
    ("one last start of OpenOCD not right", lambda: words(X + F, last(5), setw(4, lambda v: 0))),
    ("one search left out", lambda: words(X + F, lambda w, i, L: w[0] == "11", lambda w: ["#"] + w)),
    ("one clock that OpenOCD asked for is another one", lambda: words(X + D, lambda w, i, L: w[0] == "Q" and w[2][:2] == "11" and sum(1 for x in L[:i] if x[:1] == "Q" and " 11" in x[:22]) == 6, lambda w: w[:2] + ["11c0270900"] + w[3:])),
    ("the timer's notes of all replies 10 clocks later", lambda: words(X + D, dpidr, late_fall)),
    ("ARM's readings in moment1 10 clocks later", lambda: words(X + M, lambda w, i, L: True, setw(4, lambda v: v + 10))),
    ("other start bytes before one search", lambda: words(X + B, lambda w, i, L: len(w) > 2 and w[1:3] == ["SET", "7"], lambda w: [x.replace("0,1,1,0,0,0,1,0", "0,1,1,0,9,0,1,0") for x in w])),
    ("the start bytes of one search are missing", lambda: words(X + B, lambda w, i, L: len(w) > 2 and w[1:3] == ["SET", "7"], lambda w: ["#"])),
    ("one frame between PC and microcontroller broken", lambda: open(X + D, "a").write("X 1.0 broken answer\n") and 1),
    ("moment.txt of moment2 is gone", lambda: os.remove(X + "/run_main/moment2/moment.txt") or 1),
]
noticed = 0
for name, change in TESTS:
    shutil.rmtree(X, ignore_errors=True)
    shutil.copytree(S, X)
    n = change() if change else 0
    j = judge()
    noticed += change is not None and " FAIL " in j
    print("%-52s %4s lines changed: %s" % (name, n, j[:15]))
shutil.rmtree(os.path.dirname(X))
print("JUDGE_CONTROLS %d of %d planted mistakes noticed" % (noticed, len(TESTS) - 1))

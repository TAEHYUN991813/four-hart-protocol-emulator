#!/usr/bin/env python3
# JTAG 찾기 시험 판정기의 대조 시험: 모사 원자료의 사본에 한 군데씩 틀린 값을 넣고 판정이 FAIL 로 바뀌는지 봄 (원본은 고치지 않음)
"""usage: python3 -B judge_controls.py        the raw data of the simulated development plan (sim/dev), one planted mistake at a time in a copy"""
import os
import shutil
import subprocess
import sys
import tempfile

W = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S, X = W + "/sim/dev", tempfile.mkdtemp() + "/run"
RESET, CHECK = "1208ff", "140d41004100010041004100010001"


def judge():
    r = subprocess.run([sys.executable, "-B", W + "/judge_jfind.py", S + "/plan.tsv", X], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return r.stdout.strip().split("\n")[-1][:60]


def words(path, pick, change):
    """change(list of words) on the lines that pick chooses"""
    path = X + path
    L, n = open(path).read().split("\n"), 0
    for i, l in enumerate(L):
        w = l.split(" ")
        if l and l[0] != "#" and pick(w, i, L):
            L[i] = " ".join(change(w))
            n += 1
    open(path, "w").write("\n".join(L))
    return n


def setw(j, f):
    return lambda w: w[:j] + [str(f(int(w[j])))] + w[j + 1:]


def last(w, i, L):
    return not any(x and x[0] != "#" for x in L[i + 1:])


def start(k):
    return lambda w, i, L: w[0] == str(k)


def nth(k, test):
    """the k-th line that test takes"""
    count = [0]

    def pick(w, i, L):
        count[0] += bool(test(w))
        return bool(test(w)) and count[0] == k
    return pick


def listed(k):
    """the k-th scan command of ARM's list"""
    return lambda w, i, L: scan(w) and [x[:2] == "Q " and scan(x.split(" ")) for x in L[max(n for n in range(i) if L[n][:2] == "P " and " list " in L[n]):i]].count(True) == k - 1 if any(" list " in x[:30] for x in L[:i]) else False


def flip(w):
    return w[:5] + [w[5][:-1] + "%x" % (int(w[5][-1], 16) ^ 1)] + w[6:]


def stopped():
    """the search ends at a place that OpenOCD accepted, as if the program could not be earlier: the refused start is gone, the notes fit to each other"""
    p = X + R + "found.txt"
    L = open(p).read().rstrip("\n").split("\n")[:-1]
    w = [int(x) for x in L[-1].split()]
    w[9] = w[4]
    w[2:4] = [0, (w[8] + w[9]) // 2 - 2]
    open(p, "w").write("\n".join(L[:-1] + [" ".join(map(str, w))]) + "\n")
    return 2


R = "/run_main/find2/"          # a search at the fast clock
scan = lambda w: w[0] == "Q" and w[2][:2] == "14" and len(w) > 5 and len(w[5]) > 8
row = lambda key: lambda w: len(w) > 2 and w[1] == "LOADED" and w[2] == key
TESTS = [
    ("nothing changed", None),
    ("one early end 3 places later", lambda: words(R + "found.txt", last, setw(9, lambda v: v + 3))),
    ("one late end 3 places earlier", lambda: words(R + "found.txt", last, setw(8, lambda v: v - 3))),
    ("one setting that is not the middle", lambda: words(R + "found.txt", last, setw(3, lambda v: v + 1))),
    ("OpenOCD's message at one start is another one", lambda: words(R + "found.txt", start(6), setw(1, lambda v: 1 - v))),
    ("the chip's note at one start is another one", lambda: words(R + "found.txt", start(6), setw(7, lambda v: 0))),
    ("one start of OpenOCD left out", lambda: words(R + "found.txt", start(6), lambda w: ["#"] + w)),
    ("a search ends without a refused early place", stopped),
    ("no reset behind a refused check scan", lambda: words(R + "find.log", lambda w, i, L: w[0] == "Q" and w[2] == RESET and " " + CHECK in L[i - 1], lambda w: w[:2] + ["140a41"] + w[3:])),
    ("one connection after a search with another IDCODE", lambda: words(R + "openocd.txt", nth(3, lambda w: w[0] == "IDCODE"), lambda w: ["IDCODE", "4ba00476"])),
    ("one answer of ARM's list after a search changed", lambda: words(R + "dap.log", listed(5), flip)),
    ("one answer of the long list changed", lambda: words("/run_main/long1/dap.log", listed(150), flip)),
    ("somebody wrote to the chip in a search", lambda: words("/board.log", nth(2, row("find")), lambda w: w + ["\n1.0 SET 5 set 17 9,1"])),
    ("another program in one plain block", lambda: words("/board.log", nth(2, row("plain")), lambda w: w[:2] + ["fixed"] + w[3:])),
    ("a gap in the places that ARM's code reads right", lambda: words("/run_main/map1/map.txt", lambda w, i, L: w[:2] == ["2600", "9"], lambda w: w[:6] + ["1001"] * (len(w) - 6))),
    ("map2 is gone", lambda: os.remove(X + "/run_main/map2/map.txt") or 1),
    ("the ends in map2 two places later", lambda: words("/run_main/map2/map.txt", lambda w, i, L: True, setw(1, lambda v: v + 2))),
    ("one frame between PC and microcontroller broken", lambda: open(X + R + "find.log", "a").write("X 1.0 broken answer\n") and 1),
    ("the board's log ends too early", lambda: words("/board.log", lambda w, i, L: 3 * i > 2 * len(L), lambda w: ["#"])),
]
noticed = 0
for name, change in TESTS:
    shutil.rmtree(X, ignore_errors=True)
    shutil.copytree(S, X)
    n = change() if change else 0
    j = judge()
    noticed += change is not None and " FAIL " in j
    print("%-52s %4s lines changed: %s" % (name, n, j[:16]))
shutil.rmtree(os.path.dirname(X))
print("JUDGE_CONTROLS %d of %d planted mistakes noticed" % (noticed, len(TESTS) - 1))

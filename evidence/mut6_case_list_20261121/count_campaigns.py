#!/usr/bin/env python3
# 변이 캠페인 커밋마다 그 커밋 mutrun.py 의 시험 목록 정규식을 같은 커밋 test/test*.py 에 적용해 빠진 시험을 세는 스크립트
"""Usage: count_campaigns.py <repository> <label>=<commit> ...

For each commit: the pattern of list_tests in that commit's tools/mutation/mutrun.py (the
line with `async def`), applied to every test/test*.py of the same commit; prints the files,
the @cocotb.test decorators, the tests found and the names missed."""
import os, re, subprocess, sys


def git(repo, *a):
    return subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, check=True).stdout


repo = sys.argv[1]
for arg in sys.argv[2:]:
    label, c = arg.split("=")
    src = git(repo, "show", f"{c}:tools/mutation/mutrun.py")
    pat = re.search(r're\.findall\(r"(.*?async def \(\\w\+\))"', src).group(1)
    nf = nd = nn = 0
    missed = []
    for f in git(repo, "ls-tree", "--name-only", c, "test/").split():
        b = os.path.basename(f)
        if not (b.startswith("test") and b.endswith(".py")):
            continue
        s = git(repo, "show", f"{c}:{f}")
        dec = len(re.findall(r"(?m)^@cocotb\.test\b", s))
        if not dec:
            continue
        found = re.findall(pat, s)
        nf, nd, nn = nf + 1, nd + dec, nn + len(found)
        if len(found) != dec:
            missed.append(f"{b}: {dec - len(found)}")
    print(f"{label} {c}: files {nf}, decorators {nd}, found {nn}, missed {nd - nn}"
          + (f" ({'; '.join(missed)})" if missed else "") + f"\n  pattern: {pat}")

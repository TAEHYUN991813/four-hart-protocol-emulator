#!/usr/bin/env python3
# MUT6 트리 커밋마다 옛·새 list_tests 정규식이 찾는 cocotb 시험 수를 세고, 빠진 case 의 1ace5f4 회귀 판정을 표로 쓰는 스크립트
"""Usage: count_cases.py <repository> <results_xml dir of regression_area_1ace5f4> <out dir> <commit>...

For each commit, every test*.py of test/ (the files mutrun.list_tests reads): the number of
@cocotb.test decorators, the tests the old pattern of list_tests finds (before 245a9d1) and
the tests the new pattern finds. Writes counts.txt and, for the tests only the new pattern
finds, missed_cases.tsv with their verdict and time in the regression of 1ace5f4."""
import glob, os, re, subprocess, sys
import xml.etree.ElementTree as ET

OLD = r"(?m)^@cocotb\.test\b.*\n(?:@.*\n)*\s*async def (\w+)"
NEW = r"(?m)^@cocotb\.test\b.*\n(?:[ \t]*(?:[@#].*)?\n)*[ \t]*async def (\w+)"
DEC = r"(?m)^@cocotb\.test\b"
repo, xmldir, out, commits = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]


def git(*a):
    return subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, check=True).stdout


res = {}
for f in glob.glob(os.path.join(xmldir, "**", "*.xml"), recursive=True):
    mod = os.path.basename(f)[:-4]
    for tc in ET.parse(f).getroot().iter("testcase"):
        st = "fail" if tc.find("failure") is not None or tc.find("error") is not None else \
            "skip" if tc.find("skipped") is not None else "pass"
        res[(mod, tc.get("name"))] = (st, float(tc.get("time", 0)))

lines, missed = [], {}
for c in commits:
    tot = [0, 0, 0]
    files = 0
    for f in git("ls-tree", "--name-only", c, "test/").split():
        b = os.path.basename(f)
        if not (b.startswith("test") and b.endswith(".py")):
            continue
        s = git("show", f"{c}:{f}")
        d, o, n = len(re.findall(DEC, s)), re.findall(OLD, s), re.findall(NEW, s)
        tot = [tot[0] + d, tot[1] + len(o), tot[2] + len(n)]
        m = [x for x in n if x not in o]
        if m:
            files += 1
            for x in m:
                missed.setdefault((b[:-3], x), set()).add(c)
    lines.append(f"{c}: decorators {tot[0]}, old pattern {tot[1]}, new pattern {tot[2]}, "
                 f"missed {tot[2] - tot[1]} in {files} files")
os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "missed_cases.tsv"), "w") as fh:
    fh.write("module\tname\tverdict_1ace5f4\ttime_s\n")
    t = 0
    for (m, n) in sorted(missed):
        st, tm = res.get((m, n), ("absent", 0))
        t += tm if st == "pass" else 0
        fh.write(f"{m}\t{n}\t{st}\t{tm}\n")
npass = sum(res.get(k, ("absent",))[0] == "pass" for k in missed)
lines.append(f"missed cases (union over the commits): {len(missed)}; pass in 1ace5f4: {npass}; "
             f"their time there: {t:.1f} s")
open(os.path.join(out, "counts.txt"), "w").write("\n".join(lines) + "\n")
print("\n".join(lines))

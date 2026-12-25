#!/usr/bin/env python3
# 비교 방법의 음성 대조: RTL 에 버그 하나를 심은 사본을 JavaScript 로 옮겨, 기록된 시험에서 출력이 다르다고 나오는지 보는 도구
"""usage: planted.py <repository> <yosys> <comparison folder with norm/, out/ and play_half.js>
planted.tsv: bug, file of src/, sed expression, the tests it is played with (fixed before the run)."""
import os, shutil, subprocess, sys
R, YOSYS, W = sys.argv[1:4]; H = os.path.dirname(os.path.abspath(__file__)); T = H + "/copy"; caught = n = 0
for line in open(H + "/planted.tsv", encoding="utf8"):
    if line.startswith("#"): continue
    bug, src, sed, tests = line.rstrip("\n").split("\t"); n += 1
    shutil.rmtree(H + "/copy", ignore_errors=True); os.makedirs(T)
    for d in ("src", "macro", "tools"): shutil.copytree(f"{R}/{d}", f"{T}/{d}")
    before = open(f"{T}/src/{src}").read(); subprocess.run(["sed", "-i", sed, f"{T}/src/{src}"], check=True)
    assert open(f"{T}/src/{src}").read() != before, "not applied: " + bug
    subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, '{T}/tools'); import rtl2js; open('{H}/chip_bug.js', 'w').write(rtl2js.Gen(rtl2js.netlist('{T}', '{YOSYS}')).emit())"], check=True)
    seen = "NOT NOTICED"
    for t in tests.split():
        end = open(f"{W}/norm/{t}.end").read().strip()
        subprocess.run(["node", f"{W}/play_half.js", f"{H}/chip_bug.js", f"{W}/norm/{t}.txt", end, f"{H}/bug.out"], check=True, stdout=subprocess.DEVNULL)
        a, b = open(f"{H}/bug.out").read().split("\n"), open(f"{W}/out/{t}.v0").read().split("\n")
        if a != b:
            first = next((x for x, y in zip(a, b) if x != y), "-").split(" ")[0]; seen = f"noticed by {t}, first at clock {int(first) // 2}"; caught += 1; break
    print(f"{bug}\t{src}\t{seen}", flush=True)
print(f"PLANTED {caught} of {n} noticed")

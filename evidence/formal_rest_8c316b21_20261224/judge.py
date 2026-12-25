#!/usr/bin/env python3
# 증명 20 개의 출력과 종료 코드를 등록한 기준으로 판정하는 스크립트: judge.py <폴더(out/ 가 있는 곳)>
import re, sys, os
X = sys.argv[1]; M = dict(su_hm="SUH", su_adv0="SU_ADV0", su_line="SUL", su="SU", su_fast="SUF", su_pins="SUP", su_rbp="SURB", su_rxgate="SUR", su_rxn="SUX", su_pdbl="SUP", su_ctlrej="SUC", shm="SHM", pelper="PELPER", frule="FR", pulse="PULSE", sym="SYM", pad="PAD", capture="CAPTURE", tickgen="TG", fifo="FIFO_MUTANTS")
BAD = re.compile(r"SURVIVED|NOT_APPLIED|SED_ERROR|YOSYS_ERR|TOOL_MISSING|YOSYS_VERSION|MISSING|\bFAIL\b|\bERROR\b")
npass = 0
for n in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs.txt")).read().split():
    o, r = f"{X}/out/{n}.out", f"{X}/out/{n}.rc"
    if not (os.path.exists(o) and os.path.exists(r)): print(f"{n:10s} INCOMPLETE"); continue
    s = open(o, errors="replace").read(); rc = open(r).read().strip()
    mark = "FIFO_MUTANTS" if n == "fifo" else M[n] + "_ALL"
    ok = rc == "0" and re.search(rf"^{mark} PASS", s, re.M) and not re.search(rf"^{mark} FAIL", s, re.M)
    bad = [l for l in s.split("\n") if BAD.search(l)]; und = [l for l in s.split("\n") if "UNDECIDED" in l]
    npass += bool(ok) and not bad
    print(f"{n:10s} {'PASS' if ok and not bad else 'FAIL'} rc {rc} caught {len(re.findall(r'^MUTANT .*caught', s, re.M))} 나쁜 줄 {len(bad)} UNDECIDED {len(und)}")
    for l in (bad + und)[:6]: print("      ", l[:170])
print("REST_FORMAL", npass, "/ 20")

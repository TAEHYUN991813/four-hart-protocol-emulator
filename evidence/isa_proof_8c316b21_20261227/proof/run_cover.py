# 리셋에서 출발한 실행으로 명령 형태 102 가지에 모두 닿는지 확인해, 증명이 빈 것이 아님을 보이는 스크립트
"""Usage: run_cover.py OUTDIR      environment: SRC, MODEL as in mk_smt2.sh
For each hart: the same wrapper, but the core starts from rst_n (FROM_RESET) and the solver looks for a run in which the
hart executes the form. A run is found for a form only if no assumption of the proof forbids it."""
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
out, good = sys.argv[1], 0
os.makedirs(out, exist_ok=True)
for hart in (0, 1):
    t0, base = time.time(), os.path.join(out, f"cover_h{hart}")
    subprocess.run([os.path.join(HERE, "mk_smt2.sh"), base + ".smt2", str(hart), "65535", "1", "-D", "FROM_RESET"], check=True)
    r = subprocess.run(["yosys-smtbmc", "-s", "yices", "--noprogress", "-c", "-t", "8", base + ".smt2"], capture_output=True, text=True)
    open(base + ".log", "w").write(r.stdout + r.stderr)
    hit = {int(f): int(s) for s, f in re.findall(r"Reached cover statement in step (\d+) at isa_proof: cov\[(\d+)\]\.c\.C_form", r.stdout)}
    good += set(hit) == set(range(1, 103))
    print(f"COVER h{hart}: {len(hit)} of 102 instruction forms reached from reset, the last in clock {max(hit.values(), default=0)}, "
          f"{time.time() - t0:.1f} s; missing {sorted(set(range(1, 103)) - set(hit))}", flush=True)
print(f"COVER {'PASS' if good == 2 else 'FAIL'} (102 of 102 forms on both harts)" if good == 2 else "COVER FAIL")
sys.exit(good != 2)

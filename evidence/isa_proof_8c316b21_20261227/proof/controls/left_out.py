# 모델 사본에서 읽기(readings.py) 하나씩을 빼고 증명을 돌려, 빠진 자리의 비교만 실패하는지 보는 대조 스크립트
"""Usage: left_out.py MODEL.v WORKDIR [JOBS]      environment: SRC as in mk_smt2.sh
Each reading is one place where the circuit does something else than the author's model. Without it the proof must fail,
and only at the comparisons that the place concerns: so none of them is there without need, and none hides more."""
import concurrent.futures as cf
import os
import re
import subprocess
import sys

PROOF = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECT = {                                      # the comparisons that fail without this reading, on both harts
    "M01": "A_unit B_unit",                               # only the position in the unit
    "M02": "A_pc B_pc B_pc_o Q_fetch",                    # the PC, and the word that is fetched next
    "M03": "B_out",                                       # the output bit after the other hart's clock
    "M04": "B_oe",                                        # the enable bit after the other hart's clock
    "M05": "A_pc B_pc B_pc_o Q_fetch Q_steal",            # the store ends at once: PC, next word, steal flag
    "M08": "B_late_o B_tg_late",                          # the late flag, and its bit in STATUS
    "M09": "B_tg_acc",                                    # the accumulator
}
model, work = sys.argv[1], sys.argv[2]
os.makedirs(work, exist_ok=True)


def one(m):
    copy = os.path.join(work, f"isa_step_without_{m}.v")
    subprocess.run([sys.executable, os.path.join(PROOF, "readings.py"), model, copy, "all-" + m], check=True, capture_output=True)
    r = subprocess.run([sys.executable, os.path.join(PROOF, "run_groups.py"), os.path.join(work, "without_" + m), "--groups", "every",
                        "--defs=-D ALL_WORDS", "--timeout", "1800"], capture_output=True, text=True, env=dict(os.environ, MODEL=copy))
    runs = re.findall(r"GROUP \S+ +(\S+) +\S+ s *(.*)", r.stdout)
    return m, [st for st, _ in runs], sorted(set(" ".join(n for _, n in runs).split()))


good = 0
with cf.ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 1) as ex:
    for m, st, names in ex.map(one, EXPECT):
        ok = st == ["FAIL", "FAIL"] and names == EXPECT[m].split()
        good += ok
        print(f"WITHOUT {m} {' '.join(st)}: {' '.join(names)} -> {'as expected' if ok else 'NOT AS EXPECTED'}", flush=True)
print(f"LEFT OUT {'PASS' if good == len(EXPECT) else 'FAIL'} ({good} of {len(EXPECT)} fail at their own comparisons only)")
sys.exit(good != len(EXPECT))

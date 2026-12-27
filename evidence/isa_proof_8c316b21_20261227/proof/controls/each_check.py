# 회로 변경 195 개에서 한 번도 실패하지 않은 비교마다 잘못을 하나씩 심어, 모든 비교가 실패할 수 있음을 보이는 대조 스크립트
"""Usage: each_check.py SRC/pe_core.v WORKDIR PLANTS_STATE.txt [JOBS]
A check that cannot fail would say nothing. Most checks fail for one of the changes in changed_circuits.tsv, those of the
reset also in the control without a reset (PLANTS_STATE.txt, from run_state.py --controls). The checks that no change
touches get a mistake of their own here. At the end every check of isa_*.vh must have failed for at least one mistake."""
import concurrent.futures as cf
import glob
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROVE = os.path.dirname(HERE)
# check that must fail, old text, new text (in a copy of pe_core.v)
PLANTS = [
    ("Q_arm_hart", "assign pel_arm_hart = slot;", "assign pel_arm_hart = 1'b1;"),
    ("W_low", "assign own_low  = (oeA_n & ~outA_n) | (oeB_n & ~outB_n);", "assign own_low  = (oeA_n & ~outA_n);"),
    ("W_high", "assign own_high = (oeA_n & outA_n) | (oeB_n & outB_n);", "assign own_high = (oeA_n & outA_n);"),
    ("W_oe", "assign own_oe   = oeA_n | oeB_n;", "assign own_oe   = oeA_n;"),
    ("W_want_out", "(drive_high & ~drive_low)", "drive_high"),
    ("W_want_oe", "(own_oe | peer_oe)", "own_oe"),
    ("W_slot", "slot    <= !slot;", "slot    <= slot;"),
    ("W_slot_o", "assign slot_o   = slot;", "assign slot_o   = 1'b0;"),
    ("I1_ldw", "ldw_addr <= {slot, rd};", "ldw_addr <= {!slot, rd};"),
    ("D_defined", None, None),      # not the circuit: isa_open.vh without its row for the ignored bits of ret (OPEN_CONTROL)
]
text = open(sys.argv[1]).read()
work, state_txt = sys.argv[2:4]
jobs = int(sys.argv[4]) if len(sys.argv) > 4 else 1
os.makedirs(work, exist_ok=True)


def one(p):
    check, old, new = p
    env, out, defs, group = dict(os.environ), os.path.join(work, check), "-DALL_WORDS", "every"
    if old:
        assert text.count(old) == 1, (check, text.count(old))
        env["CORE"] = os.path.join(work, check + ".v")
        open(env["CORE"], "w").write(text.replace(old, new))
    else:
        defs, group = "-DALL_WORDS -DOPEN_CONTROL", "branch"
    cmd = ["run_state.py", out] if check[0] == "I" else ["run_groups.py", out, "--groups", group, "--harts", "0", "--defs=" + defs]
    r = subprocess.run([sys.executable, os.path.join(PROVE, cmd[0])] + cmd[1:], capture_output=True, text=True, env=env)
    return check, set(sum((ln.split()[5:] for ln in r.stdout.splitlines() if re.match(r"(GROUP|STATE) \S+ +FAIL ", ln)), []))


failed, good = set(), 0
with cf.ThreadPoolExecutor(jobs) as ex:
    for check, names in ex.map(one, PLANTS):
        good += check in names
        failed |= names
        print(f"PLANT {check:11s} {'seen' if check in names else 'NOT SEEN'}: {' '.join(sorted(names))}", flush=True)
for ln in open(os.path.join(PROVE, "..", "changed_circuits.tsv")):
    failed |= set(ln.split("\t")[6].split())
failed |= set(open(state_txt).read().split())
checks = [n for f in sorted(glob.glob(os.path.join(PROVE, "isa_*.vh"))) for n in re.findall(r"(\w+):\s*assert \(", open(f).read())]
never = [n for n in checks if n not in failed]
ok = good == len(PLANTS) and not never
print(f"EACH CHECK {'PASS' if ok else 'FAIL'} ({good} of {len(PLANTS)} seen; of {len(checks)} checks {len(never)} never failed{': ' * bool(never)}{' '.join(never)})")
sys.exit(not ok)

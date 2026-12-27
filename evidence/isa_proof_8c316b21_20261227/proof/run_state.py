# 상태에 관한 증명(불변식, 소프트 리셋, rst_n)을 돌려 하나에 결과 한 줄씩 내는 스크립트
"""Usage: run_state.py OUTDIR [--controls]      environment: SRC, CORE, MODEL as in mk_smt2.sh
inv      the facts I1 to I3 (isa_inv.vh) hold after rst_n and, if they hold in a clock, in the next one
soft_hN  the state one clock after a soft reset, from any state; rst_hN the same for rst_n
--controls: the same questions with an assumption taken away; these must fail."""
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = [("inv", 0, "-D INV_PROOF"), ("soft_h0", 0, "-D RESET_PROOF"), ("soft_h1", 1, "-D RESET_PROOF"),
        ("rst_h0", 0, "-D RESET_PROOF -D HARD_RESET"), ("rst_h1", 1, "-D RESET_PROOF -D HARD_RESET")]
CONTROLS = [("inv_from_any_state", 0, "-D INV_PROOF -D INV_CONTROL"), ("no_soft_reset", 0, "-D RESET_PROOF -D RESET_CONTROL")]


def run(out, name, hart, defs):
    base, t0 = os.path.join(out, name), time.time()
    r = subprocess.run([os.path.join(HERE, "mk_smt2.sh"), base + ".smt2", str(hart), "65535", "1"] + defs.split(),
                       capture_output=True, text=True)
    if r.returncode:
        return "BUILD_ERROR", [r.stderr[-300:]], time.time() - t0
    r = subprocess.run(["yosys-smtbmc", "-s", "bitwuzla", "--noprogress", "--presat", "--keep-going", "-t", "2", base + ".smt2"],
                       capture_output=True, text=True)
    text = r.stdout + r.stderr
    open(base + ".log", "w").write(text)
    st = "PASS" if "Status: PASSED" in text else "FAIL" if "Status: FAILED" in text else "NO_STATUS"
    return st, sorted(set(re.findall(r"Assert failed in isa_proof: (\S+)", text))), time.time() - t0


def main():
    out, controls = sys.argv[1], "--controls" in sys.argv
    os.makedirs(out, exist_ok=True)
    good, runs = 0, CONTROLS if controls else RUNS
    for name, hart, defs in runs:
        st, failed, dt = run(out, name, hart, defs)
        good += st == ("FAIL" if controls else "PASS")
        print(f"STATE {name:18s} {st:8s} {dt:6.1f} s  {' '.join(failed)}", flush=True)
    word = "CONTROLS" if controls else "STATE"
    print(f"{word} {'PASS' if good == len(runs) else 'FAIL'} ({good} of {len(runs)}{' fail, as they must' if controls else ''})", flush=True)
    sys.exit(good != len(runs))


if __name__ == "__main__":
    main()

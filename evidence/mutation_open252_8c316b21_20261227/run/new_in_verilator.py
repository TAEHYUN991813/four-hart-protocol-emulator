# 새 시험을 모두 원본 회로에서 Verilator 로 한 번씩 돌리는 실행기 (Icarus 전용인 test_open_fault 는 뺌)
"""usage: new_in_verilator.py <bench: test dir made by tools/mk_real.sh .. rtl wand> <folder of the new tests> <work dir> <out.tsv> <cores>
env: VENV. The tests in <folder>/test_open_*.py run on the plain bench, those in <folder>/wand/ on the bench with WAND=1.
Registers start with random values (+verilator+rand+reset+2). One row for each test: test, verdict, seconds, detail."""
import glob
import os
import re
import subprocess
import sys
import threading

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import shrun                                       # noqa: E402

BENCH, T, W, OUT, CORES = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]), sys.argv[4], sys.argv[5].split(",")
VENV = os.environ["VENV"]
os.environ["PATH"] = VENV + ":" + os.environ["PATH"]
os.environ["PYTHONPATH"] = f"{T}:{T}/wand"
shrun.LIBPY = subprocess.run([VENV + "/cocotb-config", "--libpython"], stdout=subprocess.PIPE, text=True).stdout.strip()
shrun.build_of = lambda c: ("wand" if c.startswith("test_open_wand.") else "rtl", c.split(".")[0])
todo = [f"{os.path.basename(f)[:-3]}.{x}" for f in sorted(glob.glob(T + "/test_open_*.py") + glob.glob(T + "/wand/test_open_*.py"))
        for x in re.findall(r"@cocotb\.test\([^\n]*\)\n(?:@[^\n]*\n)*async def (\w+)", open(f, encoding="utf-8").read())]
n, rows, lock = len(todo), [], threading.Lock()


def worker(core):
    while True:
        with lock:
            if not todo:
                return
            case = todo.pop(0)
        r = shrun.run(BENCH, W, core, case, "", 1800, plus=("+verilator+rand+reset+2", "+verilator+seed+1", "+MUT=0"))
        with lock:
            rows.append(r)
            print(case, r["verdict"], r["time"], str(r.get("detail", ""))[:200], sep="\t", file=out, flush=True)


with open(OUT, "w", encoding="utf-8") as out:
    print("test\tverdict\tseconds\tdetail", file=out, flush=True)
    ts = [threading.Thread(target=worker, args=(c,)) for c in CORES]
    [t.start() for t in ts]
    [t.join() for t in ts]
print(n, "tests,", sum(r["verdict"] == "pass" for r in rows), "pass")

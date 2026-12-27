# (변이, 시험 경우) 목록을 변이를 켠 칩에서 실제로 돌려 시험이 실패하는지 적는 실행기
"""usage: realrun.py --bench <test dir of mk_real.sh> --work <dir> --pairs <file: number case per line> --out <jsonl> --cores 0,1
                      [--budget <s>] [--limit <s>] [--factor <n>: limit = n x the time of the original + 60 s]
Number 0 is the original. One line per run: {"n", "case", "verdict", "time", "detail"}. For every case the
original is run once before the mutants (same bench, same seed); a pair is run only if the original passes."""
import argparse
import json
import os
import subprocess
import sys
import threading
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shrun  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    for a in ("bench", "work", "pairs", "out", "cores"):
        ap.add_argument("--" + a, required=True)
    ap.add_argument("--budget", type=float, default=1e9)
    ap.add_argument("--limit", type=float, default=3600)
    ap.add_argument("--factor", type=float, default=10)
    a = ap.parse_args()
    shrun.LIBPY = subprocess.run([os.environ["VENV"] + "/cocotb-config", "--libpython"], stdout=subprocess.PIPE, text=True,
                                 env={**os.environ, "PATH": os.environ["VENV"] + ":" + os.environ["PATH"]}).stdout.strip()
    rows = [json.loads(l) for l in open(a.out)] if os.path.exists(a.out) else []
    done = {(r["n"], r["case"]) for r in rows}
    orig = {r["case"]: r for r in rows if r["n"] == 0}
    by_case = {}
    for l in open(a.pairs):
        n, case = l.split()
        if (int(n), case) not in done:
            by_case.setdefault(case, []).append(int(n))
    todo = list(by_case.items())
    lock, t0 = threading.Lock(), time.time()

    def put(n, r):
        with lock, open(a.out, "a") as fh:
            fh.write(json.dumps({"n": n, "case": r["case"], "verdict": r["verdict"], "time": r["time"], "detail": r.get("detail", "")}) + "\n")

    def worker(core):
        while time.time() - t0 < a.budget:
            with lock:
                if not todo:
                    return
                case, ns = todo.pop(0)
            o = orig.get(case)
            if o is None:
                o = shrun.run(os.path.abspath(a.bench), a.work, core, case, "", a.limit, plus=("+MUT=0",))
                put(0, o)
            if o["verdict"] != "pass":
                continue
            for n in ns:
                if n:
                    put(n, shrun.run(os.path.abspath(a.bench), a.work, core, case, "", min(a.limit, a.factor * o["time"] + 60), plus=(f"+MUT={n}",)))

    ts = [threading.Thread(target=worker, args=(int(c),)) for c in a.cores.split(",")]
    [t.start() for t in ts]
    [t.join() for t in ts]
    print(f"{len(todo)} cases not started, {time.time() - t0:.0f} s")


main()

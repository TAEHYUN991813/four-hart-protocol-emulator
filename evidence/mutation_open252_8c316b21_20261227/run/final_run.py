# 시험 파일이 굳은 뒤 시험마다 원본에서 한 번, 잡힌 변이마다 그 시험에서 한 번 Icarus 로 다시 돌리고 기록을 남기는 스크립트
"""usage: final_run.py <home> <pairs.tsv> <out dir> <cores, e.g. 16,17,18>      env: VENV (the bin folder of cocotb), PATH (iverilog)
pairs.tsv: one job a line, "original" or a mutant, a tab, module.test. The longest jobs should come first.
Every job gets a copy of the repository with this one edit (the campaign's own mutrun.py makes the copy, builds it and runs the test).
Writes <out dir>/results.jsonl (one row a job, "why" = the last line of the failure that the log shows) and <out dir>/logs/<mutant or original>.<module.test>.log.
A test file is found in tests_new/, tests_wand/ (bench with WAND=1) or tests_icarus/ of the home folder, else in the repository's test/."""
import json
import multiprocessing as mp
import os
import re
import sys
import time

sys.dont_write_bytecode = True
H, PAIRS, OUT, CORES = os.path.abspath(sys.argv[1]), sys.argv[2], os.path.abspath(sys.argv[3]), [int(c) for c in sys.argv[4].split(",")]
sys.path[:0] = [H + "/tools", H + "/base/tools/mutation_campaign"]
import mutrun                                      # noqa: E402

os.environ["PATH"] = os.environ["VENV"] + ":" + os.environ["PATH"]
os.environ["PYTHONPATH"] = ":".join(f"{H}/{d}" for d in ("tests_new", "tests_wand", "tests_icarus"))
mutrun.OWN_BENCH["test_open_wand"] = {"": (["WAND=1"], "sim_build/wand")}
MUTS = {m["id"]: m for m in json.load(open(H + "/mutants.json", encoding="utf-8"))["mutants"]}


def why(log):
    """The exception that ended the test: the last line of the last traceback in the log."""
    x = re.findall(r"(?m)^\s*(?:[\d.]+ns\s+\S+\s+\S+\s+)?((?:[A-Za-z_.]+)?(?:Error|Exception|Failure|Timeout)\b.*)$", log)
    return x[-1].strip()[:300] if x else ""


def worker(core, jobs, lock):
    os.sched_setaffinity(0, {core})
    sb = f"{OUT}/w{core}"
    while True:
        j = jobs.get()
        if j is None:
            return
        who, case = j
        mod, name = case.split(".")
        t0 = time.time()
        try:
            mutrun.make_sandbox(sb, H + "/base/test", None if who == "original" else MUTS[who])
            ok, log = mutrun.compile_sb(sb)
            f = f"{OUT}/logs/{who}.{case.replace(':', '_')}.log"
            v, dt, det = mutrun.run_case(sb, mod, name, 6000, log_path=f) if ok else ("error", 0, log[-200:])
            r = {"mutant": who, "case": case, "verdict": v, "time": round(dt, 1), "why": why(open(f, encoding="utf-8").read()) if ok and v != "pass" else "",
                 "detail": str(det)[:300]}
        except Exception as e:                                 # one job must not end the run
            r = {"mutant": who, "case": case, "verdict": "error", "time": round(time.time() - t0, 1), "why": "", "detail": f"{type(e).__name__}: {e}"[:300]}
        with lock:
            open(OUT + "/results.jsonl", "a").write(json.dumps(r) + "\n")
            print(time.strftime("%T"), who, case, r["verdict"], r["time"], r["why"][:100] or r["detail"][:100], flush=True)


if __name__ == "__main__":
    os.nice(19)
    os.makedirs(OUT + "/logs", exist_ok=True)
    jobs, lock = mp.Queue(), mp.Lock()
    todo = [tuple(l.rstrip("\n").split("\t")) for l in open(PAIRS) if l.strip()]
    done = {(r["mutant"], r["case"]) for r in map(json.loads, open(OUT + "/results.jsonl"))} if os.path.exists(OUT + "/results.jsonl") else set()
    for j in todo:
        if j not in done:
            jobs.put(j)
    for _ in CORES:
        jobs.put(None)
    ps = [mp.Process(target=worker, args=(c, jobs, lock)) for c in CORES]
    [p.start() for p in ps]
    [p.join() for p in ps]
    print(time.strftime("%F %T"), "END", len(todo), "jobs", flush=True)

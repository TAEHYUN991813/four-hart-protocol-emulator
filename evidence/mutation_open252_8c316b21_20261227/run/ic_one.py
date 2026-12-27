# 변이 하나만 고친 칩을 Icarus 로 지어 시험 하나를 돌리는 확인 도구 (원본은 orig, 캠페인의 mutrun.py 함수를 그대로 씀)
"""usage: ic_one.py <home> <work dir> <core> <module.test[:build]> <mutant id or orig> [..]      env: VENV, PATH, PYTHONPATH"""
import json
import os
import sys

sys.dont_write_bytecode = True
H, W, core, case, ids = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5:]
sys.path[:0] = [H + "/tools", H + "/base/tools/mutation_campaign"]
import mutrun                                      # noqa: E402

os.environ["PATH"] = os.environ["VENV"] + ":" + os.environ["PATH"]
MUTS = {m["id"]: m for m in json.load(open(H + "/mutants.json", encoding="utf-8"))["mutants"]}
os.sched_setaffinity(0, {core})
os.nice(19)
mod, name = case.split(".")
for i in ids:
    sb = f"{W}/ic{core}"
    mutrun.make_sandbox(sb, H + "/base/test", None if i == "orig" else MUTS[i])
    ok, log = mutrun.compile_sb(sb)
    v, dt, det = mutrun.run_case(sb, mod, name, 6000) if ok else ("error", 0, log[-200:])
    print(json.dumps({"mutant": i, "case": case, "verdict": v, "time": round(dt, 1), "detail": str(det)[:200]}), flush=True)

# 접촉(wand) 벤치에서 도는 새 시험 하나를 원본과 지정한 변이에서 Verilator 와 Icarus 로 돌리는 도구
"""usage: wand_one.py <home> <folder of the test> <module.test> <work dir> <core> <mutant id> [<mutant id> ..]
The same functions as run_sim.py: shrun.run for Verilator (the bench with all mutants, switched by
+MUT), mutrun for Icarus (a copy with only this edit). Only the bench is chosen here: WAND=1."""
import json
import os
import subprocess
import sys

sys.dont_write_bytecode = True
H, tests, case, W, core = sys.argv[1:6]
H, W = os.path.abspath(H), os.path.abspath(W)
sys.path.insert(0, H + "/tools")
sys.path.insert(0, H + "/base/tools/mutation_campaign")
import mutrun   # noqa: E402
import shrun    # noqa: E402

VENV = os.environ["VENV"]
os.environ["PATH"] = VENV + ":" + os.environ["PATH"]
os.environ["PYTHONPATH"] = os.path.abspath(tests)
shrun.LIBPY = subprocess.run([VENV + "/cocotb-config", "--libpython"], stdout=subprocess.PIPE, text=True).stdout.strip()
mod, name = case.split(".")
shrun.build_of = lambda c: ("wand", mod)
mutrun.OWN_BENCH[mod] = {"": (["WAND=1"], "sim_build/wand")}
IDS = [""] + open(H + "/all.ids").read().split()
MUTS = {m["id"]: m for m in json.load(open(H + "/mutants.json", encoding="utf-8"))["mutants"]}
os.makedirs(W, exist_ok=True)
for m in [""] + sys.argv[6:]:
    n = IDS.index(m) if m else 0
    r = shrun.run(H + "/rl/repo/test", W + "/v", int(core), case, "", 600,
                  plus=("+verilator+rand+reset+2", "+verilator+seed+1", f"+MUT={n}"))
    print("Verilator", m or "original", case, r["verdict"], r["time"], r.get("detail", ""), flush=True)
    mutrun.make_sandbox(W + "/ic", H + "/base/test", MUTS[m] if m else None)
    v, dt, det = mutrun.run_case(W + "/ic", mod, name, 900)
    print("Icarus", m or "original", case, v, round(dt, 1), det[:200].replace("\n", " "), flush=True)

# 두 PC 에서 같은 경우를 돌려 결과 줄을 견주기 위한 시험: 그림자 실행, 변이를 켠 실제 실행, Icarus 실행을 하나씩 하고 시간을 뺀 줄을 찍음
"""usage: samecase.py <home> <work> <core>      env: VENV, PATH, LD_LIBRARY_PATH as for run_sim.py"""
import json
import os
import subprocess
import sys

H, W, core = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), int(sys.argv[3])
sys.path[:0] = [H + "/tools", H + "/base/tools/mutation_campaign"]
sys.dont_write_bytecode = True
import shrun                                       # noqa: E402
import mutrun                                      # noqa: E402

VENV = os.environ["VENV"]
os.environ["PATH"] = VENV + ":" + os.environ["PATH"]
shrun.LIBPY = subprocess.run([VENV + "/cocotb-config", "--libpython"], stdout=subprocess.PIPE, text=True).stdout.strip()
IDS = [""] + open(H + "/all.ids").read().split()
MUTS = {m["id"]: m for m in json.load(open(H + "/mutants.json", encoding="utf-8"))["mutants"]}
every = ",".join(str(n) for n in range(1, 303) if n not in (221, 268, 293, 295))
PLUS = ("+verilator+rand+reset+2", "+verilator+seed+1")
os.makedirs(W, exist_ok=True)


def show(kind, r):
    r = {k: v for k, v in r.items() if k != "time"}
    print(kind, json.dumps(r, sort_keys=True), flush=True)


for c in ("test_spw.test_spw_pb_parity_covered", "test_dly.test_dly_fine_bit_outside_usb", "test_eth_rx:ethpb.test_rx_bad_fcs_and_odd_length"):
    show("shadow", shrun.run(H + "/sh/repo/test", W, core, c, every, 1500, extra_env={"SH_RAND": "1"}))
for n in (0, IDS.index("pe_core_024")):
    show("real", shrun.run(H + "/rl/repo/test", W + "/r", core, "test_spw.test_spw_pb_parity_covered", "", 900, plus=PLUS + (f"+MUT={n}",)))
for m in (None, "pe_core_010"):
    sb = f"{W}/ic{core}"
    mutrun.make_sandbox(sb, H + "/base/test", MUTS[m] if m else None)
    ok, log = mutrun.compile_sb(sb)
    v, dt, det = mutrun.run_case(sb, "test_tickgen_chip", "test_tick_uart_921600", 900) if ok else ("error", 0, log[-200:])
    show("icarus", {"mutant": m, "verdict": v, "detail": det})

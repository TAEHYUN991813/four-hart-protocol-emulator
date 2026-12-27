# 시험 경우 목록을 그림자 칩을 붙인 벤치에서 차례로 돌려, 경우마다 핀이 갈라진 변이와 시간을 적는 실행기
"""usage: shrun.py --bench <test dir of mk_shadow.sh> --work <dir> --cases <file> --ids <numbers, "1-298"> --out <jsonl>
                   --cores 0,1 [--budget <s>] [--limit <s per case>] [--drop <jsonl of killed numbers>]
One line per case: {"case", "verdict" (of the original in Verilator), "time", "end_ns", "edges", "ref" (first
difference of the unchanged copy, null = none), "diff": {number: [ns, xor]}}. A case whose "ref" is not null
or whose verdict is not pass says nothing about the mutants."""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET

ETH = ("test_eth", "test_eth_rx", "test_net", "test_udp", "test_tcp_echo", "test_tcp_echo_bounds", "test_tcp_echo_judgecap")


def build_of(case):
    mod = case.split(".")[0]
    pymod, _, variant = mod.partition(":")
    if variant == "ethpb":
        return "ethpb", "eth_pb_mode," + pymod
    if variant:
        return None, pymod
    if pymod == "test_v2_c2":
        return "wand", pymod
    if pymod == "test_can_j7":
        return None, pymod
    return "rtl", pymod


def judge(res, name):
    try:
        root = ET.parse(res).getroot()
    except (OSError, ET.ParseError):
        return "error", "no results file"
    seen = 0
    for tc in root.iter("testcase"):
        if tc.get("name") != name and not tc.get("name", "").startswith(name + "/"):
            continue
        seen += 1
        for tag in ("failure", "error"):
            x = tc.find(tag)
            if x is not None:
                return "fail", ((x.get("message") or x.text or "").strip().splitlines() or ["failure"])[0][:300]
        if tc.find("skipped") is not None:
            return "error", "skipped"
    return ("pass", "") if seen else ("error", "test case not in results")


def run(bench, work, core, case, ids, limit, extra_env=None, plus=(), nice=19):
    """One case in one simulation. Returns the row of the record."""
    build, mods = build_of(case)
    row = {"case": case}
    if build is None or not os.path.exists(f"{bench}/sim_build/{build}/Vtop"):
        return {**row, "verdict": "no bench", "time": 0}
    d = os.path.abspath(f"{work}/w{core}")
    if not os.path.isdir(d + "/test"):
        os.makedirs(d, exist_ok=True)
        shutil.copytree(bench, d + "/test", ignore=shutil.ignore_patterns("sim_build", "results*.xml"))
        for x in os.listdir(bench + "/.."):
            if x != "test":
                os.symlink(os.path.realpath(f"{bench}/../{x}"), f"{d}/{x}")
    name = case.split(".", 1)[1]
    res, sh = f"{d}/res.xml", f"{d}/sh.txt"
    for f in (res, sh):
        if os.path.exists(f):
            os.remove(f)
    venv = os.environ["VENV"]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("COCOTB", "SH_"))}
    env.update(PATH=f"{venv}:{env['PATH']}", PWD=d + "/test", COCOTB_TEST_MODULES=mods, COCOTB_TEST_FILTER=f"(^|\\.){name}(/.*)?$",
               COCOTB_TOPLEVEL="tb", TOPLEVEL_LANG="verilog", COCOTB_RESULTS_FILE=res, COCOTB_RANDOM_SEED="1",
               PYTHONDONTWRITEBYTECODE="1", LIBPYTHON_LOC=LIBPY, PYGPI_PYTHON_BIN=f"{venv}/python3", SH_IDS=ids, SH_OUT=sh)
    env.update(extra_env or {})
    t0 = time.time()
    with open(f"{d}/log.txt", "wb") as log:
        p = subprocess.Popen(["taskset", "-c", str(core), "nice", "-n", str(nice), f"{bench}/sim_build/{build}/Vtop", *plus], cwd=d + "/test", env=env,
                             stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            p.wait(timeout=limit)
            verdict, detail = judge(res, name)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            verdict, detail = "timeout", f"no result after {limit:.0f} s"
    row.update(verdict=verdict, time=round(time.time() - t0, 2), detail=detail, ref=None, diff={})
    if os.path.exists(sh):
        for l in open(sh):
            w = l.split()
            if w[0] == "DIFF":
                row["diff"][w[1]] = [int(w[2]), w[3]]
            elif w[0] == "REF":
                row["ref"] = [int(w[1]), w[2]]
            elif w[0] == "END":
                row.update(end_ns=int(w[1]), edges=int(w[2]))
    return row


LIBPY = ""


def main():
    global LIBPY
    ap = argparse.ArgumentParser()
    for a in ("bench", "work", "cases", "ids", "out", "cores"):
        ap.add_argument("--" + a, required=True)
    ap.add_argument("--budget", type=float, default=1e9)
    ap.add_argument("--limit", type=float, default=3600)
    a = ap.parse_args()
    LIBPY = subprocess.run([os.environ["VENV"] + "/cocotb-config", "--libpython"], stdout=subprocess.PIPE, text=True,
                           env={**os.environ, "PATH": os.environ["VENV"] + ":" + os.environ["PATH"]}).stdout.strip()
    done = {json.loads(l)["case"] for l in open(a.out)} if os.path.exists(a.out) else set()
    todo = [c for c in open(a.cases).read().split() if c not in done]
    lock, t0 = threading.Lock(), time.time()

    def worker(core):
        while time.time() - t0 < a.budget:
            with lock:
                if not todo:
                    return
                case = todo.pop(0)
            row = run(os.path.abspath(a.bench), a.work, core, case, a.ids, a.limit)
            with lock, open(a.out, "a") as fh:
                fh.write(json.dumps(row) + "\n")

    ts = [threading.Thread(target=worker, args=(int(c),)) for c in a.cores.split(",")]
    [t.start() for t in ts]
    [t.join() for t in ts]
    print(f"{len(todo)} cases not started, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    main()

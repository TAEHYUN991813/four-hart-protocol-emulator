#!/usr/bin/env python3
# AXI IIC + 칩 V2 공동 시뮬레이션을 N 0~31 x 위상 0~19 ns(2 ns 간격)로 병렬 실행해 N 별 통과 확률 CSV 를 만드는 스크립트
# Usage: sweep.py [--tag t] [--ppm 0] [--reps 1] [--phases 0,2,...] [--ns 0-31] [--jobs 28]
# Needs ./run.sh build first (snapshot tb_v2 in ./xsim.dir). Each worker gets its own copy of
# the snapshot so xsim instances never share a working directory.
import argparse
import csv
import hashlib
import os
import queue
import re
import shutil
import subprocess
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = "/tools/Xilinx/Vivado/2023.1/settings64.sh"
RE_RESULT = re.compile(r"RESULT N=(\d+) PHASE_PS=(\d+) PPM=(-?\d+) rep=(\d+) ok=(\d) wnack=(\d) rnack=(\d) nrx=(\d+) want=([0-9a-f]+) got=([0-9a-f]+)")


def vivado_env():
    out = subprocess.check_output(["bash", "-c", f"source {SETTINGS} >/dev/null && env -0"])
    env = {}
    for kv in out.split(b"\0"):
        if b"=" in kv:
            k, v = kv.split(b"=", 1)
            env[k.decode()] = v.decode(errors="replace")
    return env


def parse_range(txt):
    out = []
    for part in txt.split(","):
        if "-" in part:
            a, b = part.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="p0")
    ap.add_argument("--ppm", type=int, default=0)
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--phases", default="0,2000,4000,6000,8000,10000,12000,14000,16000,18000", help="phase list in ps")
    ap.add_argument("--ns", default="0-31")
    ap.add_argument("--jobs", type=int, default=28)
    a = ap.parse_args()

    env = vivado_env()
    phases = [int(x) for x in a.phases.split(",")]
    ns = parse_range(a.ns)
    jobs = [(n, ph) for n in ns for ph in phases]
    nworkers = min(a.jobs, len(jobs))
    wroot = os.path.join(HERE, f"work_{a.tag}")
    logdir = os.path.join(HERE, f"logs_{a.tag}")
    os.makedirs(logdir, exist_ok=True)
    for w in range(nworkers):
        wd = os.path.join(wroot, f"w{w:02d}")
        if os.path.isdir(wd):
            shutil.rmtree(wd)
        os.makedirs(wd)
        shutil.copytree(os.path.join(HERE, "xsim.dir"), os.path.join(wd, "xsim.dir"))
        shutil.copy(os.path.join(HERE, "host_script.hex"), wd)

    q = queue.Queue()
    for j in jobs:
        q.put(j)
    rows = []
    lock = threading.Lock()
    t0 = time.time()

    def worker(w):
        wd = os.path.join(wroot, f"w{w:02d}")
        while True:
            try:
                n, ph = q.get_nowait()
            except queue.Empty:
                return
            log = os.path.join(logdir, f"sim_N{n:02d}_P{ph:05d}.log")
            cmd = ["xsim", "tb_v2", "-runall", "-testplusarg", f"N={n}", "-testplusarg", f"PHASE_PS={ph}",
                   "-testplusarg", f"PPM={a.ppm}", "-testplusarg", f"REPS={a.reps}"]
            with open(log, "w") as f:
                rc = subprocess.run(cmd, cwd=wd, env=env, stdout=f, stderr=subprocess.STDOUT, timeout=1800).returncode
            got = []
            with open(log) as f:
                for line in f:
                    m = RE_RESULT.match(line.strip())
                    if m:
                        got.append(m.groups())
            with lock:
                if not got:
                    rows.append([n, ph, a.ppm, 0, 0, 0, 0, 0, "", "", f"NO_RESULT rc={rc}", os.path.relpath(log, HERE)])
                for g in got:
                    rows.append([int(g[0]), int(g[1]), int(g[2]), int(g[3]), int(g[4]), int(g[5]), int(g[6]), int(g[7]),
                                 g[8], g[9], "", os.path.relpath(log, HERE)])
                done = len(jobs) - q.qsize()
                print(f"[{time.time() - t0:6.1f}s] N={n:2d} phase={ph:5d} ps -> {'/'.join(x[4] for x in got) or 'NO_RESULT'}  ({done}/{len(jobs)} jobs started)", flush=True)

    threads = [threading.Thread(target=worker, args=(w,)) for w in range(nworkers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    rows.sort(key=lambda r: (r[0], r[1], r[3]))
    out = os.path.join(HERE, f"sweep_{a.tag}.csv")
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["N", "phase_ps", "ppm", "rep", "ok", "wnack", "rnack", "nrx", "want", "got", "note", "log"])
        w.writerows(rows)

    byn = os.path.join(HERE, f"sweep_{a.tag}_byN.csv")
    with open(byn, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["N", "runs", "pass", "prob", "fail_kinds"])
        for n in ns:
            rs = [r for r in rows if r[0] == n]
            p = sum(r[4] for r in rs)
            kinds = sorted({("wnack" if r[5] else "rnack" if r[6] else "data" if r[4] == 0 else "") for r in rs} - {""})
            w.writerow([n, len(rs), p, f"{p / len(rs):.3f}" if rs else "", "+".join(kinds)])
    for fn in (out, byn):
        h = hashlib.sha256(open(fn, "rb").read()).hexdigest()
        print(f"{h}  {fn}")
    print(f"elapsed {time.time() - t0:.1f} s, {len(rows)} rows")


if __name__ == "__main__":
    main()

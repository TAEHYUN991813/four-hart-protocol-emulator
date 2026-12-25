#!/usr/bin/env python3
# AXI Quad SPI + 칩 V2 공동 시뮬레이션을 N x 칩 clock 위상으로 병렬 실행해 N 별 통과 확률 CSV 를 만드는 스크립트
# Usage: sweep.py --tag t --mode 2 [--reps 2] [--phases 0,2000,...] [--ns 0-31] [--jobs 24] [--extra "+XFER_GAP=30000 ..."]
# Needs ./run.sh build first. Each worker gets its own copy of the snapshot.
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
RE_RESULT = re.compile(r"RESULT MODE=(\d) N=(\d+) PHASE_PS=(\d+) PPM=(-?\d+) rep=(\d+) ok=(\d) tmo=(\d) "
                       r"want=([0-9a-f]+) got=([0-9a-fxz]+) cmd_rx=([0-9a-fxz]+) pel_locked=(\S) pel_err=(\S) pel_per=([0-9a-fxz]+)")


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


def kind(want, got, tmo):
    if tmo:
        return "timeout"
    if got == want:
        return "ok"
    if "x" in got or "z" in got:
        return "xz"
    if got == "00000000":
        return "zero"
    w, g = int(want, 16), int(got, 16)
    if (g & 0xFFFFFFFE) == ((w << 1) & 0xFFFFFFFE):
        return "early1"
    if (g & 0x7FFFFFFF) == (w >> 1):
        return "late1"
    if got.startswith("0000"):
        return "zero2"
    return "data"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--mode", type=int, default=2)
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--ppm", type=int, default=0)
    ap.add_argument("--phases", default="0,2000,4000,6000,8000,10000,12000,14000,16000,18000")
    ap.add_argument("--ns", default="0-31")
    ap.add_argument("--jobs", type=int, default=24)
    ap.add_argument("--extra", default="")
    a = ap.parse_args()

    env = vivado_env()
    phases = [int(x) for x in a.phases.split(",")]
    ns = parse_range(a.ns)
    extra = [x for x in a.extra.split() if x]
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
            cmd = ["xsim", "tb_qspi", "-runall"]
            for p in [f"MODE={a.mode}", f"N={n}", f"PHASE_PS={ph}", f"PPM={a.ppm}", f"REPS={a.reps}"] + [x.lstrip("+") for x in extra]:
                cmd += ["-testplusarg", p]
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
                    rows.append([a.mode, n, ph, a.ppm, 0, 0, 0, "", "", "", "", "", "", f"NO_RESULT rc={rc}", os.path.relpath(log, HERE)])
                for g in got:
                    rows.append([int(g[0]), int(g[1]), int(g[2]), int(g[3]), int(g[4]), int(g[5]), int(g[6]), g[7], g[8], g[9],
                                 g[10], g[11], g[12], kind(g[7], g[8], int(g[6])), os.path.relpath(log, HERE)])
                done = len(jobs) - q.qsize()
                print(f"[{time.time() - t0:6.1f}s] N={n:2d} phase={ph:5d} -> {'/'.join(x[5] for x in got) or 'NO_RESULT'} ({done}/{len(jobs)})", flush=True)

    threads = [threading.Thread(target=worker, args=(w,)) for w in range(nworkers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    rows.sort(key=lambda r: (r[1], r[2], r[4]))
    out = os.path.join(HERE, f"sweep_{a.tag}.csv")
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["mode", "N", "phase_ps", "ppm", "rep", "ok", "tmo", "want", "got", "cmd_rx", "pel_locked", "pel_err", "pel_per", "kind", "log"])
        w.writerows(rows)
    byn = os.path.join(HERE, f"sweep_{a.tag}_byN.csv")
    with open(byn, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["N", "runs", "pass", "prob", "kinds", "rep0_pass", "rep1plus_pass"])
        for n in ns:
            rs = [r for r in rows if r[1] == n]
            p = sum(r[5] for r in rs)
            kinds = {}
            for r in rs:
                kinds[r[13]] = kinds.get(r[13], 0) + 1
            r0 = [r for r in rs if r[4] == 0]
            r1 = [r for r in rs if r[4] > 0]
            w.writerow([n, len(rs), p, f"{p / len(rs):.3f}" if rs else "", "+".join(f"{k}:{v}" for k, v in sorted(kinds.items())),
                        f"{sum(r[5] for r in r0)}/{len(r0)}", f"{sum(r[5] for r in r1)}/{len(r1)}"])
    for fn in (out, byn):
        print(f"{hashlib.sha256(open(fn, 'rb').read()).hexdigest()}  {fn}")
    print(f"elapsed {time.time() - t0:.1f} s, {len(rows)} rows")
    shutil.rmtree(wroot)


if __name__ == "__main__":
    main()

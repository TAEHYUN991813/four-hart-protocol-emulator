# linux-mini 에서 모듈 등가 검사(sec.py)를 코어마다 묶음 하나씩 돌리고, 패키지 온도가 90도를 넘으면 절반을 멈추는 실행기
"""usage: run_fv.py <ids file> <out dir> <chunks> <hot cores, 12,14> <cold cores, 22,23>   Hot cores are paused above 90 C, on again below 84 C."""
import os
import queue
import signal
import subprocess
import sys
import threading
import time

ids, out, nch = open(sys.argv[1]).read().split(), sys.argv[2], int(sys.argv[3])
HOT, COLD = ([int(c) for c in x.split(",") if c] for x in sys.argv[4:6])
os.makedirs(out, exist_ok=True)
q = queue.Queue()
for k in range(nch):
    p = f"{out}/chunk{k:02d}.ids"
    open(p, "w").write("\n".join(ids[k::nch]) + "\n")
    q.put(k)
procs, paused, stop = {}, False, False
log = open(out + "/run.log", "a", buffering=1)


def say(t):
    log.write(time.strftime("%F %T ") + t + "\n")


def worker(core):
    while True:
        try:
            k = q.get_nowait()
        except queue.Empty:
            return
        while paused and core in HOT:
            time.sleep(5)
        with open(f"{out}/chunk{k:02d}.log", "a") as lf:
            p = subprocess.Popen(["nice", "-n", "19", "taskset", "-c", str(core), "python3", "-B", "tools/sec.py", "--src", "base/src", "--mutants", "mutants.json",
                                  "--ids", f"{out}/chunk{k:02d}.ids", "--work", f"{out}/w{k:02d}", "--out", f"{out}/chunk{k:02d}.tsv", "--cores", str(core), "--time", "120"],
                                 stdout=lf, stderr=lf, stdin=subprocess.DEVNULL, start_new_session=True)
            procs[core] = p
            r = p.wait()
            procs.pop(core, None)
        say(f"chunk {k} on core {core}: exit {r}")


def temp():
    return int(open("/sys/class/thermal/thermal_zone1/temp").read()) / 1000


say(f"start {len(ids)} ids in {nch} chunks, pid {os.getpid()}")
ts = [threading.Thread(target=worker, args=(c,)) for c in HOT + COLD]
[t.start() for t in ts]
while any(t.is_alive() for t in ts):
    t = temp()
    if not paused and t > 90:
        paused = True
        [os.killpg(p.pid, signal.SIGSTOP) for c, p in list(procs.items()) if c in HOT]
        say(f"{t:.0f} C: hot cores paused")
    elif paused and t < 84:
        paused = False
        [os.killpg(p.pid, signal.SIGCONT) for c, p in list(procs.items()) if c in HOT]
        say(f"{t:.0f} C: hot cores go on")
    time.sleep(10)
say("DONE")

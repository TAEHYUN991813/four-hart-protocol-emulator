#!/usr/bin/env python3
# 변이 equiv 단계를 window-mini 로 나누는 분배기: 등록된 mutequiv.py 를 한 건씩 부르고 결과를 rows.jsonl 에 남김 (PREREG_mut_v4_ADD4, sub2, 12-26)
"""equiv_pool.py MUT_DIR OUT [--jobs 8] [--cores 16-23] [--overlap 10] [--host window-mini] [--mem-gib 8]

MUT_DIR  the main run's mut/ folder: read only (survivors.txt, mutants.json, work/records.jsonl)
OUT      this pool's folder: run.json (tools, versions, list), rows.jsonl, pool.log, STATUS

Order: the main run takes the survivors from the front of survivors.txt (two at a time). This pool
first runs the first --overlap of them on purpose (overlap: both places run them, to compare), then
takes the rest from the back. Before each launch it reads the main records: an id that already has
an equiv row there is skipped, and the pool stops when the next id from the back is at or before
the main run's frontier (the furthest survivor with an equiv row) plus 2 (the main run's jobs).

Each id: one call of the registered tools/mutation/mutequiv.py (unchanged) on the remote copy of
the main tree (src/ 8c316b21, tools/mutation), pinned to one core with nice 19, under
/usr/bin/time for the peak memory. Row: {"id", "result", "detail", "seconds", "seat", "rss_kb"}.
An "error" is run once more at the end (as mutrun.py equiv); if it stays, the self check (an
unchanged pe_frule) runs on that seat: equivalent -> the row is "not_proven" with detail
"equiv_error: <detail>" (as mutrun.py), anything else -> the pool stops (environment).
Memory: a check is launched only when the estimates of the running checks plus its own stay within
--mem-gib. The estimate of a module is 1.15 x the largest peak seen for it in this pool; before any
is seen, 4.4 GB for `project` (a check reached 4.1 GB, the 4 GB limit of the WebAssembly yosys) and
1.6 GB for the others. When the next id does not fit, a later one that fits is taken first.
A "wasm trap" error (the 4 GB limit of the WebAssembly yosys) comes back for the same input. The overlap
ids whose last equiv row in the main records is such a trap are the check: when the pool's first try
of each of them is a trap too, the rule is confirmed (OUT/TRAP_STATE "confirmed") and every trap from
then on is not run again: one self check, then "not_proven", detail "equiv_error: <detail>". If one
of them gives anything else, TRAP_STATE is "off" and traps are run once more like other errors.
Resume: called again with the same OUT, ids already in OUT/rows.jsonl are skipped and their peak
memory is reused. OUT/MEM_GIB, when present, is read before each launch as the memory limit.
Stop early: touch OUT/STOP (running checks finish, no new launch).
"""
import argparse, collections, hashlib, json, os, subprocess, sys, threading, time

ap = argparse.ArgumentParser()
ap.add_argument("mut"); ap.add_argument("out")
ap.add_argument("--jobs", type=int, default=8); ap.add_argument("--cores", default="16-23")
ap.add_argument("--overlap", type=int, default=10); ap.add_argument("--host", default="window-mini")
ap.add_argument("--mem-gib", type=float, default=8.0)
a = ap.parse_args()
SSH = os.environ.get("WM_SSH", "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/r5_full/add1_wm/wm_ssh.sh")
RD = "/home/th/jane_sim/equiv4"            # remote: tree/ (src, tools/mutation), mutants.json
ENV = ("export PYTHONPATH=/home/th/jane_formal_sub2/pylib MUT_YOSYS=/home/th/jane_formal_sub2/pylib/bin/yowasp-yosys "
       "PYTHONDONTWRITEBYTECODE=1; cd %s" % RD)
MAIN_JOBS = 2
os.makedirs(a.out, exist_ok=True)
LOG = open(os.path.join(a.out, "pool.log"), "a", buffering=1)
lock = threading.RLock()   # log() is also called while the lock is held


def log(s):
    with lock:
        LOG.write(time.strftime("%Y-%m-%d %H:%M:%S ") + s + "\n")


def rsh(cmd, t):
    p = subprocess.run(["bash", SSH, a.host, cmd], capture_output=True, text=True, timeout=t, env=dict(os.environ, WM_STRIP="1"))
    return p.returncode, p.stdout, p.stderr


def cores(s):
    out = []
    for part in s.split(","):
        lo, _, hi = part.partition("-"); out += list(range(int(lo), int(hi or lo) + 1))
    return out


ids = open(os.path.join(a.mut, "survivors.txt")).read().split()
pos = {i: k for k, i in enumerate(ids)}
MOD = {m["id"]: m["module"] for m in json.load(open(os.path.join(a.mut, "mutants.json")))["mutants"]}
obs = {}; running = {}


def mem_kb():
    p = os.path.join(a.out, "MEM_GIB")
    try:
        return float(open(p).read().split()[0]) * 1024 * 1024 if os.path.exists(p) else a.mem_gib * 1024 * 1024
    except (ValueError, IndexError):
        return a.mem_gib * 1024 * 1024


def est(mid):
    m = MOD[mid]
    return obs[m] * 1.15 if m in obs else (4.4e6 if m == "project" else 1.6e6)
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
rc, o, e = rsh(ENV + " && sha256sum tree/tools/mutation/mutequiv.py tree/tools/mutation/mutrun.py mutants.json && "
               "cd /tmp && $MUT_YOSYS -V 2>&1 | tail -1 && ls /home/th/jane_formal_sub2/pylib | grep '^yowasp_yosys-'", 300)
if rc: sys.exit("POOL_STOP remote check failed: " + (e or o)[-300:])
rh = {l.split()[1]: l.split()[0] for l in o.splitlines() if l.count(" ") >= 2 and len(l.split()[0]) == 64}
if rh.get("mutants.json") != sha(os.path.join(a.mut, "mutants.json")): sys.exit("POOL_STOP remote mutants.json differs from the main run's")
run = {"start": time.strftime("%Y-%m-%d %H:%M:%S"), "host": a.host, "cores": a.cores, "jobs": a.jobs, "overlap": ids[:a.overlap],
       "survivors": len(ids), "survivors_sha256": sha(os.path.join(a.mut, "survivors.txt")), "remote_sha256": rh,
       "yosys": [l for l in o.splitlines() if "Yosys" in l or l.startswith("yowasp_yosys-")], "timeout_s": 900}
json.dump(run, open(os.path.join(a.out, "run.json"), "w"), indent=1)
log("START %s jobs %d cores %s survivors %d overlap %d" % (a.host, a.jobs, a.cores, len(ids), a.overlap))


def main_trap_overlap():
    """overlap ids whose last equiv row in the main records is a wasm trap error"""
    last = {}
    with open(os.path.join(a.mut, "work", "records.jsonl"), encoding="utf8") as fh:
        for ln in fh:
            if ln.endswith("\n") and '"equiv"' in ln:
                r = json.loads(ln)
                if r.get("kind") == "equiv": last[r["id"]] = r
    return {i for i in ids[:a.overlap] if i in last and last[i].get("result") == "error" and "wasm trap" in last[i].get("detail", "")}


def main_done():
    d = {}
    p = os.path.join(a.mut, "work", "records.jsonl")
    with open(p, encoding="utf8") as fh:
        for ln in fh:
            if ln.endswith("\n") and '"equiv"' in ln:
                r = json.loads(ln)
                if r.get("kind") == "equiv" and r.get("result") != "error": d[r["id"]] = r["result"]
    return d


prev = {}
if os.path.exists(os.path.join(a.out, "rows.jsonl")):
    for ln in open(os.path.join(a.out, "rows.jsonl"), encoding="utf8"):
        if ln.strip():
            r = json.loads(ln); prev[r["id"]] = r
            if r.get("rss_kb") and r["id"] in MOD: obs[MOD[r["id"]]] = max(obs.get(MOD[r["id"]], 0), r["rss_kb"])
TRAP = lambda d: "wasm trap" in (d or "")
TS_P = os.path.join(a.out, "TRAP_STATE")
trap_state = open(TS_P).read().split()[0] if os.path.exists(TS_P) else "unconfirmed"
trap_check = {}                                   # overlap id -> True (trapped here too) / False (other result)
pending_trap = {}                                 # id -> its first row, a trap, waiting for its second turn


def set_trap(st):
    global trap_state
    trap_state = st; open(TS_P, "w").write(st + "\n"); log("TRAP_STATE %s" % st)


queue = collections.deque([(i, 0, True) for i in ids[:a.overlap] if i not in prev] + [(i, 0, False) for i in reversed(ids[a.overlap:]) if i not in prev])
if prev: log("RESUME %d ids already in rows.jsonl are skipped; trap state %s" % (len(prev), trap_state))
done_pool = set(); errors = {}; stop = [False]
free = collections.deque(cores(a.cores)[:a.jobs])
rows_f = open(os.path.join(a.out, "rows.jsonl"), "a", buffering=1)


def one(mid, tries, core):
    seat = "%s:%d" % (a.host, core)
    t0 = time.time()
    cmd = (ENV + " && rm -rf work/%s && /usr/bin/time -f 'RSS_KB %%M' taskset -c %d nice -n 19 python3 tree/tools/mutation/mutequiv.py "
           "--mutants mutants.json --id %s --work work/%s 2>&1; rm -rf work/%s") % (mid, core, mid, mid, mid)
    try:
        rc, o, e = rsh(cmd, 2400)                 # up to two configurations x 900 s each, plus copying
    except subprocess.TimeoutExpired:
        rc, o, e = -1, "", "ssh timeout 2400 s"
    sec = round(time.time() - t0, 1)
    line = [l for l in o.splitlines() if l.startswith(mid + " ")]
    rss = [l.split()[1] for l in o.splitlines() if l.startswith("RSS_KB ")]
    if line:
        _, res, detail = (line[-1] + " ").split(" ", 2); detail = detail.strip()
    else:
        res, detail = "error", ("no result line (rc %s): %s" % (rc, (e or o)[-200:])).replace("\n", " ")
    return {"id": mid, "result": res, "detail": detail, "seconds": sec, "seat": seat, "rss_kb": int(rss[-1]) if rss else None, "try": tries + 1}


def self_check(core):
    rc, o, e = rsh(ENV + " && cd tree/tools/mutation && taskset -c %d nice -n 19 python3 -c \"import mutequiv; "
                   "print('SELF', *mutequiv.check({'module': 'pe_frule'}, '../../src', '%s/work/self_check'))\"" % (core, RD), 600)
    return [l for l in o.splitlines() if l.startswith("SELF ")] or ["SELF error " + (e or o)[-200:]]


def pick():
    """under the lock: the first queued id that fits the memory budget, or None to wait"""
    md = main_done()
    front = max([pos[i] for i in md if i in pos] or [-1]) + MAIN_JOBS
    for k, (mid, tries, ov) in enumerate(list(queue)):
        if not ov and mid in md: del queue[queue.index((mid, tries, ov))]; log("SKIP %s (main has it)" % mid); continue
        if not ov and pos[mid] <= front:
            for x in [q for q in queue if not q[2] and pos[q[0]] <= front]: queue.remove(x)
            log("MEET at %s (%d), main frontier %d: the ids from there on are left to the main run" % (mid, pos[mid], front - MAIN_JOBS)); continue
        if sum(running.values()) + est(mid) <= mem_kb() or not running:
            queue.remove((mid, tries, ov)); return mid, tries, ov
    return None


def worker():
    while True:
        with lock:
            if stop[0] or os.path.exists(os.path.join(a.out, "STOP")) or not queue:
                return
            got = pick()
            if got:
                mid, tries, ov = got; core = free.popleft(); running[mid] = est(mid)
        if not got:
            if not queue: return
            time.sleep(10); continue
        log("RUN %s on %s:%d%s, estimate %.1f GB, running %.1f GB" % (mid, a.host, core, " (overlap)" if ov else "", running[mid] / 1e6, sum(running.values()) / 1e6))
        if tries == 1 and mid in pending_trap and trap_state == "confirmed":
            r = dict(pending_trap[mid]); log("TRAP %s: its first try trapped and the rule is now confirmed, not run again" % mid)
        else:
            r = one(mid, tries, core); r["overlap"] = ov
        with lock:
            running.pop(mid, None)
            if r["rss_kb"]: obs[MOD[mid]] = max(obs.get(MOD[mid], 0), r["rss_kb"])
        if r["result"] == "error" and TRAP(r["detail"]) and trap_state == "unconfirmed" and ov and mid in main_trap_overlap():
            with lock:
                trap_check[mid] = True; need = main_trap_overlap()
                if need and all(trap_check.get(i) for i in need): set_trap("confirmed")
        elif ov and mid in main_trap_overlap() and trap_state == "unconfirmed":
            with lock: trap_check[mid] = False; set_trap("off")
        if r["result"] == "error" and TRAP(r["detail"]) and trap_state == "confirmed":
            s_ = self_check(core)[-1]
            log("TRAP %s not run again (rule confirmed); self check on %s:%d: %s" % (mid, a.host, core, s_[:100]))
            if not s_.startswith("SELF equivalent"):
                with lock: stop[0] = True; free.append(core)
                log("POOL_STOP environment: the self check does not prove an unchanged module"); return
            r["result"], r["detail"] = "not_proven", "equiv_error: " + r["detail"]
        elif r["result"] == "error" and tries == 0:
            if TRAP(r["detail"]): pending_trap[mid] = r
            log("ERROR %s once, again at the end: %s" % (mid, r["detail"][:120]))
            with lock: queue.append((mid, 1, ov)); free.append(core)
            continue
        elif r["result"] == "error":
            s = self_check(core)[-1]
            log("ERROR %s twice; self check on %s:%d: %s" % (mid, a.host, core, s[:120]))
            if not s.startswith("SELF equivalent"):
                with lock: stop[0] = True; free.append(core)
                log("POOL_STOP environment: the self check does not prove an unchanged module"); return
            r["result"], r["detail"] = "not_proven", "equiv_error: " + r["detail"]
        with lock:
            rows_f.write(json.dumps(r) + "\n"); done_pool.add(mid); free.append(core)
        log("DONE %s %s %.1f s rss %s kB %s" % (mid, r["result"], r["seconds"], r["rss_kb"], r["detail"][:80]))


open(os.path.join(a.out, "run.pid"), "w").write(str(os.getpid()))
ths = [threading.Thread(target=worker) for _ in range(len(free))]
for t in ths: t.start()
for t in ths: t.join()
c = collections.Counter(json.loads(l)["result"] for l in open(os.path.join(a.out, "rows.jsonl")) if l.strip())
st = "END %s rows %d %s%s" % (time.strftime("%Y-%m-%d %H:%M:%S"), sum(c.values()), dict(c), " STOPPED_ENV" if stop[0] else "")
open(os.path.join(a.out, "STATUS"), "w").write(st + "\n"); log(st); print(st)

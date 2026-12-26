#!/usr/bin/env python3
# 변이 equiv 단계를 window-mini 와 linux-mini 로 나누는 분배기 (add4_tools/equiv_pool.py 의 두 PC 판; PREREG_mut_v4_ADD5, sub2, 12-26)
"""equiv_pool.py MUT_DIR OUT [--overlap 10] [--wm-cores 16-23] [--wm-jobs 8] [--wm-mem 8]
                 [--lm-cores 14-23] [--lm-jobs 5] [--lm-mem 24] [--lm-min-avail 10] [--no-lm]

The rules of add4_tools/equiv_pool.py (PREREG_mut_v4_ADD4) are kept as they are: the order (the first
--overlap survivors, then from the back), the main run's records read before each launch (skip, meet),
one call of the registered mutequiv.py per id on one core with nice 19, errors run once more then
the self check, the wasm-trap rule (OUT/TRAP_STATE), resume from OUT/rows.jsonl, OUT/STOP.
Called again on the add4 pool's OUT, it goes on from there.

What is new (PREREG_mut_v4_ADD5):
- Two PCs. window-mini (copy in /home/th/jane_sim/equiv4) and linux-mini (copy in
  /home/th/jane_sim/equiv5). Each has its own memory limit, read before each launch from
  OUT/MEM_GIB_<host> when present (for window-mini also OUT/MEM_GIB, the add4 file), else the option.
  The memory estimate of a module is shared (the same tool on the same input).
- linux-mini also needs `available` of `free` at --lm-min-avail GB or more before a launch, and at
  most --lm-jobs checks at once. Its package temperature (x86_pkg_temp) is logged with each launch and
  in OUT/temps_linux-mini.tsv.
- linux-mini is used only after three checks, each logged in OUT/lm_checks.json: (1) the same tools
  (sha256 of mutequiv.py, mutrun.py, mutants.json; the sha256 over every file of its yosys package
  folder, yowasp-yosys and wasmtime included, equal to window-mini's; the yosys version line);
  (2) the self check (an unchanged pe_frule) is equivalent; (3) the re-runs: ids whose result is
  already known (from OUT/rows.jsonl or the main records), one equivalent and two not_proven of
  the shortest, run again on linux-mini (rows in OUT/verify_linux-mini.jsonl, not merged); every
  result must be the same as before. If any of the three fails, linux-mini takes no id and
  window-mini goes on alone.
- Each start writes OUT/run_<time>.json (the add4 run.json is kept).
"""
import argparse, collections, hashlib, json, os, subprocess, sys, threading, time

ap = argparse.ArgumentParser()
ap.add_argument("mut"); ap.add_argument("out"); ap.add_argument("--overlap", type=int, default=10)
ap.add_argument("--wm-cores", default="16-23"); ap.add_argument("--wm-jobs", type=int, default=8); ap.add_argument("--wm-mem", type=float, default=8.0)
ap.add_argument("--lm-cores", default="14-23"); ap.add_argument("--lm-jobs", type=int, default=5); ap.add_argument("--lm-mem", type=float, default=24.0)
ap.add_argument("--lm-min-avail", type=float, default=10.0); ap.add_argument("--no-lm", action="store_true")
a = ap.parse_args()
WM_SSH = os.environ.get("WM_SSH", "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/r5_full/add1_wm/wm_ssh.sh")
LM_SSH = os.environ.get("LM_SSH", "")             # tests put a fake here; empty = ssh -o BatchMode=yes linux-mini
MAIN_JOBS = 2
os.makedirs(a.out, exist_ok=True)
LOG = open(os.path.join(a.out, "pool.log"), "a", buffering=1)
lock = threading.RLock()


def log(s):
    with lock:
        LOG.write(time.strftime("%Y-%m-%d %H:%M:%S ") + s + "\n")


def cores(s):
    out = []
    for part in s.split(","):
        lo, _, hi = part.partition("-"); out += list(range(int(lo), int(hi or lo) + 1))
    return out


class Host:
    def __init__(s, name, rd, pylib, cs, jobs, mem, min_avail=None):
        s.name, s.rd, s.pylib, s.jobs, s.mem, s.min_avail = name, rd, pylib, jobs, mem, min_avail
        s.free = collections.deque(cores(cs)); s.running = {}; s.ok = True
        s.env = "export PYTHONPATH=%s MUT_YOSYS=%s/bin/yowasp-yosys PYTHONDONTWRITEBYTECODE=1; cd %s" % (pylib, pylib, rd)

    def rsh(s, cmd, t):
        if s.name == "window-mini":
            argv = ["bash", WM_SSH, s.name, cmd]; env = dict(os.environ, WM_STRIP="1")
        else:
            argv = (["bash", LM_SSH, s.name, cmd] if LM_SSH else ["ssh", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=30", s.name, cmd]); env = None
        p = subprocess.run(argv, capture_output=True, text=True, timeout=t, env=env)
        return p.returncode, p.stdout, p.stderr

    def mem_kb(s):
        for f in ["MEM_GIB_" + s.name] + (["MEM_GIB"] if s.name == "window-mini" else []):
            p = os.path.join(a.out, f)
            if os.path.exists(p):
                try: return float(open(p).read().split()[0]) * 1024 * 1024
                except (ValueError, IndexError): pass
        return s.mem * 1024 * 1024


H = [Host("window-mini", "/home/th/jane_sim/equiv4", "/home/th/jane_formal_sub2/pylib", a.wm_cores, a.wm_jobs, a.wm_mem)]
if not a.no_lm:
    H.append(Host("linux-mini", "/home/th/jane_sim/equiv5", "/home/th/jane_sim/equiv5/pylib", a.lm_cores, a.lm_jobs, a.lm_mem, a.lm_min_avail))
ids = open(os.path.join(a.mut, "survivors.txt")).read().split()
pos = {i: k for k, i in enumerate(ids)}
MOD = {m["id"]: m["module"] for m in json.load(open(os.path.join(a.mut, "mutants.json")))["mutants"]}
obs = {}
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()


def est(mid):
    m = MOD[mid]
    return obs[m] * 1.15 if m in obs else (4.4e6 if m == "project" else 1.6e6)


def env_check(h):
    rc, o, e = h.rsh(h.env + " && sha256sum tree/tools/mutation/mutequiv.py tree/tools/mutation/mutrun.py mutants.json && "
                     "(cd %s && find . -type f ! -path '*__pycache__*' | sort | xargs sha256sum | sha256sum | sed 's/ .*/  PYLIB_BUNDLE/') && "
                     "cd /tmp && $MUT_YOSYS -V 2>&1 | tail -1 && ls %s | grep -E '^(yowasp_yosys|wasmtime)-'" % (h.pylib, h.pylib), 600)
    if rc: return None, (e or o)[-300:]
    hs = {os.path.basename(l.split()[1]): l.split()[0] for l in o.splitlines() if len(l.split()) == 2 and len(l.split()[0]) == 64}
    if not all(k in hs for k in ("mutequiv.py", "mutrun.py", "mutants.json", "PYLIB_BUNDLE")): return None, "missing hashes: %s" % sorted(hs)
    return {"sha256": hs, "yosys": [l for l in o.splitlines() if "Yosys" in l], "packages": sorted(l for l in o.splitlines() if "dist-info" in l)}, ""


def self_check(h, core):
    rc, o, e = h.rsh(h.env + " && cd tree/tools/mutation && taskset -c %d nice -n 19 python3 -c \"import mutequiv; "
                     "print('SELF', *mutequiv.check({'module': 'pe_frule'}, '../../src', '%s/work/self_check'))\"" % (core, h.rd), 600)
    return [l for l in o.splitlines() if l.startswith("SELF ")] or ["SELF error " + (e or o)[-200:]]


def host_state(h):
    """linux-mini: (available GB, package temperature C) or (None, None)"""
    rc, o, e = h.rsh("free -b | awk '/^Mem:/{print $7}'; for z in /sys/class/thermal/thermal_zone*; do [ \"$(cat $z/type)\" = x86_pkg_temp ] && cat $z/temp; done", 60)
    v = o.split()
    try: return int(v[0]) / 1e9, (int(v[1]) / 1000 if len(v) > 1 else None)
    except (ValueError, IndexError): return None, None


def one(h, mid, tries, core):
    seat = "%s:%d" % (h.name, core); t0 = time.time()
    cmd = (h.env + " && rm -rf work/%s && /usr/bin/time -f 'RSS_KB %%M' taskset -c %d nice -n 19 python3 tree/tools/mutation/mutequiv.py "
           "--mutants mutants.json --id %s --work work/%s 2>&1; rm -rf work/%s") % (mid, core, mid, mid, mid)
    try:
        rc, o, e = h.rsh(cmd, 2400)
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


def main_last():
    last = {}
    with open(os.path.join(a.mut, "work", "records.jsonl"), encoding="utf8") as fh:
        for ln in fh:
            if ln.endswith("\n") and '"equiv"' in ln:
                r = json.loads(ln)
                if r.get("kind") == "equiv": last[r["id"]] = r
    return last


def main_trap_overlap():
    last = main_last()
    return {i for i in ids[:a.overlap] if i in last and last[i].get("result") == "error" and "wasm trap" in last[i].get("detail", "")}


def main_done():
    return {i: r["result"] for i, r in main_last().items() if r.get("result") != "error"}


prev = {}
if os.path.exists(os.path.join(a.out, "rows.jsonl")):
    for ln in open(os.path.join(a.out, "rows.jsonl"), encoding="utf8"):
        if ln.strip():
            r = json.loads(ln); prev[r["id"]] = r
            if r.get("rss_kb") and r["id"] in MOD: obs[MOD[r["id"]]] = max(obs.get(MOD[r["id"]], 0), r["rss_kb"])
TRAP = lambda d: "wasm trap" in (d or "")
TS_P = os.path.join(a.out, "TRAP_STATE")
trap_state = open(TS_P).read().split()[0] if os.path.exists(TS_P) else "unconfirmed"
trap_check = {}; pending_trap = {}


def set_trap(st):
    global trap_state
    trap_state = st; open(TS_P, "w").write(st + "\n"); log("TRAP_STATE %s" % st)


# start: tools of every host, written to run_<time>.json
info = {}
for h in H:
    ci, err = env_check(h)
    if ci is None:
        if h.name == "window-mini": sys.exit("POOL_STOP window-mini check failed: " + err)
        h.ok = False; log("LM_OFF tool check failed: " + err); continue
    info[h.name] = ci
    if ci["sha256"].get("mutants.json") != sha(os.path.join(a.mut, "mutants.json")):
        if h.name == "window-mini": sys.exit("POOL_STOP window-mini mutants.json differs from the main run's")
        h.ok = False; log("LM_OFF mutants.json differs")
lmc = {}
if len(H) > 1 and H[1].ok:
    w, l = info["window-mini"], info["linux-mini"]
    same = all(w["sha256"].get(k) == l["sha256"].get(k) for k in ("mutequiv.py", "mutrun.py", "PYLIB_BUNDLE")) and w["yosys"] == l["yosys"] and w["packages"] == l["packages"]
    lmc["tools"] = {"same": same, "window-mini": w, "linux-mini": l}
    if not same: H[1].ok = False; log("LM_OFF tools differ from window-mini's: %s" % json.dumps(lmc["tools"])[:400])
run = {"start": time.strftime("%Y-%m-%d %H:%M:%S"), "hosts": {h.name: {"cores": list(h.free), "jobs": h.jobs, "mem_gib": h.mem, "ok": h.ok} for h in H},
       "overlap": ids[:a.overlap], "survivors": len(ids), "survivors_sha256": sha(os.path.join(a.mut, "survivors.txt")), "tools": info,
       "timeout_s": 900, "resumed_rows": len(prev), "trap_state": trap_state}
json.dump(run, open(os.path.join(a.out, "run_%s.json" % time.strftime("%Y%m%d_%H%M%S")), "w"), indent=1)
log("START hosts %s survivors %d overlap %d resumed %d trap %s" % ([(h.name, h.ok) for h in H], len(ids), a.overlap, len(prev), trap_state))

queue = collections.deque([(i, 0, True) for i in ids[:a.overlap] if i not in prev] + [(i, 0, False) for i in reversed(ids[a.overlap:]) if i not in prev])
stop = [False]
rows_f = open(os.path.join(a.out, "rows.jsonl"), "a", buffering=1)
TEMPS = os.path.join(a.out, "temps_linux-mini.tsv")


def lm_gate():
    """the self check and the re-runs on linux-mini; sets H[1].ok"""
    h = H[1]; core = h.free[0]
    s = self_check(h, core)[-1]; lmc["self_check"] = s
    if not s.startswith("SELF equivalent"):
        h.ok = False; log("LM_OFF self check: %s" % s[:120]); return
    known = {}
    for i, r in main_last().items():
        if r.get("result") in ("equivalent", "not_proven") and not r.get("detail", "").startswith(("timeout", "equiv_error")): known[i] = (r["result"], None)
    for i, r in prev.items():
        if r["result"] in ("equivalent", "not_proven") and not r["detail"].startswith(("timeout", "equiv_error")): known[i] = (r["result"], r.get("seconds"))
    eq = sorted([i for i, v in known.items() if v[0] == "equivalent"], key=lambda i: (known[i][1] is None, known[i][1] or 0))[:1]
    npv = sorted([i for i, v in known.items() if v[0] == "not_proven" and v[1] is not None], key=lambda i: known[i][1])[:2]
    vf = open(os.path.join(a.out, "verify_linux-mini.jsonl"), "a", buffering=1); res = []
    for mid in eq + npv:
        r = one(h, mid, 9, core); r["before"] = known[mid][0]; vf.write(json.dumps(r) + "\n"); res.append(r)
        log("VERIFY linux-mini %s: %s (before %s) %.1f s" % (mid, r["result"], known[mid][0], r["seconds"]))
    lmc["verify"] = [{"id": r["id"], "before": r["before"], "now": r["result"]} for r in res]
    if len(eq) != 1 or len(res) != 3 or any(r["result"] != r["before"] for r in res):
        h.ok = False; log("LM_OFF re-runs: %s" % lmc["verify"])
    else:
        log("LM_ON tools, self check and %d re-runs agree" % len(res))


def pick(h):
    md = main_done()
    front = max([pos[i] for i in md if i in pos] or [-1]) + MAIN_JOBS
    for mid, tries, ov in list(queue):
        if (mid, tries, ov) not in queue: continue        # removed by a MEET earlier in this pass (add4 raised here)
        if not ov and mid in md: queue.remove((mid, tries, ov)); log("SKIP %s (main has it)" % mid); continue
        if not ov and pos[mid] <= front:
            for x in [q for q in queue if not q[2] and pos[q[0]] <= front]: queue.remove(x)
            log("MEET at %s (%d), main frontier %d: the ids from there on are left to the main run" % (mid, pos[mid], front - MAIN_JOBS)); continue
        if h.name == "linux-mini" and ov: continue        # the overlap with the main run is window-mini's (as in ADD4)
        if len(h.running) < h.jobs and (sum(h.running.values()) + est(mid) <= h.mem_kb() or not h.running):
            queue.remove((mid, tries, ov)); return mid, tries, ov
    return None


def worker(h):
    while True:
        if stop[0] or not h.ok or os.path.exists(os.path.join(a.out, "STOP")) or not queue:
            return
        t_ = None
        if h.min_avail is not None:
            av, t_ = host_state(h)
            if av is None or av < h.min_avail:
                log("WAIT linux-mini available %s GB, temperature %s C" % (None if av is None else round(av, 1), t_)); time.sleep(30); continue
        with lock:
            got = pick(h) if h.free else None
            if got:
                mid, tries, ov = got; core = h.free.popleft(); h.running[mid] = est(mid)
        if not got:
            if not queue: return
            time.sleep(10); continue
        if t_ is not None:
            with open(TEMPS, "a") as fh: fh.write("%s\t%s\t%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), mid, t_))
        log("RUN %s on %s:%d%s, estimate %.1f GB, running on %s %.1f GB%s" % (mid, h.name, core, " (overlap)" if ov else "", h.running[mid] / 1e6, h.name,
                                                                              sum(h.running.values()) / 1e6, "" if t_ is None else ", %.0f C" % t_))
        if tries == 1 and mid in pending_trap and trap_state == "confirmed":
            r = dict(pending_trap[mid]); log("TRAP %s: its first try trapped and the rule is now confirmed, not run again" % mid)
        else:
            r = one(h, mid, tries, core); r["overlap"] = ov
        with lock:
            h.running.pop(mid, None)
            if r["rss_kb"]: obs[MOD[mid]] = max(obs.get(MOD[mid], 0), r["rss_kb"])
        if r["result"] == "error" and TRAP(r["detail"]) and trap_state == "unconfirmed" and ov and mid in main_trap_overlap():
            with lock:
                trap_check[mid] = True; need = main_trap_overlap()
                if need and all(trap_check.get(i) for i in need): set_trap("confirmed")
        elif ov and mid in main_trap_overlap() and trap_state == "unconfirmed":
            with lock: trap_check[mid] = False; set_trap("off")
        if r["result"] == "error" and TRAP(r["detail"]) and trap_state == "confirmed":
            s_ = self_check(h, core)[-1]
            log("TRAP %s not run again (rule confirmed); self check on %s:%d: %s" % (mid, h.name, core, s_[:100]))
            if not s_.startswith("SELF equivalent"):
                with lock: stop[0] = True; h.free.append(core)
                log("POOL_STOP environment on %s: the self check does not prove an unchanged module" % h.name); return
            r["result"], r["detail"] = "not_proven", "equiv_error: " + r["detail"]
        elif r["result"] == "error" and tries == 0:
            if TRAP(r["detail"]): pending_trap[mid] = r
            log("ERROR %s once, again at the end: %s" % (mid, r["detail"][:120]))
            with lock: queue.append((mid, 1, ov)); h.free.append(core)
            continue
        elif r["result"] == "error":
            s = self_check(h, core)[-1]
            log("ERROR %s twice; self check on %s:%d: %s" % (mid, h.name, core, s[:120]))
            if not s.startswith("SELF equivalent"):
                with lock: stop[0] = True; h.free.append(core)
                log("POOL_STOP environment on %s: the self check does not prove an unchanged module" % h.name); return
            r["result"], r["detail"] = "not_proven", "equiv_error: " + r["detail"]
        with lock:
            rows_f.write(json.dumps(r) + "\n"); h.free.append(core)
        log("DONE %s %s on %s %.1f s rss %s kB %s" % (mid, r["result"], r["seat"], r["seconds"], r["rss_kb"], r["detail"][:80]))


open(os.path.join(a.out, "run.pid"), "w").write(str(os.getpid()))
ths = [threading.Thread(target=worker, args=(H[0],)) for _ in range(H[0].jobs)]
for t in ths: t.start()
if len(H) > 1 and H[1].ok:
    lm_gate(); json.dump(lmc, open(os.path.join(a.out, "lm_checks.json"), "w"), indent=1)
    lts = [threading.Thread(target=worker, args=(H[1],)) for _ in range(H[1].jobs)] if H[1].ok else []
    for t in lts: t.start()
    ths += lts
elif len(H) > 1:
    json.dump(lmc, open(os.path.join(a.out, "lm_checks.json"), "w"), indent=1)
for t in ths: t.join()
c = collections.Counter(json.loads(l)["result"] for l in open(os.path.join(a.out, "rows.jsonl")) if l.strip())
st = "END %s rows %d %s%s" % (time.strftime("%Y-%m-%d %H:%M:%S"), sum(c.values()), dict(c), " STOPPED_ENV" if stop[0] else "")
open(os.path.join(a.out, "STATUS"), "w").write(st + "\n"); log(st); print(st)

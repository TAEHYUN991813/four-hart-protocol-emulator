# 열린 변이에 그림자 실행, 변이를 켠 실제 실행, Icarus 확인을 차례로 걸고 결과를 한 줄씩 남기는 실행기 (규칙은 RULES.md)
"""usage: run_sim.py --home DIR --state DIR --cores 8,10,.. [--hot 8,10,..] --until "YYYY-mm-dd HH:MM"
Reads DIR/run/cases.json (cases, their Icarus time, the mutants each one infects), DIR/all.ids and
state/closed.tsv (mutants closed by proof or by the scheduler on the other PC; read again before every job). Writes state/shadow.jsonl,
state/real.jsonl, state/icarus.jsonl (one row per run) and state/run.log. A restart goes on from them.
A free core takes: 1 the Icarus check of a mutant that failed in Verilator, 2 a real run of a mutant in
a case where its pins differed (at most 8 per mutant before the shadow runs are through), 3 every sixth
job a direct run (benches without a shadow: unit benches, tests that read inside the chip), 4 the next
shadow case, the largest (open mutants it infects) / (time + 20 s) first, 5 what is left."""
import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time

sys.dont_write_bytecode = True
ap = argparse.ArgumentParser()
for a in ("home", "state", "cores", "until"):
    ap.add_argument("--" + a, required=True)
ap.add_argument("--hot", default="")
ap.add_argument("--seed", default="1")            # random start values of the shadow and the real bench
ap.add_argument("--max-case", type=float, default=1e9)
ap.add_argument("--min-case", type=float, default=0)
ap.add_argument("--max-load", type=float, default=1e9)   # no new job while the load average is above this
A = ap.parse_args()
H, ST = os.path.abspath(A.home), os.path.abspath(A.state)
os.makedirs(ST, exist_ok=True)
sys.path.insert(0, H + "/tools")
sys.path.insert(0, H + "/base/tools/mutation_campaign")
import shrun                                       # noqa: E402
import mutrun                                      # noqa: E402  the campaign's runner: sandbox, compile, one case

VENV = os.environ["VENV"]
shrun.LIBPY = subprocess.run([VENV + "/cocotb-config", "--libpython"], stdout=subprocess.PIPE, text=True,
                             env={**os.environ, "PATH": VENV + ":" + os.environ["PATH"]}).stdout.strip()
os.environ["PATH"] = VENV + ":" + os.environ["PATH"]
SH, RL = H + "/sh/repo/test", H + "/rl/repo/test"
IDS = [""] + open(H + "/all.ids").read().split()
MUTS = {m["id"]: m for m in json.load(open(H + "/mutants.json", encoding="utf-8"))["mutants"]}
D = json.load(open(H + "/run/cases.json"))
CASES, NOBUILD = D["cases"], set(D["not_in_build"])  # numbers that behave like the original in the one build
EQ_CTL = set(D["equal_controls"])
UNTIL = time.mktime(time.strptime(A.until, "%Y-%m-%d %H:%M"))
HOT = {int(c) for c in A.hot.split(",") if c}
RAND = {"SH_RAND": A.seed}                         # 0: the registers start at 0
PLUS = ("+verilator+rand+reset+2", f"+verilator+seed+{A.seed}") if A.seed != "0" else ()
XTYPE = set(D["deleted"])                          # deleted statements: they need random start values
BUILDS = {b for b in ("rtl", "ethpb", "wand") if os.path.exists(f"{SH}/sim_build/{b}/Vtop") and os.path.exists(f"{RL}/sim_build/{b}/Vtop")}

L = threading.RLock()
logf = open(ST + "/run.log", "a", buffering=1)


def say(t):
    with L:
        logf.write(time.strftime("%F %T ") + t + "\n")


def rows(f):
    p = f"{ST}/{f}.jsonl"
    return [json.loads(x) for x in open(p) if x.strip()] if os.path.exists(p) else []


def put(f, r):
    r["at"] = time.strftime("%F %T")
    with L, open(f"{ST}/{f}.jsonl", "a") as fh:
        fh.write(json.dumps(r) + "\n")


covered = {}        # case -> numbers seen by a good shadow run
noshadow = {}       # case -> why the shadow says nothing
cand = {}           # n -> {case}: pins differed, no real run yet
direct = {}         # n -> {case}: to be run for real without a shadow
npass = {}          # n -> real runs that passed
real, orig, vfail, icar, icorig, caught, alarm = {}, {}, {}, {}, {}, {}, []
busy = set()


def book_shadow(r):
    c, ids = r["case"], set(r["ids"])
    if r["verdict"] != "pass" or r["ref"]:
        noshadow[c] = r["verdict"] + (" ref" if r["ref"] else "")
        for n in ids - EQ_CTL:
            direct.setdefault(n, set()).add(c)
        return
    covered.setdefault(c, set()).update(ids if r["rand"] != "0" else ids - XTYPE)
    for k in r["diff"]:
        n = int(k)
        if n in EQ_CTL:
            alarm.append((n, c))
            say(f"ALARM: {IDS[n]} is proved equal but its pins differ in {c}")
        elif (n, c) not in real:
            cand.setdefault(n, set()).add(c)


def book_real(r):
    n, c = r["n"], r["case"]
    if n == 0:
        orig[c] = r
        return
    real[(n, c)] = r["verdict"]
    cand.get(n, set()).discard(c)
    direct.get(n, set()).discard(c)
    if r["verdict"] == "fail":
        vfail.setdefault(n, {})[c] = r["time"]
    elif r["verdict"] == "pass":
        npass[n] = npass.get(n, 0) + 1


def book_icarus(r):
    n, c = r["n"], r["case"]
    if n == 0:
        icorig[c] = r
        return
    icar[(n, c)] = r["verdict"]
    direct.get(n, set()).discard(c)
    if r["verdict"] == "fail":
        caught.setdefault(n, c)
    elif r["verdict"] == "pass" and c not in vfail.get(n, {}):
        npass[n] = npass.get(n, 0) + 1


def closed():
    s = set(caught)
    p = ST + "/closed.tsv"
    if os.path.exists(p):
        s |= {IDS.index(x.split("\t")[0]) for x in open(p) if x.strip() and x.split("\t")[0] in IDS}
    return s - EQ_CTL


def waiting(n):
    """Verilator failures of n that Icarus has not judged yet."""
    return [c for c in vfail.get(n, {}) if (n, c) not in icar]


def cost(c, copies):
    return CASES[c]["b"] * (0.24 + 0.0057 * copies)


def fits(sec):
    return time.time() + sec < UNTIL + 3600


njob = [0]


def pick():
    """The next job, or None. Called with the lock held."""
    if time.time() > UNTIL or alarm:
        return None
    done = closed()
    opn = [n for n in range(1, len(IDS)) if n not in done]
    free = [n for n in opn if n not in busy]
    # 1 Icarus check
    w = [(CASES[c]["b"], n, c) for n in free for c in waiting(n) if n not in EQ_CTL]
    if w:
        b, n, c = min(w)
        return ("icarus", n, c)
    free = [n for n in free if not waiting(n)]
    # 2 real run after a pin difference
    w = [(npass.get(n, 0), CASES[c]["b"], n, c) for n in free if npass.get(n, 0) < 8 for c in cand.get(n, ())]
    if w:
        _, _, n, c = min(w)
        return ("real", n, c)
    njob[0] += 1
    dr = [(npass.get(n, 0) // 4, CASES[c]["b"], n, c) for n in free for c in direct.get(n, ()) if A.min_case < CASES[c]["b"] <= A.max_case]
    if dr and njob[0] % 6 == 0:
        _, _, n, c = min(dr)
        return ("direct", n, c)
    # 4 shadow
    act = [n for n in opn if n not in NOBUILD and not waiting(n)]
    best = None
    for c, x in CASES.items():
        if x["build"] not in BUILDS or c in noshadow or ("s", c) in busy or not A.min_case < x["b"] <= A.max_case:
            continue
        ids = [n for n in act if n in x["set"] and n not in covered.get(c, ()) and (A.seed != "0" or n not in XTYPE)]
        if not [n for n in ids if n not in EQ_CTL]:
            continue
        r = len([n for n in ids if n not in EQ_CTL]) / (cost(c, len(ids)) + 20)
        if best is None or r > best[0]:
            best = (r, c, ids)
    if best:
        return ("shadow", best[2], best[1])
    if dr:
        _, _, n, c = min(dr)
        return ("direct", n, c)
    w = [(npass.get(n, 0), CASES[c]["b"], n, c) for n in free for c in cand.get(n, ())]
    if w:
        _, _, n, c = min(w)
        return ("real", n, c)
    return "wait" if busy else None


def icarus(n, case, core):
    """The campaign's own way: a private copy with only this edit, compiled and run by Icarus."""
    mod, name = case.split(".", 1)
    sb = f"{ST}/ic{core}"
    mutrun.make_sandbox(sb, H + "/base/test", MUTS[IDS[n]] if n else None)
    ok, log = mutrun.compile_sb(sb) if ":" not in mod and mutrun.OWN_BENCH.get(mod) is None else (True, "")
    if not ok:
        return {"n": n, "case": case, "verdict": "error", "time": 0, "detail": "does not compile: " + log[-200:]}
    lim = 10 * (icorig[case]["time"] if n and case in icorig else max(CASES[case]["b"], 30)) + 60
    v, dt, det = mutrun.run_case(sb, mod, name, lim)
    return {"n": n, "case": case, "verdict": v, "time": round(dt, 2), "detail": det}


paused = [False, 0.0]


def do(job, core):
    kind, x, c = job
    t0 = time.time()
    if kind == "shadow":
        r = shrun.run(SH, ST, core, c, ",".join(map(str, x)), 20 * CASES[c]["b"] + 300, extra_env=RAND)
        r["ids"] = x
        r["rand"] = A.seed
        f, book = "shadow", book_shadow
        bad = r["verdict"] in ("timeout",)
    elif kind == "real" or (kind == "direct" and CASES[c]["build"] in BUILDS and x not in NOBUILD
                            and orig.get(c, {}).get("verdict", "pass") == "pass"):
        if c not in orig:
            o = shrun.run(RL, ST + "/r", core, c, "", 20 * CASES[c]["b"] + 300, plus=PLUS + ("+MUT=0",))
            o = {"n": 0, "case": c, "verdict": o["verdict"], "time": o["time"], "detail": o["detail"]}
            put("real", o)
            with L:
                book_real(o)
        if orig[c]["verdict"] != "pass":          # Verilator cannot judge this case: Icarus does
            with L:
                cand.get(x, set()).discard(c)
                direct.setdefault(x, set()).add(c)
            return
        r = shrun.run(RL, ST + "/r", core, c, "", 10 * orig[c]["time"] + 60, plus=PLUS + (f"+MUT={x}",))
        r = {"n": x, "case": c, "verdict": r["verdict"], "time": r["time"], "detail": r["detail"], "kind": kind}
        f, book = "real", book_real
        bad = r["verdict"] in ("timeout", "error")
    else:
        if c not in icorig:
            o = icarus(0, c, core)
            put("icarus", o)
            with L:
                book_icarus(o)
        if icorig[c]["verdict"] != "pass":
            r = {"n": x, "case": c, "verdict": "original fails", "time": 0, "detail": icorig[c]["detail"]}
        else:
            r = icarus(x, c, core)
        f, book = "icarus", book_icarus
        bad = r["verdict"] in ("timeout", "error", "cancelled")
    if bad and paused[1] > t0:                    # a pause of the hot cores fell into it: run it again
        say(f"again: {kind} {c} {x if kind != 'shadow' else ''} ({r['verdict']} over a pause)")
        return
    put(f, r)
    with L:
        book(r)
    if kind == "shadow":
        say(f"shadow {c}: {len(x)} copies, {r['time']:.0f} s, {r['verdict']}, ref {r['ref']}, {len(r['diff'])} differ")
    elif kind == "icarus" or r["verdict"] != "pass":
        say(f"{kind} {IDS[x]} {c}: {r['verdict']} {r['time']:.0f} s")


def worker(core):
    os.sched_setaffinity(0, {core})
    os.nice(0)
    while True:
        while paused[0] and core in HOT:
            time.sleep(5)
        while os.getloadavg()[0] >= A.max_load:
            if time.time() > UNTIL:
                return
            time.sleep(5)
        with L:
            job = pick()
            key = None
            if job and job != "wait":
                key = ("s", job[2]) if job[0] == "shadow" else job[1]
                busy.add(key)
        if job is None:
            return
        if job == "wait":
            time.sleep(3)
            continue
        try:
            do(job, core)
        except Exception as e:                    # noqa: BLE001  one bad job must not stop the others
            say(f"runner: {job[0]} {job[2]} {job[1] if job[0] != 'shadow' else ''}: {e!r}")
            with L:
                if job[0] == "shadow":
                    noshadow[job[2]] = repr(e)
                else:
                    cand.get(job[1], set()).discard(job[2])
                    direct.get(job[1], set()).discard(job[2])
                    vfail.get(job[1], {}).pop(job[2], None)
        finally:
            with L:
                busy.discard(key)


def children(cores):
    """Our direct children that run on the given cores only."""
    out = []
    for t in os.listdir(f"/proc/{os.getpid()}/task"):
        try:
            for p in open(f"/proc/{os.getpid()}/task/{t}/children").read().split():
                if os.sched_getaffinity(int(p)) <= cores:
                    out.append(int(p))
        except (OSError, ProcessLookupError):
            pass
    return out


def guard():
    while True:
        try:
            t = int(open("/sys/class/thermal/thermal_zone1/temp").read()) / 1000
        except OSError:
            return
        if not paused[0] and t > 90:
            paused[0], paused[1] = True, time.time()
        elif paused[0] and t < 84:
            paused[0], paused[1] = False, time.time()
            say(f"{t:.0f} C: hot cores go on")
            for p in children(HOT):
                try:
                    os.killpg(p, signal.SIGCONT)
                except (ProcessLookupError, PermissionError):
                    pass
        if paused[0]:
            paused[1] = time.time()
            n = 0
            for p in children(HOT):
                try:
                    os.killpg(p, signal.SIGSTOP)
                    n += 1
                except (ProcessLookupError, PermissionError):
                    pass
        time.sleep(10)


def main():
    for c, x in CASES.items():
        x["set"] = set(x["inf"])
        if x["build"] not in ("rtl", "ethpb", "wand"):
            for n in x["inf"]:
                if n not in EQ_CTL:
                    direct.setdefault(n, set()).add(c)
        elif x.get("inside"):
            for n in x["inf"]:
                if n not in EQ_CTL:
                    direct.setdefault(n, set()).add(c)
    for n in NOBUILD:                             # not in the one build: Icarus runs, shortest first
        if IDS[n] in D["undecided"]:
            for c, x in CASES.items():
                if n in x["set"]:
                    direct.setdefault(n, set()).add(c)
    for r in rows("shadow"):
        book_shadow(r)
    for r in rows("real"):
        book_real(r)
    for r in rows("icarus"):
        book_icarus(r)
    say(f"start, pid {os.getpid()}, cores {A.cores}, {len(CASES)} cases, closed {len(closed())}, until {A.until}")
    if HOT:
        threading.Thread(target=guard, daemon=True).start()
    ts = [threading.Thread(target=worker, args=(int(c),)) for c in A.cores.split(",")]
    [t.start() for t in ts]
    [t.join() for t in ts]
    say(f"DONE, closed {len(closed())}, caught {len(caught)}, alarms {alarm}")


main()

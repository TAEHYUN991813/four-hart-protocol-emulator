#!/usr/bin/env python3
# 변이 시험 weak 단계의 case 를 여러 PC 의 빈 코어가 하나씩(짧은 것은 묶어서) 가져가 고정 도구로 돌리게 하는 배정 도구 (sub3, ctl_pool.py 방식)
"""usage:
  weak_pool.py init <main mut/work> <mutants.json> <kit mut_tools dir> <COMMIT 40 hex> <jobs.tsv> <pool dir>
      pool dir: baseline.json, mutants.json, group_row.json (the last weakgroup row of the main records whose case
      list is every baseline case that passes), tools/ (the five kit files), expected_stamp.json, units.json.
      Cases the main records already have a weakcase row for are left out. Units: a case over 300 s
      (fpga-work seconds) alone, the shorter ones in batches of about 600 s; ten overlap units (rule below).
  weak_pool.py setup <host|local*> <seat dir (absolute)> <tree tar on that PC> <pool dir> <core>...
      per core: <seat dir>/w<core>/{tree/ (the tar, kit tools over tools/mutation), COMMIT, baseline.json,
      mutants.json, group_row.json}. A seat that exists is left alone.
  weak_pool.py run <pool dir> <workers.txt> <out>
      workers.txt line = <host> <core> <long|short> <seat dir> <env command>  (# starts a comment; read again every
      POLL s; replace it with mv). A host starting with "local" runs on this PC. long seats take the longest unit
      first, short seats the shortest. A removed line ends its seat after the unit it runs; <out>/STOP ends all.
      A seat checks its stamp once when it opens (refuses on a difference, SEAT_BAD). A unit with no rows is put
      back once. Calling run again with the same out goes on (units with rows in <out>/rows.jsonl are done).
  weak_pool.py status <pool dir> <out>

Overlap: the ten units "dup:<case>" repeat ten short cases chosen before any result by the rule "the ten cases of
at most 60 fpga-work seconds with the smallest sha256 of their name". A dup unit runs only on a host other than
the one whose row for that case is already in rows.jsonl; mut_split.py merge-pool compares the two rows.

A unit on a seat: in <seat>/w<core>/u_<n>/ a records.jsonl with the group row and one "split_other" row per case
not in the unit, so that the frozen tool (mutrun.py weak --resume <group> --jobs 1) runs exactly the unit's
cases; its real weakcase rows go to <out>/rows.jsonl as {"seat": host:core, "unit": id, "row": {...}}.
"""
import collections as C, glob, hashlib, json, os, re, shlex, shutil, subprocess, sys, tarfile, io, threading, time

SSH = shlex.split(os.environ.get("SSH", "ssh -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=30 -o ServerAliveCountMax=6"))
POLL = float(os.environ.get("POLL", 20))
TOOLS = ("vparse.py", "mutgen.py", "mutrun.py", "mutequiv.py", "mutinf.py")
STAMPED = ("mutrun.py", "mutinf.py", "vparse.py", "mutgen.py")
LONG_S, BATCH_S, DUP_N, DUP_MAX_S, BATCH_MAX = 300, 600, 10, 60, 60
WANT_VER = {"iverilog": "version 11.0", "cocotb": "2.0.1", "python": "3.10."}   # the values ADD2 sets (PREREG_mut_v4.md line 12 has Python 3.10.12; ADD2 allows 3.10.x)
if os.environ.get("WEAK_POOL_TEST"):   # the tool test only: small batches and fewer overlap cases
    LONG_S, BATCH_S, DUP_N = (float(x) for x in os.environ["WEAK_POOL_TEST"].split(","))
    DUP_N = int(DUP_N)
FAC_MIN, FAC_MAX, FAC_DEFAULT = 0.15, 1.5, 1.0
sha = lambda b: hashlib.sha256(b).hexdigest()
is_local = lambda h: h.startswith("local")


def factors(cases, jobs_tsv):
    """fpga-work seconds per baseline second, per test module: est_fw_s of its runs / its cases' baseline sum."""
    est = C.defaultdict(float)
    for l in open(jobs_tsv):
        r = l.rstrip("\n").split("\t")
        if len(r) < 4 or l.startswith("#") or r[0].startswith("blind."):
            continue
        m = re.search(r"COCOTB_TEST_MODULES=(\S+)", r[3])
        if m:
            est[m.group(1)] += float(r[1])
    base = C.defaultdict(float)
    for t, c in cases.items():
        base[t.split(".")[0].split(":")[0]] += c["time"]
    return {m: min(FAC_MAX, max(FAC_MIN, est[m] / base[m])) if m in est and base[m] > 0 else FAC_DEFAULT for m in base}


def cmd_init(a):
    work, mutants, kit, commit, jobs, P = a
    if os.path.exists(P):
        sys.exit(f"exists: {P}")
    b = json.load(open(os.path.join(work, "baseline.json"), encoding="utf8"))
    cases = {f"{c['module']}.{c['name']}": c for c in b["cases"] if c["verdict"] == "pass"}
    rows = [json.loads(l) for l in open(os.path.join(work, "records.jsonl"), encoding="utf8") if l.strip().endswith("}")]
    gr = [r for r in rows if r["kind"] == "weakgroup" and len(r["cases"]) == len(cases)]
    if not gr:
        sys.exit("no weakgroup row with every baseline case in the main records")
    gr = gr[-1]; g = gr["group"]
    have = {r["case"] for r in rows if r["kind"] == "weakcase" and r["group"] == g}
    fac = factors(cases, jobs)
    fw = {t: round(cases[t]["time"] * fac[t.split(".")[0].split(":")[0]], 1) for t in gr["cases"]}
    todo = sorted((t for t in gr["cases"] if t not in have), key=lambda t: -fw[t])
    units, batch, acc = [], [], 0.0
    for t in todo:
        if fw[t] > LONG_S:
            units.append({"id": f"u{len(units):04d}", "cases": [t], "est": fw[t]})
        else:
            batch.append(t); acc += fw[t]
            if acc >= BATCH_S or len(batch) >= BATCH_MAX:
                units.append({"id": f"u{len(units):04d}", "cases": batch, "est": round(acc, 1)}); batch, acc = [], 0.0
    if batch:
        units.append({"id": f"u{len(units):04d}", "cases": batch, "est": round(acc, 1)})
    dups = sorted((t for t in todo if fw[t] <= DUP_MAX_S), key=lambda t: sha(t.encode()))[:DUP_N]
    units += [{"id": f"dup:{t}", "cases": [t], "est": fw[t], "dup": True} for t in dups]
    os.makedirs(os.path.join(P, "tools"))
    shutil.copy2(os.path.join(work, "baseline.json"), P); shutil.copy2(mutants, os.path.join(P, "mutants.json"))
    json.dump(gr, open(os.path.join(P, "group_row.json"), "w"))
    for f in TOOLS:
        shutil.copy2(os.path.join(kit, f), os.path.join(P, "tools"))
    st = {f: sha(open(os.path.join(kit, f), "rb").read()) for f in STAMPED}
    st.update({"baseline.json": sha(open(os.path.join(P, "baseline.json"), "rb").read()),
               "mutants.json": sha(open(os.path.join(P, "mutants.json"), "rb").read()), "COMMIT": commit})
    json.dump(st, open(os.path.join(P, "expected_stamp.json"), "w"), indent=1)
    json.dump({"group": g, "main_had": sorted(have), "factors": fac, "fw": fw, "units": units,
               "rule": f"long > {LONG_S} s alone, batches of about {BATCH_S} s, dup = {DUP_N} cases <= {DUP_MAX_S} s by sha256 of the name"},
              open(os.path.join(P, "units.json"), "w"), indent=1)
    print(f"INIT {g}: {len(todo)} cases ({len(have)} already in the main records), {len(units) - len(dups)} units + {len(dups)} overlap, "
          f"{sum(fw[t] for t in todo) / 3600:.1f} h fpga-work; longest {todo[0] if todo else '-'} {fw[todo[0]] if todo else 0:.0f} s")


def cmd_init_mut(a):
    """weak_pool.py init-mut <main mut dir> <mutants.json> <kit mut_tools dir> <COMMIT> <jobs.tsv> <pool dir> first|cheap
    first: the mutants of mut/first_<g>.ids with the regex of mut/first_<g>.rx (g = su, host, core, rest), as s_first calls
    run --no-rest --no-formal --first <rx> --only <ids>; cheap: mut/cheap.txt with --medium 10 (as s_cheap).
    What is left of each mutant is computed with the kit's own Mutant class on the main records (as Campaign resumes):
    a mutant with a verdict or parked after its first/medium cases is done and left out."""
    M, mutants, kit, commit, jobs, P, stage = a
    if os.path.exists(P):
        sys.exit(f"exists: {P}")
    sys.path.insert(0, kit)
    import mutrun
    W = os.path.join(M, "work")
    base = mutrun.load_baseline(W)
    rows = [json.loads(l) for l in open(os.path.join(W, "records.jsonl"), encoding="utf8") if l.strip().endswith("}")]
    muts = {m["id"]: m for m in json.load(open(mutants, encoding="utf8"))["mutants"]}
    shadow = mutrun.load_shadow(rows)
    if stage == "first":
        plan = [(g, open(f"{M}/first_{g}.ids").read().split(), open(f"{M}/first_{g}.rx").read().strip())
                for g in ("su", "host", "core", "rest") if os.path.exists(f"{M}/first_{g}.ids")]
        medium = 0
    else:
        plan = [("cheap", open(f"{M}/cheap.txt").read().split(), None)]; medium = 10
    cases = {f"{c['module']}.{c['name']}": c for c in base["cases"]}
    fac = factors(cases, jobs)
    units, left, done_n = [], [], 0
    for g, ids, rx in plan:
        work = []
        for i in ids:
            mu = mutrun.Mutant(muts[i], base, medium, rx)
            for r in rows:
                if r.get("id") != i:
                    continue
                if r["kind"] == "reset":
                    mu = mutrun.Mutant(muts[i], base, medium, rx)
                elif r["kind"] == "compile" and not r["ok"]:
                    mu.compiled = False
                elif r["kind"] == "case" and r["verdict"] != "cancelled":
                    mu.done[r["case"]] = r["verdict"]
            mu.shadow = shadow.get(i); mu.equiv = "skipped"
            mu.replan(); mu.apply_medium()
            if mu.verdict() is not None or mu.parked():
                done_n += 1; continue
            rem = [c for c in mu.quick if mu.tag(c) not in mu.done]
            fw = 30 + sum(c["time"] * fac[mu.tag(c).split(".")[0].split(":")[0]] for c in rem)
            work.append({"id": i, "fw": round(fw, 1), "est_s": sum(4 * c["time"] + 60 for c in rem) + 300})
        work.sort(key=lambda w: -w["fw"])
        batch = []
        def flush():
            if batch:
                units.append({"id": f"{g}{len(units):04d}", "cases": [w["id"] for w in batch], "rx": rx, "group": g,
                              "est": round(sum(w["fw"] for w in batch), 1), "est_s": sum(w["est_s"] for w in batch)})
        for w in work:
            if w["fw"] > LONG_S:
                units.append({"id": f"{g}{len(units):04d}", "cases": [w["id"]], "rx": rx, "group": g, "est": w["fw"], "est_s": w["est_s"]})
                continue
            batch.append(w)
            if sum(x["fw"] for x in batch) >= BATCH_S or len(batch) >= 20:
                flush(); batch = []
        flush()
        left += [(w, rx, g) for w in work]
    dup = sorted((x for x in left if x[0]["fw"] <= 2 * DUP_MAX_S * 10), key=lambda x: sha(x[0]["id"].encode()))[:DUP_N]
    units += [{"id": f"dup:{w['id']}", "cases": [w["id"]], "rx": rx, "group": g, "est": w["fw"], "est_s": w["est_s"], "dup": True} for w, rx, g in dup]
    ids = {i for u in units for i in u["cases"]}
    os.makedirs(os.path.join(P, "tools"))
    shutil.copy2(os.path.join(W, "baseline.json"), P); shutil.copy2(mutants, os.path.join(P, "mutants.json"))
    with open(os.path.join(P, "mut_rows.jsonl"), "w") as fo:
        fo.writelines(json.dumps(r) + "\n" for r in rows if r.get("id") in ids)
    for f in TOOLS:
        shutil.copy2(os.path.join(kit, f), os.path.join(P, "tools"))
    st = {f: sha(open(os.path.join(kit, f), "rb").read()) for f in STAMPED}
    st.update({"baseline.json": sha(open(os.path.join(P, "baseline.json"), "rb").read()),
               "mutants.json": sha(open(os.path.join(P, "mutants.json"), "rb").read()), "COMMIT": commit})
    json.dump(st, open(os.path.join(P, "expected_stamp.json"), "w"), indent=1)
    json.dump({"group": stage, "mode": stage, "medium": medium, "units": units, "factors": fac,
               "rule": f"one mutant alone over {LONG_S} s (fpga-work), else batches of about {BATCH_S} s and at most 20 mutants of one group; "
                       f"dup = {DUP_N} mutants by sha256 of the id"},
              open(os.path.join(P, "units.json"), "w"), indent=1)
    print(f"INIT_MUT {stage}: {len(left)} mutants with work left ({done_n} done in the main records), {len(units) - len(dup)} units + {len(dup)} overlap, "
          f"{sum(w['fw'] for w, _, _ in left) / 3600:.1f} h fpga-work")


def cmd_setup(a):
    host, seat, tar, P, cores = a[0], a[1], a[2], a[3], a[4:]
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as tf:
        for f in ("baseline.json", "mutants.json", "group_row.json"):
            if os.path.exists(os.path.join(P, f)):      # first/cheap pools have no group row
                tf.add(os.path.join(P, f), arcname=f)
        for f in TOOLS:
            tf.add(os.path.join(P, "tools", f), arcname="tools/" + f)
    script = ('set -e; seat=$1 tar=$2; shift 2; mkdir -p "$seat"; cat > "$seat/pool_files.tar.xz"; k=$(git get-tar-commit-id < "$tar"); '
              'for c in "$@"; do t=$seat/w$c; if [ -d "$t" ]; then echo "w$c exists, left alone"; continue; fi; mkdir -p "$t.new/tree"; '
              'tar -xf "$tar" -C "$t.new/tree"; tar -xJf "$seat/pool_files.tar.xz" -C "$t.new"; cp "$t.new"/tools/*.py "$t.new/tree/tools/mutation/"; '
              'echo "$k" > "$t.new/COMMIT"; mv "$t.new" "$t"; echo "w$c made, commit $k"; done')
    cmd = ["bash", "-c", script, "_", seat, tar, *cores]
    if not is_local(host):
        cmd = SSH + [host, "bash -c " + shlex.quote(script) + " _ " + " ".join(shlex.quote(x) for x in [seat, tar, *cores])]
    r = subprocess.run(cmd, input=buf.getvalue(), capture_output=True)
    print(r.stdout.decode(), r.stderr.decode()[-400:], f"SETUP {host} rc {r.returncode} ({len(buf.getvalue())} bytes sent)")
    sys.exit(r.returncode)


GEN = r'''
import json, sys
u, cases = sys.argv[1], set(sys.stdin.read().split()); gr = json.load(open("group_row.json"))
with open(u + "/records.jsonl", "w") as fo:
    fo.write(json.dumps(gr) + "\n")
    for t in gr["cases"]:
        if t not in cases:
            fo.write(json.dumps({"kind": "weakcase", "group": gr["group"], "case": t, "split_other": "pool unit"}) + "\n")
'''


MGEN = r'''
import json, sys
u = sys.argv[1]; ls = open(u + "/input").read().splitlines(); head = json.loads(ls[0])
open(u + "/records.jsonl", "w").write("".join(l + "\n" for l in ls[1:]))
open(u + "/n0", "w").write(str(len(ls) - 1)); open(u + "/ids", "w").write(" ".join(head["ids"]))
if head.get("rx"):
    open(u + "/rx", "w").write(head["rx"])
'''


def remote(host, cmd, timeout, stdin=""):
    """the command string stays short (window-mini: base64 through cmd.exe, at most 8,191 characters); data goes by stdin"""
    full = ["bash", "-c", cmd] if is_local(host) else SSH + [host, cmd]
    try:
        return subprocess.run(full, input=stdin, capture_output=True, text=True, errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return None


def cmd_run(a):
    P, wfile, out = a
    os.makedirs(out, exist_ok=True); open(out + "/run.pid", "w").write(str(os.getpid()))
    U = json.load(open(P + "/units.json")); g = U["group"]; exp = json.load(open(P + "/expected_stamp.json"))
    base = {f"{c['module']}.{c['name']}": c for c in json.load(open(P + "/baseline.json"))["cases"]}
    lock = threading.Lock(); tries = C.Counter(); live = {}; busy = {}
    rows_p = out + "/rows.jsonl"
    MROWS = C.defaultdict(list)   # first/cheap: the main records' rows of each unit mutant (sent with the unit)
    if os.path.exists(P + "/mut_rows.jsonl"):
        for l in open(P + "/mut_rows.jsonl"):
            r = json.loads(l); MROWS[r["id"]].append(r)

    def mut_cmd(T, core, envc, u, ud):
        """first/cheap unit: a records copy with only these mutants' rows, then the frozen tool's run on them"""
        head = {"ids": u["cases"], "rx": u.get("rx"), "medium": U.get("medium", 0)}
        stdin = json.dumps(head) + "\n" + "".join(json.dumps(r) + "\n" for i in u["cases"] for r in MROWS[i])
        lim = int(u["est_s"] * 3 + 1800)
        opt = (f'--first "$(cat {ud}/rx)" ' if u.get("rx") else "") + (f"--medium {U['medium']} " if U.get("medium") else "")
        work = (f"taskset -c {core} nice -n 19 python3 -B tree/tools/mutation/mutrun.py run --work $PWD/{ud} --mutants $PWD/mutants.json "
                f"--jobs 1 --no-rest --no-formal {opt}--only $(cat {ud}/ids) > {ud}/run.log 2>&1; rc=$?; "
                f"tail -n +$(( $(cat {ud}/n0) + 1 )) {ud}/records.jsonl > done_{ud}.part; mv done_{ud}.part done_{ud}.jsonl; "
                f"[ $rc = 0 ] || tail -3 {ud}/run.log > {ud}.err; rm -rf {ud}")
        cmd = (f"exec 9> {T}.lock; flock -w {lim} 9 || exit 75; cd {T} && if [ -s done_{ud}.jsonl ]; then cat done_{ud}.jsonl; exit 0; fi; "
               f"{envc} && rm -rf {ud} && mkdir {ud} && cat > {ud}/input && cp baseline.json {ud}/ && python3 -c {shlex.quote(MGEN)} {ud} && "
               f"{{ setsid bash -c {shlex.quote(work)} < /dev/null > /dev/null 2>&1 & wait $!; }}; cat done_{ud}.jsonl 2>/dev/null; "
               f"[ -s {ud}.err ] && cat {ud}.err >&2; rm -f {ud}.err; true")
        return cmd, stdin, lim

    MODE = U.get("mode", "weak")

    def done_rows():
        """item (case for weak, mutant id for first/cheap) -> seat host -> its row (weakcase; parked or final)"""
        d = C.defaultdict(dict)
        if os.path.exists(rows_p):
            for l in open(rows_p):
                if l.endswith("\n") and l.strip():
                    x = json.loads(l); r = x["row"]; h = x["seat"].rsplit(":", 1)[0]
                    if MODE == "weak":
                        d[r["case"]][h] = r
                    elif r.get("kind") in ("parked", "final"):
                        d[r["id"]][h] = r
        return d
    d0 = done_rows()
    todo = [u for u in U["units"] if not (u.get("dup") and len(d0.get(u["cases"][0], {})) >= 2)
            and not (not u.get("dup") and all(t in d0 for t in u["cases"]))]
    todo.sort(key=lambda u: -u["est"])
    for u in todo:   # a batch half done: only the cases without a row
        if not u.get("dup"):
            u["cases"] = [t for t in u["cases"] if t not in d0]
    total = len(todo)

    def log(s):
        with open(out + "/pool.log", "a") as f:
            f.write(time.strftime("%F %T ") + s + "\n")
    log(f"BEGIN pid {os.getpid()} group {g}, units {total}, {sum(u['est'] for u in todo) / 3600:.2f} h (fpga-work seconds)")

    def workers():
        w = {}
        for l in open(wfile):
            p = l.split("#")[0].split(None, 4)
            if len(p) == 5:
                w[p[0], p[1]] = (p[2], p[3], p[4].strip())
        return w

    def pick(key, kind):
        """the next unit for this seat: dup units only on another host than the case's first row"""
        d = done_rows(); order = range(len(todo)) if kind == "long" else range(len(todo) - 1, -1, -1)
        for i in order:
            u = todo[i]
            if u.get("dup"):
                hs = set(d.get(u["cases"][0], {}))
                if not hs or key[0] in hs:
                    continue
            return todo.pop(i)
        return None

    def loop(key):
        host, core = key; cfg = workers().get(key); T = f"{cfg[1]}/w{core}"
        st = remote(host, f"cd {T} && {cfg[2]} && sha256sum tree/tools/mutation/{{mutrun,mutinf,vparse,mutgen}}.py baseline.json mutants.json && cat COMMIT "
                          f"&& iverilog -V 2>&1 | head -1 && python3 -c 'import cocotb, sys; print(cocotb.__version__); print(sys.version.split()[0])'", 120)
        got, ver = {}, {}
        if st and st.returncode == 0:
            ls = st.stdout.split("\n")
            for l in ls[:6]:
                h, f = l.split(); got[os.path.basename(f)] = h
            got["COMMIT"] = ls[6].strip()
            ver = {"iverilog": ls[7].strip(), "cocotb": ls[8].strip(), "python": ls[9].strip()}
        os.makedirs(out + "/stamps", exist_ok=True)
        json.dump(dict(got, versions=ver), open(f"{out}/stamps/{host}_{core}.json", "w"), indent=1)
        badver = [k for k, v in WANT_VER.items() if not (ver.get(k, "").startswith(v) if k != "iverilog" else v in ver.get(k, ""))]
        if got != exp or badver:
            log(f"SEAT_BAD {host}:{core} stamp differs: {[k for k in set(got) | set(exp) if got.get(k) != exp.get(k)]}, versions not registered: {[(k, ver.get(k)) for k in badver]}")
            with lock:
                live.pop(key, None)
            return
        while True:
            cfg = workers().get(key)
            if cfg is None or os.path.exists(out + "/STOP"):
                break
            with lock:
                u = pick(key, cfg[0])
                if u is None:
                    if not todo:
                        break
                if u is not None:
                    busy[key] = (u, time.time())
            if u is None:
                time.sleep(POLL); continue
            ud = f"u_{u['id'].replace(':', '_').replace('.', '_')}_{sha(' '.join(sorted(u['cases'])).encode())[:8]}"   # same cases, same name
            lim = sum(3 * (4 * base[t]["time"] + 60) for t in u["cases"]) + 1800 if MODE == "weak" else 0
            # the rows stay on the seat as done_<ud>.jsonl: a lost connection loses no result, the same unit there sends them first
            # the simulation runs in its own session (setsid) holding the seat lock: if the connection drops it still ends and
            # leaves done_<ud>.jsonl; the same unit sent again waits on the lock and then sends that file
            work = (f"taskset -c {core} nice -n 19 python3 -B tree/tools/mutation/mutrun.py weak --work $PWD/{ud} --mutants $PWD/mutants.json "
                    f"--jobs 1 --resume {shlex.quote(g)} > {ud}/weak.log 2>&1; rc=$?; grep '\"weakcase\"' {ud}/records.jsonl | grep -v split_other > done_{ud}.part; "
                    f"mv done_{ud}.part done_{ud}.jsonl; [ $rc = 0 ] || tail -3 {ud}/weak.log > {ud}.err; rm -rf {ud}")
            cmd = (f"exec 9> {T}.lock; flock -w {int(lim)} 9 || exit 75; cd {T} && if [ -s done_{ud}.jsonl ]; then cat done_{ud}.jsonl; exit 0; fi; "
                   f"{cfg[2]} && rm -rf {ud} && mkdir {ud} && cat > {ud}/cases && cp baseline.json {ud}/ && python3 -c {shlex.quote(GEN)} {ud} < {ud}/cases && "
                   f"{{ setsid bash -c {shlex.quote(work)} < /dev/null > /dev/null 2>&1 & wait $!; }}; cat done_{ud}.jsonl 2>/dev/null; "
                   f"[ -s {ud}.err ] && cat {ud}.err >&2; rm -f {ud}.err; true")
            stdin = "\n".join(u["cases"]) + "\n"
            if MODE != "weak":
                cmd, stdin, lim = mut_cmd(T, core, cfg[2], u, ud)
            t0 = time.time(); r = remote(host, cmd, lim + 600, stdin=stdin)
            new = []
            for l in (r.stdout if r else "").splitlines():
                try:
                    x = json.loads(l)
                except json.JSONDecodeError:
                    continue
                if MODE == "weak" and x.get("kind") == "weakcase" and x.get("group") == g and x.get("case") in u["cases"] and "verdict" in x:
                    new.append(x)
                elif MODE != "weak" and x.get("id") in u["cases"] and x.get("kind"):
                    new.append(x)
            with lock:
                busy.pop(key, None)
                with open(rows_p, "a") as f:
                    f.writelines(json.dumps({"seat": f"{host}:{core}", "unit": u["id"], "row": x}) + "\n" for x in new)
                got_items = {x["case"] for x in new} if MODE == "weak" else {x["id"] for x in new if x["kind"] in ("parked", "final")}
                left = [t for t in u["cases"] if t not in got_items]
                if left:
                    tries[u["id"]] += 1
                    if tries[u["id"]] < 2:
                        todo.append(dict(u, cases=left)); todo.sort(key=lambda v: -v["est"])
                with open(out + "/units.tsv", "a") as f:
                    f.write(f"{time.strftime('%F %T', time.localtime(t0))}\t{host}:{core}\t{u['id']}\t{len(u['cases'])}\t{u['est']}\t"
                            f"{time.time() - t0:.0f}\t{len(new)} rows" + (f"\tNO_RESULT {len(left)}: " + ((r.stderr if r else 'timeout') or '').strip()[-160:].replace(chr(10), ' ') if left else "") + "\n")
            if left:
                log(f"NO_RESULT {host}:{core} {u['id']} {len(left)} cases (try {tries[u['id']]})"); time.sleep(min(60, POLL))
        with lock:
            live.pop(key, None)
        log(f"SEAT_END {host}:{core}")

    while True:
        w = workers(); stop = os.path.exists(out + "/STOP")
        with lock:
            for k in w:
                if k not in live and todo and not stop:
                    live[k] = threading.Thread(target=loop, args=(k,), daemon=True); live[k].start(); log(f"SEAT_START {k[0]}:{k[1]} {w[k][0]}")
            n, l = len(todo), len(live)
            open(out + "/STATUS", "w").write(f"{time.strftime('%F %T')} left {n} of {total} units ({sum(u['est'] for u in todo) / 3600:.2f} h), running {len(busy)}: "
                                             + " ".join(f"{k[0]}:{k[1]}={u['id']}({time.time() - t:.0f}s)" for k, (u, t) in busy.items()) + "\n")
        if l == 0 and (stop or n == 0):
            break
        if l == 0 and n and all(u.get("dup") for u in todo) and len(w) and len({k[0] for k in w}) < 2:
            log("WAIT overlap units need a second host");
        time.sleep(POLL)
    log(f"END left {len(todo)}{' (STOP)' if os.path.exists(out + '/STOP') else ''}, no result {[k for k, v in tries.items() if v > 1]}")
    print(open(out + "/pool.log").read().splitlines()[-1])


def cmd_status(a):
    P, out = a; U = json.load(open(P + "/units.json"))
    cases = {t for u in U["units"] if not u.get("dup") for t in u["cases"]}
    d = C.defaultdict(set)
    if os.path.exists(out + "/rows.jsonl"):
        for l in open(out + "/rows.jsonl"):
            if l.endswith("\n"):
                x = json.loads(l); d[x["row"]["case"]].add(x["seat"].rsplit(":", 1)[0])
    print(f"STATUS {U['group']}: cases {len(cases)}, with a row {len(cases & set(d))}, overlap pairs {sum(len(v) >= 2 for v in d.values())}")


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"init": cmd_init, "init-mut": cmd_init_mut, "setup": cmd_setup, "run": cmd_run, "status": cmd_status}[cmd](sys.argv[2:])

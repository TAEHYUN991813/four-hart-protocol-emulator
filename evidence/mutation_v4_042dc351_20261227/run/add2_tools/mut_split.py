#!/usr/bin/env python3
# 변이 시험 weak 단계의 case 를 여러 PC 로 나누고(본 실행은 그대로), 다른 PC 의 weakcase 줄을 검사해 본 records 에 합치는 도구 (sub3)
"""Split the weak stage of mutrun.py over several PCs without changing the frozen tools.

mutrun.py weak --resume <group> skips every case that has a weakcase row of that group in
records.jsonl, and the main run's queue is fixed when it starts: longest case first. So the main
run is left alone, the other PCs take the short end of its queue, and the two meet in the middle.

  plan   --work W --group G --main-jobs J [--margin N] --host NAME:JOBS:SPEED ... --out plan.json
         W is (a copy of) the main run's mut/work. The main run's queue is rebuilt exactly as
         cmd_weak builds it (baseline cases that pass, the group's case list, minus the cases with
         a weakcase row, by time, longest first). The cases the main run has taken already (done,
         running: the first done + J + margin of that order) are never given away. The rest is cut
         so that the main run (J jobs, speed 1) and the other hosts (JOBS jobs, SPEED times the main
         PC per job; linux-mini = 1, fpga-work about 4.6) end at the same time by the baseline times;
         the hosts' part is the short end, dealt out longest first to the host that is free first.
  prep   --plan plan.json --host NAME --work W --out DIR
         DIR/work for that host: baseline.json and the main records' weakgroup row of the group, and
         one row per case that is not this host's, {"kind": "weakcase", "group": G, "case": c,
         "split_other": ...} with no verdict, so that weak --resume G on that PC runs only its share.
         DIR/stamp.json: sha256 of the tool files, baseline.json, mutants.json and the tree's COMMIT.
  stamp  --tree T --mutants M --work W           print the stamp of a PC (to compare before a run)
  merge  --plan plan.json --host NAME --work W --their R [--their-stamp S] [--tree T --mutants M]
         Appends the host's real weakcase rows to W/records.jsonl. Refuses (exit 2, nothing written) on
         a cut line in R, a row of another group, a weakcase row without verdict or infected list, a
         case not in the host's share, a case twice in R, a case the main records have with another
         verdict or infection set (the same row: skipped and counted), a stamp different from the
         plan's, or the main run still holding its run.lock. Backs up records.jsonl first and writes
         W/split_hosts_<G>.tsv (case, host) beside it. Then run the main command again: weak resumes
         the group and runs what is left.
"""
import argparse, fcntl, glob, hashlib, json, os, shutil, sys, time

TOOLS = ("mutrun.py", "mutinf.py", "vparse.py", "mutgen.py")


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def read_rows(path, strict):
    """Rows of a records file. strict: a last line without newline is an error (their file);
    else it is dropped as mutrun.py's Records does (the main file)."""
    data = open(path, "rb").read() if os.path.exists(path) else b""
    cut = data.rfind(b"\n") + 1
    if cut < len(data):
        if strict:
            raise SystemExit(f"MERGE REFUSED: {path} ends with a cut line of {len(data) - cut} bytes")
        data = data[:cut]
    rows = []
    for i, line in enumerate(data.decode("utf8").splitlines(), 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                raise SystemExit(f"MERGE REFUSED: {path}:{i} is not a JSON row")
    return rows


def baseline_cases(work):
    b = json.load(open(os.path.join(work, "baseline.json"), encoding="utf8"))
    return {f"{c['module']}.{c['name']}": c for c in b["cases"] if c["verdict"] == "pass"}


def main_queue(work, group):
    rows = read_rows(os.path.join(work, "records.jsonl"), False)
    gr = [r for r in rows if r["kind"] == "weakgroup" and r["group"] == group]
    if not gr:
        raise SystemExit(f"no weakgroup row {group} in {work}/records.jsonl")
    cases = baseline_cases(work)
    have = {r["case"] for r in rows if r["kind"] == "weakcase" and r["group"] == group}
    tags = gr[0]["cases"]
    queue = sorted((t for t in tags if t not in have), key=lambda t: -cases[t]["time"])   # as cmd_weak
    return rows, gr[0], cases, have, queue


def stamp(tree, mutants, work):
    s = {f: sha(os.path.join(tree, "tools", "mutation", f)) for f in TOOLS}
    s["baseline.json"] = sha(os.path.join(work, "baseline.json"))
    s["mutants.json"] = sha(mutants)
    s["COMMIT"] = open(os.path.join(os.path.dirname(tree.rstrip("/")), "COMMIT")).read().strip() \
        if os.path.exists(os.path.join(os.path.dirname(tree.rstrip("/")), "COMMIT")) else "?"
    return s


def cmd_plan(a):
    rows, gr, cases, have, queue = main_queue(a.work, a.group)
    taken = len(have) + a.main_jobs + a.margin          # done + running + margin, in queue order
    head, rest = queue[:max(0, taken - len(have))], queue[max(0, taken - len(have)):]
    hosts = []
    for h in a.host:
        n, j, s = h.split(":")
        hosts.append((n, int(j), float(s)))
    rate_main = a.main_jobs * 1.0
    rate_other = sum(j * s for _, j, s in hosts)
    total = sum(cases[t]["time"] for t in rest)
    want_main = total * rate_main / (rate_main + rate_other)
    acc, cut = 0.0, 0
    for i, t in enumerate(rest):                        # main keeps the long end up to its share
        if acc >= want_main:
            break
        acc += cases[t]["time"]; cut = i + 1
    mine, theirs = rest[:cut], rest[cut:]
    load = {n: 0.0 for n, _, _ in hosts}; share = {n: [] for n, _, _ in hosts}
    per = {n: j * s for n, j, s in hosts}
    for t in theirs:                                    # longest first to the host free first
        n = min(load, key=lambda k: load[k] + cases[t]["time"] / per[k])
        share[n].append(t); load[n] += cases[t]["time"] / per[n]
    plan = {"group": a.group, "made": time.strftime("%F %T"), "main_jobs": a.main_jobs, "margin": a.margin,
            "hosts": {n: {"jobs": j, "speed": s} for n, j, s in hosts},
            "main_done": len(have), "main_taken": head, "main_rest": mine, "shares": share,
            "estimate_s": {"main": round((sum(cases[t]["time"] for t in head) + acc) / rate_main),
                           **{n: round(load[n]) for n in load}},
            "work_sha": {"baseline.json": sha(os.path.join(a.work, "baseline.json"))}}
    json.dump(plan, open(a.out, "w"), indent=1)
    print(f"PLAN {a.group}: done {len(have)}, main taken {len(head)}, main rest {len(mine)}, "
          + ", ".join(f"{n} {len(share[n])} cases" for n in share)
          + f"; estimate (baseline s / rate): " + ", ".join(f"{k} {v / 3600:.1f} h" for k, v in plan["estimate_s"].items()))


def cmd_prep(a):
    plan = json.load(open(a.plan))
    g, mine = plan["group"], set(plan["shares"][a.host])
    rows, gr, cases, have, queue = main_queue(a.work, g)
    if sha(os.path.join(a.work, "baseline.json")) != plan["work_sha"]["baseline.json"]:
        raise SystemExit("PREP REFUSED: baseline.json differs from the plan's")
    w = os.path.join(a.out, "work"); os.makedirs(w)
    shutil.copy2(os.path.join(a.work, "baseline.json"), w)
    with open(os.path.join(w, "records.jsonl"), "w") as fo:
        fo.write(json.dumps(gr) + "\n")
        for t in gr["cases"]:
            if t not in mine:
                fo.write(json.dumps({"kind": "weakcase", "group": g, "case": t, "split_other": "not " + a.host}) + "\n")
    print(f"PREP {a.host}: {len(mine)} cases to run, {len(gr['cases']) - len(mine)} marked as others'; {w}")


def cmd_stamp(a):
    print(json.dumps(stamp(a.tree, a.mutants, a.work), indent=1))


def cmd_merge(a):
    plan = json.load(open(a.plan))
    g, share = plan["group"], set(plan["shares"][a.host])
    main_p = os.path.join(a.work, "records.jsonl")
    lock = os.path.join(os.path.dirname(os.path.dirname(a.work.rstrip("/"))), "run.lock")
    if os.path.exists(lock):
        fh = open(lock, "a")
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit(f"MERGE REFUSED: the main run holds {lock}; stop it first (kill -TERM run.pid)")
    errs = []
    ts = json.load(open(a.their_stamp)); ms = stamp(a.tree, a.mutants, a.work)
    if ts != ms:
        errs.append("stamp differs: " + ", ".join(k for k in set(ts) | set(ms) if ts.get(k) != ms.get(k)))
    theirs = read_rows(a.their, True)
    main = read_rows(main_p, False)
    mrow = {r["case"]: r for r in main if r["kind"] == "weakcase" and r["group"] == g}
    take, same, seen = [], 0, set()
    for i, r in enumerate(theirs, 1):
        if r.get("kind") != "weakcase":
            if r.get("kind") == "weakgroup" and r.get("group") == g:
                continue
            errs.append(f"row {i}: kind {r.get('kind')} group {r.get('group')}, not a weakcase of {g}"); continue
        if r.get("split_other"):
            continue
        if r.get("group") != g:
            errs.append(f"row {i}: group {r.get('group')}, the plan's is {g}"); continue
        if "verdict" not in r or not isinstance(r.get("infected"), list):
            errs.append(f"row {i}: {r.get('case')} has no verdict or infected list"); continue
        c = r["case"]
        if c not in share:
            errs.append(f"row {i}: {c} is not in the share of {a.host}"); continue
        if c in seen:
            errs.append(f"row {i}: {c} twice in {a.their}"); continue
        seen.add(c)
        if c in mrow:
            m = mrow[c]
            if (m["verdict"], sorted(m["infected"])) == (r["verdict"], sorted(r["infected"])):
                same += 1; continue
            errs.append(f"row {i}: {c} also in the main records with another result "
                        f"({m['verdict']}, {len(m['infected'])} infected vs {r['verdict']}, {len(r['infected'])})"); continue
        take.append(r)
    if errs:
        print("\n".join("ERROR " + e for e in errs[:40]))
        raise SystemExit(f"MERGE REFUSED: {len(errs)} problems, nothing written")
    bak = main_p + ".bak_split_" + time.strftime("%Y%m%d_%H%M%S")
    shutil.copy2(main_p, bak)
    data = open(main_p, "rb").read()
    with open(main_p, "ab") as fo:
        if data and not data.endswith(b"\n"):     # a cut last line: drop it as Records would
            fo.truncate(data.rfind(b"\n") + 1)
        for r in take:
            fo.write((json.dumps(r) + "\n").encode())
    with open(os.path.join(a.work, f"split_hosts_{g}.tsv"), "a") as fo:
        for r in take:
            fo.write(f"{r['case']}\t{a.host}\n")
    left = share - seen
    print(f"MERGE {a.host} -> {main_p}: appended {len(take)}, same as main {same}, share left unrun {len(left)} "
          f"(the main run's resume runs them); backup {os.path.basename(bak)}")


def main_lock_free(work):
    lock = os.path.join(os.path.dirname(os.path.dirname(work.rstrip("/"))), "run.lock")
    if os.path.exists(lock):
        fh = open(lock, "a")
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit(f"MERGE REFUSED: the main run holds {lock}; stop it first (kill -TERM run.pid)")
        return fh


def cmd_merge_pool(a):
    """weak_pool.py results -> main records: one row per case; a case from two hosts must agree."""
    keep = main_lock_free(a.work)
    U = json.load(open(os.path.join(a.pool, "units.json"))); g = U["group"]
    exp = json.load(open(os.path.join(a.pool, "expected_stamp.json")))
    errs = []
    ms = stamp(a.tree, a.mutants, a.work)
    if ms != exp:
        errs.append("main stamp differs from the pool's: " + ", ".join(k for k in set(ms) | set(exp) if ms.get(k) != exp.get(k)))
    seats = sorted(glob.glob(os.path.join(a.out, "stamps", "*.json")))
    want = {"iverilog": "version 11.0", "cocotb": "2.0.1", "python": "3.10."}   # the values ADD2 sets (PREREG_mut_v4.md line 12 has Python 3.10.12; ADD2 allows 3.10.x)
    for sp_ in seats:
        d = json.load(open(sp_)); ver = d.pop("versions", {})
        if d != exp:
            errs.append(f"seat stamp {os.path.basename(sp_)} differs")
        bad = [k for k, v in want.items() if not (v in ver.get(k, "") if k == "iverilog" else ver.get(k, "").startswith(v))]
        if bad:
            errs.append(f"seat {os.path.basename(sp_)}: versions not registered {[(k, ver.get(k)) for k in bad]}")
    rp = os.path.join(a.out, "rows.jsonl")
    data = open(rp, "rb").read()
    if data and not data.endswith(b"\n"):
        raise SystemExit(f"MERGE REFUSED: {rp} ends with a cut line")
    want = {t for u in U["units"] if not u.get("dup") for t in u["cases"]}
    main = read_rows(os.path.join(a.work, "records.jsonl"), False)
    mrow = {r["case"]: r for r in main if r["kind"] == "weakcase" and r["group"] == g}
    by = {}
    for i, l in enumerate(data.decode().splitlines(), 1):
        try:
            x = json.loads(l); r = x["row"]; host = x["seat"].rsplit(":", 1)[0]
        except (json.JSONDecodeError, KeyError, TypeError):
            errs.append(f"rows.jsonl:{i} is not a pool row"); continue
        if r.get("kind") != "weakcase" or r.get("group") != g or "verdict" not in r or not isinstance(r.get("infected"), list):
            errs.append(f"rows.jsonl:{i} not a full weakcase row of {g}"); continue
        if r["case"] not in want:
            errs.append(f"rows.jsonl:{i} {r['case']} is not a case of the pool"); continue
        by.setdefault(r["case"], []).append((host, r))
    overlap = 0
    for c, lst in by.items():
        res = {(r["verdict"], tuple(sorted(r["infected"]))) for _, r in lst}
        if c in mrow:
            res.add((mrow[c]["verdict"], tuple(sorted(mrow[c]["infected"]))))
        if len(res) > 1:
            errs.append(f"{c}: results differ between {', '.join(h for h, _ in lst)}{' and the main records' if c in mrow else ''}")
        if len({h for h, _ in lst}) >= 2:
            overlap += 1
    missing = sorted(want - set(by) - set(mrow))
    if missing:
        errs.append(f"{len(missing)} cases without a row, e.g. {missing[:3]}")
    if overlap < a.min_overlap:
        errs.append(f"overlap: {overlap} cases ran on two hosts, {a.min_overlap} required")
    if errs:
        print("\n".join("ERROR " + e for e in errs[:40]))
        raise SystemExit(f"MERGE REFUSED: {len(errs)} problems, nothing written")
    take = [lst[0][1] for c, lst in sorted(by.items()) if c not in mrow]
    mp = os.path.join(a.work, "records.jsonl"); bak = mp + ".bak_pool_" + time.strftime("%Y%m%d_%H%M%S")
    shutil.copy2(mp, bak)
    with open(mp, "ab") as fo:
        d0 = open(mp, "rb").read()
        if d0 and not d0.endswith(b"\n"):
            fo.truncate(d0.rfind(b"\n") + 1)
        fo.writelines((json.dumps(r) + "\n").encode() for r in take)
    with open(os.path.join(a.work, f"split_hosts_{g}.tsv"), "w") as fo:
        for c, lst in sorted(by.items()):
            fo.write(f"{c}\t{','.join(sorted({h for h, _ in lst}))}\n")
    print(f"MERGE_POOL {g}: appended {len(take)}, overlap {overlap} cases agree, seats {len(seats)}; backup {os.path.basename(bak)}")


def cmd_merge_mut(a):
    """weak_pool.py first/cheap results -> main records: each mutant's new rows from one seat only; the overlap mutants
    (two hosts) must agree on the outcome: (final verdict, killer), or parked."""
    keep = main_lock_free(a.work)
    U = json.load(open(os.path.join(a.pool, "units.json"))); exp = json.load(open(os.path.join(a.pool, "expected_stamp.json")))
    errs = []
    ms = stamp(a.tree, a.mutants, a.work)
    if ms != exp:
        errs.append("main stamp differs from the pool's: " + ", ".join(k for k in set(ms) | set(exp) if ms.get(k) != exp.get(k)))
    want_v = {"iverilog": "version 11.0", "cocotb": "2.0.1", "python": "3.10."}
    seats = sorted(glob.glob(os.path.join(a.out, "stamps", "*.json")))
    for sp_ in seats:
        d = json.load(open(sp_)); ver = d.pop("versions", {})
        if d != exp:
            errs.append(f"seat stamp {os.path.basename(sp_)} differs")
        if [k for k, v in want_v.items() if not (v in ver.get(k, "") if k == "iverilog" else ver.get(k, "").startswith(v))]:
            errs.append(f"seat {os.path.basename(sp_)}: versions not registered {ver}")
    rp = os.path.join(a.out, "rows.jsonl"); data = open(rp, "rb").read()
    if data and not data.endswith(b"\n"):
        raise SystemExit(f"MERGE REFUSED: {rp} ends with a cut line")
    ids = {i for u in U["units"] if not u.get("dup") for i in u["cases"]}
    by = {}   # id -> seat -> rows (in order)
    for i, l in enumerate(data.decode().splitlines(), 1):
        try:
            x = json.loads(l); r = x["row"]; seat = x["seat"]
        except (json.JSONDecodeError, KeyError, TypeError):
            errs.append(f"rows.jsonl:{i} is not a pool row"); continue
        if r.get("id") not in ids or not r.get("kind"):
            errs.append(f"rows.jsonl:{i} not a row of a pool mutant"); continue
        lst = by.setdefault(r["id"], {}).setdefault(seat, [])
        if r["kind"] == "compile":   # a new attempt on this seat (each attempt compiles first): keep only the last one
            lst.clear()
        lst.append(r)
    def outcome(rs):
        f = [r for r in rs if r["kind"] == "final"]
        if f:
            return ("final", f[-1]["verdict"], f[-1].get("killer"))
        return ("parked",) if any(r["kind"] == "parked" for r in rs) else None
    overlap, take, hosts = 0, [], {}
    for i in sorted(ids):
        done = {s: outcome(rs) for s, rs in by.get(i, {}).items() if outcome(rs)}
        if not done:
            errs.append(f"{i}: no parked or final row from any seat"); continue
        if len(set(done.values())) > 1:
            errs.append(f"{i}: outcomes differ between seats {done}")
        if len({s.rsplit(':', 1)[0] for s in done}) >= 2:
            overlap += 1
        s0 = sorted(done)[0]
        take += by[i][s0]; hosts[i] = sorted(done)
    if overlap < a.min_overlap:
        errs.append(f"overlap: {overlap} mutants ran on two hosts, {a.min_overlap} required")
    if errs:
        print("\n".join("ERROR " + e for e in errs[:40]))
        raise SystemExit(f"MERGE REFUSED: {len(errs)} problems, nothing written")
    mp = os.path.join(a.work, "records.jsonl"); bak = mp + ".bak_" + U["mode"] + "_" + time.strftime("%Y%m%d_%H%M%S")
    shutil.copy2(mp, bak)
    with open(mp, "ab") as fo:
        d0 = open(mp, "rb").read()
        if d0 and not d0.endswith(b"\n"):
            fo.truncate(d0.rfind(b"\n") + 1)
        fo.writelines((json.dumps(r) + "\n").encode() for r in take)
    with open(os.path.join(a.work, f"split_hosts_{U['mode']}.tsv"), "w") as fo:
        fo.writelines(f"{i}\t{','.join(h)}\n" for i, h in sorted(hosts.items()))
    print(f"MERGE_MUT {U['mode']}: {len(hosts)} mutants, {len(take)} rows appended, overlap {overlap} agree, seats {len(seats)}; backup {os.path.basename(bak)}")


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sp = ap.add_subparsers(dest="cmd", required=True)
p = sp.add_parser("plan"); p.add_argument("--work", required=True); p.add_argument("--group", required=True)
p.add_argument("--main-jobs", type=int, required=True); p.add_argument("--margin", type=int, default=2)
p.add_argument("--host", action="append", required=True); p.add_argument("--out", required=True)
p = sp.add_parser("prep"); p.add_argument("--plan", required=True); p.add_argument("--host", required=True)
p.add_argument("--work", required=True); p.add_argument("--out", required=True)
p = sp.add_parser("stamp"); p.add_argument("--tree", required=True); p.add_argument("--mutants", required=True); p.add_argument("--work", required=True)
p = sp.add_parser("merge"); p.add_argument("--plan", required=True); p.add_argument("--host", required=True)
p.add_argument("--work", required=True); p.add_argument("--their", required=True); p.add_argument("--their-stamp", required=True)
p.add_argument("--tree", required=True); p.add_argument("--mutants", required=True)
p = sp.add_parser("merge-pool"); p.add_argument("--pool", required=True); p.add_argument("--out", required=True)
p.add_argument("--work", required=True); p.add_argument("--tree", required=True); p.add_argument("--mutants", required=True)
p.add_argument("--min-overlap", type=int, default=10)
p = sp.add_parser("merge-mut"); p.add_argument("--pool", required=True); p.add_argument("--out", required=True)
p.add_argument("--work", required=True); p.add_argument("--tree", required=True); p.add_argument("--mutants", required=True)
p.add_argument("--min-overlap", type=int, default=10)
a = ap.parse_args()
{"plan": cmd_plan, "prep": cmd_prep, "stamp": cmd_stamp, "merge": cmd_merge, "merge-pool": cmd_merge_pool, "merge-mut": cmd_merge_mut}[a.cmd](a)

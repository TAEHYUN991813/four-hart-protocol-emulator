#!/usr/bin/env python3
# r5_full 의 run 전부를 판정 1(시험 이름 집합, pass·skipped·unpicked, FAIL 0, make 0, ci_shards 판정), 2'(FWLOAD sha256 대조와 FWLOAD 0 인 run 의 낱말표), 3(블라인드 규칙)으로 판정하는 도구 (judge_r3_full.py 를 고쳐 씀; 12-24 지휘 검토 B4, M1-M3, M9, N7 반영)
"""usage: judge_r5_full.py COMMIT [TOOLS_DIR] [--preview]

COMMIT: the registered r5 commit (full id or a prefix of the one in the tables). TOOLS_DIR: tools/ of the
r5 tree (default ./tree/tools). Before judging (B4) it checks that the first line of every table says
"# commit <COMMIT>", that q/COMMIT is COMMIT, that the runs of TOOLS_DIR/ci_shards.py equal
expected_runs_r5.tsv (names and make args), and that there is at least one run; otherwise exit 2.
Reads expected_runs_r5.tsv, expected_tests_r5.tsv, q/summary_all.tsv (one row per finished run per host),
fetched/<host>/results/<run>.xml and fetched/<host>/logs/<run>.log; a run (or blind test) that ran on
two hosts is judged on every result (either one off -> BAD), as in r3.
expected: pass, skipped, unpicked (a test a COCOTB_TESTCASE run does not pick; must be skipped), HOLE
(not filled: exit 2 unless --preview). A source starting FIRST-JUDGED is judged as written and listed.
M9: a run whose results are missing or empty, or whose make status is 124 (timeout), 137 or 143 (killed),
is NO_RESULT, written apart from BAD (a failed test); rule 1 is not PASS while any remains.
Rule 2'(b) takes RULE2B_words_r5.tsv (run, word, reason): every run without a FWLOAD line needs a row,
else PENDING; a direct use of peasm in the run's modules, or the word "assembles", is a 2' FAIL.
Rule 4 (tools/sim_gap_check.py on the tree with the evidence folder, without the
"until regression_r5_8c316b21_20261225" lines) is run in the tree, not here.
Exit status: 0 only when rules 1, 2' and 3 pass (3 may be EXCLUDED); 1 otherwise; 2 refused; 3 always with --preview.
"""
import glob, hashlib, os, re, subprocess, sys
import xml.etree.ElementTree as ET
args = [a for a in sys.argv[1:] if not a.startswith("--")]
PREVIEW = "--preview" in sys.argv
if not args:
    sys.exit(__doc__)
R = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.abspath(args[1] if len(args) > 1 else R + "/tree/tools")
TREE = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import ci_shards  # noqa: E402


def rows(p):
    return [l.rstrip("\n").split("\t") for l in open(p, encoding="utf8") if l.strip() and not l.startswith("#")] if os.path.exists(p) else []


def first_commit(p):
    l = open(p, encoding="utf8").readline().split() if os.path.exists(p) else []
    return l[2] if len(l) > 2 and l[:2] == ["#", "commit"] else None


# B4: identity
refuse = []
tables = ["expected_runs_r5.tsv", "expected_tests_r5.tsv", "runtimes.tsv", "blind_decision_r5.tsv", "blind_jobs_r5.tsv", "RULE2B_words_r5.tsv"]   # Y7: the word table too
cs = {t: first_commit(f"{R}/{t}") for t in tables}
COMMIT = cs["expected_runs_r5.tsv"] or ""
if not COMMIT or not COMMIT.startswith(args[0]):
    refuse.append(f"expected_runs_r5.tsv is for {COMMIT or 'no commit'}, not {args[0]}")
refuse += [f"{t} is for {c}, not {COMMIT}" for t, c in cs.items() if c != COMMIT]
qc = open(R + "/q/COMMIT").read().strip() if os.path.exists(R + "/q/COMMIT") else None
if qc != COMMIT:
    refuse.append(f"q/COMMIT is {qc}, not {COMMIT}")
runs = rows(R + "/expected_runs_r5.tsv")
if not runs:
    refuse.append("expected_runs_r5.tsv has no run")
tr = subprocess.run(["python3", "tools/ci_shards.py", "runs"], cwd=TREE, capture_output=True, text=True).stdout
tree_runs = sorted(tuple(l.replace("make -B NODUMP=1 ", "", 1).split("\t")) for l in tr.splitlines())
if tree_runs != sorted((r[0], r[1]) for r in runs):
    refuse.append(f"the runs of {TOOLS}/ci_shards.py differ from expected_runs_r5.tsv")
want, first = {}, []
for r, t, e, *src in rows(R + "/expected_tests_r5.tsv"):
    want.setdefault(r, {})[t] = e
    if src and src[0].startswith("FIRST-JUDGED"):
        first.append(f"{r}::{t}")
holes = [f"{r}::{t}" for r in want for t, e in want[r].items() if e == "HOLE"]
if holes:
    refuse.append("HOLE in expected_tests_r5.tsv: " + ", ".join(holes))
if refuse and not PREVIEW:
    print("REFUSED", *refuse, sep="\n  ")
    sys.exit(2)
for x in refuse:
    print("PREVIEW-ONLY (would refuse):", x)

rc, hosts = {}, {}   # X2: summary_all.tsv holds only the attempt that counts (a no-result attempt is in q/noresult.txt); X4: hosts with a row
for c in rows(R + "/q/summary_all.tsv"):
    rc.setdefault(c[1], []).append(c[6] if len(c) > 6 else "?"); hosts.setdefault(c[1], set()).add(c[0])
fw = set(os.path.relpath(p, TREE) for p in glob.glob(TREE + "/firmware/**/*.pe", recursive=True) + glob.glob(TREE + "/test/fw_controls/*.pe"))


def files(run, ext, sub):   # X4: only the hosts whose attempt counts (a row in summary_all.tsv)
    return sorted(f"{R}/fetched/{h}/{sub}/{run}.{ext}" for h in hosts.get(run, ()) if os.path.exists(f"{R}/fetched/{h}/{sub}/{run}.{ext}"))


def status(tc):
    return "skipped" if tc.find("skipped") is not None else "fail" if (tc.find("failure") is not None or tc.find("error") is not None) else "pass"


def earlier_fail(run):   # N1: a failure in an earlier attempt (fetched as <run>.log.attempt.<t0> / .noresult.<t0>) blocks rule 1
    out = [os.path.relpath(x, R) for x in glob.glob(f"{R}/fetched/*/results/{run}.xml.*") if re.search(r"<failure|<error", open(x, errors="replace").read())]
    return out + [os.path.relpath(x, R) for x in glob.glob(f"{R}/fetched/*/logs/{run}.log.*") if re.search(r"cocotb\.regression +\S+ failed *$", open(x, errors="replace").read(), re.M)]


def parse(x):
    try:
        return ET.parse(x).getroot() if os.path.getsize(x) else None
    except ET.ParseError:
        return None


ok = bad = miss = nores = 0
p2, zero, pending = [], [], []
words = {r[0]: r[1] for r in rows(R + "/RULE2B_words_r5.tsv")}
for run, margs, *_ in runs:
    xs = files(run, "xml", "results")
    if run not in rc:
        miss += 1; print("MISSING", run); continue
    roots = [(x, parse(x)) for x in xs]
    failed = [v for v in rc[run] if v.startswith("FAILED_")] + ["failure in xml" for _, r in roots if r is not None and any(status(t) == "fail" for t in r.iter("testcase"))]
    failed += ["failed line in log" for lg in files(run, "log", "logs") if re.search(r"cocotb\.regression +\S+ failed *$", open(lg, errors="replace").read(), re.M)]
    failed += [f"failure in an earlier attempt {x}" for x in earlier_fail(run)]
    if failed or "124" in rc[run]:   # X3: a failed test anywhere, or a timeout, is FAIL
        bad += 1; print("BAD", run, "; ".join(failed + (["make rc 124 (timeout)"] if "124" in rc[run] else []))); continue
    if not roots or any(r is None for _, r in roots) or any(v in ("137", "143") for v in rc[run]):
        nores += 1; print("NO_RESULT", run, f"make rc {rc[run]}, results {[os.path.relpath(x, R) for x in xs] or 'none'}"); continue
    p = []
    for x, root in roots:
        got = {}
        for tc in root.iter("testcase"):
            if tc.get("name") in got:
                p.append(f"{tc.get('name')} twice")
            got[tc.get("name")] = status(tc)
        w = want.get(run, {})
        if set(got) != set(w):
            p.append(f"test names differ in {os.path.relpath(x, R)} (+{sorted(set(got) - set(w))[:3]} -{sorted(set(w) - set(got))[:3]})")
        for t, e in w.items():
            if t in got and got[t] != {"unpicked": "skipped"}.get(e, e):
                p.append(f"{t} {got[t]} expected {e}")
        if ci_shards.judge(x)[0] != "pass":
            p.append("ci_shards judge " + ci_shards.judge(x)[0])
    if any(v != "0" for v in rc[run]):
        p.append(f"make rc {rc[run]}")
    if p:
        bad += 1; print("BAD", run, "; ".join(p))
    else:
        ok += 1
    lines = []
    for lg in files(run, "log", "logs"):
        lines += re.findall(r"FWLOAD name=(.+?) sha256=([0-9a-f]{16})", open(lg, errors="replace").read())
    for m, h in lines:                              # rule 2' (a)
        if m in fw:
            if hashlib.sha256(open(TREE + "/" + m, encoding="utf8").read().encode("utf8")).hexdigest()[:16] != h:
                p2.append(f"{run}: {m} sha256 {h} differs from the tree file")
        elif m == "test text" or (m.endswith("+test text") and all(y in fw for y in m[:-len("+test text")].split("+"))):
            pass
        else:
            p2.append(f"{run}: FWLOAD name {m}")
    if not lines:                                   # rule 2' (b): the word table, and a direct peasm use as a guard (M3)
        mods = re.search(r"COCOTB_TEST_MODULES=(\S+)", margs)
        mods = mods.group(1).split(",") if mods else [run.split(".")[0]]
        src = "".join(open(f"{TREE}/test/{m}.py", encoding="utf8").read() for m in mods if os.path.exists(f"{TREE}/test/{m}.py"))
        asm = bool(re.search(r"\bpeasm\b|\bassemble\(", src))
        wd = words.get(run)
        zero.append(f"{run}: word {wd or 'MISSING'}; {'ASSEMBLES in its own module' if asm else 'no peasm in its own module (imports: see the word table)'}")
        if asm or wd == "assembles":
            p2.append(f"{run}: loads a program assembled with peasm but no FWLOAD line")
        elif not wd:
            pending.append(run)
print("FWLOAD 0 runs (2-prime b; words from RULE2B_words_r5.tsv, read from the sources with imports followed):")
for x in zero: print("  ZERO", x)
for x in p2: print("  P2", x)
if pending: print("  PENDING (no word in RULE2B_words_r5.tsv):", " ".join(pending))
for x in first: print("  FIRST-JUDGED (no registered expectation):", x)
counts = {}
for f in ("released", "died", "noresult", "stopped"):   # X3: earlier attempts, listed apart; N4: counts per run
    for l in (open(f"{R}/q/{f}.txt").read().splitlines() if os.path.exists(f"{R}/q/{f}.txt") else []):
        print(f"  {f.upper()}", l)
        n_ = l.split("\t")[1] if "\t" in l else l.split()[3]
        counts.setdefault(n_, {}).setdefault(f, 0); counts[n_][f] += 1
for n_, c in sorted(counts.items()):
    print(f"  ATTEMPTS {n_}: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))

# rule 3 (M1, M2): the decision table decides; RERUN rows need their jobs and a result on every host they ran
bj = rows(R + "/blind_jobs_r5.tsv")
dec = rows(R + "/blind_decision_r5.tsv")
exp = {c[1]: c for c in rows(os.path.dirname(R) + "/blind4_on_v4/expected.tsv")}
rerun = [c for c in dec if c[1] == "RERUN"]
b_ok = b_bad = b_miss = same = 0
r3_problem = []
if len(dec) != 6:
    r3_problem.append(f"blind_decision_r5.tsv has {len(dec)} rows, not 6")
if sum(int(c[2]) for c in rerun) != len(bj):
    r3_problem.append(f"RERUN modules hold {sum(int(c[2]) for c in rerun)} tests but blind_jobs_r5.tsv has {len(bj)}")
for n, a, *_ in bj:
    t = n[len("blind."):]; p_, _, seed, ns, _ = exp[t]
    logs = files(n, "log", "logs")
    if not logs or n not in rc:
        b_miss += 1; print("BLIND NO_RESULT", t); continue
    good = True
    for lg in logs:
        s = open(lg, errors="replace").read()
        m = re.search(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+) SKIP=(\d+)", s)
        r = re.search(r"\*\* test_%s\.%s\s+(\w+)\s+([\d.]+)" % (p_, t), s); sd = re.search(r"random module with (?:supplied seed )?(\d+)", s)
        if m and m.groups() == ("1", "1", "0", "0") and r and r[1] == "PASS" and sd and sd[1] == seed:
            if r[2] != ns: print("BLIND SIM_TIME_DIFFERS", t, os.path.relpath(lg, R), ns, r[2])
            else: same += 1
        else:
            good = False; print("BLIND BAD", t, os.path.relpath(lg, R), m and m[0], sd and sd[1])
    if earlier_fail(n): good = False; print("BLIND BAD", t, "failure in an earlier attempt", earlier_fail(n))   # N1
    if good and all(v == "0" for v in rc[n]): b_ok += 1
    else: b_bad += 1
if r3_problem:
    r3s, r3txt = "NOT_PASS", "rule 3 NOT_PASS: " + "; ".join(r3_problem)
elif not rerun:
    r3s, r3txt = "EXCLUDED", "rule 3 EXCLUDED: blind_check.py found no changed input in " + ", ".join(c[0] for c in dec)
else:
    r3s = "PASS" if b_ok == len(bj) else "NOT_PASS"
    r3txt = f"rule 3 {r3s}: {b_ok} of {len(bj)} blind tests (bad {b_bad}, no result {b_miss}, logs with the r3 sim time {same})"
r1 = "PASS" if ok == len(runs) and runs else "NOT_PASS"
r2 = "FAIL" if p2 else "PENDING" if pending else "PASS"
print(f"R5_FULL{' PREVIEW' if PREVIEW else ''} commit {COMMIT[:8]}: rule 1 {r1}: ok {ok} bad {bad} no_result {nores} missing {miss} of {len(runs)}; "
      f"rule 2-prime {r2} ({len(p2)} problems, {len(pending)} pending); {r3txt}")
sys.exit(3 if PREVIEW else 0 if r1 == "PASS" and r2 == "PASS" and r3s in ("PASS", "EXCLUDED") else 1)   # N10: a preview never ends 0

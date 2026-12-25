#!/usr/bin/env python3
# r5_full(또는 시험용 r3_full)의 results.xml·로그를 evidence 회귀 형식으로 묶는 도구 (sub3), 기대 run 이 빠지면 exit 1, 개인 문자열이 있으면 exit 3
"""usage: build_r5_evidence.py <out dir> [--src r5|r6|...|r3] [--commit <hash>] [--patterns <file>] [--dir <copy of the source folder>] [--cutoff <addendum folder>]

Builds evidence/regression_r5_8c316b21_20261225 in the layout of regression_src_8c316b21 and
regression_r3_8c316b21_20261224 (run/build_r3_evidence.py, which this follows):
  summary.tsv          one row per run of expected_runs_r5.tsv (host, make status, wall time, the
                       counts from results.xml, FWLOAD lines of the log, the expected counts, the
                       hashes of the log and results.xml, failed tests, skip reasons)
  results_xml.tar.xz, logs.tar.xz   <run>.xml and <run>.log of the row's host
  other_hosts.tar.xz   a run that ran on two PCs: the files of the PC not in the row, as
                       <host>/<run>.xml and .log (all are counted, registration: "결과를 모두 셉니다")
  attempts.tar.xz      logs and results of attempts that were put back (<run>.*.attempt.<time>)
  blind/               the rows named blind.<test> (results, logs, make_args.json keyed by that name)
  registration/, run/, verdict/   copies of the registration and stamps, the dispatcher and queue
                       records, and the judgement outputs found in the r5_full folder
  build_report.txt     counts, MISSING / NOTE lines, the privacy scan

The row of a run that ran on two PCs is the one with a failure or a make status other than 0, if
any, else the first line of q/summary_all.tsv; a NOTE names both. A run of the expected list with no
line in q/summary_all.tsv, no results.xml or no log is MISSING; the tool then exits 1 after writing
what it has. The verdict is the director's; this tool gathers and counts only.

Privacy: every file written (and every member of every .tar.xz) is searched with the patterns file
(one extended regex per line, case ignored, the file is outside the repository). Only file names and
counts are printed. Any match: exit 3 (the folder must not be committed). Local paths such as the
home folders of the PCs stay in the logs as written (as in r3).

--src r3 reads r3_full instead (its expected_runs.tsv, runs_wm; its blind/ folder is not read): the
test of this tool on real output. The out dir must not exist.
"""
import glob, hashlib, io, json, lzma, os, re, shutil, sys, tarfile, xml.etree.ElementTree as ET

GATE = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222"
PAT = GATE + "/merge_precheck_logs/privacy_patterns.txt"
a = sys.argv[1:]
out = a[0]
src = a[a.index("--src") + 1] if "--src" in a else "r5"
pat = a[a.index("--patterns") + 1] if "--patterns" in a else PAT
# the commit the runs ran on (r5: e80d7aa8; r6 and later must give --commit)
commit = a[a.index("--commit") + 1] if "--commit" in a else {"r5": "e80d7aa8"}.get(src)
if src != "r3":
    if not commit:
        sys.exit(f"BUILD_EVIDENCE refuses: --src {src} needs --commit <hash>")
    G = GATE + f"/{src}_full"
    # the r6/r6b folders keep several file names of r5 (expected_runs_r5.tsv, judge_r5_full.py, ...)
    # names tried in order: this source (r6b), its run without the letter (r6), r5
    _names = list(dict.fromkeys([src, src.rstrip("abcdefghijklmnopqrstuvwxyz"), "r6", "r5"]))
    nm = lambda pat_: next((pat_.format(x) for x in _names if os.path.exists(os.path.join(G, pat_.format(x)))), pat_.format("r5"))
    EXP = G + "/" + nm("expected_runs_{}.tsv")
    LOCAL = {"fpga-work": G + "/runs_pc"}
    TREE = "commit " + commit + " (src 8c316b21), %s"
    # PREREG_<src>_full, and for r6b also the copy of the earlier registration (PREREG_r6_full_copy.md)
    # and the copies of earlier registrations of the same regression (PREREG_r6_full_copy.md, PREREG_r6b_full_copy.md in r7_full)
    REG = tuple(dict.fromkeys(f"PREREG_{x}_full" for x in _names[:2])) + tuple(sorted(
        f for f in os.listdir(G) if f.endswith("_full_copy.md"))) + (f"SHA256SUMS_{src}_full", nm("expected_runs_{}.tsv"), nm("expected_tests_{}.tsv"),
           nm("expected_candidates_{}.tsv"), "runtimes.tsv", nm("blind_jobs_{}.tsv"), nm("blind_decision_{}.tsv"),
           nm("blind_inputs_{}.tsv"), nm("RULE2B_words_{}.tsv"))
    RUN = (nm("{}_dispatch.sh"), "hosts.conf", "slots.conf", "make_runlist.py", "blind_check.py",
           nm("judge_{}_full.py"), nm("estimate_{}_end.py"), "README.md", nm("runs_pc/{}_launch.sh"), nm("runs_pc/{}_state.sh"))
    VER = tuple(dict.fromkeys([f"VERDICT_{x}" for x in _names[:2]] + [f"judge_{x}_full" for x in _names] + ["director_count"]
                              + [f"simgap_{x}" for x in _names[:2]] + [nm("RULE2B_words_{}.tsv")]))
else:
    G = GATE + "/r3_full"
    EXP = G + "/expected_runs.tsv"
    LOCAL = {"fpga-work": G + "/runs_pc", "window-mini": G + "/runs_wm"}
    TREE = "integration tree 1eecfff2 (src 8c316b21), %s"
    REG = ("PREREG_r3_full", "SHA256SUMS_r3_full", "expected_runs.tsv", "expected_tests.tsv")
    RUN = ("r3_dispatch.sh", "r3_launch.sh", "jobs.tsv", "slots.conf")
    VER = ("VERDICT_r3", "judge_r3_full", "RULE2B_words.tsv")
if "--dir" in a:   # a copy of the r3_full / r5_full folder (the controls of this tool)
    G = a[a.index("--dir") + 1]
    EXP = os.path.join(G, os.path.basename(EXP))
    LOCAL = {h: os.path.join(G, os.path.basename(d)) for h, d in LOCAL.items()}
if os.path.exists(out):
    sys.exit(f"BUILD_R5_EVIDENCE refuses: {out} exists")
sha = lambda b: hashlib.sha256(b).hexdigest()
hostdir = lambda h: LOCAL.get(h, os.path.join(G, "fetched", h))

exp = [l.rstrip("\n").split("\t") for l in open(EXP) if l.strip() and not l.startswith("#")]
expn = {e[0] for e in exp}
have, order = {}, []
for l in open(G + "/q/summary_all.tsv"):
    if not l.strip() or l.startswith("#"):
        continue
    r = l.rstrip("\n").split("\t")
    have.setdefault(r[1], []).append(r)
    order.append(r[1])


def read_pair(host, run):
    d = hostdir(host)
    xp, lp = os.path.join(d, "results", run + ".xml"), os.path.join(d, "logs", run + ".log")
    xb = open(xp, "rb").read() if os.path.exists(xp) else None
    lb = open(lp, "rb").read() if os.path.exists(lp) else b""
    return xb, lb


def counts(xb):
    n = p = f = sk = 0; t = 0.0; failed, skips = [], []; skipped_names = []
    for tc in ET.fromstring(xb).iter("testcase"):
        n += 1; t += float(tc.get("time", 0))
        if tc.find("skipped") is not None:
            sk += 1; skipped_names.append(tc.get("name"))
            skips.append(f"{tc.get('name')}: {(tc.find('skipped').get('message') or '').strip()}")
        elif tc.find("failure") is not None or tc.find("error") is not None:
            f += 1; failed.append(tc.get("name"))
        else:
            p += 1
    return n, p, f, sk, t, failed, skips, skipped_names


# tests another run of the same split module runs (expected "unpicked" in expected_tests: COCOTB_TESTCASE picks
# some tests and cocotb writes the others as skipped); they go to the column other_part, out of tests and skip
UNPICKED = {}
_et = [x for x in (nm("expected_tests_{}.tsv") if src != "r3" else "expected_tests.tsv",) if os.path.exists(os.path.join(G, x))]
for l in (open(os.path.join(G, _et[0])) if _et else []):
    if l.strip() and not l.startswith("#"):
        c = l.rstrip("\n").split("\t")
        if len(c) > 2 and c[2] == "unpicked":
            UNPICKED.setdefault(c[0], set()).add(c[1])


head = ("module make_args host make_rc wall_s tests pass fail skip other_part test_time_s fwload_lines expected_tests "
        "expected_skip tree log_sha256 results_xml_sha256 failed_tests skip_reasons").split()
rows, xmls, logs, other, missing, notes = [], {}, {}, {}, [], []


def gather(run, args, etests, eskip, sink_x, sink_l, rows_out):
    lines = have[run]
    pick = lines[0]
    if len(lines) > 1:
        bad = [s for s in lines if s[6] != "0" or s[4] != "0"]
        pick = bad[0] if bad else lines[0]
        notes.append(f"{run}: ran on {', '.join(s[0] for s in lines)}; the row is {pick[0]}"
                     f"{' (a failure or make status not 0)' if bad else ' (the first line)'}; the other files are in other_hosts.tar.xz")
    for s in lines:
        xb, lb = read_pair(s[0], run)
        if s is not pick:
            if xb is not None:
                other[f"{s[0]}/{run}.xml"] = xb
            if lb:
                other[f"{s[0]}/{run}.log"] = lb
            continue
        if xb is None or not xb.strip():
            missing.append(f"{run}: no results.xml at {s[0]}")
            return
        if not lb:
            missing.append(f"{run}: no log at {s[0]}")
        n, p, f, sk, t, failed, skips, skipped_names = counts(xb)
        if [str(n), str(p), str(f), str(sk)] != s[2:6]:
            notes.append(f"{run}: results.xml counts {n}/{p}/{f}/{sk} differ from q/summary_all.tsv {'/'.join(s[2:6])}")
        up = UNPICKED.get(run, set())
        if up - set(skipped_names):
            missing.append(f"{run}: expected other_part (unpicked) tests not skipped in results.xml: {sorted(up - set(skipped_names))}")
        op = sum(1 for x in skipped_names if x in up)
        n, sk = n - op, sk - op
        skips = [x for x in skips if x.split(":", 1)[0] not in up]
        fw = lb.count(b"FWLOAD name=")
        rows_out.append([run, args, s[0], s[6], s[7], n, p, f, sk, op, f"{t:.0f}", fw, etests, eskip, TREE % s[0],
                         sha(lb) if lb else "", sha(xb), ",".join(failed), " | ".join(skips)])
        sink_x[run + ".xml"] = xb
        if lb:
            sink_l[run + ".log"] = lb


for e in exp:
    run, args, etests, eskip = e[0], e[1], e[2], e[3]
    if run not in have:
        missing.append(f"{run}: no line in q/summary_all.tsv")
        continue
    gather(run, args, etests, eskip, xmls, logs, rows)

# blind.<test> rows (r5): the frozen tests of the modules the blind rule reruns
bx, bl, brows, bargs = {}, {}, [], {}
if src != "r3":
    bj = [l.rstrip("\n").split("\t") for l in open(G + "/" + nm("blind_jobs_{}.tsv")) if l.strip() and not l.startswith("#")]
    for j in bj:
        bargs[j[0]] = j[1]
        if j[0] not in have:
            missing.append(f"{j[0]}: blind test without a line in q/summary_all.tsv")
            continue
        gather(j[0], j[1], "1", "0", bx, bl, brows)
for run in dict.fromkeys(order):
    if run not in expn and run not in bargs:
        notes.append(f"{run}: in q/summary_all.tsv but in no expected list; not gathered")

attempts = {}
for d in [hostdir(h) for h in set(list(LOCAL) + [os.path.basename(x) for x in glob.glob(G + "/fetched/*")])]:
    for p in glob.glob(os.path.join(d, "**", "*.attempt.*"), recursive=True):
        attempts[os.path.relpath(p, G)] = open(p, "rb").read()


def tar_xz(path, files):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for name in sorted(files):
            ti = tarfile.TarInfo(name); ti.size = len(files[name]); ti.mtime = 0; ti.mode = 0o644
            tf.addfile(ti, io.BytesIO(files[name]))
    open(path, "wb").write(lzma.compress(buf.getvalue(), preset=9))


def write_summary(path, rs):
    with open(path, "w") as fo:
        fo.write("\t".join(head) + "\n")
        for r in sorted(rs, key=lambda r: r[0]):
            fo.write("\t".join(str(x) for x in r) + "\n")


os.makedirs(out)
write_summary(os.path.join(out, "summary.tsv"), rows)
tar_xz(os.path.join(out, "results_xml.tar.xz"), xmls)
tar_xz(os.path.join(out, "logs.tar.xz"), logs)
if other:
    tar_xz(os.path.join(out, "other_hosts.tar.xz"), other)
# A run that is one part of a split module (its make args pick tests with COCOTB_TESTCASE): tools/sim_gap_check.py places a
# results file named after a run on that run only, but lists every test of the module under each part. A second copy named
# unit.<run>.xml, with that run's make arguments in the receipt, is placed by those arguments on every part of the module.
units = {f"unit.{r[0]}.xml": xmls[r[0] + ".xml"] for r in rows if "COCOTB_TESTCASE=" in r[1] and r[0] + ".xml" in xmls}
if units:
    tar_xz(os.path.join(out, "units_xml.tar.xz"), units)
    open(os.path.join(out, "unit_make_args.json"), "w").write(
        json.dumps({f"unit.{r[0]}": r[1] for r in sorted(rows) if f"unit.{r[0]}.xml" in units}, indent=1) + "\n")
if attempts:
    tar_xz(os.path.join(out, "attempts.tar.xz"), attempts)
if bargs:
    b = os.path.join(out, "blind"); os.makedirs(b)
    tar_xz(os.path.join(b, "results.tar.xz"), bx)
    tar_xz(os.path.join(b, "logs.tar.xz"), bl)
    write_summary(os.path.join(b, "blind_rows.tsv"), brows)
    open(os.path.join(b, "make_args.json"), "w").write(json.dumps(dict(sorted(bargs.items())), indent=1) + "\n")


def copy_glob(dst, names):
    os.makedirs(dst, exist_ok=True); n = 0
    for fn in sorted(os.listdir(G)):
        if any(fn == x or (fn.startswith(x) and not x.endswith((".tsv", ".py", ".sh", ".conf", ".md"))) for x in names):
            if os.path.isfile(os.path.join(G, fn)):
                shutil.copy2(os.path.join(G, fn), dst); n += 1
    return n


nreg = copy_glob(os.path.join(out, "registration"), REG)
# addenda of the registration kept in their own folders (r5: add1_wm, add2_wm, window-mini): every file, not the tests
for ad in sorted(glob.glob(os.path.join(G, "add*"))):
    if os.path.isdir(ad):
        dst = os.path.join(out, "registration", os.path.basename(ad)); os.makedirs(dst, exist_ok=True)
        for fn in sorted(os.listdir(ad)):
            if os.path.isfile(os.path.join(ad, fn)):
                shutil.copy2(os.path.join(ad, fn), dst); nreg += 1
nver = copy_glob(os.path.join(out, "verdict"), VER)
run_d = os.path.join(out, "run"); os.makedirs(run_d, exist_ok=True); nrun = 0
for fn in RUN:
    if os.path.exists(os.path.join(G, fn)):
        shutil.copy2(os.path.join(G, fn), os.path.join(run_d, os.path.basename(fn))); nrun += 1
for fn in ("summary_all.tsv", "dispatch.log", "finished.tsv", "FAIL.txt", "died.txt", "released.txt",
           "stopped.txt", "noresult.txt", "COMMIT", "jobs.tsv", "ALL_DONE"):
    if os.path.exists(os.path.join(G, "q", fn)):
        shutil.copy2(os.path.join(G, "q", fn), os.path.join(run_d, "q_" + fn)); nrun += 1
shutil.copy2(os.path.abspath(__file__), run_d)
# --cutoff <add1 folder>: runs cut off by a PC shutdown and run again (r7 ADD1). Every file of that folder but claims_first/
# (the dispatcher's markers) goes to cut_off_first_attempts/, with the queue table as the dispatcher wrote it (the tables
# of this folder come from --dir, the copy without the rows of the first attempts)
ncut, cut_rows = 0, []
if "--cutoff" in a:
    cdir = a[a.index("--cutoff") + 1]; cdst = os.path.join(out, "cut_off_first_attempts")
    for dp, dns, fs in os.walk(cdir):
        dns[:] = sorted(x for x in dns if not (dp == cdir and x == "claims_first"))
        for fn in sorted(fs):
            rel = os.path.relpath(os.path.join(dp, fn), cdir); os.makedirs(os.path.dirname(os.path.join(cdst, rel)), exist_ok=True)
            shutil.copy2(os.path.join(dp, fn), os.path.join(cdst, rel)); ncut += 1
    qa = os.path.join(os.path.dirname(os.path.abspath(cdir)), "q", "summary_all.tsv")
    shutil.copy2(qa, os.path.join(cdst, "q_summary_all_as_written.tsv")); ncut += 1
    cut_rows = [l.split("\t")[:2] for l in open(os.path.join(cdir, "first_rows_summary.tsv")) if l.strip()]
    for h, r in cut_rows:
        if r not in have:
            missing.append(f"{r}: cut off on {h}, no line of the run made again")

tot = [sum(int(r[i]) for r in rows) for i in (5, 6, 7, 8)]
btot = [sum(int(r[i]) for r in brows) for i in (5, 6, 7, 8)]
wall = sum(float(r[4] or 0) for r in rows + brows)
rep = [f"expected runs {len(exp)}; gathered {len(rows)}; missing {sum(1 for m in missing if 'blind test' not in m)}",
       f"tests {tot[0]}, pass {tot[1]}, fail {tot[2]}, skipped {tot[3]} (over the gathered runs); other_part {sum(int(r[9]) for r in rows)}"
       " (tests of a split module that another of its runs ran; not in tests or skipped)",
       f"runs with make status not 0: {sum(1 for r in rows if r[3] != '0')}; runs with a failed test: {sum(1 for r in rows if int(r[7]))}",
       f"blind: {len(bargs)} tests listed, {len(brows)} gathered, tests {btot[0]}, pass {btot[1]}, fail {btot[2]}, skipped {btot[3]}",
       f"wall time summed over the gathered rows: {wall:.0f} s ({wall / 3600:.1f} h); other_hosts files {len(other)}; attempt files {len(attempts)}",
       f"copied: registration {nreg}, verdict {nver}, run {nrun + 1}; second copies of split-module results (units_xml.tar.xz): {len(units)}"] + ([f"cut off by a PC shutdown and run again from the start: {len(cut_rows)} runs ({', '.join(sorted(r for _, r in cut_rows))}) on {', '.join(sorted({h for h, _ in cut_rows}))}; first attempts kept in cut_off_first_attempts/ ({ncut} files)"] if "--cutoff" in a else [])
rep += ["MISSING " + m for m in missing] + ["NOTE " + n_ for n_ in notes]
open(os.path.join(out, "build_report.txt"), "w").write("\n".join(rep) + "\n")

# privacy scan over everything written (names and counts only)
rx = [re.compile(l.strip(), re.I) for l in open(pat) if l.strip() and not l.startswith("#")]
hits = {}
for dp, _, fs in os.walk(out):
    for fn in fs:
        p = os.path.join(dp, fn); data = open(p, "rb").read()
        parts = {os.path.relpath(p, out): data}
        if fn.endswith(".tar.xz"):
            with tarfile.open(p) as t:
                parts.update({f"{os.path.relpath(p, out)}:{m.name}": t.extractfile(m).read() for m in t.getmembers() if m.isfile()})
        for k, v in parts.items():
            s = v.decode("utf8", "replace")
            c = sum(len(r.findall(s)) for r in rx)
            if c:
                hits[k] = c
local = 0
for k in ("logs.tar.xz",):
    with tarfile.open(os.path.join(out, k)) as t:
        local = sum(t.extractfile(m).read().count(b"/home/") for m in t.getmembers() if m.isfile())
print("\n".join(rep))
print(f"privacy: {len(rx)} patterns, {len(hits)} files with a match" + "".join(f"\n  PRIVACY {k}: {c}" for k, c in sorted(hits.items())))
print(f"local paths kept in logs.tar.xz: {local} occurrences of /home/ (as in r3)")
if hits:
    print("BUILD_R5_EVIDENCE PRIVACY_FAIL"); sys.exit(3)
print("BUILD_R5_EVIDENCE", "COMPLETE" if not missing else f"INCOMPLETE ({len(missing)} missing)")
sys.exit(1 if missing else 0)

#!/usr/bin/env python3
# 보드 묶음 폴더의 행 표 이름이 창 계획·재생표·보드 표·기대값·예측·파이프 기록·시험 목록 안의 이름과 모두 같은지 대조하는 등록 전 검사 (sub2, 12-26)
"""usage: inv5_namecheck.py <board folder> [rows file, default replay/inv5_rows.tsv] [--stage <stage dir>]
Checks, for every row of the row table, the names the runner and the judge look up (run_replay_*_y03.sh: plan/<job>.json,
the play and ref columns, <ref>_neg.json, rexp/<job>.predict; judge_board_newfw.py: run=<job>):
  own   job = i5_<id>_<test without test_> of replay/inv5_tests.tsv, firmware = <id>.pe; play = nf/boardtab/<job>.tsv whose
        '# job' line is <job>; ref = nf/rexp/<job>.json with job <job>; rexp/<job>_neg.json with job <job>_neg; plan/<job>.json
        with job <job>, play_json nf/play/<job>.json, vcd under sim/<job>/; play/<job>.json with job <job>; the same VCD
        sha256 in the play, ref and negative files; log/<job>.pipe.txt with 'REPLAY <job> SAME' and 'PIPE_DONE <job>';
        log/<job>.sim_done.txt with 'TESTS=1 PASS=1 FAIL=0' and 'ran_by_name 1'.
  ownin job = <own job>__in of an own row, same firmware, ref = that own row's ref, play = nf/boardtab/<job>.tsv, plan/<job>.json
        and play/<job>.json named <job>, rexp/<job>.predict.
  every job [a-z0-9_] and unique; every file of plan/ play/ boardtab/ rexp/ belongs to a row (no file under another name).
With --stage: the test function is an 'async def' of <stage>/<id>/test_<id>.py and <stage>/<id>/<id>.pe has the sha256 of
inv5_tests.tsv. Prints NAMECHECK PASS|FAIL <n problems> and one line per problem; exit 0 only for PASS."""
import hashlib, json, os, re, sys

a = [x for x in sys.argv[1:] if not x.startswith("--")]
D = os.path.abspath(a[0]); rows_f = os.path.join(D, a[1] if len(a) > 1 else "replay/inv5_rows.tsv")
stage = sys.argv[sys.argv.index("--stage") + 1] if "--stage" in sys.argv else None
if stage:
    a = [x for x in a if x != stage]
bad = []
def no(msg):
    bad.append(msg)
def js(p):
    try:
        return json.load(open(os.path.join(D, p)))
    except Exception as e:
        no("%s unreadable (%s)" % (p, e.__class__.__name__)); return {}
def first(p):
    try:
        return open(os.path.join(D, p)).readline().strip()
    except OSError:
        no("%s missing" % p); return ""

T = {}
for l in open(os.path.join(D, "replay/inv5_tests.tsv")):
    i, t, job, fw, sh = l.rstrip("\n").split("\t")
    T[job] = (i, t, fw, sh)
R = [l.rstrip("\n").split("\t") for l in open(rows_f) if l[0] != "#" and not l.startswith("job\t")]
seen, own, used = set(), {}, set()
for r in R:
    if len(r) != 6:
        no("row %r has %d columns, 6 wanted" % (r[:1], len(r))); continue
    job, fw, kind, play, ref, pos = r
    if job in seen:
        no("job %s twice" % job)
    seen.add(job)
    if kind == "sigrok":
        continue
    if not re.match(r"^[a-z0-9_]+$", job):
        no("job %s is not [a-z0-9_]" % job)
    base = job[:-4] if kind == "ownin" else job
    if kind == "own":
        if job not in T:
            no("own row %s is not a job of inv5_tests.tsv" % job); continue
        i, t, tfw, sh = T[job]
        if job != "i5_%s_%s" % (i, t[5:] if t.startswith("test_") else t):
            no("job %s is not i5_<id>_<test> of %s %s" % (job, i, t))
        if fw != tfw or fw != i + ".pe":
            no("job %s firmware %s, tests list %s, id %s" % (job, fw, tfw, i))
        if ref != "nf/rexp/%s.json" % job:
            no("job %s ref %s" % (job, ref))
        e, n = js("rexp/%s.json" % job), js("rexp/%s_neg.json" % job)
        if e.get("job") != job or n.get("job") != job + "_neg":
            no("job %s: rexp job %s, negative job %s" % (job, e.get("job"), n.get("job")))
        lg = os.path.join(D, "log/%s.pipe.txt" % job)
        txt = open(lg, errors="replace").read() if os.path.isfile(lg) else ""
        if not re.search(r"^REPLAY %s SAME" % job, txt, re.M) or not re.search(r"^PIPE_DONE %s " % job, txt, re.M):
            no("job %s: log/%s.pipe.txt lacks 'REPLAY %s SAME' or 'PIPE_DONE %s'" % (job, job, job, job))
        sd = os.path.join(D, "log/%s.sim_done.txt" % job)
        s = open(sd).read() if os.path.isfile(sd) else ""
        if not re.search(r"^SIM_DONE %s .*TESTS=1 PASS=1 FAIL=0 .*ran_by_name 1 " % job, s, re.M):
            no("job %s: log/%s.sim_done.txt is not one passed run of that test (%s)" % (job, job, s.strip()[:80]))
        used |= {"rexp/%s.json" % job, "rexp/%s_neg.json" % job}
        own[job] = (fw, ref, e.get("vcd_sha256"))
        if stage:
            src = os.path.join(stage, i, "test_%s.py" % i)
            if not (os.path.isfile(src) and re.search(r"^async def %s\(" % re.escape(t), open(src).read(), re.M)):
                no("job %s: no 'async def %s(' in %s" % (job, t, src))
            for kv in sh.split():
                f, h = kv.split("=")
                p = os.path.join(stage, i, f)
                if not os.path.isfile(p) or hashlib.sha256(open(p, "rb").read()).hexdigest() != h:
                    no("job %s: %s is not the firmware of the tests list" % (job, p))
    elif kind == "ownin":
        if not job.endswith("__in") or base not in own:
            no("input control %s does not follow an own row <job>__in" % job); continue
        if fw != own[base][0] or ref != own[base][1]:
            no("input control %s firmware/ref %s %s, own row %s %s" % ((job, fw, ref) + own[base][:2]))
        if not os.path.isfile(os.path.join(D, "rexp/%s.predict" % job)):
            no("input control %s: no rexp/%s.predict" % (job, job))
        used.add("rexp/%s.predict" % job)
        if os.path.isfile(os.path.join(D, "rexp/%s.phase.json" % job)):   # 12-27 inv6g: the prediction for each heartbeat phase
            used.add("rexp/%s.phase.json" % job)
            if js("rexp/%s.phase.json" % job).get("capture") != job + ".csv":
                no("input control %s: phase.json is of another capture" % job)
    else:
        no("job %s kind %s unknown" % (job, kind)); continue
    if play != "nf/boardtab/%s.tsv" % job:
        no("job %s play %s" % (job, play))
    if first("boardtab/%s.tsv" % job) != "# job %s" % job:
        no("job %s: boardtab/%s.tsv first line %r" % (job, job, first("boardtab/%s.tsv" % job)))
    p, q = js("plan/%s.json" % job), js("play/%s.json" % job)
    if p.get("job") != job or p.get("play_json") != "nf/play/%s.json" % job or "sim/%s/" % base not in str(p.get("vcd")):
        no("job %s: plan job %s play_json %s vcd %s" % (job, p.get("job"), p.get("play_json"), p.get("vcd")))
    if q.get("job") != job:
        no("job %s: play/%s.json job %s" % (job, job, q.get("job")))
    if kind == "own" and q.get("vcd_sha256") != own[job][2] or kind == "own" and js("rexp/%s_neg.json" % job).get("vcd_sha256") != own[job][2]:
        no("job %s: play, ref and negative do not come from the same VCD" % job)
    used |= {"boardtab/%s.tsv" % job, "plan/%s.json" % job, "play/%s.json" % job}
for d in ("plan", "play", "boardtab", "rexp"):
    for f in sorted(os.listdir(os.path.join(D, d))):
        if "%s/%s" % (d, f) not in used:
            no("%s/%s belongs to no row" % (d, f))
print("NAMECHECK %s %d problems, rows %d (own %d)" % ("PASS" if not bad else "FAIL", len(bad), len(R), len(own)))
for b in bad:
    print("NAME_BAD " + b)
sys.exit(0 if not bad else 1)

#!/usr/bin/env python3
# 지어낸 프로토콜 폴더들(얼린 시험·합격 기록·펌웨어)을 읽어, 해시를 대조하고 보드 재생 준비용 시험 목록(tests.tsv)과 프로토콜별 사본을 만드는 도구 (sub2, 12-26)
"""usage: inv5_stage.py <root> <stage dir> [id ...]          (no id = every <root>/<id>/ that has frozen/)

Per protocol <root>/<id>/:
  frozen/        the frozen tests: test_<id>.py and its helpers (*.py). Every file must be listed, with the same sha256, in
                 SHA256SUMS_frozen_<id> (in <root>/ or <root>/<id>/), and that list must have its .ots stamp.
  f/firmware/    <id>.pe and, if there, <id>_core1.pe (nothing else ending in .pe is taken).
  judge/         result.txt with 'INVENTED_CHECK <id> PASS', firmware.sha256 whose firmware/ lines give the same sha256
                 as the firmware taken (so the replay runs the firmware that passed).
Out: <stage>/<id>/ (the frozen *.py and the firmware), <stage>/tests.tsv (id, test, job, firmware, sha256 of the firmware
files), <stage>/left.tsv (protocols or tests not taken, with the reason), one STAGE line at the end.
A test is an 'async def' decorated with cocotb.test (any form); one with skip=True or expect_fail/expect_error is left out
with its reason. job = i5_<id>_<test without test_>; ids and jobs must be [a-z0-9_] and unique."""
import ast, hashlib, os, re, shutil, sys

root, stage = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
ids = sys.argv[3:] or sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d, "frozen")))
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
NAME = re.compile(r"^[a-z0-9_]+$")
tests, left, jobs, pend = [], [], {}, []


def cocotb_tests(path):
    """[(name, reason or '')] for the async functions decorated with cocotb.test."""
    out = []
    for n in ast.parse(open(path).read()).body:
        if not isinstance(n, ast.AsyncFunctionDef):
            continue
        for d in n.decorator_list:
            f = d.func if isinstance(d, ast.Call) else d
            if ast.unparse(f) not in ("cocotb.test", "test"):
                continue
            why = ""
            for k in (d.keywords if isinstance(d, ast.Call) else []):
                if k.arg in ("skip", "expect_fail", "expect_error") and ast.unparse(k.value) not in ("False", "()", "None"):
                    why = "decorated with %s=%s, not a plain passing test" % (k.arg, ast.unparse(k.value))
            out.append((n.name, why))
    return out


for i in ids:
    P = os.path.join(root, i); F = os.path.join(P, "frozen")
    def drop(why):
        left.append((i, "-", why))
    if not NAME.match(i):
        drop("id is not [a-z0-9_]"); continue
    sums = [s for s in (os.path.join(root, "SHA256SUMS_frozen_" + i), os.path.join(P, "SHA256SUMS_frozen_" + i)) if os.path.isfile(s)]
    if not sums:
        drop("no SHA256SUMS_frozen_%s" % i); continue
    if not os.path.isfile(sums[0] + ".ots"):
        drop("the frozen list %s has no .ots stamp" % os.path.basename(sums[0])); continue
    listed = {}
    for l in open(sums[0]):
        h, p = l.split(None, 1); p = p.strip().lstrip("*")
        if "/frozen/" in "/" + p:
            listed[os.path.basename(p)] = h
    have = sorted(os.listdir(F))
    bad = [n for n in have if listed.get(n) != sha(os.path.join(F, n))] + ["%s (listed, missing)" % n for n in listed if n not in have]
    if bad:
        drop("frozen files differ from %s: %s" % (os.path.basename(sums[0]), ", ".join(bad))); continue
    if not os.path.isfile(os.path.join(F, "test_%s.py" % i)):
        drop("no frozen/test_%s.py" % i); continue
    fwd = os.path.join(P, "f", "firmware")
    fw = [n for n in ("%s.pe" % i, "%s_core1.pe" % i) if os.path.isfile(os.path.join(fwd, n))]
    if "%s.pe" % i not in fw:
        drop("no f/firmware/%s.pe" % i); continue
    res = os.path.join(P, "judge", "result.txt")
    if not (os.path.isfile(res) and re.search(r"^INVENTED_CHECK %s PASS\b" % re.escape(i), open(res).read(), re.M)):
        if i not in os.environ.get("INV5_STAGE_PENDING", "").split(","):
            drop("judge/result.txt has no 'INVENTED_CHECK %s PASS' line" % i); continue
        # taken before its judge ended (director 12-26 19:xx): written down, and the bundle must drop it if the judge does not pass
        pend.append(i)
    judged = {}
    if os.path.isfile(os.path.join(P, "judge", "firmware.sha256")):
        for l in open(os.path.join(P, "judge", "firmware.sha256")):
            h, p = l.split(None, 1); p = p.strip()
            if p.startswith("firmware/"):
                judged[p[9:]] = h
    fsha = {n: sha(os.path.join(fwd, n)) for n in fw}
    if judged != fsha:
        drop("firmware differs from the judged one: judged %s, here %s" % (judged, fsha)); continue
    D = os.path.join(stage, i)
    shutil.rmtree(D, ignore_errors=True); os.makedirs(D)
    for n in have:
        if n.endswith(".py"):
            shutil.copy(os.path.join(F, n), D)
    for n in fw:
        shutil.copy(os.path.join(fwd, n), D)
    for t, why in cocotb_tests(os.path.join(F, "test_%s.py" % i)):
        job = "i5_%s_%s" % (i, t[5:] if t.startswith("test_") else t)
        if why:
            left.append((i, t, why)); continue
        if not NAME.match(job) or job in jobs:
            left.append((i, t, "job name %s is not [a-z0-9_] or is taken by %s" % (job, jobs.get(job)))); continue
        jobs[job] = i
        tests.append((i, t, job, "%s.pe" % i, " ".join("%s=%s" % kv for kv in sorted(fsha.items()))))
os.makedirs(stage, exist_ok=True)
open(os.path.join(stage, "tests.tsv"), "w").write("".join("\t".join(t) + "\n" for t in tests))
open(os.path.join(stage, "left.tsv"), "w").write("".join("\t".join(t) + "\n" for t in left))
if pend:
    open(os.path.join(stage, "pending_judge.txt"), "w").write("".join("%s taken before judge/result.txt had its PASS line; drop it from the bundle unless that line comes\n" % i for i in pend))
for t in left:
    print("LEFT %s %s: %s" % t)
print("STAGE protocols %d of %d, tests %d, left %d" % (len({t[0] for t in tests}), len(ids), len(tests), len(left)))

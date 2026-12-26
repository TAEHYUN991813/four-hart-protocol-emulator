#!/usr/bin/env python3
# equiv_pool.py 의 결과를 본 실행 records.jsonl 의 equiv 줄로 넣는 합치기: 덧붙임 4 도장 확인, 본 실행 정지 확인, 겹침 대조 (PREREG_mut_v4_ADD4, sub2, 12-26)
"""equiv_merge.py RUN_OUT POOL_OUT [--dry-run]

RUN_OUT   the main run's folder (run.pid, mut/work/records.jsonl, mut/survivors.txt)
POOL_OUT  the folder equiv_pool.py wrote (rows.jsonl, run.json, STATUS)

Refused (exit 2, nothing written) when: PREREG_mut_v4_ADD4.md has no .ots or differs from its
.sha256 (beside this tool's folder); the main run's run.pid is a live process; the pool has no
STATUS END line; an overlap id (in the pool and with an equiv row in the main records) has another
result in the two places; a pool row is not one of the survivors.
Written: records.jsonl.bak_equiv_<time> (a copy), then one row {"id", "kind": "equiv", "result",
"detail"} per pool id that has no equiv row in the main records yet, the pool's own result and
detail unchanged. A remote "not_proven" with detail "timeout after 900 s" stays not proven; such
timeouts are counted per seat in the summary.
When the pool's TRAP_STATE is "confirmed" (PREREG_mut_v4_ADD4 rule 3), each id whose last equiv row
in the main records is a "wasm trap" error and that the pool did not run also gets a row "not_proven",
detail "equiv_error: <its detail>", so the main run does not run it again at its end.
"""
import collections, json, os, shutil, subprocess, sys, time

RUN, POOL = sys.argv[1], sys.argv[2]; DRY = "--dry-run" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__)); C = os.path.dirname(HERE)
die = lambda m: (print("MERGE REFUSED: " + m, file=sys.stderr), sys.exit(2))
A4 = os.path.join(C, "PREREG_mut_v4_ADD4.md")
if not (os.path.isfile(A4) and os.path.isfile(A4 + ".ots")): die("PREREG_mut_v4_ADD4.md or its .ots is missing (results are merged only after the stamp)")
if subprocess.run(["sha256sum", "-c", "--quiet", "PREREG_mut_v4_ADD4.md.sha256"], cwd=C, capture_output=True).returncode:
    die("PREREG_mut_v4_ADD4.md or its tools differ from PREREG_mut_v4_ADD4.md.sha256")
pid = open(os.path.join(RUN, "run.pid")).read().strip() if os.path.exists(os.path.join(RUN, "run.pid")) else ""
if pid.isdigit() and os.path.exists("/proc/" + pid): die("the main run (pid %s) is alive: stop it first" % pid)
st = open(os.path.join(POOL, "STATUS")).read() if os.path.exists(os.path.join(POOL, "STATUS")) else ""
if not st.startswith("END "): die("the pool has not ended (STATUS: %r)" % st[:80])
surv = set(open(os.path.join(RUN, "mut", "survivors.txt")).read().split())
REC = os.path.join(RUN, "mut", "work", "records.jsonl")
main = {}
with open(REC, encoding="utf8") as fh:
    for ln in fh:
        if ln.endswith("\n") and '"equiv"' in ln:
            r = json.loads(ln)
            if r.get("kind") == "equiv": main[r["id"]] = r
pool = {}
for ln in open(os.path.join(POOL, "rows.jsonl"), encoding="utf8"):
    if ln.strip(): r = json.loads(ln); pool[r["id"]] = r
bad = sorted(i for i in pool if i not in surv)
if bad: die("pool rows that are not survivors: %s" % bad[:5])
over = sorted(i for i in pool if i in main and main[i].get("result") != "error")
diff = [(i, main[i]["result"], pool[i]["result"]) for i in over if main[i]["result"] != pool[i]["result"]]
if diff: die("overlap results differ (id, main, pool): %s" % diff)
new = [pool[i] for i in sorted(pool, key=lambda x: pool[x].get("seconds", 0)) if i not in main or main[i].get("result") == "error"]
ts = open(os.path.join(POOL, "TRAP_STATE")).read().split()[0] if os.path.exists(os.path.join(POOL, "TRAP_STATE")) else "unconfirmed"
traps = []
if ts == "confirmed":
    traps = [{"id": i, "result": "not_proven", "detail": "equiv_error: " + main[i]["detail"], "seat": "main"} for i in sorted(main)
             if main[i].get("result") == "error" and "wasm trap" in main[i].get("detail", "") and i not in pool]
new += traps
c = collections.Counter(r["result"] for r in new)
tmo = collections.Counter(r["seat"] for r in pool.values() if r["result"] == "not_proven" and r["detail"].startswith("timeout after"))
print("EQUIV_MERGE overlap %d agree; new rows %d %s; remote timeouts (not proven) per seat %s; main had %d equiv rows; trap state %s, main trap errors closed %d" % (
    len(over), len(new), dict(c), dict(tmo), len(main), ts, len(traps)))
if DRY: print("DRY RUN: nothing written"); sys.exit(0)
bak = REC + ".bak_equiv_" + time.strftime("%Y%m%d_%H%M%S"); shutil.copy2(REC, bak)
with open(REC, "a", encoding="utf8") as fh:
    for r in new: fh.write(json.dumps({"id": r["id"], "kind": "equiv", "result": r["result"], "detail": r["detail"]}) + "\n")
print("WROTE %d rows to %s (copy before: %s)" % (len(new), REC, os.path.basename(bak)))

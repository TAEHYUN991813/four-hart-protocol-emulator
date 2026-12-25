#!/usr/bin/env python3
# 지어낸 프로토콜 차례의 작업 폴더에서 결과를 모아 저장소의 heldout/invented/<id>/ 와 results.tsv, README 의 결과 표를 만드는 도구
"""usage: collect5.py <work folder> <repository> [--files] [id ...]      (default: every protocol of the record heldout/invented/draw.json;
                                                               --files: only copy the files, before the coordinator runs check.sh on them)

Per protocol it copies the specification, the frozen tests, the firmware as handed in, the notes, the review, the questions and the
planted faults, and reads from the logs of the runner: how the first run of all frozen tests ended and when, when all of them passed
for the first time (minutes after the author got the folder), what the coordinator's run said and which planted faults it noticed.
The outcome follows rules.md: pass = every frozen test passes in the coordinator's run; partial = some do; fail = none.
A protocol without a coordinator's run is listed as open. Nothing is left out."""
import datetime, glob, json, os, re, shutil, subprocess, sys
W, R = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); D = f"{R}/heldout/invented"
rec = json.load(open(D + "/draw.json")) if os.path.exists(D + "/draw.json") else {"protocols": []}
ids = [a for a in sys.argv[3:] if a != "--files"] or [p["id"] for p in rec["protocols"]]; COUNT = re.compile(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+)")
def utc(s, f): return datetime.datetime.strptime(s, f)
def last_count(t): m = COUNT.findall(t); return tuple(map(int, m[-1])) if m else None
def one(i):
    P, O = f"{W}/{i}", f"{D}/{i}"; r = dict(id=i, name="", tests=0, first="", first_min="", all_min="", judged="", faults="", words="", harts="", outcome="open")
    spec = f"{P}/frozen/spec.md" if os.path.exists(f"{P}/frozen/spec.md") else f"{P}/spec/spec.md"
    if not os.path.exists(spec): return r
    os.makedirs(O, exist_ok=True); r["name"] = open(spec, encoding="utf8").readline().lstrip("# ").strip()
    put = lambda s, d: os.path.exists(s) and (os.makedirs(os.path.dirname(f"{O}/{d}"), exist_ok=True), shutil.copy(s, f"{O}/{d}"), os.chmod(f"{O}/{d}", 0o644))
    put(spec, "spec.md"); put(f"{P}/spec/example.py", "example.py"); put(f"{P}/t/questions.md", "questions.md"); put(f"{P}/review/review.md", "review.md")
    for f in glob.glob(f"{P}/frozen/*.py"): put(f, "tests/" + os.path.basename(f))
    F = f"{P}/f"
    if not os.path.exists(F + "/START"): return r
    t0 = utc(open(F + "/START").read().strip(), "%Y-%m-%dT%H:%M:%SZ")
    for f in glob.glob(F + "/firmware/*.pe"): put(f, os.path.basename(f))
    for f in glob.glob(F + "/bugs/*.pe"): put(f, "bugs/" + os.path.basename(f))
    for n in ("notes", "problems"): put(f"{F}/notes/{n}.md", n + ".md")
    runs = []
    for f in sorted(glob.glob(f"{F}/out/*_test_{i}.log")):
        m = re.match(r"(\d{4}T\d{6})Z_(sim|slow)_test_" + i + r"\.log$", os.path.basename(f)); c = last_count(open(f, errors="replace").read()) if m else None
        if c: runs.append(((utc(f"{t0.year}{m.group(1)}", "%Y%m%dT%H%M%S") - t0).total_seconds() / 60, c))
    if runs: r["first_min"], c = round(runs[0][0]), runs[0][1]; r["tests"] = c[0]; r["first"] = f"{c[1]} of {c[0]}"; full = [t for t, c in runs if c[0] == c[1]]; r["all_min"] = round(full[0]) if full else "no"
    w, h = 0, 0
    for f in sorted(glob.glob(F + "/firmware/*.pe")):
        q = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import peasm; w, l = peasm.assemble(open(sys.argv[2]).read()); print(len(w))", R + "/tools", f], capture_output=True, text=True).stdout.split()
        w += int(q[-1]) if q else 0; s = open(f, errors="replace").read(); h += 2 if re.search(r"^(hart1|hart3):\s*\n(?!\s*halt)", s, re.M) else 1
    r["words"], r["harts"] = w, h
    j = f"{P}/judge/result.txt"
    if os.path.exists(j):
        put(j, "judge.txt"); put(f"{P}/judge/planted.txt", "planted.txt"); m = re.search(r"INVENTED_CHECK \S+ (?:PASS|FAIL) (\d+) of (\d+)", open(j).read()); c = (int(m.group(2)), int(m.group(1))) if m else (r["tests"], 0); r["tests"] = c[0]; r["judged"] = f"{c[1]} of {c[0]}"; r["outcome"] = "pass" if c[0] and c[0] == c[1] else "partial" if c[1] else "fail"
        pl = open(f"{P}/judge/planted.txt").read().split("== planted fault ")[1:] if os.path.exists(f"{P}/judge/planted.txt") else []; r["faults"] = f"{sum((last_count(x) or (0, 0, 1))[2] > 0 for x in pl)} of {len(pl)}"
    return r
rows = [one(i) for i in ids]
if "--files" in sys.argv: print("FILES", " ".join(ids)); sys.exit()
keys = list(rows[0]) if rows else []
open(D + "/results.tsv", "w", encoding="utf8").write("\t".join(keys) + "\n" + "".join("\t".join(str(r[k]) for k in keys) + "\n" for r in rows))
n = {k: sum(r["outcome"] == k for r in rows) for k in ("pass", "partial", "fail", "open")}
tab = "| Protocol | Tests | First run of all tests | All pass after | Firmware | Planted faults noticed | Outcome |\n|---|---:|---|---|---|---|---|\n" + "".join(
    f"| [{r['name'] or r['id']}]({r['id']}/spec.md) (`{r['id']}`) | {r['tests'] or ''} | " + (f"{r['first']}, after {r['first_min']} min" if r["first"] else "") + " | " + (f"{r['all_min']} min" if isinstance(r["all_min"], int) else r["all_min"]) + " | " + (f"{r['words']} words, {r['harts']} hart{'s' if r['harts'] != 1 else ''}" if r["words"] else "") + f" | {r['faults']} | {('**' + r['outcome'] + '**') if r['outcome'] != 'pass' else 'pass'}" + (f" ({r['judged']})" if r["outcome"] == "partial" else "") + " |\n" for r in rows)
p = D + "/README.md"; s = open(p, encoding="utf8").read(); a, b = "<!-- results -->\n", "<!-- /results -->\n"
if a in s: s = s[:s.index(a) + len(a)] + tab + s[s.index(b):]; open(p, "w", encoding="utf8").write(s)
print("COLLECT5", len(rows), "protocols:", ", ".join(f"{v} {k}" for k, v in n.items() if v), "" if a in s else "(no <!-- results --> marks in README.md: table only in results.tsv)")

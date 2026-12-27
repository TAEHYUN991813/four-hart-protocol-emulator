#!/usr/bin/env python3
# 빠른 지어낸 프로토콜 차례의 작업 폴더에서 결과를 모아 저장소의 heldout/invented_fast/<id>/ 와 results.tsv, README 의 결과 표를 만드는 도구 (등록된 kit/collect6.py 를 고친 사본)
"""usage: collect_fast.py <work folder> <repository> [--files] [id ...]      (default: every protocol of the record heldout/invented_fast/draw.json;
                                                               --files: only copy the files, before the coordinator runs check.sh on them)

A corrected copy of the registered kit/collect6.py, which stays as it was. The rule for the outcome is the same, and so is every
result on files that the round makes as intended. Corrected after the registration, before the results were published:
  1. a second hart is counted only when its label is followed by an instruction other than halt. The registered tool also counted
     one when a comment stood between the label and the halt (hart1:  ; idle), because the pattern could end inside the comment;
  2. the final run counts only when its line INVENTED_CHECK names the protocol itself. Another one leaves the protocol open;
  3. a table cell says "not all by the end" where the registered tool said "never all".
Added: a line under the table that names this tool.

Per protocol it copies the specification, the frozen tests, the firmware as handed in, the notes, the review, the questions and the
planted faults, and reads from the logs of the runner: how the first run of all frozen tests ended and when, when all of them passed
for the first time (minutes from the moment the author got the folder to the end of that run), what the coordinator's run said and which planted faults it noticed.
The outcome follows rules.md: pass = every frozen test passes in the coordinator's run; partial = some do; fail = none.
A protocol without a coordinator's run is listed as open. Nothing is left out."""
import datetime, glob, json, os, re, shutil, subprocess, sys
W, R = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); D = f"{R}/heldout/invented_fast"
rec = json.load(open(D + "/draw.json")) if os.path.exists(D + "/draw.json") else {"protocols": []}
ids = [a for a in sys.argv[3:] if a != "--files"] or [p["id"] for p in rec["protocols"]]; COUNT = re.compile(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+)")
# what the drawn features are in a few words; the full text of each is in features.tsv
SHAPE = {"F2": "One wire each way, no clock", "FP": "Two wires with opposite levels, no clock", "FM": "A clock, a select and a data wire each way; the chip drives the clock", "FS": "A clock, a select and a data wire each way; the partner drives the clock",
         "F4": "A clock, a frame wire and four data wires"}
CODE = {"manch": "Manchester", "bmark": "biphase mark", "bspace": "biphase space", "nrzi0": "NRZI, a zero changes", "nrzi1": "NRZI, a one changes", "plain": "plain levels", "rise": "read at the rising edge", "fall": "read at the falling edge"}
TWIST = {"scr": "a scrambled payload", "seq": "numbered frames, sent again if lost", "win": "an answer inside a time window", "beat": "signs of life in idle time", "addr": "addresses and groups",
         "perm": "the payload in another order", "rle": "equal bytes sent as a count", "time": "a time stamp in each frame", "fault": "a faulty frame on command"}
def rate(x): return {"n7": "143 ns a bit", "n11": "182 ns a bit"}.get(x) or (f"{x[1:]} ns a bit" if x[0] == "b" else f"a clock of {x[1:]} ns")
FIXED = """- **Final run**: [`check.sh`](check.sh) on the files as handed in, started by the coordinator; its output is `judge.log`.
- **Planted errors**: each author put errors into copies of the own firmware (`bugs/`) and wrote down before the run which test would notice each one.
- **Tool**: the table is made by [`collect_fast.py`](collect_fast.py), a corrected copy of the registered `kit/collect6.py`; its first lines say what was corrected.
"""
def utc(s, f): return datetime.datetime.strptime(s, f)
def last_count(t): m = COUNT.findall(t); return tuple(map(int, m[-1])) if m else None
def one(i):
    P, O = f"{W}/{i}", f"{D}/{i}"; r = dict(id=i, name="", tests=0, stopped=0, stopped_passed=0, first="", first_min="", all_min="", judged="", faults="", words="", harts="", outcome="open")
    spec = f"{P}/frozen/spec.md" if os.path.exists(f"{P}/frozen/spec.md") else f"{P}/spec/spec.md"
    if not os.path.exists(spec): return r
    os.makedirs(O, exist_ok=True); r["name"] = open(spec, encoding="utf8").readline().lstrip("# ").strip()
    put = lambda s, d: os.path.exists(s) and (os.makedirs(os.path.dirname(f"{O}/{d}"), exist_ok=True), shutil.copy(s, f"{O}/{d}"), os.chmod(f"{O}/{d}", 0o644))
    put(spec, "spec.md"); put(f"{P}/spec/example.py", "example.py"); put(f"{P}/t/questions.md", "questions.md"); put(f"{P}/review/review.md", "review.md")
    for f in glob.glob(f"{P}/frozen/*.py"): put(f, "tests/" + os.path.basename(f))
    F = f"{P}/f"
    if not os.path.exists(F + "/START"): return r
    t0 = utc(open(F + "/START").read().strip(), "%Y-%m-%dT%H:%M:%SZ")
    for f in glob.glob(F + "/firmware/*.pe") + glob.glob(F + "/firmware/*.host"): put(f, os.path.basename(f))
    for f in glob.glob(F + "/bugs/*.pe"): put(f, "bugs/" + os.path.basename(f))
    for n in ("notes", "problems"): put(f"{F}/notes/{n}.md", n + ".md")
    runs = []
    for f in sorted(glob.glob(f"{F}/out/*_test_{i}.log")):
        m = re.match(r"(\d{4}T\d{6})Z_(sim|slow)_test_" + i + r"\.log$", os.path.basename(f)); s = open(f, errors="replace").read() if m else ""; c = last_count(s)
        if not m: continue
        start = (utc(f"{t0.year}{m.group(1)}", "%Y%m%dT%H%M%S") - t0).total_seconds() / 60; end = (datetime.datetime.utcfromtimestamp(os.path.getmtime(f)) - t0).total_seconds() / 60
        if not c:
            if not runs: r["stopped"] += 1; r["stopped_passed"] += len(re.findall(r"cocotb\.regression +test_\S+ passed", s)); assert " failed" not in s, f
            continue
        took = float(re.findall(r"TESTS=\d+ PASS=\d+ FAIL=\d+ SKIP=\d+ +[\d.]+ +([\d.]+)", s)[-1]) / 60; assert -0.1 <= end - start - took <= 2, (f, start, end, took)
        if not runs: put(f, "first_run.log")
        runs.append((end, c))
    if runs: r["first_min"], c = round(runs[0][0]), runs[0][1]; r["tests"] = c[0]; r["first"] = f"{c[1]} of {c[0]}"; full = [t for t, c in runs if c[0] == c[1]]; r["all_min"] = round(full[0]) if full else "no"
    w, h = 0, 0
    for f in sorted(glob.glob(F + "/firmware/*.pe")):
        q = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import peasm; w, l = peasm.assemble(open(sys.argv[2]).read()); print(len(w))", R + "/tools", f], capture_output=True, text=True).stdout.split()
        w += int(q[-1]) if q else 0; s = re.sub(r";[^\n]*", "", open(f, errors="replace").read()); h += 2 if re.search(r"^(hart1|hart3):\s*(?!halt\b)\S", s, re.M) else 1
    r["words"], r["harts"] = w, h
    j = f"{P}/judge/result.txt"
    if os.path.exists(j) and re.search(r"INVENTED_CHECK " + re.escape(i) + r" (?:PASS|FAIL) \d+ of \d+", open(j).read()):
        put(f"{P}/judge/check.log", "judge.log"); put(j, "judge.txt"); put(f"{P}/judge/planted.txt", "planted.txt"); m = re.search(r"INVENTED_CHECK \S+ (?:PASS|FAIL) (\d+) of (\d+)", open(j).read()); c = (int(m.group(2)), int(m.group(1))) if m else (r["tests"], 0); r["tests"] = c[0]; r["judged"] = f"{c[1]} of {c[0]}"; r["outcome"] = "pass" if c[0] and c[0] == c[1] else "partial" if c[1] else "fail"
        pl = open(f"{P}/judge/planted.txt").read().split("== planted fault ")[1:] if os.path.exists(f"{P}/judge/planted.txt") else []; r["faults"] = f"{sum((last_count(x) or (0, 0, 1))[2] > 0 for x in pl)} of {len(pl)}"
        if any(last_count(x) is None for x in pl) or len(pl) < len(glob.glob(F + "/bugs/*.pe")): r["outcome"] = "open"
    return r
rows = [one(i) for i in ids]
if "--files" in sys.argv: print("FILES", " ".join(ids)); sys.exit()
keys = list(rows[0]) if rows else []
open(D + "/results.tsv", "w", encoding="utf8").write("\t".join(keys) + "\n" + "".join("\t".join(str(r[k]) for k in keys) + "\n" for r in rows))
n = {k: sum(r["outcome"] == k for r in rows) for k in ("pass", "partial", "fail", "open")}
name = lambda r: f"[`{r['id']}`]({r['id']}/spec.md)"
def drawn(i):
    f = next(p for p in rec["protocols"] if p["id"] == i); return f"{SHAPE[f['shape']]}; {rate(f['rate'])}, {CODE[f['code']]}. {TWIST[f['twists'][0]].capitalize()}; {TWIST[f['twists'][1]]}"
def first(r):
    if not r["first"]: return ""
    t = f"{r['first']}, {r['first_min']} min" + (" (*)" if r["stopped"] else ""); return t if r["all_min"] == r["first_min"] else t + (f"; all after {r['all_min']} min" if r["all_min"] != "no" else "; not all by the end")
files = lambda r: f"[{r['words']} words]({r['id']}/{r['id']}.pe), {r['harts']} hart{'s' if r['harts'] != 1 else ''}" if r["words"] else ""
final = lambda r: "open" if r["outcome"] == "open" else r["judged"] if r["outcome"] == "pass" else f"**{r['judged']}: {r['outcome']}**"
tab = "| Protocol | What the lottery drew | Firmware | First run of all tests | Final run | Planted errors noticed |\n|---|---|---|---|---|---|\n" + "".join(
    f"| {name(r)} | {drawn(r['id'])} | {files(r)} | {first(r)} | {final(r)} | {r['faults']} |\n" for r in rows)
st = [r for r in rows if r["stopped"] and r["first"]]
tab += """
- **First run**: the first run of all frozen tests that the author of the firmware let go to its end, with the minutes from the moment the author got the folder to the end of that run. The log is `first_run.log` in the folder of each protocol.
""" + (f"- **(*)** The author had stopped an earlier run by hand. Tests that had passed by then: {', '.join(str(r['stopped_passed']) + ' in ' + chr(96) + r['id'] + chr(96) for r in st)}.\n" if st else "") + FIXED
p = D + "/README.md"; s = open(p, encoding="utf8").read(); a, b = "<!-- results -->\n", "<!-- /results -->\n"
if a in s: s = s[:s.index(a) + len(a)] + tab + s[s.index(b):]; open(p, "w", encoding="utf8").write(s)
print("COLLECT", len(rows), "protocols:", ", ".join(f"{v} {k}" for k, v in n.items() if v), "" if a in s else "(no <!-- results --> marks in README.md: table only in results.tsv)")

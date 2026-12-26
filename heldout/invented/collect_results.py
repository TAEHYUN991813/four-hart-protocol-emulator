#!/usr/bin/env python3
# 지어낸 프로토콜 차례의 작업 폴더에서 결과를 모아 저장소의 heldout/invented/<id>/ 와 results.tsv, README 의 결과 표를 만드는 도구 (등록된 kit/collect5.py 를 고친 사본)
"""usage: collect_results.py <work folder> <repository> [--files] [id ...]      (default: every protocol of the record heldout/invented/draw.json;
                                                               --files: only copy the files, before the coordinator runs check.sh on them)

A corrected copy of the registered kit/collect5.py, which stays as it was. The rule for the outcome is the same. Corrected after the
registration, before the results were published:
  1. the minutes of the author's first run count to the END of the run. The registered tool took its start and so made every author faster;
  2. a second hart is also counted when an instruction stands on the line of its label (hart1:  ldi r7, 0);
  3. a protocol whose coordinator's run, or a run of a planted error, has not ended is open, not failed.
Added: runs that the author stopped before the first complete one (column stopped), the logs of the first complete run and of the
coordinator's run, and a few words on what each protocol is (from features.tsv).

Per protocol it copies the specification, the frozen tests, the firmware as handed in, the notes, the review, the questions and the
planted faults, and reads from the logs of the runner: how the first run of all frozen tests ended and when, when all of them passed
for the first time (minutes after the author got the folder), what the coordinator's run said and which planted faults it noticed.
The outcome follows rules.md: pass = every frozen test passes in the coordinator's run; partial = some do; fail = none.
A protocol without a coordinator's run is listed as open. Nothing is left out."""
import datetime, glob, json, os, re, shutil, subprocess, sys
W, R = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); D = f"{R}/heldout/invented"
rec = json.load(open(D + "/draw.json")) if os.path.exists(D + "/draw.json") else {"protocols": []}
ids = [a for a in sys.argv[3:] if a != "--files"] or [p["id"] for p in rec["protocols"]]; COUNT = re.compile(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+)")
# what the drawn features are in a few words; the full text of each is in features.tsv
SHAPE = {"W1": "One open-drain wire", "W2": "One wire each way", "CD": "A clock and one data wire for both directions", "OD": "Open-drain clock and data", "FD": "A clock, a select and a data wire each way",
         "DP": "Two wires with opposite levels", "DS": "Data and strobe, a pair each way", "N4": "A clock and four data wires", "Q1": "Four pulse wires and an acknowledge, no clock",
         "RA": "Four data wires, a request and an acknowledge", "T3": "A clock, a frame wire and a data wire each way", "CB": "Bursts of a carrier, one wire each way"}
RATE = {"b26u": "26 us a bit", "b800": "800 ns a bit", "b1u6": "1.6 us a bit", "c2u5": "400 kHz", "c1u6": "625 kHz", "c10u": "100 kHz", "h2u": "2 us a symbol or more", "h1u": "1 us a symbol or more", "k36": "36 kHz"}
TWIST = {"rle": "equal bytes sent as a count", "arb": "two senders may start together", "time": "a time stamp in each frame", "fast": "the payload at another speed", "fault": "a faulty frame on command",
         "scr": "a scrambled payload", "win": "an answer inside a time window", "addr": "addresses and groups", "urgent": "an urgent byte inside a running frame", "learn": "the speed learned from a preamble",
         "perm": "the payload in another order", "seq": "numbered frames, sent again if lost", "beat": "signs of life in idle time"}
NAMES = {"inv_w2": "Slowtail", "inv_n4": "Tessel-4", "inv_q1": "FourDrop", "inv_t3": "SlotCall", "inv_cb": "Longburst"}   # the authors gave the other seven no name
FIXED = """- **Final run**: [`check.sh`](check.sh) on the files as handed in, started by the coordinator; its output is `judge.log`. Two of these runs (`inv_w2`, `inv_ds`) were broken off without a result when their computer stopped, and were started again on another one.
- **Planted errors**: each author put errors into copies of the own firmware (`bugs/`) and wrote down before the run which test would notice each one.BESIDE_NOTE

**Passing all tests is not the same as being right in every case.** The authors looked for the limits of their own programs and wrote them into `notes.md`. In three of them a rule of the specification is broken where no frozen test looks:

- `inv_ds`, rule 5.1: if the computer leaves the last bytes of a report unread for more than about 1 ms, the next request starts before the computer has the report.
- `inv_od`, section 7.3: the text says that the chip keeps under 64 bytes beside the running frame, and the program keeps up to 255 bytes of reports.
- `inv_q1`: an acknowledge wire that is released between about 445.5 and 450 us after the start of a request is reported as a fault, though the text still allows a reply.

All twelve run in simulation, on the source of the submitted circuit. Where the authors left the working rules is in [`slips.md`](slips.md). The table is made by [`collect_results.py`](collect_results.py), a corrected copy of the registered tool; its first lines say what was corrected.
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
    for f in glob.glob(F + "/firmware/*.pe"): put(f, os.path.basename(f))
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
        w += int(q[-1]) if q else 0; s = open(f, errors="replace").read(); h += 2 if re.search(r"^(hart1|hart3):\s*(;[^\n]*\s*)*(?!halt|;)\S", s, re.M) else 1
    r["words"], r["harts"] = w, h
    j = f"{P}/judge/result.txt"
    if os.path.exists(j) and re.search(r"INVENTED_CHECK \S+ (?:PASS|FAIL) \d+ of \d+", open(j).read()):
        put(f"{P}/judge/check.log", "judge.log"); put(j, "judge.txt"); put(f"{P}/judge/planted.txt", "planted.txt"); m = re.search(r"INVENTED_CHECK \S+ (?:PASS|FAIL) (\d+) of (\d+)", open(j).read()); c = (int(m.group(2)), int(m.group(1))) if m else (r["tests"], 0); r["tests"] = c[0]; r["judged"] = f"{c[1]} of {c[0]}"; r["outcome"] = "pass" if c[0] and c[0] == c[1] else "partial" if c[1] else "fail"
        pl = open(f"{P}/judge/planted.txt").read().split("== planted fault ")[1:] if os.path.exists(f"{P}/judge/planted.txt") else []; r["faults"] = f"{sum((last_count(x) or (0, 0, 1))[2] > 0 for x in pl)} of {len(pl)}"
        if any(last_count(x) is None for x in pl) or len(pl) < len(glob.glob(F + "/bugs/*.pe")): r["outcome"] = "open"
    return r
rows = [one(i) for i in ids]
beside = [f"`{i}`" for i in ids if os.path.exists(f"{W}/{i}/judge/planted_beside")]      # their planted errors ran at the same time as the final run
FIXED = FIXED.replace("BESIDE_NOTE", f" Those of {', '.join(beside)} ran beside the final run, not after it, because its tests take hours." if beside else "")
if "--files" in sys.argv: print("FILES", " ".join(ids)); sys.exit()
keys = list(rows[0]) if rows else []
open(D + "/results.tsv", "w", encoding="utf8").write("\t".join(keys) + "\n" + "".join("\t".join(str(r[k]) for k in keys) + "\n" for r in rows))
n = {k: sum(r["outcome"] == k for r in rows) for k in ("pass", "partial", "fail", "open")}
name = lambda r: f"[{NAMES[r['id']]}]({r['id']}/spec.md) (`{r['id']}`)" if r["id"] in NAMES else f"[`{r['id']}`]({r['id']}/spec.md)"
def drawn(i):
    f = next(p for p in rec["protocols"] if p["id"] == i); return f"{SHAPE[f['shape']]}, {RATE[f['rate']]}. {TWIST[f['twists'][0]].capitalize()}; {TWIST[f['twists'][1]]}"
def first(r):
    if not r["first"]: return ""
    t = f"{r['first']}, {r['first_min']} min" + (" (*)" if r["stopped"] else ""); return t if r["all_min"] == r["first_min"] else t + (f"; all after {r['all_min']} min" if r["all_min"] != "no" else "; never all")
files = lambda r: f"[{r['words']} words]({r['id']}/{r['id']}.pe), {r['harts']} hart{'s' if r['harts'] != 1 else ''}" if r["words"] else ""
final = lambda r: "open" if r["outcome"] == "open" else r["judged"] if r["outcome"] == "pass" else f"**{r['judged']}: {r['outcome']}**"
tab = "| Protocol | What the lottery drew | Firmware | First run of all tests | Final run | Planted errors noticed |\n|---|---|---|---|---|---|\n" + "".join(
    f"| {name(r)} | {drawn(r['id'])} | {files(r)} | {first(r)} | {final(r)} | {r['faults']} |\n" for r in rows)
st = [r for r in rows if r["stopped"] and r["first"]]; assert all(r["stopped"] == 1 for r in st), st
tab += """
- **First run**: the first run of all frozen tests that the author of the firmware let go to its end, with the minutes from the moment the author got the folder to the end of that run. The log is `first_run.log` in the folder of each protocol.
""" + (f"- **(*)** The author had stopped an earlier run by hand, because the processor core was busy. Every test that had ended by then had passed: {', '.join(str(r['stopped_passed']) + ' in ' + chr(96) + r['id'] + chr(96) for r in st)}.{' In ' + chr(96) + 'inv_t3' + chr(96) + ' the program was changed between the two runs.' if any(r['id'] == 'inv_t3' for r in st) else ''}\n" if st else "") + FIXED
p = D + "/README.md"; s = open(p, encoding="utf8").read(); a, b = "<!-- results -->\n", "<!-- /results -->\n"
if a in s: s = s[:s.index(a) + len(a)] + tab + s[s.index(b):]; open(p, "w", encoding="utf8").write(s)
print("COLLECT", len(rows), "protocols:", ", ".join(f"{v} {k}" for k, v in n.items() if v), "" if a in s else "(no <!-- results --> marks in README.md: table only in results.tsv)")

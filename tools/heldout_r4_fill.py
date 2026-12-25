#!/usr/bin/env python3
# 블라인드 4 차 결과를 최종 판정 실행의 FINAL_JUDGE 줄과 결정 파일에서 읽어 record_r4.json, result_r4_<id>.md, flexibility.md 표에 같은 자리로 채우는 도구
"""Fill the record of the fourth blind round. Python 3 only.

  heldout_r4_fill.py <runs dir> <decisions.json> [--root DIR] [--write]

<runs dir>: the folders of final_judge.sh (heldout/judge_rules_blind4.md, heldout/final_run_rule_r4.md
and its addition heldout/final_run_rule_r4_add1.md), each with a RESULT.txt whose line is
  FINAL_JUDGE <id> <test|all> firmware_commit <sha> test_commit <sha> rc <n> <TESTS=.. PASS=.. FAIL=.. SKIP=..|NO_SUMMARY> log_sha256 <hex>
or a JUDGE_ERROR line. Folders whose name does not start with a pick of heldout/record_r4.json are
left out. Runs are taken in the order of the UTC stamp of the folder name. The first complete
result counts and no later run replaces it: a whole-module run with a summary, or single-test runs
that cover exactly the tests of the frozen test file (git show <test commit>:test/test_<id>.py),
each once, all of one firmware commit and one test commit. A run without a test result (JUDGE_ERROR,
NO_SUMMARY) does not count. SKIP is not a pass. Every run is listed on the pick's page.

<decisions.json>: {"<id>": {"outcome": "pass|partial|fail|not started", "outcome_first":
"<outcome by the frozen tests>", "started_utc": "", "first_pass_utc": "", "ended_utc": "",
"words": "", "controls": "", "external_judge": "", "board": "", "could_not": "", "commits": [],
"firmware": [] (optional; default firmware/<id>.pe)}}. heldout/review_r4/<id>.md, if present, is appended
to the pick's page as it is.
Fields that are not decided stay "". The outcome is the coordinator's decision under the rules;
the tool refuses `pass` unless the counted final result is a full pass of every frozen test.

Every pick gets the same rows in the same order whatever its outcome, so a pass, a partial and a
fail look alike on the page. Without --write the tool prints what it would write and changes
nothing. Exit 0 written or printed, 2 a refused decision or a bad input."""
import json, os, re, sys

OUTCOMES = ("pass", "partial", "fail", "not started")
LINE = re.compile(r"^FINAL_JUDGE (\S+) (\S+) firmware_commit (\S+) test_commit (\S+) rc (\d+) "
                  r"(?:TESTS=(\d+) PASS=(\d+) FAIL=(\d+) SKIP=(\d+)|NO_SUMMARY) log_sha256 (\S+)$")
STAMP = re.compile(r"_(\d{4}T\d{6}Z)")
FIELDS = ("started_utc", "first_pass_utc", "ended_utc", "words", "controls", "external_judge", "board", "could_not")
ROWS = [  # (label, how the value is made) for result_r4_<id>.md; the same for every pick
    ("Outcome (by the frozen tests, first count)", "outcome_first"),
    ("Outcome (after any test correction)", "outcome"),
    ("Started (UTC)", "started_utc"),
    ("First full pass (UTC, the session's own run)", "first_pass_utc"),
    ("Ended (UTC)", "ended_utc"),
    ("Time taken", "hours"),
    ("Firmware words", "words"),
    ("Final run (final_judge.sh)", "final"),
    ("Firmware commit of the final run", "firmware_commit"),
    ("Test commit of the final run", "test_commit"),
    ("Controls failing as named", "controls"),
    ("External judge", "external_judge"),
    ("Board", "board"),
    ("What the chip could not do", "could_not"),
]
BEGIN, END = "<!-- R4_TABLE_BEGIN (tools/heldout_r4_fill.py) -->", "<!-- R4_TABLE_END -->"


def die(msg):
    print("R4_FILL ERROR " + msg)
    sys.exit(2)


def read_runs(runs, picks):
    """{id: [run, ...]} in time order (the UTC stamp of the folder name). A run is a dict with
    folder, stamp, test, firmware_commit, test_commit, rc, summary (TESTS, PASS, FAIL, SKIP) or None,
    and error (the JUDGE_ERROR text, or None). Lines that are neither are an input error."""
    out = {}
    for d in sorted(os.listdir(runs)):
        f = os.path.join(runs, d, "RESULT.txt")
        if not os.path.isfile(f):
            continue
        body = open(f).read().strip()
        line = body.splitlines()[-1] if body else ""
        s = STAMP.search(d)
        pid = next((p for p in picks if d.startswith(p + "_")), None)
        if pid is None:
            continue
        if not s:
            die(f"{d}: no UTC stamp in the folder name")
        m = LINE.match(line)
        if m:
            if m.group(1) != pid:
                die(f"{d}: the line is of {m.group(1)}, the folder of {pid}")
            run = dict(folder=d, stamp=s.group(1), test=m.group(2), firmware_commit=m.group(3), test_commit=m.group(4),
                       rc=int(m.group(5)), error=None,
                       summary=None if m.group(6) is None else tuple(int(m.group(k)) for k in range(6, 10)))
        elif line.startswith("JUDGE_ERROR"):
            run = dict(folder=d, stamp=s.group(1), test="", firmware_commit="", test_commit="", rc=None,
                       summary=None, error=line)
        else:
            die(f"{f}: neither FINAL_JUDGE nor JUDGE_ERROR: {line[:120]}")
        out.setdefault(pid, []).append(run)
    for v in out.values():
        v.sort(key=lambda r: (r["stamp"], r["folder"]))
    return out


def frozen_tests(root, pid, test_commit):
    """The names of the cocotb tests of the frozen test file test/test_<id>.py at the test commit."""
    import ast, subprocess
    try:
        src = subprocess.run(["git", "-C", root, "show", f"{test_commit}:test/test_{pid}.py"], capture_output=True,
                             text=True, check=True).stdout
    except subprocess.CalledProcessError:
        return None
    names = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
            for dec in node.decorator_list:
                f = dec.func if isinstance(dec, ast.Call) else dec
                if isinstance(f, ast.Attribute) and f.attr == "test" and getattr(f.value, "id", "") == "cocotb":
                    names.append(node.name)
    return names


def final_of(root, pid, runs):
    """RULE_final_run_r4.md and its ADD1: (text, (firmware, test commit), ok, listing). The first
    complete result counts and no later run replaces it; a run without a test result (NO_SUMMARY,
    JUDGE_ERROR) does not count; single-test runs count only as the exact set of the frozen tests,
    each once, of one firmware commit and one test commit; SKIP is not a pass."""
    listing, result = [], None
    groups = {}                       # (firmware, test commit) -> {test: run}, single-test runs in order
    for r in runs:
        why = None
        if result is not None:
            why = "after the counted result (ADD1 1)"
        elif r["error"]:
            why = "no test result: " + r["error"]
        elif r["summary"] is None:
            why = f"no test result: NO_SUMMARY, rc {r['rc']}"
        elif r["test"] == "all":
            names = frozen_tests(root, pid, r["test_commit"])
            if names is None:
                why = f"test commit {r['test_commit'][:8]} has no test/test_{pid}.py here"
            else:
                result = dict(runs=[r], names=names, kind="module")
        else:
            key = (r["firmware_commit"], r["test_commit"])
            g = groups.setdefault(key, {})
            if r["test"] in g:
                why = f"{r['test']} again; the first run of it counts (ADD1 1, 4)"
            else:
                g[r["test"]] = r
                names = frozen_tests(root, pid, r["test_commit"])
                if names is not None and set(g) == set(names) and len(g) == len(names):
                    result = dict(runs=list(g.values()), names=names, kind="tests")
        listing.append((r, why))
    lines = []
    for r, why in listing:
        counted = result is not None and r in result["runs"]
        what = r["error"] or (f"{r['test']} firmware {r['firmware_commit'][:8]} tests {r['test_commit'][:8]} rc {r['rc']} "
                               + ("NO_SUMMARY" if r["summary"] is None else "TESTS={} PASS={} FAIL={} SKIP={}".format(*r["summary"])))
        state = "counted" if counted else ("not counted: " + why if why else "not counted: part of no complete set")
        lines.append(f"{r['folder']}: {what}; {state}")
    if result is None:
        mixed = len({k for k, g in groups.items() if g}) > 1
        text = "no final result" + (" (single-test runs of more than one commit, ADD1 5)" if mixed else "") if runs else ""
        return text, ("", ""), False, lines
    tot = [0, 0, 0, 0]
    for r in result["runs"]:
        tot = [a + b for a, b in zip(tot, r["summary"])]
    n = len(result["names"])
    ok = (tot[0] == n and tot[1] == n and tot[2] == 0 and tot[3] == 0 and all(r["rc"] == 0 for r in result["runs"]))
    r0 = result["runs"][0]
    text = (f"TESTS={tot[0]} PASS={tot[1]} FAIL={tot[2]} SKIP={tot[3]} of the {n} frozen tests, "
            f"{'one module run' if result['kind'] == 'module' else str(len(result['runs'])) + ' single-test runs'}")
    return text, (r0["firmware_commit"][:8], r0["test_commit"][:8]), ok, lines


def hours(d):
    from datetime import datetime
    try:
        a = datetime.strptime(d["started_utc"], "%Y-%m-%dT%H:%M:%SZ")
        b = datetime.strptime(d["ended_utc"], "%Y-%m-%dT%H:%M:%SZ")
    except (KeyError, ValueError):
        return ""
    m = int((b - a).total_seconds() // 60)
    return f"{m // 60} h {m % 60:02d} min"


def main():
    a = sys.argv[1:]
    write = "--write" in a
    root = a[a.index("--root") + 1] if "--root" in a else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    args = [x for i, x in enumerate(a) if x not in ("--write", "--root") and (i == 0 or a[i - 1] != "--root")]
    if len(args) != 2:
        print(__doc__)
        sys.exit(2)
    runs, dec_file = args
    rec_path = os.path.join(root, "heldout", "record_r4.json")
    rec = json.load(open(rec_path))
    picks = rec["picks"]
    dec = json.load(open(dec_file))
    for pid in dec:
        if pid not in picks:
            die(f"decision for {pid}, which is not a pick")
    found = read_runs(runs, picks)
    pages, table = {}, []
    for pid in picks:
        d = {k: "" for k in FIELDS}
        d.update(outcome="not started", outcome_first="not started", commits=[])
        d.update(dec.get(pid, {}))
        for k in ("outcome", "outcome_first"):
            if d[k] not in OUTCOMES:
                die(f"{pid}: {k} '{d[k]}' is not one of {OUTCOMES}")
        text, (fw, tc), ok, listing = final_of(root, pid, found.get(pid, []))
        if d["outcome"] == "pass" and not ok:
            die(f"{pid}: outcome pass refused, the final run is not a full pass ({text})")
        d.update(final=text, firmware_commit=fw, test_commit=tc, hours=hours(d))
        rows = "\n".join(f"| {label} | {d[key] or ''} |" for label, key in ROWS)
        pages[pid] = (f"# Result, blind round 4, pick {picks.index(pid) + 1}: {pid}\n\n"
                      "Filled by `tools/heldout_r4_fill.py` from the final runs of `final_judge.sh` and the "
                      "coordinator's decisions; see `heldout/judge_rules_blind4.md`, `heldout/final_run_rule_r4.md`, "
                      "`heldout/final_run_rule_r4_add1.md` and the section of `docs/flexibility.md`.\n\n"
                      "This page is the coordinator's record. The firmware session's own documents (preregistration, "
                      f"result, failures, the model review) are in [heldout/r4/{pid}/](r4/{pid}/), unchanged from the "
                      "pick's official commit. Which test caught each planted bug, the frozen one named for it or a "
                      "test of the session, is in [heldout/planted_bugs_r4.md](planted_bugs_r4.md).\n\n"
                      "Ended is the time of the session's result document, 1 to 3 minutes after the end of its last "
                      "run; rule 4 says \"to the last run\", and the same reading is used for all six picks.\n\n"
                      "| Item | Value |\n|---|---|\n" + rows + "\n\n## Final runs (every run, also those that did not count)\n\n"
                      + ("\n".join("- " + l for l in listing) if listing else "none yet") + "\n")
        rv = os.path.join(root, "heldout", "review_r4", f"{pid}.md")
        if os.path.exists(rv):
            pages[pid] += "\n" + open(rv, encoding="utf8").read().rstrip("\n") + "\n"
        res = next(r for r in rec["results"] if r["id"] == pid)
        res.update(outcome=d["outcome"], started_utc=d["started_utc"], first_pass_utc=d["first_pass_utc"],
                   hours=d["hours"], words=d["words"], tests=d["final"], controls=d["controls"],
                   board=d["board"], commits=d.get("commits") or [])
        res["firmware"] = (d.get("firmware") or [f"firmware/{pid}.pe"]) if d["outcome"] != "not started" else []
        table.append(f"| {pid} | {d['started_utc'][11:16]} | {d['first_pass_utc'][11:16]} | {d['hours']} | "
                     f"{d['words']} | {d['final'] if d['outcome'] != 'not started' else ''} | {d['controls']} | "
                     f"{d['external_judge']} | {d['board']} | {d['outcome_first']} | {d['outcome']} |")
    head = ("| Pick | Started | First full pass | Time taken | Firmware words | Final run | Controls failing as named "
            "| External judge | Board | Outcome by the frozen tests | Outcome |\n|" + "---|" * 11)
    block = BEGIN + "\n" + head + "\n" + "\n".join(table) + "\n" + END
    flex = os.path.join(root, "docs", "flexibility.md")
    text = open(flex, encoding="utf8").read()
    if text.count(BEGIN) != 1 or text.count(END) != 1:
        die(f"{flex}: the markers of the table are not there exactly once")
    new_flex = text[:text.index(BEGIN)] + block + text[text.index(END) + len(END):]
    if not write:
        print(block)
        for pid in picks:
            print(f"R4_FILL {pid}: {pages[pid].count(chr(10))} lines")
        print("R4_FILL DRY (nothing written)")
        return
    for pid, page in pages.items():
        open(os.path.join(root, "heldout", f"result_r4_{pid}.md"), "w", encoding="utf8").write(page)
    open(rec_path, "w").write(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
    open(flex, "w", encoding="utf8").write(new_flex)
    print(f"R4_FILL WRITTEN {len(pages)} pages, record_r4.json, the table of docs/flexibility.md")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# held-out pick 의 8 작업시간 시간 상자를 한 번에 하나씩 열고 닫으며 시작, 끝, 8 h 시점 HEAD 를 해시 사슬 append-only 기록으로 남기는 도구
"""Time boxes of the held-out picks (docs/flexibility.md, section 4), one at a time.

    timebox.py start PICK         open the box of PICK; refused while another box is open
    timebox.py end PICK           close it; records HEAD
    timebox.py at8h PICK          after start + 8 h: records the HEAD of that moment, the last
                                  first-parent commit with a committer time at or before it
    timebox.py check              checks the whole log; prints each box and its outcome HEAD

Rules (the author's decision of 2026-11-23): one pick at a time, in order; the box of a pick
is 8 hours of wall time from its start; the outcome of a pick is fixed by the HEAD at its end
when the end comes within 8 hours, and otherwise by the HEAD at start + 8 h (work after it is
recorded but does not change the outcome).

The log, heldout/boxlog.tsv by default, has one line per event:
    seq  event  pick  utc  head  prev
`prev` is the SHA-256 of the previous line (of the header line for the first event), so a
changed, removed or reordered line breaks the chain. `check` also compares the log with its
committed version (git show HEAD:<log>): the committed lines must be the first lines of the
file. Python 3 and git, no other package.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys

HEADER = "seq\tevent\tpick\tutc\thead\tprev"
BOX = dt.timedelta(hours=8)
FMT = "%Y-%m-%dT%H:%M:%SZ"


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


def utc(s):
    return dt.datetime.strptime(s, FMT).replace(tzinfo=dt.timezone.utc)


def now(a):
    return utc(a.now) if a.now else dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def sha(line):
    return hashlib.sha256(line.encode()).hexdigest()


def read_log(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return f.read().splitlines()


def parse(lines, problems):
    """Events of the log; every broken rule goes into problems."""
    if not lines:
        return []
    if lines[0] != HEADER:
        problems.append("first line is not the header")
        return []
    ev, prev = [], sha(lines[0])
    for n, line in enumerate(lines[1:], 1):
        cols = line.split("\t")
        if len(cols) != 6:
            problems.append(f"line {n + 1}: {len(cols)} columns, 6 required")
            prev = sha(line)
            continue
        seq, event, pick, t, head, p = cols
        if p != prev:
            problems.append(f"line {n + 1}: prev does not match the line before (changed, removed or reordered)")
        if seq != str(n):
            problems.append(f"line {n + 1}: seq {seq}, expected {n}")
        if event not in ("start", "end", "at8h"):
            problems.append(f"line {n + 1}: event {event!r}")
        try:
            tt = utc(t)
        except ValueError:
            problems.append(f"line {n + 1}: time {t!r} is not YYYY-MM-DDTHH:MM:SSZ")
            tt = None
        ev.append(dict(seq=n, event=event, pick=pick, utc=tt, head=head))
        prev = sha(line)
    return ev


def boxes(ev, problems):
    """Boxes in order, from the events; checks one open box at a time and the time order."""
    out, cur, last_t = [], None, None
    for e in ev:
        if e["utc"] is not None and last_t is not None and e["utc"] < last_t:
            problems.append(f"event {e['seq']}: time {e['utc']:{FMT}} before the event before it")
        last_t = e["utc"] or last_t
        if e["event"] == "start":
            if cur is not None:
                problems.append(f"event {e['seq']}: start of {e['pick']} while {cur['pick']} is open")
                continue
            if any(b["pick"] == e["pick"] for b in out):
                problems.append(f"event {e['seq']}: {e['pick']} has a box already")
            cur = dict(pick=e["pick"], start=e, end=None, at8h=None)
            out.append(cur)
        elif cur is None or cur["pick"] != e["pick"]:
            problems.append(f"event {e['seq']}: {e['event']} of {e['pick']} without its open box")
        elif e["event"] == "at8h":
            if cur["at8h"] is not None:
                problems.append(f"event {e['seq']}: second at8h of {e['pick']}")
            elif e["utc"] and e["utc"] < cur["start"]["utc"] + BOX:
                problems.append(f"event {e['seq']}: at8h before start + 8 h")
            cur["at8h"] = e
        else:
            cur["end"] = e
            cur = None
    return out


def outcome_head(b):
    """The HEAD that fixes the outcome: the end within 8 h, else the HEAD at start + 8 h."""
    if b["end"] and b["end"]["utc"] and b["start"]["utc"] and b["end"]["utc"] <= b["start"]["utc"] + BOX:
        return b["end"]["head"], "end within 8 h"
    if b["at8h"]:
        return b["at8h"]["head"], "HEAD at start + 8 h"
    return None, "open, no at8h yet" if not b["end"] else "ended after 8 h, at8h missing"


def head_at(repo, t):
    """Last first-parent commit of HEAD with a committer time at or before t."""
    rc, out = git(repo, "log", "--first-parent", "--format=%H %ct", "HEAD")
    if rc:
        sys.exit("git log failed")
    for line in out.splitlines():
        h, ct = line.split()
        if int(ct) <= t.timestamp():
            return h
    sys.exit(f"no commit at or before {t:{FMT}}")


def append(a, event, pick, head):
    lines = read_log(a.log)
    problems = []
    ev = parse(lines, problems)
    bx = boxes(ev, problems)
    if problems:
        sys.exit("log is broken, nothing written:\n  " + "\n  ".join(problems))
    t = now(a)
    open_box = bx[-1] if bx and bx[-1]["end"] is None else None
    if event == "start":
        if open_box:
            sys.exit(f"refused: the box of {open_box['pick']} is open; one pick at a time")
        if any(b["pick"] == pick for b in bx):
            sys.exit(f"refused: {pick} has a box already")
    else:
        if not open_box or open_box["pick"] != pick:
            sys.exit(f"refused: no open box of {pick}")
        if event == "at8h":
            limit = open_box["start"]["utc"] + BOX
            if t < limit:
                sys.exit(f"refused: start + 8 h is {limit:{FMT}}, not reached")
            if open_box["at8h"]:
                sys.exit(f"refused: at8h of {pick} is recorded")
            head, t = head_at(a.repo, limit), limit
    new_file = not lines
    if new_file:
        lines = [HEADER]
    line = "\t".join([str(len(lines)), event, pick, t.strftime(FMT), head, sha(lines[-1])])
    with open(a.log, "a", encoding="utf-8") as f:
        if new_file:
            f.write(HEADER + "\n")
        f.write(line + "\n")
    print(line)


def cmd_check(a):
    lines = read_log(a.log)
    problems = []
    rel = os.path.relpath(os.path.abspath(a.log), os.path.abspath(a.repo))
    rc, committed = git(a.repo, "show", f"HEAD:{rel}")
    if rc == 0 and committed:
        cl = committed.splitlines()
        if lines[:len(cl)] != cl:
            problems.append("the committed lines are not the first lines of the file (history rewritten)")
    ev = parse(lines, problems)
    bx = boxes(ev, problems)
    for b in bx:
        h, why = outcome_head(b)
        s = b["start"]["utc"]
        e = b["end"]["utc"] if b["end"] else None
        hours = f"{(e - s).total_seconds() / 3600:.2f} h" if e and s else "open"
        print(f"{b['pick']}: start {s:{FMT}}, end {e.strftime(FMT) if e else '-'} ({hours}), "
              f"outcome HEAD {h or '-'} ({why})")
    if a.json:
        json.dump([dict(pick=b["pick"], outcome_head=outcome_head(b)[0], basis=outcome_head(b)[1])
                   for b in bx], sys.stdout, indent=1)
        print()
    for p in problems:
        print("FAIL:", p)
    print("TIMEBOX", "FAIL" if problems else "PASS", f"({len(bx)} boxes, {len(ev)} events)")
    raise SystemExit(1 if problems else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--log", default="heldout/boxlog.tsv")
    ap.add_argument("--repo", default=".")
    ap.add_argument("--now", help="UTC time to use instead of the clock (for tests)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("start", "end", "at8h"):
        sub.add_parser(c).add_argument("pick")
    sub.add_parser("check").add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.cmd == "check":
        cmd_check(a)
    rc, head = git(a.repo, "rev-parse", "HEAD")
    if rc:
        sys.exit("not a git repository")
    append(a, a.cmd, a.pick, head)


if __name__ == "__main__":
    main()

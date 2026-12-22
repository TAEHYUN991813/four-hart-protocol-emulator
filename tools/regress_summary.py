#!/usr/bin/env python3
# 회귀 실행 폴더(progress.log, results/, logs/)에서 모듈별 summary.tsv 와 evidence 사본을 만드는 도구
"""Make evidence/regression_<name>/ from a regression run folder.

A run folder holds jobs.txt (name, make arguments), start.txt (HH:MM:SS), commit.txt (the
tree's HEAD at the start, then "src tree <hash>"), progress.log (one line per job:
"END <name> tests= fail= skip= rc= wall=<s>s <HH:MM:SS>"), logs/<name>.log and
results/<name>.xml. Each job copied the worktree's test/ when it started and linked the
rest (src, host, firmware ...), so a commit made during the run reaches the jobs that
started after it. summary.tsv records that per job:

  start, end            wall clock of the job (end minus wall)
  tree_at_start         the newest commit of the worktree at the job's start
  changed_during_run    commits after the run's start commit, up to tree_at_start, that touch
                        what the job reads: test/<module>.py, the shared bench files of test/,
                        firmware/, src/, macro/, and host/ for a module that imports pehost
  skip_reasons          the skip messages of results/<name>.xml

usage: regress_summary.py RUN_FOLDER WORKTREE DATE OUT_FOLDER [--fixed-tree]
  DATE          the run's day (YYYY-MM-DD; the progress.log times carry no date)
  --fixed-tree  every job ran on one copy of the start commit (git archive), so no job took
                a later commit: tree_at_start is that commit and changed_during_run is empty
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

BENCH = ["test/test.py", "test/tb.v", "test/tb2.v", "test/Makefile", "test/late_check.py",
         "test/host_cocotb.py", "test/edge_log.v"]


def git(tree, *args):
    return subprocess.run(["git", "-C", tree] + list(args), capture_output=True, text=True,
                          check=True).stdout.strip()


def skip_condition(mod_file, test):
    """The skip= expression of the cocotb.test decorator above test (cocotb writes no
    message for a test skipped by its decorator)."""
    if not os.path.exists(mod_file):
        return ""
    lines = open(mod_file, errors="replace").read().split("\n")
    for i, line in enumerate(lines):
        if re.match(rf"\s*async def {re.escape(test)}\b", line):
            for back in lines[max(0, i - 4):i][::-1]:
                m = re.search(r"skip=([^,)]+)", back)
                if m:
                    return "decorator skip=" + m.group(1).strip()
    return ""


def sha256(path):
    if not os.path.exists(path):
        return ""
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    run, tree, day, out = sys.argv[1:5]
    fixed = "--fixed-tree" in sys.argv[5:]
    start_commit = open(os.path.join(run, "commit.txt")).read().split()[0]
    run_start = datetime.fromisoformat(f"{day}T{open(os.path.join(run, 'start.txt')).read().strip()}")
    # commits of the worktree after the run's start commit, with their commit times
    log = "" if fixed else git(tree, "log", "--reverse", "--format=%h %cI", f"{start_commit}..HEAD")
    later = []
    for line in log.splitlines():
        h, t = line.split()
        later.append((h, datetime.fromisoformat(t).replace(tzinfo=None)))
    rows = []
    for line in open(os.path.join(run, "progress.log")):
        m = re.match(r"END (\S+) tests=(\d+) fail=(\d+) skip=(\d+) rc=(\d+) wall=(\d+)s (\d\d:\d\d:\d\d)", line)
        if not m:
            continue
        name, tests, fail, skip, rc, wall, end_s = m.groups()
        end = datetime.fromisoformat(f"{day}T{end_s}")
        if end < run_start:
            end += timedelta(days=1)
        start = end - timedelta(seconds=int(wall))
        at_start = start_commit
        for h, t in later:
            if t <= start:
                at_start = h
        module = name.split(".")[0]
        paths = [f"test/{module}.py"] + BENCH + ["firmware", "src", "macro"]
        mod_file = os.path.join(tree, "test", f"{module}.py")
        if os.path.exists(mod_file) and "pehost" in open(mod_file, errors="replace").read():
            paths.append("host")
        changed = ""
        if at_start != start_commit:
            changed = " ".join(git(tree, "log", "--reverse", "--format=%h", f"{start_commit}..{at_start}",
                                   "--", *paths).split())
        xml = os.path.join(run, "results", f"{name}.xml")
        reasons, failed, ttime = [], [], 0.0
        if os.path.exists(xml):
            for tc in ET.parse(xml).getroot().iter("testcase"):
                ttime += float(tc.get("time", "0") or 0)
                sk = tc.find("skipped")
                if sk is not None:
                    why = (sk.get("message") or sk.text or "").strip() or skip_condition(mod_file, tc.get("name"))
                    reasons.append(f"{tc.get('name')}: {why[:120]}")
                if tc.find("failure") is not None or tc.find("error") is not None:
                    failed.append(tc.get("name"))
        n, f_, s_ = int(tests), int(fail), int(skip)
        rows.append([name, n, n - f_ - s_, f_, s_, int(rc), int(wall), round(ttime),
                     start.isoformat(timespec="seconds"), end.isoformat(timespec="seconds"),
                     at_start, changed, sha256(os.path.join(run, "logs", f"{name}.log")), sha256(xml),
                     ",".join(failed), " | ".join(reasons)])
    rows.sort(key=lambda r: r[0])
    os.makedirs(os.path.join(out, "run"), exist_ok=True)
    with open(os.path.join(out, "summary.tsv"), "w") as f:
        f.write("\t".join(["module", "tests", "pass", "fail", "skip", "make_rc", "wall_s", "test_time_s",
                           "start", "end", "tree_at_start", "changed_during_run", "log_sha256",
                           "results_xml_sha256", "failed_tests", "skip_reasons"]) + "\n")
        for r in rows:
            f.write("\t".join(str(x) for x in r) + "\n")
    for k in ("commit.txt", "jobs.txt", "start.txt", "progress.log", "notes.txt"):
        if os.path.exists(os.path.join(run, k)):
            shutil.copy(os.path.join(run, k), os.path.join(out, "run", k))
    # members at the archive's root, as tools/evidence_check.py reads them (<module>.log, .xml)
    for sub, tar in (("logs", "logs.tar.xz"), ("results", "results_xml.tar.xz")):
        with tarfile.open(os.path.join(out, tar), "w:xz") as t:
            for fn in sorted(os.listdir(os.path.join(run, sub))):
                t.add(os.path.join(run, sub, fn), arcname=fn)
    tot = [sum(r[i] for r in rows) for i in (1, 2, 3, 4)]
    print(f"{len(rows)} runs, {tot[0]} tests, {tot[1]} pass, {tot[2]} fail, {tot[3]} skip; "
          f"{sum(1 for r in rows if r[11])} runs read a file changed during the run")


if __name__ == "__main__":
    main()

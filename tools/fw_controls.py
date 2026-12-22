#!/usr/bin/env python3
# 펌웨어(또는 시험 모델) 사본에 버그를 하나씩 심고 지정한 cocotb 시험이 FAIL 하는지 세는 대조군 실행기
"""Planted-bug controls for firmware, run in private copies of the tree.

    fw_controls.py CONFIG.json [CONFIG.json ...] [--jobs N] [--log DIR] [--apply-only]

A config (test/fw_controls/*.json) names one cocotb module and its controls:

    {"module": "test_sht1x",
     "controls": [{"name": "sck_12_ticks", "file": "firmware/sht1x.pe",
                   "old": ".equ H, 13 ", "new": ".equ H, 12 ",
                   "tests": ["test_sht1x_measure"]}]}

Per control: a private copy of the tree (src/, firmware/ and the tracked files of test/
copied; macro/, tools/, spec/, host/ linked) in which `old` is replaced by `new` in `file`;
`old` must occur exactly once, or the control is NOT APPLIED. The module then runs in the
copy's test/ with COCOTB_TESTCASE set to the named tests. The control is caught when
every named test ran and at least one of them failed.

Per config, one clean copy (nothing replaced) runs the union of the named tests; every one
of them must pass, or no control of that config counts as caught: a test that fails without
a planted bug says nothing about the bug.

The original tree is never written. Runs go in parallel (--jobs, default 4); each run's make
log and results.xml are kept in the log folder (--log, default a new temporary folder), with
summary.txt, one line per run. --apply-only checks that every `old` applies, without
simulating. Exit status 0 only if the clean runs pass and every control is caught.
"""
import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ci_shards  # noqa: E402  (the make arguments of a module with a test bench of its own)

COPY = ("src", "firmware")
LINK = ("macro", "tools", "spec", "host")
TIMEOUT_S = 7200


def tree_copy(dst):
    for d in COPY:
        shutil.copytree(os.path.join(ROOT, d), os.path.join(dst, d),
                        ignore=shutil.ignore_patterns("__pycache__"))
    for d in LINK:
        os.symlink(os.path.join(ROOT, d), os.path.join(dst, d))
    tracked = subprocess.run(["git", "ls-files", "-z", "test"], cwd=ROOT, capture_output=True,
                             check=True).stdout.decode().split("\0")
    for rel in filter(None, tracked):
        os.makedirs(os.path.dirname(os.path.join(dst, rel)), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, rel), os.path.join(dst, rel))


def make_args(module):
    runs = ci_shards.runs(module)
    if len(runs) != 1:
        sys.exit(f"{module}: {len(runs)} runs in tools/ci_shards.py RUNS; one is needed")
    args = runs[0][1]
    return args if "COCOTB_TEST_MODULES=" in args else f"{args} COCOTB_TEST_MODULES={module}"


def results(xml, tests):
    """(ran, failed) among the named tests in a results.xml."""
    ran, failed = set(), set()
    if not os.path.exists(xml):
        return ran, failed
    for tc in ET.parse(xml).getroot().iter("testcase"):
        name = tc.get("name")
        if name not in tests or tc.find("skipped") is not None:
            continue
        ran.add(name)
        if tc.find("failure") is not None or tc.find("error") is not None:
            failed.add(name)
    return ran, failed


def run(job, log):
    """One copy, one change (or none), one make. Returns the job with ran/failed filled in."""
    work = tempfile.mkdtemp(prefix=job["run"] + ".", dir=log)
    try:
        tree_copy(work)
        if job.get("file"):
            path = os.path.join(work, job["file"])
            with open(path, encoding="utf8") as f:
                text = f.read()
            with open(path, "w", encoding="utf8") as f:
                f.write(text.replace(job["old"], job["new"]))
        test = os.path.join(work, "test")
        # COCOTB_TESTCASE (names, comma separated; deprecated in cocotb 2 but kept): the
        # Makefile puts the value into a shell line unquoted, so a COCOTB_TEST_FILTER regex
        # with ( | ) breaks the line
        cmd = f"make -B NODUMP=1 {make_args(job['module'])} COCOTB_TESTCASE={','.join(job['tests'])}"
        env = dict(os.environ, PWD=test)   # the Makefile reads $(PWD)
        t0 = time.time()
        with open(os.path.join(log, job["run"] + ".log"), "w") as out:
            try:
                subprocess.run(cmd, shell=True, cwd=test, env=env, stdout=out,
                               stderr=subprocess.STDOUT, timeout=TIMEOUT_S)
            except subprocess.TimeoutExpired:
                out.write(f"\nfw_controls: timeout after {TIMEOUT_S} s\n")
        xml = os.path.join(test, "results.xml")
        job["ran"], job["failed"] = results(xml, set(job["tests"]))
        if os.path.exists(xml):
            shutil.copy2(xml, os.path.join(log, job["run"] + ".xml"))
        job["wall_s"] = time.time() - t0
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return job


def jobs_of(path):
    with open(path, encoding="utf8") as f:
        cfg = json.load(f)
    module = cfg["module"]
    base = os.path.splitext(os.path.basename(path))[0]
    out, union, bad = [], [], []
    for c in cfg["controls"]:
        with open(os.path.join(ROOT, c["file"]), encoding="utf8") as f:
            n = f.read().count(c["old"])
        if n != 1:
            bad.append(f"NOT APPLIED  {base}.{c['name']}: `old` occurs {n} times in {c['file']}")
        out.append(dict(c, module=module, config=base, run=f"{base}.{c['name']}"))
        union += [t for t in c["tests"] if t not in union]
    clean = {"name": "clean", "module": module, "config": base, "run": f"{base}.clean", "tests": union}
    return [clean] + out, bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("configs", nargs="+")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--log")
    ap.add_argument("--apply-only", action="store_true")
    a = ap.parse_args()

    jobs, bad = [], []
    for p in a.configs:
        j, b = jobs_of(p)
        jobs += j
        bad += b
    for line in bad:
        print(line)
    n_ctl = sum(1 for j in jobs if j.get("file"))
    if a.apply_only or bad:
        print(f"FW_CONTROLS {'FAIL' if bad else 'APPLY PASS'} ({n_ctl - len(bad)} of {n_ctl} planted bugs apply)")
        return 1 if bad else 0

    log = os.path.abspath(a.log) if a.log else tempfile.mkdtemp(prefix="fw_controls_")
    os.makedirs(log, exist_ok=True)
    print(f"logs in {log}; {len(jobs)} runs, {a.jobs} at a time", flush=True)
    done = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as ex:
        for f in concurrent.futures.as_completed([ex.submit(run, j, log) for j in jobs]):
            j = f.result()
            done[j["run"]] = j
            print(f"  finished {j['run']}: {len(j['failed'])} of {len(j['ran'])} named tests FAIL "
                  f"({j['wall_s']:.0f} s)", flush=True)

    lines, caught = [], 0
    clean_ok = {}
    for j in jobs:
        if not j.get("file"):
            r = done[j["run"]]
            ok = len(r["ran"]) == len(r["tests"]) and not r["failed"]
            clean_ok[j["config"]] = ok
            lines.append(f"{'clean' if ok else 'CLEAN FAIL'}  {j['run']}: {len(r['ran']) - len(r['failed'])} of "
                         f"{len(r['tests'])} named tests pass")
    for j in jobs:
        if not j.get("file"):
            continue
        r = done[j["run"]]
        if len(r["ran"]) != len(r["tests"]):
            verdict = "ERROR"   # a named test did not run: crash, timeout or a wrong name
        elif r["failed"] and clean_ok[j["config"]]:
            verdict = "caught"
            caught += 1
        elif r["failed"]:
            verdict = "VOID"    # the clean copy fails too
        else:
            verdict = "SURVIVED"
        lines.append(f"{verdict}  {j['run']}: {len(r['failed'])} of {len(r['tests'])} named tests FAIL"
                     f" ({', '.join(sorted(r['failed'])) or 'none'})")
    ok = caught == n_ctl and all(clean_ok.values())
    lines.append(f"FW_CONTROLS {'PASS' if ok else 'FAIL'} ({caught} of {n_ctl} planted bugs caught)")
    with open(os.path.join(log, "summary.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

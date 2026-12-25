#!/usr/bin/env python3
# 저장소의 src·macro·info.yaml 이 하드닝 입력과 같고 gl·gds·lef 가 그 하드닝 산출물과 같은지 대조하는 검사 도구
"""Hardening input check. Python 3 and git, no other package.

The layout in gds/ and the netlist in gl/ come from one hardening run of the local Tiny Tapeout
flow (evidence/physical_rc1_6b7d6b93_20261221). Its inputs are recorded in
evidence/hardening_input_a3aca5e2_20261222/inputs.txt. This tool checks, for a commit REV of
this repository (default HEAD):

  1. the git tree of src/ and macro/ and the blob of info.yaml at REV equal the run's inputs
     (a git tree id depends only on the files under it, so equal ids mean the same files);
  2. the run's own stamp (src_tree.txt, written by tools/hard_gate.py stamp when the run
     ended; the run script checked the commit and src/ when it started) names the same src tree;
  3. gl/, gds/ and lef/ at REV have the MD5 that the run's artifacts.md5 gives for its netlist,
     GDS and LEF;
  4. with --commit-id FILE (the commit_id.json of a flow run of this repository, such as the
     GitHub gds workflow), the commit it names has the same src/, macro/ and info.yaml.

The commit of the hardening run itself (run_commit) is a commit of the private development
repository; it is not needed: the check compares content, not commit ids.

usage:
  hardening_input_check.py [--rev REV] [--commit-id FILE]
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INPUTS = "evidence/hardening_input_8c316b21_20261223"
RUN = "evidence/physical_v4_9cae4381_20261223"
OUTPUTS = [  # file in this repository, name in the run's artifacts.md5
    ("gl/tt_um_taehyun9999_protocol_emulator.v", "nl/tt_um_taehyun9999_protocol_emulator.nl.v"),
    ("gds/tt_um_taehyun9999_protocol_emulator.gds", "gds/tt_um_taehyun9999_protocol_emulator.gds"),
    ("lef/tt_um_taehyun9999_protocol_emulator.lef", "lef/tt_um_taehyun9999_protocol_emulator.lef"),
]


def git(*args, text=True):
    r = subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=text)
    if r.returncode != 0:
        raise SystemExit(f"HARDENING_INPUT FAIL: git {' '.join(args)}: {r.stderr.strip() if text else r.stderr.decode().strip()}")
    return r.stdout.strip() if text else r.stdout


def read_kv(path):
    out = {}
    for line in open(os.path.join(ROOT, path), encoding="utf-8"):
        if line.startswith("#") or ":" not in line:
            continue
        k, v = line.split(":", 1)
        out[k.strip()] = v.strip()
    return out


def trees(rev):
    return {"src_tree": git("rev-parse", f"{rev}:src"), "macro_tree": git("rev-parse", f"{rev}:macro"),
            "info_yaml_blob": git("rev-parse", f"{rev}:info.yaml")}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("--commit-id", help="commit_id.json of a flow run of this repository")
    a = ap.parse_args()
    want = read_kv(f"{INPUTS}/inputs.txt")
    stamp = read_kv(f"{INPUTS}/src_tree.txt")
    problems, lines = [], []

    have = trees(a.rev)
    for k, v in have.items():
        ok = v == want[k]
        lines.append(f"{k}: {a.rev} {v[:12]}, run input {want[k][:12]}: {'same' if ok else 'DIFFERENT'}")
        if not ok:
            problems.append(f"{k} of {a.rev} is not the run input")
    if stamp.get("src_tree") != want["src_tree"]:
        problems.append(f"the run's src_tree.txt names {stamp.get('src_tree')}, inputs.txt {want['src_tree']}")
    else:
        lines.append(f"run stamp src_tree.txt: src {stamp['src_tree'][:12]}, dirty {stamp.get('src_dirty')}")
    if stamp.get("src_dirty") != "0":
        problems.append("the run's src_tree.txt says src had uncommitted changes")

    md5 = {}
    for line in open(os.path.join(ROOT, RUN, "artifacts.md5"), encoding="utf-8"):
        h, name = line.split(None, 1)
        md5[name.strip()] = h
    for path, name in OUTPUTS:
        h = hashlib.md5(git("show", f"{a.rev}:{path}", text=False)).hexdigest()
        ok = h == md5.get(name)
        lines.append(f"{path}: md5 {h[:8]}, run {name} {str(md5.get(name))[:8]}: {'same' if ok else 'DIFFERENT'}")
        if not ok:
            problems.append(f"{path} of {a.rev} is not the run's {name}")

    if a.commit_id:
        cid = json.load(open(a.commit_id, encoding="utf-8"))
        c = cid.get("commit", "")
        other = trees(c)
        for k, v in other.items():
            ok = v == want[k]
            lines.append(f"{k}: commit_id.json commit {c[:12]} {v[:12]}: {'same' if ok else 'DIFFERENT'}")
            if not ok:
                problems.append(f"{k} of the commit in {a.commit_id} is not the run input")

    for l in lines:
        print(l)
    for p in problems:
        print(f"PROBLEM {p}")
    print(f"HARDENING_INPUT {'FAIL' if problems else 'PASS'} ({len(lines)} checks, {len(problems)} problems)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

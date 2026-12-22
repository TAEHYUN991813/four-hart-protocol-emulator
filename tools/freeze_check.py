#!/usr/bin/env python3
# 동결 tag 이후 RTL(src/, macro/)과 info.yaml 의 빌드 항목이 바뀌지 않았는지 git 으로 확인하는 검사 도구
"""RTL freeze check for docs/flexibility.md. Python 3 and git, no other package.

  freeze_check.py manifest [--rev REV]     sha256 of every frozen file and their digest
  freeze_check.py check --tag TAG [--rev REV]
                                           exit 1 if a frozen file or a build key of info.yaml
                                           differs between TAG and REV (default HEAD)

Frozen: every file under src/ and macro/, and in info.yaml the keys that choose what is
built (tiles, top_module, clock_hz, source_files). The digest is the SHA-256 of the
manifest text, which is the output of
  LC_ALL=C; git archive REV src macro | tar -x -C D; cd D;
  find src macro -type f -print0 | sort -z | xargs -0 sha256sum
so it can be checked without this script.

Both commands also run tools/ctl_apply.sh on a clean worktree of REV: every planted bug of every
control list and formal script must still change its file. A NOT_APPLIED, SED_ERROR, NOFILE or
UNKNOWN_FORMAT line makes the command FAIL (exit 1), so the freeze tag cannot be cut on an RTL
whose planted bugs no longer apply. (The repository's own GitHub Actions are blocked since
2026-11-20, so this local run is the check of record; .github/workflows/planted_bugs.yaml runs
the same script only in the CI copy of the new account.)
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys

FROZEN = ("src", "macro")
INFO_KEYS = ("tiles", "top_module", "clock_hz")


def git(*args, text=True):
    r = subprocess.run(["git", *args], capture_output=True, text=text)
    if r.returncode != 0:
        err = r.stderr if text else r.stderr.decode(errors="replace")
        raise SystemExit(f"git {' '.join(args)}: {err.strip()}")
    return r.stdout


def manifest(rev):
    lines = []
    paths = git("ls-tree", "-r", "--name-only", rev, "--", *FROZEN).split("\n")
    for p in sorted(x for x in paths if x):
        blob = git("cat-file", "blob", f"{rev}:{p}", text=False)
        lines.append(f"{hashlib.sha256(blob).hexdigest()}  {p}\n")
    lines.sort(key=lambda s: s.split("  ", 1)[1].encode())
    text = "".join(lines)
    return text, hashlib.sha256(text.encode()).hexdigest()


def info_build_keys(rev):
    text = git("show", f"{rev}:info.yaml")
    keys, files, in_src = {}, [], False
    for line in text.split("\n"):
        body = line.split("#", 1)[0].rstrip()
        m = re.match(r"^\s+(\w+):\s*(.*)$", body)
        if in_src:
            f = re.match(r"^\s+-\s*(.+)$", body)
            if f:
                files.append(f.group(1).strip().strip('"'))
                continue
            if body.strip():
                in_src = False
        if m and m.group(1) in INFO_KEYS:
            keys[m.group(1)] = m.group(2).strip().strip('"')
        if m and m.group(1) == "source_files":
            in_src = True
    keys["source_files"] = files
    return keys


def planted(rev):
    """tools/ctl_apply.sh on a clean detached worktree of rev: (ok, report lines)."""
    import shutil, subprocess, tempfile
    d = tempfile.mkdtemp(prefix="freeze_ctl_")
    wt = os.path.join(d, "wt")
    try:
        git("worktree", "add", "-q", "--detach", wt, rev)
        p = subprocess.run(["bash", os.path.join(wt, "tools", "ctl_apply.sh"), wt],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        lines = [l for l in p.stdout.splitlines() if l.strip()]
        if p.returncode not in (0, 1):
            lines.append(f"ctl_apply.sh exit {p.returncode}")
        return p.returncode == 0 and not lines, lines
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", wt], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        shutil.rmtree(d, ignore_errors=True)


def cmd_manifest(a):
    text, digest = manifest(a.rev)
    sys.stdout.write(text)
    print(f"digest {digest}  ({a.rev}: {', '.join(FROZEN)})")
    print(f"src tree {git('rev-parse', a.rev + ':src').strip()}")
    ok, lines = planted(a.rev)
    for l in lines:
        print("FAIL: planted bug:", l)
    print("planted bugs (tools/ctl_apply.sh):", "PASS" if ok else "FAIL")
    raise SystemExit(0 if ok else 1)


def cmd_check(a):
    bad = []
    changed = git("diff", "--name-only", a.tag, a.rev, "--", *FROZEN).split()
    if changed:
        bad.append(f"frozen files changed since {a.tag}: {' '.join(changed)}")
    k0, k1 = info_build_keys(a.tag), info_build_keys(a.rev)
    for k in (*INFO_KEYS, "source_files"):
        if k0.get(k) != k1.get(k):
            bad.append(f"info.yaml {k}: {k0.get(k)!r} at {a.tag}, {k1.get(k)!r} at {a.rev}")
    msg = git("tag", "-l", "--format=%(contents)", a.tag)
    m = re.search(r"frozen-digest:\s*([0-9a-f]{64})", msg)
    _, digest = manifest(a.rev)
    if m and m.group(1) != digest:
        bad.append(f"digest {digest} at {a.rev}, the tag message says {m.group(1)}")
    if not m:
        print(f"NOTE: no 'frozen-digest:' line in the message of {a.tag}")
    ok, lines = planted(a.rev)
    bad += [f"planted bug: {l}" for l in lines] if not ok else []
    if not ok and not lines:
        bad.append("planted bug check failed")
    for b in bad:
        print("FAIL:", b)
    print(f"freeze check {a.tag}..{a.rev}:", "FAIL" if bad else "PASS", f"(digest {digest})")
    raise SystemExit(1 if bad else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("manifest"); p.add_argument("--rev", default="HEAD"); p.set_defaults(f=cmd_manifest)
    p = sp.add_parser("check"); p.add_argument("--tag", required=True); p.add_argument("--rev", default="HEAD")
    p.set_defaults(f=cmd_check)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()

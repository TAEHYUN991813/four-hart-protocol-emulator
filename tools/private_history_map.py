#!/usr/bin/env python3
# 문서가 인용한 비공개 개발 저장소의 커밋을 tree 해시 대응표(docs/private_history_map.tsv)로 만드는 도구
"""Map of the commits that the documents cite. Python 3 and git, no other package.

The development history is in a private repository; this public repository has only the final
tree. Documents still name earlier revisions by their commit hash. This tool, run in a clone of
the private repository, writes docs/private_history_map.tsv: one row per cited commit, with the
git tree ids of src/, firmware/, test/, macro/ and gl/ at that commit. A git tree id depends only
on the content and modes of the files under it, so a reader can compare any tree of this
repository (git rev-parse HEAD:src) or of a copy with the row without the private repository.
src_v_sha256 is the SHA-256 of the lines "<md5>  <path>" (sorted by path) of the files src/*.v
(git pathspec, so also in subfolders): two commits with the same value have the same Verilog,
what `git diff A B -- 'src/*.v'` being empty means. `src-v` prints it for a folder on disk.

usage:
  private_history_map.py write [--root DIR]     writes docs/private_history_map.tsv (private clone only)
  private_history_map.py check [--root DIR]     every hash cited in the documents has a row (in a
                                                clone of this repository, its own commits, such as
                                                the release tag, are exempt)
  private_history_map.py src-v [--root DIR]     src_v_sha256 of <root>/src on disk
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys

OUT = "docs/private_history_map.tsv"
TREES = ["src", "firmware", "test", "macro", "gl"]
HEX = re.compile(r"(?<![0-9A-Za-z_])([0-9a-f]{7,40})(?![0-9A-Za-z_])")
HEADER = ["commit", "date", "subject"] + [f"{t}_tree" for t in TREES] + ["src_v_sha256"]


def git(root, *args):
    r = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def src_v_digest(files):
    """files: {path under the repository: bytes}; the digest of the src/*.v among them"""
    lines = "".join(f"{hashlib.md5(b).hexdigest()}  {p}\n" for p, b in sorted(files.items())
                    if p.startswith("src/") and p.endswith(".v"))
    return hashlib.sha256(lines.encode()).hexdigest()


def src_v_at(root, rev):
    names = (git(root, "ls-tree", "-r", "--name-only", rev, "--", "src") or "").split("\n")
    files = {}
    for n in names:
        if n.endswith(".v"):
            files[n] = subprocess.run(["git", "-C", root, "show", f"{rev}:{n}"], capture_output=True).stdout
    return src_v_digest(files)


def src_v_on_disk(root):
    files = {}
    for d, _, fs in os.walk(os.path.join(root, "src")):
        for f in fs:
            full = os.path.join(d, f)
            files[os.path.relpath(full, root).replace(os.sep, "/")] = open(full, "rb").read()
    return src_v_digest(files)


def doc_files(root):
    out = git(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z") or ""
    names = [n for n in out.split("\0") if n]
    return sorted(n for n in names if n.endswith((".md", ".yaml")) and not n.startswith(".github/")
                  and os.path.exists(os.path.join(root, n)))


def cited_tokens(root):
    toks = {}
    for n in doc_files(root):
        for h in HEX.findall(open(os.path.join(root, n), encoding="utf-8", errors="replace").read()):
            if re.search("[a-f]", h) and re.search("[0-9]", h):
                toks.setdefault(h, set()).add(n)
    return toks


def read_map(root):
    p = os.path.join(root, OUT)
    rows = [l.rstrip("\n").split("\t") for l in open(p, encoding="utf-8") if not l.startswith("#")]
    return {r[0]: r for r in rows[1:]}


def cmd_write(root):
    rows = {}
    for h in cited_tokens(root):
        if git(root, "cat-file", "-t", h) != "commit":
            continue
        full = git(root, "rev-parse", h + "^{commit}")
        if full in rows:
            continue
        date, subject = git(root, "log", "-1", "--format=%cI%x09%s", full).split("\t", 1)
        trees = [git(root, "rev-parse", f"{full}:{t}") or "-" for t in TREES]
        rows[full] = [full, date, subject.replace("\t", " ")] + trees + [src_v_at(root, full)]
    with open(os.path.join(root, OUT), "w", encoding="utf-8") as f:
        f.write("# Commits of the private development repository that the documents cite, oldest first.\n")
        f.write("# Written by tools/private_history_map.py write; *_tree are git tree ids (- = folder absent).\n")
        f.write("\t".join(HEADER) + "\n")
        for r in sorted(rows.values(), key=lambda r: (r[1], r[0])):
            f.write("\t".join(r) + "\n")
    print(f"PRIVATE_HISTORY_MAP WRITE {len(rows)} commits -> {OUT}")


def cmd_check(root):
    rows = read_map(root)
    known = set(rows)
    problems = []
    # a clone without any row's commit is the public repository: its own commits (the release
    # tag and after) are cited as such and need no row; in the private one every cited commit does
    public = not any(git(root, "cat-file", "-t", c) == "commit" for c in known)
    # in a clone that has the cited commits (the private one), every cited commit must have a row
    for h in sorted(cited_tokens(root)):
        hit = [c for c in known if c.startswith(h)]
        if len(hit) > 1:
            problems.append(f"{h}: matches {len(hit)} rows")
        elif not hit and git(root, "cat-file", "-t", h) == "commit":
            if public and git(root, "merge-base", "--is-ancestor", h, "HEAD") is not None:
                continue
            problems.append(f"{h}: cited commit without a row")
    for c, r in rows.items():
        if len(r) != len(HEADER) or not re.fullmatch(r"[0-9a-f]{40}", c):
            problems.append(f"{c[:12]}: malformed row")
    for p in problems:
        print(f"PROBLEM {p}")
    print(f"PRIVATE_HISTORY_MAP {'FAIL' if problems else 'PASS'} ({len(rows)} rows, {len(problems)} problems)")
    return 1 if problems else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["write", "check", "src-v"])
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    a = ap.parse_args()
    if a.cmd == "src-v":
        print(src_v_on_disk(a.root))
        return 0
    if a.cmd == "write":
        cmd_write(a.root)
        return 0
    return cmd_check(a.root)


if __name__ == "__main__":
    sys.exit(main())

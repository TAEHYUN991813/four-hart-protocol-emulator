#!/usr/bin/env python3
# formal 실행이 읽은 src 의 tree hash, 미커밋 여부, 파일별 md5 를 로그 앞머리에 남기는 도구
"""Stamp of the sources a formal run reads (panel 2026-11-15, V2-5). Python 3 only.

  src_stamp.py SRC [FILE ...]

Prints, for the head of the run's summary (the run_formal_*.sh scripts also keep it as
src_stamp.txt in their log folder):

  src_tree: <git tree hash of the files in SRC as they are on disk>
  src_head: <HEAD commit of the git repository that holds SRC, or none>
  src_dirty: n | y | unknown   (y: the files differ from HEAD's tree of SRC; unknown: no git)
  md5 <path>: <md5>            every file of SRC, then every FILE (props, the script)

src_tree is computed from the files themselves, the way git hashes a tree, so it equals
`git rev-parse <commit>:src` for any commit whose src holds the same files, also when the
run used a copy folder without git. tools/evidence_check.py compares it with the commit
that cites the log.
"""
import hashlib
import os
import subprocess
import sys


def blob_id(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).digest()


def tree_id(path):
    """The git tree hash (binary) of the folder as it is on disk."""
    entries = []
    for name in os.listdir(path):
        p = os.path.join(path, name)
        if os.path.islink(p):
            entries.append((name, b"120000", blob_id(os.readlink(p).encode())))
        elif os.path.isdir(p):
            entries.append((name + "/", b"40000", tree_id(p)))
        else:
            mode = b"100755" if os.access(p, os.X_OK) else b"100644"
            entries.append((name, mode, blob_id(open(p, "rb").read())))
    body = b"".join(mode + b" " + name.rstrip("/").encode() + b"\0" + h
                    for name, mode, h in sorted(entries))
    return hashlib.sha1(b"tree %d\0" % len(body) + body).digest()


def tree_hash(path):
    return tree_id(path).hex()


def git(src, *args):
    r = subprocess.run(["git", "-C", src] + list(args), capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def files_of(path):
    out = []
    for d, _, names in os.walk(path):
        out += [os.path.join(d, n) for n in names]
    return sorted(out)


def stamp(src, extra):
    tree = tree_hash(src)
    head, dirty = "none", "unknown"
    top = git(src, "rev-parse", "--show-toplevel")
    if top:
        head = git(src, "rev-parse", "HEAD") or "none"
        rel = os.path.relpath(os.path.realpath(src), os.path.realpath(top))
        committed = git(src, "rev-parse", f"HEAD:{rel}")
        dirty = "n" if committed == tree else "y"
    lines = [f"src_tree: {tree}", f"src_head: {head}", f"src_dirty: {dirty}"]
    for f in files_of(src) + list(extra):
        lines.append(f"md5 {f}: {hashlib.md5(open(f, 'rb').read()).hexdigest()}")
    return "\n".join(lines) + "\n"


def main(argv):
    if len(argv) < 2 or not os.path.isdir(argv[1]):
        sys.exit(__doc__)
    sys.stdout.write(stamp(argv[1], argv[2:]))


if __name__ == "__main__":
    main(sys.argv)

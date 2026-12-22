# 옛 커밋을 읽는 검사가 이력 없는 저장소에서도 같은 판정을 내도록 git 출력을 기록하고 재생하는 모듈
"""Recorded answers of the git commands that the document checkers ask about older commits.

The public repository holds the final tree as one commit; the commits that the documents
cite are in the private development repository. evidence_check.py, ledger_check.py,
doclinks.py and test/check_asm_compat.py read those commits with git. This module answers
their git commands from a record, evidence/private_history_20261210/git_record.json.xz, made in
the development repository (`record` below). The record is an evidence file: its SHA-256 is
in evidence/MANIFEST.sha256 and in its receipt, so it cannot change without evidence_check
failing.

Which answer a command gets:
  - development repository (the record's source commit is present): git runs, and when the
    record holds the same command its answer must be the same, or the checker stops with
    RecordMismatch (a stale record fails, it is not used silently);
  - any other repository (a clone of the public repository): a command the record holds
    gets the recorded answer; a command it does not hold runs in git, as before.
A checker therefore gives the same verdict on the same documents in both repositories, and
a planted error in a document (a number, a path, a ledger value) is caught in both: the
record answers git questions about older commits, it does not hold any verdict.

Usage (development repository):
  python3 tools/git_record.py record     run the checkers with recording on, write the record
  python3 tools/git_record.py verify     run every recorded command in git, compare
"""
import hashlib
import json
import lzma
import os
import subprocess
import sys
import tempfile

REL = os.path.join("evidence", "private_history_20261210", "git_record.json.xz")
_cache = {}


class RecordMismatch(Exception):
    pass


def _toplevel(repo):
    r = subprocess.run(["git", "-C", repo, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else os.path.abspath(repo)


def _state(repo):
    """(entries, live): the record of this repository and whether git must be run and compared."""
    top = _toplevel(repo)
    if top not in _cache:
        path = os.path.join(top, REL)
        entries, source = {}, None
        if os.path.isfile(path) and not os.environ.get("PE_GIT_RECORD"):  # recording: git only
            rec = json.loads(lzma.decompress(open(path, "rb").read()))
            entries, source = rec["entries"], rec["source_commit"]
        live = source is None or subprocess.run(
            ["git", "-C", top, "cat-file", "-e", source + "^{commit}"], capture_output=True).returncode == 0
        _cache[top] = (entries, live)
    return _cache[top]


def _key(args):
    return json.dumps(list(args), separators=(",", ":"))


def _log(key, value):
    out = os.environ.get("PE_GIT_RECORD")
    if out:
        with open(out, "a") as f:
            f.write(json.dumps([key, value], separators=(",", ":")) + "\n")


def answer(repo, args, compute):
    """The answer to one question: compute() asks git (returns a JSON value), args name it."""
    entries, live = _state(repo)
    key = _key(args)
    if live:
        value = compute()
        if key in entries and entries[key] != value:
            raise RecordMismatch(f"git record: {key[:160]} differs from git in this repository "
                                 f"(remake it: python3 tools/git_record.py record)")
        _log(key, value)
        return value
    if key in entries:
        return entries[key]
    return compute()


def git(repo, *args):
    """git -C repo args: [returncode, stdout] (text), recorded or live."""
    def compute():
        r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
        return [r.returncode, r.stdout]
    return answer(repo, ["git", *args], compute)


def src_md5(repo, rev, folder="src"):
    """[tree hash, {path under folder: md5}] of one folder of one commit, recorded or live."""
    def compute():
        t = subprocess.run(["git", "-C", repo, "rev-parse", f"{rev}:{folder}"], capture_output=True, text=True)
        if t.returncode != 0:
            return None
        names = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", rev, "--", folder],
                               capture_output=True, text=True, check=True).stdout.split()
        md5 = {}
        for p in names:
            data = subprocess.run(["git", "-C", repo, "show", f"{rev}:{p}"], capture_output=True, check=True).stdout
            md5[p[len(folder) + 1:]] = hashlib.md5(data).hexdigest()
        return [t.stdout.strip(), md5]
    return answer(repo, ["md5", rev, folder], compute)


CHECKERS = [
    ["tools/evidence_check.py", "check"],
    ["tools/ledger_check.py", "check"],
    ["tools/doclinks.py"],
    ["test/check_asm_compat.py"],
    ["tools/doc_controls.py"],
    ["tools/ledger_check.py", "selftest"],
]


def cmd_record(root):
    """Run every checker with recording on and write the record from what they asked."""
    fd, tmp = tempfile.mkstemp(suffix=".jsonl")
    os.close(fd)
    env = dict(os.environ, PE_GIT_RECORD=tmp)
    # while recording (PE_GIT_RECORD set) the old record is not read: every answer comes from git
    path = os.path.join(root, REL)
    for c in CHECKERS:
        r = subprocess.run([sys.executable, os.path.join(root, c[0]), *c[1:]], cwd=root, env=env,
                           capture_output=True, text=True)
        last = (r.stdout.strip().splitlines() or [""])[-1]
        print(f"{' '.join(c)}: rc {r.returncode}: {last[:120]}")
        if r.returncode != 0:
            raise SystemExit(f"GIT_RECORD FAIL: {c[0]} does not pass in the development repository")
    entries = {}
    for line in open(tmp):
        k, v = json.loads(line)
        if k in entries and entries[k] != v:
            raise SystemExit(f"GIT_RECORD FAIL: two answers for {k[:120]}")
        entries[k] = v
    os.remove(tmp)
    head = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = json.dumps({"source_commit": head,
                       "note": "answers of git commands about commits of the private development repository; "
                               "see tools/git_record.py",
                       "entries": dict(sorted(entries.items()))}, indent=0) + "\n"
    with open(path, "wb") as f:
        f.write(lzma.compress(text.encode(), preset=9))
    print(f"GIT_RECORD written: {len(entries)} answers, source commit {head[:12]}, {os.path.getsize(path)} bytes")


def cmd_verify(root):
    """Every recorded answer against git in this repository (the development repository)."""
    entries, live = _state(root)
    if not live:
        print("GIT_RECORD_VERIFY FAIL: the record's source commit is not in this repository")
        return 1
    bad = 0
    for key, value in entries.items():
        args = json.loads(key)
        _cache.clear()
        if args[0] == "git":
            r = subprocess.run(["git", "-C", root, *args[1:]], capture_output=True, text=True)
            now = [r.returncode, r.stdout]
        else:
            # compute without the record: an empty state for the call
            _cache[_toplevel(root)] = ({}, True)
            now = src_md5(root, args[1], args[2])
        if now != value:
            bad += 1
            print(f"differs: {key[:160]}")
    print(f"GIT_RECORD_VERIFY {'PASS' if not bad else 'FAIL'} ({len(entries)} answers, {bad} differ)")
    return 1 if bad else 0


def main(argv):
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    if argv[:1] == ["record"]:
        cmd_record(root)
        return 0
    if argv[:1] == ["verify"]:
        return cmd_verify(root)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
# 옛 어셈블러(기준 커밋)와 지금 어셈블러로 모든 펌웨어와 시험 프로그램을 어셈블해 바이너리가 bit 단위로 같은지 전수 비교하는 스크립트
"""Usage: check_asm_compat.py [--rev REV] [trace.jsonl ...]

1. Every firmware/*.pe and firmware/gen/*.pe of REV (default d4412a9, the last commit
   before the int6 instructions): the file as it was at REV, assembled by the assembler
   of REV and by tools/peasm.py now. Same words and same hart 1 start address, or the
   check fails. A file whose text changed since REV is also marked EDITED (its words
   may differ because the program changed, which is not an assembler difference). A file
   removed from the tree since REV is compared the same way from its REV text and marked
   GONE_SAME or GONE_DIFF (GONE_DIFF fails). Files added after REV are listed and skipped.
2. Every (program text, defines) in the given trace files (JSON lines with "text" and
   "defines", written while the test suite runs): the same text through both assemblers.
   A program the old assembler rejects uses the new instructions; it is counted, not
   compared.
REV is any commit, tag or branch this clone has; a name it does not have (a branch of
another clone) ends with ASM_COMPAT ERROR. Exit status 1 on that, on any difference, or when
the new assembler rejects a program the old one accepted.
"""
import argparse
import glob
import importlib.util
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import git_record  # noqa: E402  (answers about older commits in a clone without them)


def git_show(rev, path):
    rc, out = git_record.git(ROOT, "show", f"{rev}:{path}")
    return out if rc == 0 else None


def load_module(name, source):
    d = tempfile.mkdtemp()
    p = os.path.join(d, name + ".py")
    with open(p, "w", encoding="utf8") as f:
        f.write(source)
    spec = importlib.util.spec_from_file_location(name, p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run(asm, text, defines):
    try:
        words, labels = asm.assemble(text, defines)
        return words, labels.get("hart1", 0), None
    except Exception as e:  # noqa: BLE001 - compared, not handled
        return None, None, f"{type(e).__name__}: {e}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rev", default="d4412a9")
    ap.add_argument("traces", nargs="*")
    args = ap.parse_args()
    rc, out = git_record.git(ROOT, "rev-parse", "--verify", "--quiet", args.rev + "^{commit}")
    if rc != 0:
        sys.exit(f"ASM_COMPAT ERROR: '{args.rev}' is not a commit of this clone "
                 "(give a commit hash or a tag; branch names of other clones are not here)")
    args.rev = out.strip()[:7]
    old = load_module("peasm_old", git_show(args.rev, "tools/peasm.py"))
    with open(os.path.join(ROOT, "tools", "peasm.py"), encoding="utf8") as f:
        new = load_module("peasm_new", f.read())
    bad = 0

    names = git_record.git(ROOT, "ls-tree", "-r", "--name-only", args.rev, "firmware")[1].split()
    names = [n for n in names if n.endswith(".pe")]
    words_total = edited = gone_same = gone_diff = 0
    for n in names:
        text = git_show(args.rev, n)
        a, b = run(old, text, {}), run(new, text, {})
        cur = os.path.join(ROOT, n)
        if not os.path.exists(cur):
            # removed from the tree since REV: its REV text is still compared by both assemblers
            same = a == b and a[2] is None
            gone_same += same
            gone_diff += not same
            print(f"{'GONE_SAME' if same else 'GONE_DIFF'}  {n}  {len(a[0] or [])} words, hart1={a[1]}"
                  + ("" if same else f"  old={a[2]} new={b[2]}"))
            bad += not same
            continue
        with open(cur, encoding="utf8") as f:
            changed = f.read() != text
        edited += changed
        same = a == b and a[2] is None
        words_total += len(a[0] or [])
        print(f"{'SAME' if same else 'DIFF'}  {n}  {len(a[0] or [])} words, hart1={a[1]}"
              + ("  EDITED since " + args.rev if changed else "") + ("" if same else f"  old={a[2]} new={b[2]}"))
        bad += not same
    added = sorted(set(os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "firmware", "**", "*.pe"), recursive=True)) - set(names))
    for n in added:
        print(f"NEW   {n} (not in {args.rev}, not compared)")
    print(f"files of {args.rev}: {len(names)} compared, {len(names) - bad} same with both assemblers, "
          f"{words_total} words; {edited} edited since; {gone_same + gone_diff} removed from the tree "
          f"({gone_same} GONE_SAME, {gone_diff} GONE_DIFF)")

    seen, tb, newisa = set(), 0, 0
    for t in args.traces:
        for line in open(t, encoding="utf8"):
            r = json.loads(line)
            key = (r["text"], json.dumps(r["defines"], sort_keys=True))
            if key in seen:
                continue
            seen.add(key)
            a, b = run(old, r["text"], r["defines"]), run(new, r["text"], r["defines"])
            if a[2] is not None and b[2] is None:
                newisa += 1
                continue
            if a != b:
                tb += 1
                first = next((x.strip() for x in r["text"].splitlines() if x.strip()), "")[:50]
                print(f"DIFF  trace {r.get('mod', '')} '{first}' old={a[2]} new={b[2]}")
    if args.traces:
        print(f"trace programs: {len(seen)} distinct, {len(seen) - newisa - tb} of "
              f"{len(seen) - newisa} old-ISA programs same, {newisa} use the new instructions")
    bad += tb
    print("ASM_COMPAT PASS" if bad == 0 else f"ASM_COMPAT FAIL ({bad})")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# 이전 RTL 에서 뽑은 변이 목록을 줄 대응으로 새 RTL 위치에 옮기고, 옮길 수 없는 변이를 따로 적는 대응기
"""Carry a mutant list over to a newer version of the RTL.

A mutant is carried over when every source line its edits touch is still in the new file
unchanged apart from whitespace (difflib line matching on whitespace-normalized lines, a
line counts only inside an "equal" block): the edit is then moved to the same token of
the matching line, so the mutant is the same text change of the same statement. The moved mutant must also be one of the candidates that
mutgen.py finds in the new source (same edits), which checks that the site is still
mutated by the same rules (not moved into `ifdef FORMAL`, for example); its `reset`
flag and `where` are taken from that candidate. Ids are kept.

Usage:
    mutmap.py --old-src DIR --mutants OLD.json --out NEW.json [--src DIR]
"""

import argparse
import difflib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mutgen import FILES, file_candidates  # noqa: E402
from vparse import Parser  # noqa: E402,F401

REPO = os.path.abspath(os.path.join(HERE, "..", ".."))


def line_starts(text):
    out = [0]
    for i, ch in enumerate(text):
        if ch == "\n":
            out.append(i + 1)
    return out


def line_of(starts, pos):
    """0-based line index of character position pos."""
    lo, hi = 0, len(starts) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if starts[mid] <= pos:
            lo = mid
        else:
            hi = mid - 1
    return lo


def norm(text):
    return " ".join(text.split())


def nonws_col(line, k, end):
    """Column of the k-th non-blank character of line (end: just after the k-th)."""
    if end and k == 0:
        return 0
    n = 0
    for i, ch in enumerate(line):
        if not ch.isspace():
            n += 1
            if end and n == k:
                return i + 1
            if not end and n == k + 1:
                return i
    return len(line)


def move(old_text, so, new_text, sn, ls, nl, pos, end):
    """Position pos of old line ls, moved to the same non-blank character of new line nl."""
    old_line = old_text[so[ls]:].split("\n", 1)[0]
    new_line = new_text[sn[nl]:].split("\n", 1)[0]
    k = sum(1 for ch in old_line[:pos - so[ls]] if not ch.isspace())
    return sn[nl] + nonws_col(new_line, k, end)


def line_map(old, new):
    """{old line index: new line index} for lines inside equal blocks."""
    a, b = [norm(x) for x in old.split("\n")], [norm(x) for x in new.split("\n")]
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out = {}
    for tag, i1, i2, j1, _j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                out[i1 + k] = j1 + k
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--old-src", required=True)
    ap.add_argument("--src", default=os.path.join(REPO, "src"))
    ap.add_argument("--mutants", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    with open(a.mutants, encoding="utf8") as fh:
        doc = json.load(fh)
    texts, maps, cands = {}, {}, {}
    for f in {m["file"] for m in doc["mutants"]}:
        with open(os.path.join(a.old_src, f), encoding="utf8") as fh:
            old = fh.read()
        with open(os.path.join(a.src, f), encoding="utf8") as fh:
            new = fh.read()
        texts[f] = (old, new, line_starts(old), line_starts(new))
        maps[f] = line_map(old, new)
    for f in FILES:
        path = os.path.join(a.src, f)
        with open(path, encoding="utf8") as fh:
            t = fh.read()
        for c in file_candidates(path, t):
            cands[(f, tuple(tuple(e) for e in sorted(c["edits"])))] = c

    moved, lost = [], []
    for m in doc["mutants"]:
        old, new, so, sn = texts[m["file"]]
        lm = maps[m["file"]]
        edits, why = [], None
        for s, e, rep in m["edits"]:
            ls, le = line_of(so, s), line_of(so, max(s, e - 1))
            if ls not in lm or le not in lm or lm[le] - lm[ls] != le - ls:
                why = f"line {ls + 1} changed"
                break
            if e > s:
                ns = move(old, so, new, sn, ls, lm[ls], s, False)
                ne = move(old, so, new, sn, le, lm[le], e, True)
            else:  # an insertion stays glued to the character before it, if any
                glued = s > so[ls] and not old[s - 1].isspace()
                ns = ne = move(old, so, new, sn, ls, lm[ls], s, glued)
            if norm(new[ns:ne]) != norm(old[s:e]):
                why = "text differs after the move"
                break
            edits.append([ns, ne, rep])
        if why is None:
            c = cands.get((m["file"], tuple(tuple(x) for x in sorted(edits))))
            if c is None:
                why = "not a candidate in the new source"
        if why:
            lost.append({"id": m["id"], "file": m["file"], "line": m["line"], "desc": m["desc"],
                         "why": why})
            continue
        n = dict(m)
        n["edits"] = edits
        n["olds"] = [new[s:e] for s, e, _ in edits]
        n["line"] = c["line"]
        n["where"] = c["where"]
        n["reset"] = c["reset"]
        n["old_line"] = m["line"]
        moved.append(n)
    out = {"seed": doc.get("seed"), "caps": doc.get("caps"), "mapped_from": os.path.abspath(a.old_src),
           "mutants": moved, "lost": lost}
    with open(a.out, "w", encoding="utf8") as fh:
        json.dump(out, fh, indent=1)
    print(f"{len(moved)} carried over, {len(lost)} not (line changed or no longer a site)")
    for x in lost:
        print(f"  {x['id']:<18} {x['file']}:{x['line']:<4} {x['why']:<34} {x['desc'][:60]}")


if __name__ == "__main__":
    main()

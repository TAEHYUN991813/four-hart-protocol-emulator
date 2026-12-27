#!/usr/bin/env python3
# firmware/ 와 heldout/ 의 프로그램이 M01 ~ M09 의 틈에 기댈 수 있는지 명령 조합으로 찾는 도구
"""Usage: search_programs.py REPO [folder ...]     (default folders: firmware heldout; REPO is . in the repository)

For every .pe file: which instructions it uses. A difference can matter only to a program that uses the instructions
of that difference together, so this prints, per number, the files that do. It reads the order in the file, not the
order in time; a file that is named has to be looked at.
"""
import os
import re
import sys

repo = sys.argv[1]
folders = sys.argv[2:] or ["firmware", "heldout"]
files = sorted(os.path.join(d, f) for top in folders for d, _, fs in os.walk(os.path.join(repo, top)) for f in fs if f.endswith(".pe"))
hit = {k: [] for k in ("M01", "M03", "M05", "M08", "M09")}
stats = {"tfn": 0, "frz": 0, "tpre": 0, "launch": 0, ".h": 0, "store": 0}
for path in files:
    ops = []                                                     # (mnemonic, operands) in the order of the file
    equ = {}
    for line in open(path, errors="replace"):
        line = line.split(";")[0]
        m = re.match(r"\s*\.equ\s+(\w+)\s*,\s*(\S+)", line)
        if m:
            equ[m.group(1)] = m.group(2)
        line = re.sub(r"^\s*\w+:", "", line).strip()
        m = re.match(r"([a-z][a-z0-9.]*)\s*(.*)", line)
        if m:
            ops.append((m.group(1), m.group(2).strip()))
    names = [o for o, _ in ops]
    rel = os.path.relpath(path, repo)
    has = lambda rx: any(re.fullmatch(rx, o) for o in names)
    stats["tfn"] += has("tfn"); stats["frz"] += has(r"wait.*\.frz.*"); stats["launch"] += has("plaunchr?")
    stats[".h"] += has(r"(low|high|rel|shout|wrp|woe)(\..*)?\.h(\..*)?"); stats["store"] += has("stx?")
    pre = [a for o, a in ops if o == "tpre" and a not in ("0",)]
    stats["tpre"] += bool(pre)
    if pre and has(r"wait.*\.frz.*"):
        hit["M01"].append(f"{rel} (tpre {','.join(sorted(set(pre)))})")
    if has("plaunchr?") and has(r"(low|high|rel|shout|wrp|woe)(\..*)?\.h(\..*)?"):
        hit["M03"].append(rel)
    if has("stx?") and has("capon|txframe|rxarm|erxon|etx"):
        hit["M05"].append(rel)
    if has("tfn"):
        first = {}
        for i, (o, a) in enumerate(ops):
            if o in ("tfk", "tfm", "tfn"):
                first.setdefault(o, i)
        late = [o for o in ("tfk", "tfm") if o in first and first[o] > first["tfn"]]
        if late:
            seq = " ".join(f"{o} {a}" for o, a in ops if o in ("tfk", "tfm", "tfn"))
            hit["M09"].append(f"{rel}: {seq}")
        if names.count("tfn") > 1:
            hit["M08"].append(rel)
print(f"{len(files)} programs in {' and '.join(folders)}; that use tfn {stats['tfn']}, .frz {stats['frz']}, tpre above 0 {stats['tpre']}, "
      f"a launch {stats['launch']}, a .h write {stats['.h']}, a store {stats['store']}")
what = {"M01": "tpre above 0 and a wait with .frz", "M03": "a launch and a .h write (M03, M04)",
        "M05": "a store and capon, txframe or rxarm", "M08": "tfn more than once", "M09": "k or M first written after the first tfn"}
for k, v in hit.items():
    print(f"\n{k}: {what[k]}: {len(v)}")
    for x in v:
        print("   ", x)

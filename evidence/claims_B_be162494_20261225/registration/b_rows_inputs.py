#!/usr/bin/env python3
# claims B 23 행이 읽는 입력(도구·import·데이터 경로)을 행마다 적고, 두 커밋 사이 또는 예정 변경 목록과 겹치는 행을 가리는 검사 (r5_prep)
"""usage: b_rows_inputs.py <repo> <old commit> <new commit> [--future <paths.txt>]

Prints, per B row, the inputs that differ between the two commits (git diff --name-only, matched
by path prefix) and, with --future, the planned paths of a commit not yet made that the row reads.
A row whose inputs are "*" reads the whole tree (the document checkers: every .md, the ledger and
every raw file it names, evidence/ with its hashes): any change counts.
The tool files of each row are closed over their `import` of other tools/*.py (as claims_fp.py does).
"""
import re, subprocess, sys

ROWS = {  # row: (tool roots, data path prefixes); "*" = whole tree. Read from the tools at e80d7aa8.
    "fw_count":        ([], ["firmware/"]),
    "peasm":           (["tools/peasm.py"], ["firmware/uart.pe"]),
    "petime":          (["tools/petime.py"], ["firmware/uart.pe"]),
    "asm_compat":      (["test/check_asm_compat.py"], ["tools/peasm.py", "firmware/", "evidence/private_history_20261210/git_record.json.xz"]),
    "verify_src":      (["tools/hard_gate.py"], ["gl/", "src/", "macro/"]),
    "struct":          (["tools/struct_check.py"], ["tools/struct_exceptions.txt", "src/", "info.yaml"]),
    "loop":            (["tools/loop_check.py"], ["src/", "info.yaml"]),
    "ctl_apply":       (["tools/ctl_apply.sh"], ["test/controls", "test/Makefile", "test/tb.v", "formal/", "src/", "firmware/", "macro/"]),
    "src_tree":        ([], ["src/"]),
    "hardening_input": (["tools/hardening_input_check.py"], ["evidence/hardening_input_8c316b21_20261223/", "evidence/physical_v4_9cae4381_20261223/", "gl/", "src/", "macro/"]),
    "freeze":          (["tools/freeze_check.py", "tools/ctl_apply.sh"], ["src/", "macro/", "test/controls", "test/Makefile", "test/tb.v", "formal/", "firmware/"]),
    "board_mbist":     ([], ["evidence/board_submitted_45bdd3f5_20261208/run/"]),
    "ots_prereg":      ([], ["evidence/board_v2_b9921653_20261222/runs/c1oe_b9921653_20261222_1902/05_scripts/PREREG_c1_board_sub2.md"]),
    "heldout":         (["tools/heldout.py"], []),
    "sources":         (["tools/sources.py"], ["docs/sources.tsv"]),
    "timebox":         (["tools/timebox.py"], ["heldout/"]),
    "evidence":        (["tools/evidence_check.py"], ["*"]),
    "ledger":          (["tools/ledger_check.py"], ["*"]),
    "readme_numbers":  (["tools/readme_numbers.py"], ["*"]),
    "doclinks":        (["tools/doclinks.py"], ["*"]),
    "doc_controls":    (["tools/doc_controls.py"], ["*"]),
    "phmap":           (["tools/private_history_map.py"], ["*"]),
    "struct_rev":      (["tools/struct_check.py"], []),   # --rev 7192284c is not in a single-commit copy: rc 1 from the tool alone
}

def g(repo, *a): return subprocess.check_output(["git", "-C", repo] + list(a), text=True)

def closure(repo, rev, roots):
    tools = {x.split("/", 1)[1][:-3] for x in g(repo, "ls-tree", "--name-only", rev, "tools/").split() if x.endswith(".py")}
    todo, seen = list(roots), set()
    while todo:
        f = todo.pop()
        if f in seen: continue
        seen.add(f)
        if not f.endswith(".py"): continue
        try: src = g(repo, "show", "%s:%s" % (rev, f))
        except subprocess.CalledProcessError: continue
        for m in re.finditer(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w., ]+))", src, re.M):
            for name in (m.group(1) or m.group(2)).split(","):   # "import ledger_check as L": first word
                top = (name.split() or [""])[0].split(".")[0]
                if top in tools: todo.append("tools/%s.py" % top)
    return sorted(seen)

def hits(paths, inputs):
    if "*" in inputs: return list(paths)
    return [p for p in paths if any(p == i or p.startswith(i) for i in inputs)]

a = sys.argv[1:]
repo, old, new = a[0], a[1], a[2]
fut = [l.split("#")[0].strip() for l in open(a[a.index("--future") + 1])] if "--future" in a else None
fut = [x for x in (fut or []) if x]
changed = g(repo, "diff", "--name-only", old, new).split()
rerun = []
for row, (roots, data) in ROWS.items():
    inputs = closure(repo, new, roots) + data
    h = hits(changed, inputs)
    line = "%-16s %-6s %s" % (row, "DIFFER" if h else "same", (("%d paths: " % len(h)) + ", ".join(h[:4]) + (" ..." if len(h) > 4 else "")) if h else "")
    if fut is not None:
        hf = hits(fut, inputs)
        line += "\n%-16s future %s" % ("", ", ".join(hf[:6]) + (" ..." if len(hf) > 6 else "") if hf else "-")
    print(line)
    if h: rerun.append(row)
print("B_INPUTS %s..%s: %d of %d rows read a changed path: %s" % (old[:8], new[:8], len(rerun), len(ROWS), " ".join(rerun)))

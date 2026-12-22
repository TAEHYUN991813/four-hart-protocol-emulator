# 칩 top 을 하드닝 없이 Yosys 로 펼쳐 조합 루프(found logic loop)가 하나라도 있으면 FAIL 하는 빠른 검사
"""Combinational loop check of the chip top, without hardening.

    python3 tools/loop_check.py [--tree <repo>] [--rev <git rev>]

Reads the source list and top module of info.yaml, runs Yosys (YOSYS, default yowasp-yosys of
the project venv, 0.55) with read_verilog, hierarchy, proc, flatten, opt_clean and check, and
prints every "found logic loop" warning. LOOP_CHECK PASS when there is none, FAIL otherwise
(exit 1); a Yosys error is LOOP_CHECK ERROR (exit 2). With --rev the files are taken from that
commit of the tree (git show), so an older design can be checked without a checkout.
Added 2026-11-26 after the frame-rule loop of 2050ed26 (c_end -> rf_end -> f_rearm -> c_end)
reached a board build: hard_gate.py only read layout results, and the layout runs did not fail
on it."""
import argparse
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VENV_YOSYS = os.path.join(HERE, "..", "..", "..", "04_LOCAL_FLOW", "venv", "bin", "yowasp-yosys")


def read_info(text):
    top = re.search(r'top_module:\s*"([^"]+)"', text).group(1)
    block = text.split("source_files:", 1)[1]
    files = []
    for line in block.splitlines()[1:]:
        m = re.match(r'\s*-\s*"([^"]+)"', line)
        if not m:
            if line.strip():
                break
            continue
        files.append(m.group(1))
    return top, files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", default=os.path.join(HERE, ".."))
    ap.add_argument("--rev")
    a = ap.parse_args()
    tree = os.path.abspath(a.tree)
    if a.rev and subprocess.run(["git", "-C", tree, "cat-file", "-e", f"{a.rev}^{{commit}}"], capture_output=True).returncode:
        sys.exit(f"HISTORY_NEEDED: commit {a.rev} is not in this clone; the development history is in a private repository (docs/private_history_map.tsv gives its trees), so --rev works only on commits of this repository")
    yosys = os.environ.get("YOSYS") or (VENV_YOSYS if os.path.exists(VENV_YOSYS) else "yowasp-yosys")

    def get(path):
        if a.rev:
            return subprocess.run(["git", "-C", tree, "show", f"{a.rev}:{path}"], check=True,
                                  capture_output=True, text=True).stdout
        with open(os.path.join(tree, path)) as f:
            return f.read()

    top, files = read_info(get("info.yaml"))
    with tempfile.TemporaryDirectory() as d:
        for f in files:
            with open(os.path.join(d, f), "w") as o:
                o.write(get("src/" + f))
        script = (f"read_verilog -sv {' '.join(files)}; hierarchy -top {top}; proc; flatten; "
                  "opt_clean; check")
        r = subprocess.run([yosys, "-p", script], cwd=d, capture_output=True, text=True)
    out = r.stdout + r.stderr
    if r.returncode != 0:
        print("\n".join(out.splitlines()[-8:]))
        print(f"LOOP_CHECK ERROR (yosys exit {r.returncode})")
        return 2
    loops = [ln.strip() for ln in out.splitlines() if "found logic loop" in ln]
    detail = [ln.rstrip() for ln in out.splitlines() if re.search(r"^\s+(cell|wire) ", ln)]
    for ln in loops:
        print(ln)
    for ln in detail[:40]:
        print(ln)
    what = f"{a.rev or 'work tree'} of {tree}, top {top}, {len(files)} files"
    if loops:
        print(f"LOOP_CHECK FAIL ({len(loops)} logic loops; {what})")
        return 1
    print(f"LOOP_CHECK PASS (0 logic loops; {what})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

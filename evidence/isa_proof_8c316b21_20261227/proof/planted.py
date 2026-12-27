# 변이 시험 캠페인의 회로 변경 하나하나에 증명 전체를 돌려, 증명이 무엇을 보고 무엇을 못 보는지 표로 만드는 스크립트
"""Usage: planted.py MUTANTS.json ACCOUNT.tsv OUTDIR [--jobs N] [--ids a,b,...] [--keep]
MUTANTS.json  evidence/mutation_v4_042dc351_20261227/data/mutants.json (positions in the source files of that tree)
ACCOUNT.tsv   evidence/mutation_open252_8c316b21_20261227/account_1650.tsv (what the tests said about each change)
Environment: SRC (the unchanged circuit), MODEL (the model with the readings).
Every change of the five modules of the core but pe_pad (it has proofs of its own) is made in a copy of the circuit, and
the whole proof runs on the copy, for both harts: all 65,536 words, any word while the hart does not run, the
invariants, the two kinds of reset (9 runs)."""
import argparse
import collections
import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.path.join(HERE, "..", "changed_circuits.tsv")
MODULES = ("pe_core", "pe_hart_regs", "pe_tickgen", "pe_rf")
# Yosys refuses four of the changed circuits as they are. Each gets another text that does the same where the proof looks:
# pe_core_099, pe_core_140: the same output of both tick generators drives one wire. In Verilog an output drives one way
#   only, but Yosys makes one net of both sides of a port. So the output that the change has moved is left open.
#   099: nothing reads that wire. 140: the wire of hart 0 has no driver, as after the change; that the wire of hart 1 has
#   two is left out, so the proof judges a circuit with half of the damage.
# pe_rf_009, pe_tickgen_019: the reset is turned around, and no flip-flop can do that. In a clock with rst_n = 1 the changed
#   text loads the reset value; so does a register that has no reset edge.
OTHER_TEXT = {
    "pe_core_099": (".tick (tg_tick_h[1]),\n      .ready(tg_ready_h[0]),", ".tick (),\n      .ready(tg_ready_h[0]),"),
    "pe_core_140": (".late (tg_late_h[1])\n`ifdef FORMAL", ".late ()\n`ifdef FORMAL"),
    "pe_rf_009": ("always @(posedge clk or negedge rst_n) begin\n        if (rst_n) word", "always @(posedge clk) begin\n        if (rst_n) word"),
    "pe_tickgen_019": ("always @(posedge clk or negedge rst_n) begin\n    if (rst_n) begin", "always @(posedge clk) begin\n    if (rst_n) begin"),
}


def one(m, a):
    t0 = time.time()
    d = os.path.join(a.out, m["id"])
    src = os.path.join(d, "src")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(src)
    for f in MODULES + ("pe_pad",):
        shutil.copy(os.path.join(os.environ["SRC"], f + ".v"), src)
    path = os.path.join(src, m["file"])
    text = open(path).read()
    for (s, e, new), old in sorted(zip(m["edits"], m["olds"]), key=lambda x: -x[0][0]):
        if old:
            assert text[s:e] == old, (m["id"], old, text[s:e])
        text = text[:s] + new + text[e:]
    if m["id"] in OTHER_TEXT:
        assert text.count(OTHER_TEXT[m["id"]][0]) == 1, m["id"]
        text = text.replace(*OTHER_TEXT[m["id"]])
    open(path, "w").write(text)
    env = {k: v for k, v in os.environ.items() if k != "CORE"}
    env["SRC"] = src
    out = ""
    for cmd in (["run_groups.py", os.path.join(d, "g"), "--groups", "every,idle", "--defs=-D ALL_WORDS", "--timeout", "1800"],
                ["run_state.py", os.path.join(d, "s")]):
        out += subprocess.run([sys.executable, os.path.join(HERE, cmd[0])] + cmd[1:], capture_output=True, text=True, env=env).stdout
    open(os.path.join(d, "result.txt"), "w").write(out)
    by, names, odd = [], collections.Counter(), []
    for ln in out.splitlines():
        w = ln.split()
        if w and w[0] in ("GROUP", "STATE") and len(w) >= 5 and w[4] == "s":
            if w[2] == "FAIL":
                by.append(w[1])
                names.update(w[5:])
            elif w[2] != "PASS":
                odd.append(w[1] + ":" + w[2])
    n = len(re.findall(r"^(?:GROUP|STATE) \S+ +\S+ +[\d.]+ s", out, re.M))
    if not a.keep:
        for sub in ("g", "s"):
            shutil.rmtree(os.path.join(d, sub), ignore_errors=True)
    return m, by, list(names), odd, n, time.time() - t0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mutants")
    p.add_argument("account")
    p.add_argument("out")
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--ids", default="")
    p.add_argument("--keep", action="store_true")
    a = p.parse_args()
    acc = {ln.split("\t")[0]: ln.rstrip("\n").split("\t") for ln in open(a.account)}
    ms = [m for m in json.load(open(a.mutants))["mutants"] if m["module"] in MODULES]
    if a.ids:
        ms = [m for m in ms if m["id"] in a.ids.split(",")]
    os.makedirs(a.out, exist_ok=True)
    rows, seen = [], 0
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for m, by, names, odd, n, dt in ex.map(lambda m: one(m, a), ms):
            r = "seen" if by else "NOT_SEEN" if not odd and n == 9 else "NO_ANSWER"
            seen += r == "seen"
            c = (acc.get(m["id"]) or ["", "", "not in the account"])[2]
            rows.append([m["id"], m["module"], str(m["line"]), m["op"], m["desc"].replace("\t", " ").replace("\n", " "), r,
                         " ".join(by), " ".join(names), " ".join(odd), c])
            print(f"CHANGE {m['id']:17s} {r:9s} {dt:6.0f} s  {len(by)} runs  {' '.join(names)[:120]}  [{c}]", flush=True)
            with open(os.path.join(a.out, "planted.tsv"), "w") as fd:
                fd.write("change\tmodule\tline\tkind\twhat changes\tproof\truns that fail\tcomparisons that fail\truns without an answer\tcampaign\n")
                fd.writelines("\t".join(x) + "\n" for x in rows)
    # the same result as in the table of this folder: seen or not, and by the same checks
    table = {w[0]: (w[5] == "seen", set(w[6].split())) for w in (ln.rstrip("\n").split("\t") for ln in open(TABLE))}
    other = [r[0] for r in rows if table.get(r[0]) != (r[5] == "seen", set(r[7].split())) or r[5] == "NO_ANSWER"]
    print(f"CHANGED {'PASS' if not other else 'FAIL'} ({seen} of {len(rows)} seen; not as in changed_circuits.tsv: {' '.join(other) or 'none'})", flush=True)
    sys.exit(bool(other))


if __name__ == "__main__":
    main()

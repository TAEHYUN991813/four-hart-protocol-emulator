#!/usr/bin/env python3
# 시험을 통과한 변이 모듈이 원본과 형식적으로 같은지 Yosys equiv_* 로 증명하는 검사기
"""Formal equivalence check of one mutated module against the original.

The mutated module (with its submodules flattened in) is compared with the original by
register correspondence: equiv_make matches the ports and every flip-flop output by
name, equiv_simple and a one-step equiv_induct then try to prove every match. Names of
other internal wires are hidden first, so a difference that is masked before any
flip-flop or port does not count.

One-step induction is a statement about a single clock step from any state in which
the matched signals agree, so it holds for any clocking (the design has falling-edge
flip-flops too) and any reset timing. "equivalent" requires 0 unproven matches.

What the check cannot open is cut out of both copies: the SRAM macros and the delay taps
(pe_dly_tap). Every input pin of such a cell, also one tied to a constant, becomes an output
that must match, and its outputs become inputs that both copies share. Up to 2026-12-27 the
check compared only the macro pins that a wire drives and read a delay tap as a plain wire,
so it called three mutants "equivalent" that are not: pe_progmem_001 (a constant pin of the
memory), pe_dly_000 and pe_dly_003 (which line delays: with taps of no delay the calibration
never comes into its range and every line stays bypassed).

Result: ("equivalent" | "not_proven" | "error", detail).

Usage (stand-alone): mutequiv.py --mutants FILE --id ID [--work DIR]
"""

import argparse
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
YOSYS = os.environ.get("MUT_YOSYS", os.path.join(
    REPO, "..", "..", "04_LOCAL_FLOW", "venv", "bin", "yowasp-yosys"))

# test/Makefile PROJECT_SOURCES and the port-only SRAM blackboxes
FILES = ["project.v", "pe_core.v", "pe_tickgen.v", "pe_hart_regs.v", "pe_ffmem.v", "pe_rf.v",
         "pe_shm.v", "pe_progmem.v", "pe_progmem1k.v", "pe_fifo.v", "pe_capture.v",
         "pe_hostif.v",
         "pe_pel.v", "pe_dly.v", "pe_dbg.v", "pe_mbist.v", "pe_mbist_col.v", "pe_pblock.v", "pe_pad.v", "pe_pulse.v",
         "pe_frule.v", "pe_sym.v",
         "RM_IHPSG13_1P_512x16_c2_bm_bist.v", "RM_IHPSG13_1P_1024x16_c2_bm_bist.v"]
TOP = {"project": "tt_um_taehyun9999_protocol_emulator"}
# pe_ffmem is generic; it is checked at each parameter set the design uses.
PARAMS = {"pe_ffmem": [{"WIDTH": 8, "DEPTH": 16, "ABITS": 4},
                       {"WIDTH": 8, "DEPTH": 128, "ABITS": 7},
                       {"WIDTH": 16, "DEPTH": 64, "ABITS": 6}],
          # the chip has collars of both sizes and shared-SRAM units with and without line
          # writers (project.v u_mbc0..4, u_shm and u_shm1)
          # v4 (commit 042dc351): project.v 327 and 339 BIG 1 FIRST 1, 331, 335 and 343 BIG 0
          "pe_mbist_col": [{"BIG": 0, "FIRST": 0}, {"BIG": 1, "FIRST": 1}],
          # project.v 694 u_pblock (default ADV 1) and 780 u_pblock1 (ADV 0)
          "pe_pblock": [{"ADV": 1}, {"ADV": 0}],
          "pe_shm": [{"LINE": 1}, {"LINE": 0}]}
# cells that are cut out: the SRAM macros and one tap of a delay line
CUT = ["RM_IHPSG13_1P_512x16_c2_bm_bist", "RM_IHPSG13_1P_1024x16_c2_bm_bist", "pe_dly_tap"]
# tops whose hierarchy holds such a cell (the top level, the shared-SRAM unit with its
# wrapper, the program memories, the delay lines)
CUT_TOPS = {"tt_um_taehyun9999_protocol_emulator", "pe_shm", "pe_sram512bm", "pe_progmem",
            "pe_progmem1k", "pe_dly", "pe_dly_line", "pe_dly_chain"}
TIMEOUT_S = 900
RUN = subprocess.run  # mutrun.py puts its own starter here, so a stop also ends yosys


def prep(src_dir, top, params, name):
    files = " ".join(f"{src_dir}/{f}" for f in FILES)
    chp = "".join(f" -chparam {k} {v}" for k, v in params.items())
    lines = [
        f"read_verilog -sv {files}",
        "blackbox pe_dly_tap",
        f"hierarchy -top {top}{chp}",
        "proc",
        "flatten",
    ]
    if top in CUT_TOPS:
        # Every input pin of a cut cell, constants too, becomes an output that must match, its
        # outputs become inputs shared by both designs (same inputs, same word or edge).
        lines += [f"expose -evert t:{c}" for c in CUT]
        lines += ["setundef -undriven -expose"]
    lines += [
        "select -set ffq t:$*ff* t:$*latch* %u %co:+[Q] w:* %i",
        "select -set keep @ffq x:* %u",
        "rename -hide w:* @keep %d",
        f"rename {top} {name}",
        f"design -stash {name}",
    ]
    return lines


def script(top, params):
    return "\n".join(
        prep("gold_src", top, params, "gold") + prep("gate_src", top, params, "gate") + [
            "design -copy-from gold -as gold gold",
            "design -copy-from gate -as gate gate",
            "equiv_make gold gate equiv",
            "hierarchy -top equiv",
            "async2sync",
            "equiv_struct",
            "equiv_simple -undef",
            "equiv_induct -undef -seq 1",
            "equiv_status -assert",
        ]) + "\n"


def check(mutant, mut_src_dir, work_dir, orig_src_dir=None):
    mod = mutant["module"]
    orig_src_dir = orig_src_dir or os.path.join(REPO, "src")
    # yowasp-yosys (WebAssembly) reliably sees only paths below its working directory,
    # so both source trees are copied there and named relatively.
    if os.path.exists(work_dir):
        shutil.rmtree(work_dir)
    os.makedirs(work_dir)
    for d, name in ((orig_src_dir, "gold_src"), (mut_src_dir, "gate_src")):
        os.makedirs(os.path.join(work_dir, name))
        for f in FILES:
            shutil.copy2(os.path.join(d, f), os.path.join(work_dir, name, f))
    top = TOP.get(mod, mod)
    for k, params in enumerate(PARAMS.get(mod, [{}])):
        with open(os.path.join(work_dir, f"equiv{k}.ys"), "w", encoding="utf8") as fh:
            fh.write(script(top, params))
        try:
            p = RUN([YOSYS, "-q", "-l", f"equiv{k}.log", "-s", f"equiv{k}.ys"], cwd=work_dir,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, text=True, timeout=TIMEOUT_S)
        except subprocess.TimeoutExpired:
            return "not_proven", f"timeout after {TIMEOUT_S} s"
        out = p.stdout.strip().splitlines()
        if p.returncode != 0:
            last = out[-1] if out else ""
            if "unproven $equiv" in last:
                return "not_proven", last[:200] + (f" (params {params})" if params else "")
            return "error", next((ln for ln in out if "ERROR" in ln), last or f"exit code {p.returncode}")[:300]
    shutil.rmtree(work_dir, ignore_errors=True)
    return "equivalent", "all matched ports and flip-flops proven"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mutants", required=True)
    ap.add_argument("--id", required=True, nargs="+")
    ap.add_argument("--work", default="equiv_work")
    a = ap.parse_args()
    sys.path.insert(0, HERE)
    from mutrun import apply_mutant
    with open(a.mutants, encoding="utf8") as fh:
        muts = {m["id"]: m for m in json.load(fh)["mutants"]}
    for i in a.id:
        m = muts[i]
        d = os.path.join(a.work, i)
        src = os.path.join(d, "src")
        if os.path.exists(src):
            shutil.rmtree(src)
        shutil.copytree(os.path.join(REPO, "src"), src)
        apply_mutant(src, m)
        res, detail = check(m, src, os.path.join(d, "yosys"))
        print(i, res, detail)


if __name__ == "__main__":
    main()

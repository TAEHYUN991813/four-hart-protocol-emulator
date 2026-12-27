#!/usr/bin/env python3
# 명령 묶음마다 증명 파일을 만들고 풀이기를 돌려, 묶음 하나에 결과 한 줄을 내는 스크립트
"""Usage: run_groups.py OUTDIR [--groups alu,sys,...] [--harts 0,1] [--jobs N] [--solver bitwuzla] [--steps 3]
                       [--defs "-D X ..."] [--traces] [--timeout s]

For every group and hart: one SMT2 file (mk_smt2.sh), one bounded run of 3 clocks from any state (clock A, clock B, the
state after them). PASS means: no state, word of the group and inputs exist for which a comparison fails.
Environment: SRC, CORE, MODEL as in mk_smt2.sh.
"""
import argparse
import concurrent.futures as cf
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
# name: (mask of opcodes, the hart executes)
GROUPS = {
    "alu":    (0x001E, 1),   # ldi addi cmpi, ALU
    "sys":    (0x0001, 1),   # opcode 0: nop halt twait tget cap pelsel rxarm txframe rxwait rxbytes tpre evs evc
    "branch": (0x0060, 1),   # branches, call, ret, jtab, djnz
    "pin":    (0x0080, 1),   # low high rel shout shin rdp wrp woe gpo gpi and their .h forms
    "wait":   (0x0100, 1),   # waitp waitp2 waitm waite
    "timer":  (0x0600, 1),   # tset tsetr
    "fifo":   (0x0800, 1),   # rxb txb rxp txp
    "launch": (0x1000, 1),   # plaunch plaunchr
    "mem":    (0x2000, 1),   # ld st
    "crc":    (0x4000, 1),   # crc crcset crcpoly crcgh crcgl
    "ext":    (0x8000, 1),   # ljmp lcall ldx stx dlyw dlyr pelper tfn tfk tfm twait.f pbread pbwrite
    "idle":   (0xFFFF, 0),   # any word while the hart does not run
    "every":  (0xFFFF, 1),   # all groups in one run: a check of the masks above, and shorter for the changed circuits
}


def one(job):
    out, group, hart, a = job
    tag = f"{group}_h{hart}"
    base = os.path.join(out, tag)
    mask, runs = GROUPS[group]
    t0 = time.time()
    r = subprocess.run([os.path.join(HERE, "mk_smt2.sh"), base + ".smt2", str(hart), str(mask), str(runs)] + a.defs.split(),
                       capture_output=True, text=True)
    if r.returncode:
        return tag, "BUILD_ERROR", [r.stderr[-400:]], time.time() - t0
    cmd = ["yosys-smtbmc", "-s", a.solver, "--noprogress", "--presat", "--keep-going", "-t", str(a.steps)]
    if a.traces:
        cmd += ["--dump-vcd", base + "_%.vcd"]
    try:
        r = subprocess.run(cmd + [base + ".smt2"], capture_output=True, text=True, timeout=a.timeout)
        text = r.stdout + r.stderr
    except subprocess.TimeoutExpired as e:
        text = (e.stdout or b"").decode() + "\nTIMEOUT\n"
    open(base + ".log", "w").write(text)
    failed = sorted(set(re.findall(r"Assert failed in isa_proof: (\S+)", text)))
    st = "PASS" if "Status: PASSED" in text else "FAIL" if "Status: FAILED" in text else "NO_STATUS"
    if "PREUNSAT" in text or "Assumptions are unsatisfiable" in text:
        st = "EMPTY"
    return tag, st, failed, time.time() - t0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("--groups", default=",".join(g for g in GROUPS if g != "every"))
    p.add_argument("--harts", default="0,1")
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--solver", default="bitwuzla")
    p.add_argument("--steps", type=int, default=3)
    p.add_argument("--defs", default="")
    p.add_argument("--traces", action="store_true")
    p.add_argument("--timeout", type=float, default=1800)
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    jobs = [(a.out, g, int(h), a) for g in a.groups.split(",") for h in a.harts.split(",")]
    bad = 0
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for tag, st, failed, dt in ex.map(one, jobs):
            bad += st != "PASS"
            print(f"GROUP {tag:10s} {st:8s} {dt:6.1f} s  {' '.join(failed)}", flush=True)
    print(f"GROUPS {'PASS' if not bad else 'FAIL'} ({len(jobs) - bad} of {len(jobs)})", flush=True)
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()

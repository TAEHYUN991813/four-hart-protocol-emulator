#!/usr/bin/env python3
# RTL 을 일부러 약하게 만든 사본과 틀린 모델로 차등 시험이 FAIL 하는지 확인하는 대조군 실행기
"""Control runs for test_iss_diff.py: each mutant is a copy of src/ in a temporary folder
with one deliberate change; the differential test must FAIL on every one. A last control
puts a wrong meaning into the model (ISS_MODEL_BUG) with the real RTL, which must FAIL too.
The repository's src/ is never touched.

Usage (from test/, with the cocotb venv active):
    python3 iss_mutants.py [--tmp DIR] [--seeds 0-79] [--jobs 3] [--only NAME,...]
"""
import argparse
import concurrent.futures as cf
import glob
import os
import re
import shutil
import subprocess
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "src")

# name: (file, original text, mutated text, what it breaks)
MUTANTS = {
    "shr_carry": ("pe_core.v", "c_d      = rd_val[0];", "c_d      = rd_val[1];",
                  "flag: shr puts bit 1 instead of bit 0 into C"),
    "djnz_predec": ("pe_core.v", "if (sum[7:0] != 8'd0) pc_d = pc_tgt;",
                    "if (rd_val != 8'd0) pc_d = pc_tgt;",
                    "djnz boundary: tests the count before the decrement (one pass more)"),
    "twait_end": ("pe_core.v", "wire tmr_zero = (tmr_q[15:1] == 15'd0);",
                  "wire tmr_zero = (tmr_q == 16'd0);",
                  "timer: a period ends one tick late (twait, waitp.to)"),
    "fifo_depth3": ("pe_fifo.v", "assign full  = full_q;",
                    "assign full  = (count == 3'd3);",
                    "host FIFOs hold three bytes instead of four"),
    "shout_od": ("pe_core.v",
                 "oe_d  = shout_b ? (oe_q & ~pin_mask) : (oe_q | pin_mask);",
                 "oe_d  = shout_b ? (oe_q | pin_mask) : (oe_q & ~pin_mask);",
                 "pins: shout.od drives low for a 1 and releases for a 0"),
    "pin_high_wins": ("pe_core.v", "8'd0 : (drive_high & ~drive_low);",
                      "8'd0 : drive_high;",
                      "pins: a high of one hart wins over a low of the other"),
    "pad_up_both": ("pe_pad.v", "wire [7:0] up_first   = ~pin_oe",
                    "wire [7:0] up_first   = 8'd0 & ~pin_oe",
                    "pads: release -> high changes the output and the enable at one edge"),
    "waitp2_c_first": ("pe_core.v", "if (ins[5] && !ins[3]) c_d = pin2_hit;",
                       "if (ins[5] && !ins[3]) c_d = !pin2_hit;",
                       "waitp2: C names the first pin instead of the second"),
    "pin_shared_oe": ("pe_core.v", "wire [7:0]  oe_q  = oeA;",
                      "wire [7:0]  oe_q  = slot ? oeB : oeA;",
                      "pins: hart 1 starts from hart 0's enables (one shared enable view)"),
    "adc_no_cin": ("pe_core.v", "{8'd0, is_sub ^ use_c}", "{8'd0, is_sub}",
                   "adc/sbc/cpc ignore the carry in"),
    "par_7bit": ("pe_core.v", "c_d = ^rf_wdata;", "c_d = ^rf_wdata[6:0];",
                 "par leaves bit 7 out of the parity"),
    "jtab_no_plus1": ("pe_core.v", "pc_q[8:0] + {1'b0, rs_val} + 9'd1}",
                      "pc_q[8:0] + {1'b0, rs_val}}",
                      "jtab lands one word early"),
    "tpre_ignored": ("pe_core.v", "!frz_q && ptick)", "!frz_q)",
                     "timer: the count drops every tick whatever the prescale"),
    "dm_map_a0": ("project.v", "(dm_addr >= 8'hA0);", "(dm_addr >= 8'hA1);",
                  "address map: byte 0xA0 goes to the frame buffer instead of data byte 32"),
    "ljmp_9bit": ("pe_core.v", "          pc_d = ins[9:0];", "          pc_d = {pc_q[9], ins[8:0]};",
                  "ljmp/lcall stay in the segment of the PC (branch int5)"),
    "ldx_page0": ("project.v", "dm_x ? {dm_page, dm_addr}", "dm_x ? {2'b00, dm_addr}",
                  "ldx/stx ignore the page: every page is page 0 (branch int5)"),
}
MODEL_BUG = ("model_sub_carry", "sub_carry", "model: sub sets C when a > b (no RTL change)")


def run(name, src_dir, env_extra, args, tmp):
    out = os.path.join(tmp, name)
    os.makedirs(out, exist_ok=True)
    results = os.path.join(out, "results.xml")
    cmd = ["make", "-s", "COCOTB_TEST_MODULES=test_iss_diff", f"COCOTB_TESTCASE={args.test}",
           "FST=-none",
           f"SRC_DIR={src_dir}", f"SIM_BUILD={os.path.join(out, 'sim_build')}",
           f"COCOTB_RESULTS_FILE={results}", f"ISS_SEEDS={args.seeds}",
           f"ISS_OUT={os.path.join(out, 'iss')}"] + [f"{k}={v}" for k, v in env_extra.items()]
    t0 = time.time()
    with open(os.path.join(out, "log.txt"), "w") as log:
        subprocess.run(cmd, cwd=HERE, stdout=log, stderr=subprocess.STDOUT)
    secs = time.time() - t0
    if not os.path.exists(results):
        return name, "ERROR (no results: did it build?)", secs, ""
    xml = open(results).read()
    fails = glob.glob(os.path.join(out, "iss", "fail_seed*.txt"))
    first = ""
    if fails:
        with open(fails[0]) as f:
            first = f.readline().strip()
    if "<failure" in xml:
        return name, "FAIL (detected)", secs, first
    return name, "PASS (NOT detected)", secs, first


def make_mutant(name, tmp):
    fname, old, new, _ = MUTANTS[name]
    dst = os.path.join(tmp, name, "src")
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(SRC, dst)
    path = os.path.join(dst, fname)
    text = open(path).read()
    n = text.count(old)
    if n != 1:
        raise SystemExit(f"{name}: expected one '{old}' in {fname}, found {n}")
    with open(path, "w") as f:
        f.write(text.replace(old, new))
    return dst


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tmp", help="work folder (default: a new temporary folder)")
    ap.add_argument("--seeds", default="0-79")
    ap.add_argument("--jobs", type=int, default=3, help="parallel simulations (at most 4)")
    ap.add_argument("--only", help="comma separated mutant names (and/or model_sub_carry)")
    ap.add_argument("--test", default="test_iss_random",
                    help="cocotb test(s) to run, comma separated (default: the random test)")
    args = ap.parse_args()
    tmp = args.tmp or tempfile.mkdtemp(prefix="iss_mutants_")
    os.makedirs(tmp, exist_ok=True)
    names = list(MUTANTS) + [MODEL_BUG[0]]
    if args.only:
        names = [n for n in names if n in args.only.split(",")]
    jobs = []
    for name in names:
        if name == MODEL_BUG[0]:
            jobs.append((name, os.path.abspath(SRC), {"ISS_MODEL_BUG": MODEL_BUG[1]}))
        else:
            jobs.append((name, make_mutant(name, tmp), {}))
    print(f"work folder {tmp}, seeds {args.seeds}, test {args.test}")
    rows = []
    with cf.ThreadPoolExecutor(max_workers=min(args.jobs, 4)) as ex:
        futs = [ex.submit(run, n, s, e, args, tmp) for n, s, e in jobs]
        for fut in cf.as_completed(futs):
            rows.append(fut.result())
            print(f"  {rows[-1][0]:16s} {rows[-1][1]:22s} {rows[-1][2]:6.0f} s  {rows[-1][3]}",
                  flush=True)
    desc = {n: MUTANTS[n][3] for n in MUTANTS}
    desc[MODEL_BUG[0]] = MODEL_BUG[2]
    print("\n| Control | Change | Result | First mismatch |")
    print("|---|---|---|---|")
    for name, res, secs, first in sorted(rows, key=lambda r: names.index(r[0])):
        m = re.match(r"seed (\d+): mismatch at edge (\d+) .*?: (.*)", first)
        where = f"seed {m.group(1)}, edge {m.group(2)}: {m.group(3)}" if m else first
        print(f"| {name} | {desc[name]} | {res} | {where} |")
    bad = [r for r in rows if not r[1].startswith("FAIL")]
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()

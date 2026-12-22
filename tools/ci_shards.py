#!/usr/bin/env python3
# cocotb 모듈을 지난 회귀의 실행 시간으로 묶어 GitHub Actions matrix 용 shard 목록(.github/ci_shards.json)을 만드는 도구
"""Shard plan and module runner for the `test_all` workflow. Python 3, no other package.

  ci_shards.py write [--budget S]   write .github/ci_shards.json
  ci_shards.py check                exit 1 unless the committed plan lists every module of
                                    test/ exactly once and every module with a test bench of
                                    its own is in RUNS (run by the workflow before the matrix)
  ci_shards.py print                the plan as a table
  ci_shards.py runs [MODULE ...]    the make command of every run of the modules (default all)
  ci_shards.py run --all | MODULE ...
                                    run them in test/, one after another; log and results.xml
                                    of each run go to test/out/<run>.log and .xml, one line per
                                    run to test/out/summary.txt; exit 1 if a run has a failing
                                    test, no test, or no results.xml

Most modules run with the chip's test/Makefile. A module whose second line says
"Run with test/Makefile.<x>" has a test bench of its own and is listed in RUNS with the
make arguments of each of its runs. The workflow, the loop of README.md and `run` all take
their commands from RUNS, so a module cannot run with the wrong Makefile in one of them.

Times come from evidence/regression_698c6c5_20261113/summary.tsv (test_time_s on the
author's machine, the full regression of branch int5b, at most five modules at a time).
A module without a time there takes its time from MEASURED_S (a single run of it, named in
the comment) or else gets 300 s.
Modules are packed first-fit, longest first, into shards of at most --budget seconds
(default 2400); a module longer than the budget is a shard of its own.
"""
import ast
import glob
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SUMMARY = os.path.join(ROOT, "evidence", "regression_698c6c5_20261113", "summary.tsv")
PLAN = os.path.join(ROOT, ".github", "ci_shards.json")
DEFAULT_S = 300
# Modules newer than SUMMARY with one measured run: seconds and where the time comes from.
MEASURED_S = {
    "test_four_board": 909,   # fpga/zcu104_demo/four_harts/README.md, simulation of 2026-11-23
    "test_four_board_v2": 1943,   # fpga/zcu104_demo/four_harts/README.md, version 2, simulation of 2026-11-23
    # 4b (2026-11-30), one run each on the work tree of sub3/usb4b_fwc, three simulations at a time
    "test_usb_pb_fw": 1087,
    "test_usb_pb_probe": 158,
    "test_usb_pb_rx_cases": 392,
    "test_usb_pb_rx_flush": 298,
    "test_two_pb": 40,   # three tests, a single run of 2026-12-01 (34 s on the author's machine)
    # v2 C1/C2 (2026-12-20), a single run each on the work tree of branch v2/c1c2-20261220
    "test_v2_c1": 7,
    "test_v2_c2": 4,
}
MAKE = "make -B NODUMP=1"

# Modules with a test bench of their own: (run name, make arguments) for each run.
RUNS = {
    "test_mbist": [("test_mbist.pdk", "-f Makefile.mbist MODEL=pdk"),
                   ("test_mbist.fault", "-f Makefile.mbist MODEL=fault")],
    "test_tickgen": [("test_tickgen", "-f Makefile.tickgen")],
    # the frame rules and the pulse sub-module on their own benches (tb_pe_frule.v, tb_pe_pulse.v):
    # missing here until 2026-12-01, so `runs` gave the chip Makefile and every test failed on x_we
    "test_pe_frule": [("test_pe_frule", "-f Makefile.frule")],
    "test_pe_pulse": [("test_pe_pulse", "-f Makefile.pulse")],
    # two chips on one CAN bus: the chip's Makefile with the bench tb2.v
    "test_can_j7": [("test_can_j7", "-f Makefile TB_TOP=tb2 COCOTB_TEST_MODULES=test_can_j7")],
    "test_su": [("test_su", "-f Makefile.su COCOTB_TEST_MODULES=test_su")],
    "test_su_model": [("test_su_model", "-f Makefile.su COCOTB_TEST_MODULES=test_su_model")],
    # line mode of the shift unit (absorption step 1) on tb_su
    "test_su_line": [("test_su_line", "-f Makefile.su COCOTB_TEST_MODULES=test_su_line")],
    "test_su_usb_ref": [("test_su_usb_ref", "-f Makefile.su COCOTB_TEST_MODULES=test_su_usb_ref")],
    # pin-level independent checker of the table mode (bit lengths, stuffing, data) on tb_su
    "test_su_pinchk": [("test_su_pinchk", "-f Makefile.su COCOTB_TEST_MODULES=test_su_pinchk")],
    "test_su_rxs": [("test_su_rxs", "-f Makefile.su COCOTB_TEST_MODULES=test_su_rxs")],
    "test_su_pair": [("test_su_pair", "-f Makefile.su COCOTB_TEST_MODULES=test_su_pair")],
    # EDGE receive settings of 4d+ on tb_su: tail words, slow lines, RXW in table mode
    "test_su_rx_tail": [("test_su_rx_tail", "-f Makefile.su COCOTB_TEST_MODULES=test_su_rx_tail")],
    "test_su_edge_slow": [("test_su_edge_slow", "-f Makefile.su COCOTB_TEST_MODULES=test_su_edge_slow")],
    "test_su_edge_stuff": [("test_su_edge_stuff", "-f Makefile.su COCOTB_TEST_MODULES=test_su_edge_stuff")],
    "test_su_edge_rz": [("test_su_edge_rz", "-f Makefile.su COCOTB_TEST_MODULES=test_su_edge_rz")],
    "test_su_tbl_rxw": [("test_su_tbl_rxw", "-f Makefile.su COCOTB_TEST_MODULES=test_su_tbl_rxw")],
    "test_su_tbl_slow": [("test_su_tbl_slow", "-f Makefile.su COCOTB_TEST_MODULES=test_su_tbl_slow")],
    # direct shift mode (SLNK bit 5 seg1, 4f): one clock a bit, on tb_su
    "test_su_fast": [("test_su_fast", "-f Makefile.su COCOTB_TEST_MODULES=test_su_fast")],
    # a TX flush leaves no next bit of a flushed entry, on tb_su
    "test_su_flush": [("test_su_flush", "-f Makefile.su COCOTB_TEST_MODULES=test_su_flush")],
    # the second Protocol Block (ADV = 0): its own check, and the G4 tests on it
    "test_su_adv0": [("test_su_adv0", "-f Makefile.su SU_ADV0=1 COCOTB_TEST_MODULES=test_su_adv0,test_su,test_su_pinchk,test_su_usb_ref,test_su_model")],
    # units alone at their ports, for the gaps the mutation campaign MUT6 found
    "test_shm_unit": [("test_shm_unit", "-f Makefile.shmunit")],
    # 10BASE-T on the Protocol Block (step 4): the chip's Makefile with the pin map of tb.v ETH_PB and
    # the host procedure of test/eth_pb_mode.py in front of the unchanged tests
    "test_eth": [("test_eth", "-f Makefile ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_eth")],
    "test_eth_rx": [("test_eth_rx", "-f Makefile ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_eth_rx")],
    "test_net": [("test_net", "-f Makefile ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_net")],
    "test_udp": [("test_udp", "-f Makefile ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_udp")],
    # the duty sweep: its 10BASE-T tests on the Protocol Block as above, its USB test without it
    "test_clock_duty": [("test_clock_duty", "-f Makefile COCOTB_TEST_MODULES=test_clock_duty"),
                        ("test_clock_duty.eth", "-f Makefile ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_clock_duty")],
    # arm requests not taken: its 10BASE-T test on the Protocol Block as above (673d7496 left it out
    # of these runs), the others without it
    "test_rx_arm_void": [("test_rx_arm_void", "-f Makefile COCOTB_TEST_MODULES=test_rx_arm_void"),
                         ("test_rx_arm_void.eth", "-f Makefile ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_rx_arm_void")],
    # symbol layer pe_sym alone (G12, plan 28.4); not yet in the chip
    "test_pe_sym": [("test_pe_sym", "-f Makefile.sym")],
    # v2 C2 pin contention flags: the chip's Makefile with the wired-AND line model of tb.v (WAND_BUS)
    "test_v2_c2": [("test_v2_c2", "-f Makefile WAND=1 COCOTB_TEST_MODULES=test_v2_c2")],
}


def runs(m):
    return RUNS.get(m, [(m, f"COCOTB_TEST_MODULES={m}")])


def named_benches(m):
    """The test/Makefile.<x> names in the first 25 lines of the module or anywhere in its docstring
    (read with ast). Both: the docstring alone missed six modules that name their Makefile in the
    head comments (test_mbist, test_tickgen, ...), the first lines alone missed test_su_pinchk,
    which names Makefile.su after line 25 (sub2 review and director, 2026-12-01)."""
    with open(os.path.join(ROOT, "test", m + ".py"), encoding="utf8") as f:
        text = f.read()
    head = "".join(text.splitlines(keepends=True)[:25])
    doc = ast.get_docstring(ast.parse(text)) or ""
    return sorted(set(re.findall(r"\b(Makefile\.\w+)", head + "\n" + doc)))


def own_bench(m):
    """The Makefile named on line 2 of the module, or None."""
    with open(os.path.join(ROOT, "test", m + ".py"), encoding="utf8") as f:
        head = f.readline() + f.readline()
    hit = re.search(r"Run with test/(Makefile\.\w+)", head)
    return hit.group(1) if hit else None


def run(mods):
    test = os.path.join(ROOT, "test")
    out = os.path.join(test, "out")
    os.makedirs(out, exist_ok=True)
    bad = []
    for m in mods:
        for name, args in runs(m):
            t0 = time.time()
            xml = os.path.join(test, "results.xml")
            if os.path.exists(xml):
                os.remove(xml)
            with open(os.path.join(out, name + ".log"), "w") as log:
                subprocess.run(f"{MAKE} {args}", shell=True, cwd=test, stdout=log, stderr=subprocess.STDOUT)
            n = f = k = 0
            if os.path.exists(xml):
                os.replace(xml, os.path.join(out, name + ".xml"))
                for tc in ET.parse(os.path.join(out, name + ".xml")).getroot().iter("testcase"):
                    n += 1
                    if tc.find("skipped") is not None:
                        k += 1
                    elif tc.find("failure") is not None or tc.find("error") is not None:
                        f += 1
                ok = n > 0 and f == 0
            else:
                ok = False
            line = (f"{name} {'ok' if ok else 'FAILED'} TESTS={n} PASS={n - f - k} FAIL={f} SKIP={k}"
                    f" wall_s={time.time() - t0:.0f}")
            print(line, flush=True)
            with open(os.path.join(out, "summary.txt"), "a") as sf:
                sf.write(line + "\n")
            if not ok:
                bad.append(name)
    if bad:
        sys.exit(f"failed runs: {' '.join(bad)}")


def modules():
    names = [os.path.basename(p)[:-3] for p in glob.glob(os.path.join(ROOT, "test", "test_*.py"))]
    return ["test"] + sorted(names)


def times():
    rows = [l.rstrip("\n").split("\t") for l in open(SUMMARY)]
    col = rows[0].index("test_time_s")
    t = {r[0]: int(r[col]) for r in rows[1:]}
    for m, sec in MEASURED_S.items():
        t.setdefault(m, sec)
    return t


def plan(budget):
    t = times()
    todo = sorted(modules(), key=lambda m: (-t.get(m, DEFAULT_S), m))
    shards = []
    for m in todo:
        s = t.get(m, DEFAULT_S)
        for sh in shards:
            if sh["seconds"] + s <= budget:
                sh["modules"].append(m)
                sh["seconds"] += s
                break
        else:
            shards.append({"modules": [m], "seconds": s})
    out = []
    for i, sh in enumerate(shards):
        out.append({"shard": f"{i + 1:02d}", "modules": " ".join(sh["modules"]), "seconds": sh["seconds"]})
    return {"budget_s": budget, "source": os.path.relpath(SUMMARY, ROOT), "default_s": DEFAULT_S,
            "total_s": sum(s["seconds"] for s in out), "include": out}


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "print"
    if cmd == "write":
        budget = int(sys.argv[sys.argv.index("--budget") + 1]) if "--budget" in sys.argv else 2400
        p = plan(budget)
        with open(PLAN, "w") as f:
            json.dump(p, f, indent=1)
            f.write("\n")
        print(f"{len(p['include'])} shards, {len(modules())} modules, {p['total_s']} s")
    elif cmd == "check":
        p = json.load(open(PLAN))
        listed = [m for s in p["include"] for m in s["modules"].split()]
        want = modules()
        bad = sorted(set(want) ^ set(listed)) + sorted(m for m in set(listed) if listed.count(m) > 1)
        if bad:
            sys.exit(f"CI_SHARDS FAIL: not listed exactly once: {bad} (run tools/ci_shards.py write)")
        own = {m: own_bench(m) for m in want}
        wrong = [m for m in want if own[m] and not all(own[m] in a for _, a in runs(m))]
        wrong += [m for m in RUNS if m not in want]
        wrong += [m for m in RUNS for _, a in RUNS[m] if not os.path.exists(os.path.join(ROOT, "test", a.split()[1]))]
        if wrong:
            sys.exit(f"CI_SHARDS FAIL: own test bench not run with its Makefile in RUNS: {sorted(set(wrong))}")
        # a module that names test/Makefile.<x> (first 25 lines or docstring) must run with it, and every test/Makefile.<x> must be
        # the Makefile of some run (2026-12-01: test_pe_frule and test_pe_pulse were left to the chip Makefile)
        mks = sorted(os.path.basename(x) for x in glob.glob(os.path.join(ROOT, "test", "Makefile.*")))
        unrun = [f"{m} ({x})" for m in want for x in named_benches(m) if x in mks and not any(x in a.split() for _, a in runs(m))]
        unrun += [f"{x} (no run uses it)" for x in mks if not any(x in a.split() for m in want for _, a in runs(m))]
        if unrun:
            sys.exit(f"CI_SHARDS FAIL: test bench Makefile not used by RUNS: {unrun}")
        nrun = sum(len(runs(m)) for m in want)
        print(f"CI_SHARDS PASS: {len(want)} modules ({nrun} runs) in {len(p['include'])} shards")
    elif cmd == "runs":
        for m in sys.argv[2:] or modules():
            for name, args in runs(m):
                print(f"{name}\t{MAKE} {args}")
    elif cmd == "run":
        run(modules() if sys.argv[2:] == ["--all"] else sys.argv[2:])
    else:
        p = json.load(open(PLAN))
        for s in p["include"]:
            print(f"{s['shard']}  {s['seconds']:5d} s  {s['modules']}")
        print(f"total {p['total_s']} s in {len(p['include'])} shards (budget {p['budget_s']} s)")


if __name__ == "__main__":
    main()

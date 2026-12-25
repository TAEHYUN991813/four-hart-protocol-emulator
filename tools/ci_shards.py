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
  ci_shards.py judge XML [TEST]     the verdict of one results.xml: pass, fail or missing
                                    (exit 0, 1, 2). With TEST (a run that picked one test with
                                    COCOTB_TESTCASE), only that test counts: cocotb 2.0 writes
                                    the tests it did not pick as skipped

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
    # blind 4 (2026-12-23, v2 RTL): per test, the longest real time of a passing run in the firmware
    # sessions' out/ logs and the final runs of final_judge.sh, added up per module; two to four
    # simulations at a time on the author's machine, so these are on the long side
    "test_ds1302_edge": 10970,
    "test_cbm_iec_edge": 10330,
    "test_amiga_kbd": 8950,
    "test_x10_tw523": 8840,
    "test_cbm_iec": 5160,
    "test_hdq_ext": 4640,
    "test_hdq": 4330,
    "test_x10_tw523_edge": 4220,
    "test_amiga_kbd_edge": 3010,
    "test_ds1302": 2580,
    "test_hdq_model": 10,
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
    # blind 3 (2026-12-14), one `ci_shards.py run` each (wall_s) on a git archive of the integration
    # branch: a second PC one simulation at a time, or the author's machine two at a time
    "test_pocsag_tx": 1669,   # second PC
    "test_pocsag_rx": 1614,   # second PC
    "test_pocsag_bound": 930,   # author's machine
    "test_tcp_echo": 889,   # author's machine
    "test_tcp_echo_bounds": 343,   # second PC
    "test_tcp_echo_judgecap": 121,   # second PC
    "test_seatalk1_tx": 1853,   # author's machine
    "test_seatalk1_rx": 1653,   # author's machine
    "test_psx_pad": 125,   # second PC
    "test_sbw": 171,   # second PC
    "test_tm1638": 95,   # second PC
    "test_tm1638_bound": 45,   # second PC
    "test_hx711": 130,   # second PC
    "test_hx711_bound": 284,   # second PC
    "test_rcmm": 2255,   # second PC
    # 2026-12-23, each test once, one simulation at a time on a loaded machine (load 65 to 100)
    "test_modbus256": 3665,
    "test_dmx512": 639,
    # r5 (2026-12-24): the registered runs of the sub2 sessions (GATE r5_*_sub2/RESULT), one module at a time;
    # test_i2c_pelwin on the second PC (slower), test_usb_fs_pb_reenum on the third
    "test_i2c_pelwin": 2380,
    "test_clkfollow": 273,
    "test_usb_fs_pb_reenum": 105,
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
    "test_su_rxs_end_e2": [("test_su_rxs_end_e2", "-f Makefile.su COCOTB_TEST_MODULES=test_su_rxs_end_e2")],
    "test_su_rxn_tail_reg": [("test_su_rxn_tail_reg", "-f Makefile.su COCOTB_TEST_MODULES=test_su_rxn_tail_reg")],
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
    "test_tcp_echo": [("test_tcp_echo", "-f Makefile ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_tcp_echo")],
    "test_tcp_echo_bounds": [("test_tcp_echo_bounds", "-f Makefile ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_tcp_echo_bounds")],
    "test_tcp_echo_judgecap": [("test_tcp_echo_judgecap", "-f Makefile ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_tcp_echo_judgecap")],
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


# Modules too long for one shard (the job limit of test_all.yaml is 350 minutes): their tests are
# split over runs (COCOTB_TESTCASE), and each run is a unit of the plan with its own time (seconds on the author's
# machine, from the same source as MEASURED_S, 2026-12-23). The last run of a module has no list:
# it takes every test the earlier runs do not name, so a test added later cannot fall out. `check`
# fails unless the runs select every test of the module exactly once.
SPLIT = {
    "test_mbus": [("test_mbus.p300", ["test_mbus_300"], 12840),
                  ("test_mbus.ack300", ["test_mbus_300_ack"], 6650),
                  ("test_mbus.a", ["test_mbus_faults", "test_mbus_repeat_after_time_limit"], 4400),
                  ("test_mbus.b", ["test_mbus_addresses", "test_mbus_fcb", "test_mbus_2400"], 5300),
                  ("test_mbus.rest", None, 3680)],
    "test_mbus_edge": [("test_mbus_edge.a", ["test_mbus_edge_longest_answer", "test_mbus_edge_choices",
                                             "test_mbus_edge_start_inside", "test_mbus_edge_4800"], 6967),
                       ("test_mbus_edge.b", ["test_mbus_edge_longest_foreign", "test_mbus_edge_1200",
                                             "test_mbus_edge_break"], 7254),
                       ("test_mbus_edge.c", ["test_mbus_edge_every_fault", "test_mbus_edge_600",
                                             "test_mbus_edge_baud_error"], 6352),
                       ("test_mbus_edge.rest", None, 5099)],
    "test_ds1302_edge": [("test_ds1302_edge.a", ["test_ds1302_edge_years", "test_ds1302_edge_write_over_change"], 6439),
                         ("test_ds1302_edge.rest", None, 4530)],
    "test_cbm_iec_edge": [("test_cbm_iec_edge.a", ["test_cbm_iec_edge_talk_cut", "test_cbm_iec_edge_listen_cut",
                                                   "test_cbm_iec_edge_listen_limits", "test_cbm_iec_edge_byte_values"], 5400),
                          ("test_cbm_iec_edge.rest", None, 4930)],
}


def module_tests(m):
    """The @cocotb.test functions of test/<m>.py, in file order (read with ast)."""
    tree = ast.parse(open(os.path.join(ROOT, "test", m + ".py"), encoding="utf8").read())
    names = []
    for n in tree.body:
        if isinstance(n, (ast.AsyncFunctionDef, ast.FunctionDef)):
            for d in n.decorator_list:
                f = d.func if isinstance(d, ast.Call) else d
                if isinstance(f, ast.Attribute) and f.attr == "test" and getattr(f.value, "id", "") == "cocotb":
                    names.append(n.name)
    return names + generated_tests(tree)


def generated_tests(tree):
    """Tests a module makes in a loop (r5, test_cbm_iec_edge): a top-level
    `CASES = {f.__name__[k:]: f for f in (a, b, ...)}` and `for _n, _c in CASES.items():
    globals()[f"<prefix>{_n}"] = ...`. Other ways of making tests are not seen (test_su_lmod)."""
    cases, out = {}, []
    for n in tree.body:
        if (isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
                and isinstance(n.value, ast.DictComp) and isinstance(n.value.key, ast.Subscript)
                and isinstance(n.value.key.slice, ast.Slice) and isinstance(n.value.generators[0].iter, ast.Tuple)):
            k = ast.literal_eval(n.value.key.slice.lower) if n.value.key.slice.lower else 0
            cases[n.targets[0].id] = [e.id[k:] for e in n.value.generators[0].iter.elts if isinstance(e, ast.Name)]
        elif (isinstance(n, ast.For) and isinstance(n.iter, ast.Call) and isinstance(n.iter.func, ast.Attribute)
              and n.iter.func.attr == "items" and getattr(n.iter.func.value, "id", "") in cases
              and isinstance(n.target, ast.Tuple)):
            var = n.target.elts[0].id
            for b in n.body:
                t = b.targets[0] if isinstance(b, ast.Assign) else None
                if (isinstance(t, ast.Subscript) and isinstance(t.value, ast.Call)
                        and getattr(t.value.func, "id", "") == "globals" and isinstance(t.slice, ast.JoinedStr)):
                    parts = t.slice.values
                    if (len(parts) == 2 and isinstance(parts[0], ast.Constant)
                            and isinstance(parts[1], ast.FormattedValue) and getattr(parts[1].value, "id", "") == var):
                        out += [parts[0].value + c for c in cases[n.iter.func.value.id]]
    return out


# Tests that skip by design under the default conditions (their skip= needs an environment variable;
# tools/sim_gap_allow.txt lists them as skipped). A run that names a test (COCOTB_TESTCASE) runs it even
# when its skip is true (llm-wiki concepts/cocotb-testcase-name-ignores-skip; x64 ADD2 failed so on
# test_cbm_iec_edge_debug), so the runs of a split module leave them out and `check` fails if one is named.
SKIP_BY_DESIGN = {"test_ds1302_edge_count_1000", "test_cbm_iec_edge_debug"}

def split_selection(m, split=None):
    """[(run name, tests)] of a split module; the run without a list gets the rest."""
    out, named = [], []
    for name, tests, _ in (split or SPLIT)[m]:
        if tests is None:
            tests = [t for t in module_tests(m) if t not in named and t not in SKIP_BY_DESIGN]
        named += tests
        out.append((name, list(tests)))
    return out


def split_problems(split=None):
    """Why the runs of a split module do not select each of its tests exactly once."""
    bad = []
    for m, entries in (split or SPLIT).items():
        rest = [i for i, (_, t, _) in enumerate(entries) if t is None]
        if rest != [len(entries) - 1]:
            bad.append(f"{m}: exactly one run, the last, must take the rest")
        have = module_tests(m)
        sel = [t for _, ts in split_selection(m, split) for t in ts]
        bad += [f"{m}: {t} is not a test of the module" for t in sel if t not in have]
        bad += [f"{m}: {t} selected twice" for t in sorted(set(sel)) if sel.count(t) > 1]
        bad += [f"{m}: {t} selected by no run" for t in have if t not in sel and t not in SKIP_BY_DESIGN]
        bad += [f"{m}: {t} skips by design and is named by a run" for t in sel if t in SKIP_BY_DESIGN]
    return bad


def runs(m):
    if m in SPLIT:
        # COCOTB_TESTCASE, a comma list of names: the Makefile puts COCOTB_TEST_FILTER into the
        # shell unquoted (test/README.md), so a regular expression with ( or | is a syntax error
        # there; COCOTB_TESTCASE is deprecated in cocotb 2.0 but works in 2.0.1, which
        # test/requirements.txt pins
        return [(name, f"-f Makefile COCOTB_TEST_MODULES={m} COCOTB_TESTCASE={','.join(ts)}")
                for name, ts in split_selection(m)]
    for mod in SPLIT:
        hit = [r for r in runs(mod) if r[0] == m]
        if hit:
            return hit
    return RUNS.get(m, [(m, f"COCOTB_TEST_MODULES={m}")])


SHELL_SPECIAL = set("()|$'\";&<>`\\")


def shell_problems(rs):
    """Runs whose make command does not pass bash -n once make has put it together. With
    cocotb-config, the recipe of `make -n` is split into commands and each goes through
    bash -n -c; without it (the docs workflow installs no cocotb), the same is done for the
    line cocotb's Makefile.sim builds, which puts COCOTB_* values into the shell unquoted
    (test/README.md). Returns (method, [(run, message)])."""
    import shlex
    import shutil
    test = os.path.join(ROOT, "test")
    use_make = shutil.which("cocotb-config") is not None
    bad = []
    for name, args in rs:
        if use_make:
            txt = subprocess.run(f"{MAKE} -n {args}", shell=True, cwd=test, capture_output=True, text=True).stdout
        else:
            words = shlex.split(args)
            txt = " ".join(w for w in words if "=" in w and w.split("=", 1)[0].startswith("COCOTB_")) + " true"
        cmds, cur = [], ""
        for line in txt.splitlines():
            if line.startswith(("make[", "make:")):
                continue
            cur = cur + line[:-1] + " " if line.endswith("\\") else cur + line
            if not line.endswith("\\"):
                cmds.append(cur)
                cur = ""
        for c in cmds:
            res = subprocess.run(["bash", "-n", "-c", c], capture_output=True, text=True)
            if res.returncode != 0 or res.stderr.strip():
                bad.append((name, res.stderr.strip().splitlines()[0][:160]))
                break
    return ("make -n" if use_make else "the Makefile.sim line"), bad


def shell_checked_runs():
    """The split runs and every run whose make arguments have a character the shell treats specially."""
    out = []
    for m in modules():
        for name, args in runs(m):
            if m in SPLIT or set(args) & SHELL_SPECIAL:
                out.append((name, args))
    return out


def units():
    """What the plan places in shards: a module, or one run of a split module."""
    return [name for m in modules() for name in ([n for n, _, _ in SPLIT[m]] if m in SPLIT else [m])]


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


def judge(xml, pick=None):
    """("pass" | "fail" | "missing", tests, passed, failed, skipped) of one results.xml.

    Without pick, a run passes when no test fails and at least one test passes: a test
    filter that selects nothing, or a module whose every test is skipped, ends with make
    status 0 and FAIL=0 (2026-12-23). With pick, only the testcase of that name counts
    (missing if absent or skipped): cocotb 2.0 lists the tests a COCOTB_TESTCASE run did not
    pick as skipped, so a count of tests is not a verdict (x64/PREREG_x64_ADD1.md, 2026-12-24).
    """
    if not os.path.exists(xml):
        return ("missing", 0, 0, 0, 0)
    n = f = k = 0
    state = None
    for tc in ET.parse(xml).getroot().iter("testcase"):
        n += 1
        if tc.find("skipped") is not None:
            k += 1
            st = "skipped"
        elif tc.find("failure") is not None or tc.find("error") is not None:
            f += 1
            st = "fail"
        else:
            st = "pass"
        if pick is not None and tc.get("name") == pick:
            state = st if state in (None, st) else "fail"
    if pick is not None:
        v = "missing" if state in (None, "skipped") else state
    else:
        v = "missing" if n == 0 else "fail" if f else "pass" if n - f - k > 0 else "missing"
    return (v, n, n - f - k, f, k)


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
            if os.path.exists(xml):
                os.replace(xml, os.path.join(out, name + ".xml"))
            v, n, _, f, k = judge(os.path.join(out, name + ".xml"))
            ok = v == "pass"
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


# Runs the default shard plan leaves out: longer than a job may take on the hosted runners at the
# speed ratio of the head of test_all.yaml. Its long job (input long) runs them; the record of each
# is a run on the author's machine. `check` fails if a name here is not a unit, or is in the plan.
LONG = {"test_mbus.p300"}
# The most a unit of the plan may take on the author's machine (the head of test_all.yaml: 9,500 x 1.72
# = 272 minutes against the job's 350); `check` fails if a unit outside LONG has a longer time.
CAP_S = 9500


def plan(budget):
    t = times()
    t.update({name: sec for m in SPLIT for name, _, sec in SPLIT[m]})
    todo = sorted((u for u in units() if u not in LONG), key=lambda m: (-t.get(m, DEFAULT_S), m))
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
        print(f"{len(p['include'])} shards, {len(modules())} modules ({len(units())} units), {p['total_s']} s")
    elif cmd == "check":
        p = json.load(open(PLAN))
        listed = [m for s in p["include"] for m in s["modules"].split()]
        want = modules()
        bad = sorted((set(units()) - LONG) ^ set(listed)) + sorted(m for m in set(listed) if listed.count(m) > 1)
        bad += [f"LONG {m}: not a unit" for m in sorted(LONG - set(units()))]
        tt = times()
        tt.update({name: sec for m in SPLIT for name, _, sec in SPLIT[m]})
        bad += [f"{u}: {tt.get(u, DEFAULT_S)} s over CAP_S {CAP_S}" for u in units() if u not in LONG and tt.get(u, DEFAULT_S) > CAP_S]
        wf = open(os.path.join(ROOT, ".github", "workflows", "test_all.yaml"), encoding="utf8").read()
        ran = {u for line in re.findall(r"run: python3 tools/ci_shards\.py run (.+)", wf) for u in line.split()}
        bad += [f"LONG {m}: not run by the long job of test_all.yaml" for m in sorted(LONG - ran)]
        if bad:
            sys.exit(f"CI_SHARDS FAIL: not listed exactly once: {bad} (run tools/ci_shards.py write)")
        sp = split_problems()
        if sp:
            sys.exit(f"CI_SHARDS FAIL: split runs do not select each test once: {sp}")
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
        method, sh = shell_problems(shell_checked_runs())
        if sh:
            sys.exit(f"CI_SHARDS FAIL: a run's command is not valid shell once make has put it together ({method}): {sh}")
        nrun = sum(len(runs(m)) for m in want)
        print(f"CI_SHARDS PASS: {len(want)} modules ({nrun} runs) in {len(p['include'])} shards; "
              f"{len(shell_checked_runs())} runs through bash -n ({method})")
    elif cmd == "runs":
        for m in sys.argv[2:] or modules():
            for name, args in runs(m):
                print(f"{name}\t{MAKE} {args}")
    elif cmd == "judge":
        v, n, p, f, k = judge(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
        print(f"{v} TESTS={n} PASS={p} FAIL={f} SKIP={k}")
        sys.exit({"pass": 0, "fail": 1}.get(v, 2))
    elif cmd == "run":
        run(modules() if sys.argv[2:] == ["--all"] else sys.argv[2:])
    else:
        p = json.load(open(PLAN))
        for s in p["include"]:
            print(f"{s['shard']}  {s['seconds']:5d} s  {s['modules']}")
        print(f"total {p['total_s']} s in {len(p['include'])} shards (budget {p['budget_s']} s)")


if __name__ == "__main__":
    main()

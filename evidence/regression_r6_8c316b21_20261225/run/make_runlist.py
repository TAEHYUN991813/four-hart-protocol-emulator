#!/usr/bin/env python3
# r5 커밋의 tools/ci_shards.py run 목록에서 expected_runs_r5.tsv, expected_tests_r5.tsv, runtimes.tsv 를 만들고 fb566984 목록과의 차이를 보이는 도구 (r5_full 초안)
"""usage: make_runlist.py COMMIT [--base fb566984] [--repo DIR] [--py PYTHON] [--out DIR]

COMMIT   the r5 commit (registration) or a candidate for a dry run.
--base   the run list to compare with (default fb566984, the merged commit before r5).
--py     a python with cocotb 2.0.1 (lists each run's tests the way cocotb finds them,
         tools/sim_gap_check.tree_tests of COMMIT). Default: static_k/.venv3p.
--out    where the three files go (default: this folder).

Expected value of each test, in this order (the first source that names it wins):
  1. expected_candidates_r5.tsv (new r5 tests, copied from their registrations)
  2. r4_rerun_A: ADD1 for test_tmp102 (nine tests), then expected_tests_A.tsv
  3. r3_full expected_tests.tsv
  4. edge_default (count_1000 and edge_debug skip in a whole-module run)
  5. x64 expected.tsv (the 64 edge and model tests, v4 rows)
  6. blind4_on_v4 expected.tsv (the 73 frozen tests: pass)
A run with COCOTB_TESTCASE (a split unit) lists every test of its module in results.xml; the tests it
does not pick are written "unpicked" (cocotb 2.0 writes them as skipped). A picked test whose skip flag is true
under the default environment (read from the cocotb Test object) is forced to run (cocotb TESTCASE mode ignores skip; llm-wiki concepts/
cocotb-testcase-name-ignores-skip.md) and gets HOLE. A test no source names gets HOLE.
The judge refuses a table with HOLE: each must be filled at registration.
"""
import argparse, collections, json, os, re, subprocess, sys, tempfile
R = os.path.dirname(os.path.abspath(__file__))
G = os.path.dirname(R)
REPO = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/01_DESIGN_REPO"
PY = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/static_k/.venv3p/bin/python"
R3 = G + "/r3_full"
R4 = G + "/a3_midread_sub2/r4_rerun_A"
# r4 ADD1 section 1: the nine tests of test_tmp102 at 5da4cfa1/042dc351 (all pass)
TMP102_ADD1 = ["test_tmp102_registers", "test_tmp102_comparator_fault_queue", "test_tmp102_interrupt_and_alert_response",
               "test_tmp102_read_across_conversion_end", "test_tmp102_rates", "test_tmp102_shutdown_one_shot",
               "test_tmp102_linux_driver", "test_tmp102_realtime_conversion_and_rates", "test_tmp102_realtime_linux_driver"]
# wall seconds -> fpga-work seconds (fpga-work = 1). Medians of r4 wall / r3 wall of the same run on other hosts
# (runs over 200 s): fpga-work -> taehyun 1.27 (4 runs), linux-mini -> taehyun 0.25 (11 runs), window-mini -> taehyun 0.66 (1 run)
TO_FW = {"fpga-work": 1.0, "taehyun": 1 / 1.27, "linux-mini": 0.25 / 1.27, "window-mini": 0.66 / 1.27}
UNKNOWN_S = 3600          # a run with no time anywhere: placed early rather than late
ONLY = {"test_thirdparty": "fpga-work"}   # cocotbext only in fpga-work's .venv3p (r4_rerun_A ADD4: taehyun skipped all 14)


def sh(cmd, cwd=None, inp=None):
    r = subprocess.run(cmd, cwd=cwd, input=inp, capture_output=True, text=isinstance(inp, str) or inp is None)
    if r.returncode:
        sys.exit(f"command failed: {cmd}\n{r.stderr}")
    return r.stdout


def extract(repo, commit, d):
    tar = subprocess.run(["git", "-C", repo, "archive", commit, "--", ".", ":(exclude)evidence", ":(exclude)gds"],
                         capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", d], input=tar, check=True)


def runs_of(d):
    out = []
    for line in sh(["python3", "tools/ci_shards.py", "runs"], cwd=d).splitlines():
        name, cmd = line.split("\t")
        out.append((name, cmd.replace("make -B NODUMP=1 ", "", 1)))
    return out


def tree_tests(d, py, runs):
    """{run: {test: skip flag under the default environment}} as tools/sim_gap_check.tree_tests lists them"""
    code = r"""
import sys, json, io, contextlib, importlib, logging
sys.path.insert(0, 'tools'); import sim_gap_check as s
from cocotb._decorators import Test, Parameterized
import cocotb
if not hasattr(cocotb, 'log'): cocotb.log = logging.getLogger('cocotb')
out = {}
for name, args in json.load(sys.stdin):
    t = {}
    for mod in s.run_modules(name, args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            x = importlib.import_module(mod)
        for o in vars(x).values():
            if isinstance(o, Test): t[o.name] = bool(getattr(o, 'skip', False))
            elif isinstance(o, Parameterized):
                for g in o.generate_tests(): t[g.name] = bool(getattr(g, 'skip', False))
    out[name] = t
print(json.dumps(out))
"""
    return json.loads(sh([py, "-c", code], cwd=d, inp=json.dumps(runs)))


def ci_consts(d):
    code = ("import sys, json; sys.path.insert(0, 'tools'); import ci_shards as c; "
            "print(json.dumps({'measured': c.MEASURED_S, 'split': {n: s for m in c.SPLIT for n, _, s in c.SPLIT[m]}, "
            "'long': sorted(getattr(c, 'LONG', []))}))")
    return json.loads(sh(["python3", "-c", code], cwd=d))


def rows(path):
    for l in open(path, encoding="utf8"):
        if l.strip() and not l.startswith("#"):
            yield l.rstrip("\n").split("\t")


def sources():
    """[(label, {(key, test): (expected, note)})] in priority order; key = run name or module name"""
    cand, r4, r3, edge, x64, blind = {}, {}, {}, {}, {}, {}
    for c in rows(R + "/expected_candidates_r5.tsv"):
        cand[(c[0], c[2])] = (c[3], c[5])
        m = re.search(r"COCOTB_TEST_MODULES=(\S+)", c[1])
        if m and "COCOTB_TESTCASE" in c[1]:
            cand[(m.group(1), c[2])] = (c[3], c[5])
    for t in TMP102_ADD1:
        r4[("test_tmp102", t)] = ("pass", "r4_rerun_A ADD1 (nine tests)")
    for r, t, e in rows(R4 + "/expected_tests_A.tsv"):
        r4.setdefault((r, t), (e, "r4_rerun_A expected_tests_A.tsv"))
    for r, t, e in rows(R3 + "/expected_tests.tsv"):
        r3[(r, t)] = (e, "r3_full expected_tests.tsv")
    edge[("test_ds1302_edge", "test_ds1302_edge_count_1000")] = ("skipped", "edge_default PREREG (whole module, no DS1302_SCALED)")
    edge[("test_cbm_iec_edge", "test_cbm_iec_edge_debug")] = ("skipped", "edge_default PREREG (whole module, no CBM_IEC_CASE)")
    for c in rows(G + "/x64/expected.tsv"):
        if c[3] == "v4":
            x64[(c[1], c[2])] = ({"skip": "skipped"}.get(c[4], c[4]), "x64 expected.tsv v4")
    for c in rows(G + "/blind4_on_v4/expected.tsv"):
        blind[("test_" + c[0], c[1])] = ("pass", "blind4_on_v4 expected.tsv (frozen 73; r3 rule 3 PASS)")
    return [("candidates", cand), ("r4", r4), ("r3", r3), ("edge_default", edge), ("x64", x64), ("blind73", blind)]


def runtimes(name, module, consts, cand_s):
    r4 = {}
    for c in rows(R4 + "/evidence_stage/r4_rerun_20261224/runs_result.tsv"):
        if c[0] == "run" or c[0].endswith(".fw"):
            continue
        if c[0] not in r4 or c[2] == "fpga-work":          # tmp102 ran twice: keep the fpga-work one
            r4[c[0]] = (c[2], int(c[10]))
    r3 = {c[1]: (c[0], int(c[3])) for c in rows(R3 + "/q/finished.tsv")}
    if name in cand_s:
        return cand_s[name], "", "", "registration result (expected_candidates_r5.tsv)"
    if name in r4 and not (name == "test_thirdparty"):
        h, w = r4[name]
        return round(w * TO_FW[h]), w, h, f"r4_rerun_A wall on {h} x {TO_FW[h]:.2f}"
    if name in r3:
        h, w = r3[name]
        return round(w * TO_FW[h]), w, h, f"r3_full wall on {h} x {TO_FW[h]:.2f}"
    if name in consts["split"]:
        return consts["split"][name], "", "", "ci_shards SPLIT seconds (author's machine)"
    if module in consts["measured"]:
        return consts["measured"][module], "", "", "ci_shards MEASURED_S (author's machine)"
    return UNKNOWN_S, "", "", "unknown (default)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("commit"); ap.add_argument("--base", default="fb566984"); ap.add_argument("--repo", default=REPO)
    ap.add_argument("--py", default=PY); ap.add_argument("--out", default=R)
    a = ap.parse_args()
    full = sh(["git", "-C", a.repo, "rev-parse", a.commit]).strip()
    with tempfile.TemporaryDirectory(prefix="r5rl_") as tmp:
        dn, db = os.path.join(tmp, "new"), os.path.join(tmp, "base")
        os.mkdir(dn); os.mkdir(db)
        extract(a.repo, full, dn); extract(a.repo, a.base, db)
        new, base = runs_of(dn), runs_of(db)
        names = tree_tests(dn, a.py, new)
        consts = ci_consts(dn)

    # 1. the diff against the base list
    bn, nn = dict(base), dict(new)
    print(f"== run list of {a.commit} ({full[:8]}): {len(new)} runs; {a.base}: {len(base)} runs")
    for n in [n for n, _ in new if n not in bn]:
        print(f"  + {n}\t{nn[n]}")
    for n in [n for n, _ in base if n not in nn]:
        print(f"  - {n}\t{bn[n]}")
    for n in [n for n, _ in new if n in bn and bn[n] != nn[n]]:
        print(f"  ~ {n}\n      was {bn[n]}\n      now {nn[n]}")
    if consts["long"]:
        print(f"  LONG units (left out of the default CI plan, in `runs` and so in r5): {', '.join(consts['long'])}")

    # 2. expected tests
    src = sources()
    cand_runs = {c[0] for c in rows(R + "/expected_candidates_r5.tsv")}
    cand_s = {c[0]: int(c[4]) for c in rows(R + "/expected_candidates_r5.tsv")}
    used = set()
    trows, rrows, holes, forced = [], [], [], []
    for n, args in new:
        mods = re.search(r"COCOTB_TEST_MODULES=(\S+)", args)
        mods = mods.group(1).split(",") if mods else [n.split(".")[0]]
        main_mod = mods[-1]
        pick = re.search(r"COCOTB_TESTCASE=(\S+)", args)
        pick = set(pick.group(1).split(",")) if pick else None
        cnt = collections.Counter()
        for t in names.get(n, []):
            if pick is not None and t not in pick:
                e, why = "unpicked", "not picked by COCOTB_TESTCASE (cocotb 2.0 writes it as skipped)"
            else:
                e = why = None
                for label, s in src:
                    for k in (n, main_mod):
                        if (k, t) in s:
                            e, why = s[(k, t)]; used.add((label, k, t)); break
                    if e:
                        break
                if pick is not None and names[n][t]:
                    forced.append(f"{n}::{t} (expected elsewhere: {e})")
                    e, why = "HOLE", f"picked by name although it is skipped under the default environment: cocotb TESTCASE mode runs it anyway; was {e} ({why})"
                if e is None:
                    e, why = "HOLE", "no source names this test"
                if e == "HOLE":
                    holes.append(f"{n}::{t}")
            cnt[e] += 1
            trows.append(f"{n}\t{t}\t{e}\t{why}")
        est, w, h, how = runtimes(n, main_mod, consts, cand_s)
        tag = " CONFIRM against the commit (candidate)" if n in cand_runs else ""
        rrows.append((n, args, len(names.get(n, [])), cnt["skipped"], cnt["unpicked"], cnt["HOLE"], est, how + tag, w, h))

    # 3. what the sources name that the commit does not run
    absent = collections.defaultdict(list)
    have = {(n, t) for n, _ in new for t in names.get(n, [])}
    have |= {(re.search(r"COCOTB_TEST_MODULES=(\S+)", a_).group(1).split(",")[-1], t) for n, a_ in new if "COCOTB_TEST_MODULES=" in a_ for t in names.get(n, [])}
    for label, s in src:
        for (k, t) in s:
            if (k, t) not in have:
                absent[label].append(f"{k}::{t}")
    missing_cands = sorted(cand_runs - set(nn))

    with open(os.path.join(a.out, "expected_runs_r5.tsv"), "w") as f:
        f.write(f"# commit {full}\n# r5_full run list from `tools/ci_shards.py runs` (made by make_runlist.py; DRAFT unless COMMIT in the registration is this id)\n")
        f.write("# run\tmake args\ttests\tskip expected\tunpicked\tHOLE\test_fw_s\tsource of est_fw_s\n")
        for r in rrows:
            f.write("\t".join(str(x) for x in r[:8]) + "\n")
    with open(os.path.join(a.out, "expected_tests_r5.tsv"), "w") as f:
        f.write(f"# commit {full}\n# r5_full expected tests: run, test, expected (pass | skipped | unpicked | HOLE), source; a source starting FIRST-JUDGED has no registered expectation (judge_r5_full.py lists it)\n")
        f.write("\n".join(trows) + "\n")
    with open(os.path.join(a.out, "runtimes.tsv"), "w") as f:
        f.write(f"# commit {full}\n# seconds per run for the dispatcher (longest first), in fpga-work seconds; made by make_runlist.py\n")
        f.write("# run\test_fw_s\thosts\tsource\tmeasured wall s\tmeasured on\n")
        for r in sorted(rrows, key=lambda r: -r[6]):
            f.write(f"{r[0]}\t{r[6]}\t{ONLY.get(r[0], 'any')}\t{r[7]}\t{r[8]}\t{r[9]}\n")

    tot = sum(r[2] for r in rrows)
    c = collections.Counter(x.split("\t")[2] for x in trows)
    print(f"== tests: {tot} in {len(rrows)} runs: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
    print(f"== work: {sum(r[6] for r in rrows) / 3600:.1f} h in fpga-work seconds")
    for x in forced:
        print("  FORCED-SKIP", x)
    for x in holes:
        print("  HOLE", x)
    for label in absent:
        print(f"  named by {label} but not a test of any run here: {len(absent[label])}" + (": " + ", ".join(absent[label][:12]) if absent[label] else ""))
    for n in missing_cands:
        print(f"  candidate run not in this commit: {n} (its rows are kept in expected_candidates_r5.tsv)")
    unk = [r[0] for r in rrows if r[7].startswith("unknown")]
    if unk:
        print(f"  no time known ({UNKNOWN_S} s used): {', '.join(unk)}")
    print(f"MAKE_RUNLIST {full[:8]}: {len(rrows)} runs, {tot} tests, HOLE {len(holes)}")


if __name__ == "__main__":
    main()

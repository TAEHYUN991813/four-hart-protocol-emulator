#!/usr/bin/env python3
# 커밋된 RTL 시뮬레이션 증거가 지금 트리의 모든 cocotb 시험을 지금의 시험 파일과 펌웨어로 덮는지 보는 검사
"""Usage: python3 tools/sim_gap_check.py [-v]

Two gaps, both found on 2026-12-23 by hand after the v4 regression (108 tests and the six modules
that read firmware/can_gen.pe had no run on the v4 RTL with the files of the tree):

1. A test of the tree that no evidence ran. The tree's tests are found as cocotb finds them: each
   run of tools/ci_shards.py (its COCOTB_TEST_MODULES, else the COCOTB_TEST_MODULES of its
   Makefile, else the module itself) is imported outside the simulator and its cocotb Test and
   parametrize objects are listed. The evidence's tests are the testcases of the results files
   (*.xml, and *.xml inside *.tar.xz) of every evidence folder whose receipt says RTL simulation
   and whose test commit has the src/ tree of HEAD. The run name is the file name without .xml.
   Only a passed testcase counts; a skipped one (a test filter that selected nothing ends with
   make status 0 and every test skipped) or a failed one does not.
2. A test whose every run is older than a file it reads. The files of a run: test/<module>.py of
   each module, the test/ and tools/ modules they import (followed), the Makefile it is run with,
   and the firmware/*.pe and test/fw_controls/*.pe files named by a string constant in those files
   (a name built at run time from parts is not seen). The test commit of a receipt is commit.id,
   or commit.tests when given ("self" = the commit that added the receipt). A run is older than a
   file when git diff <test commit> HEAD lists the file (or the work tree does, before a commit).

A results file whose name is not a run of the tree (a run of one test, named after the test, or
results_A.xml of a run split by hand) is placed by the make arguments its receipt gives for it
(receipt key make_args: {file name without .xml: arguments}): it counts for each run of the tree
whose arguments are the same once the test selection (COCOTB_TESTCASE, COCOTB_TEST_FILTER) and the
seed (COCOTB_RANDOM_SEED) are left out, and only if the classname of every testcase in it is a
module of that run. Other arguments (a Makefile, PDK, SDF, a scale such as DS1302_SCALED) must be
equal, so such a run is not covered by a default run, nor the other way round; a file with no
arguments in its receipt counts for no run. Added 2026-12-24: the blind tests of r3_full and the
three parts of the tmp102 run are named after the test or the part, so before this they were gaps
although they ran. A receipt may also give tests_by_file: {file name without .xml: commit} for
results that ran on another commit than the rest of its folder (the blind tests of r3_full ran on
1eecfff2 with the 48 files of the blind round added, eb4ff994); those results are then aged
against that commit. A skipped testcase counts as skipped only in a results file whose arguments
(its receipt's make_args, or the run's own arguments) select no test: a run with COCOTB_TESTCASE or
COCOTB_TEST_FILTER marks the tests it did not pick as skipped, which is not a skip under the
default conditions, so a "skipped" line needs a run of the whole module (added 2026-12-24).

tools/sim_gap_allow.txt: lines "<run>[::<test>] until <evidence folder>  # reason". <run> may be *.
Lines "<run>::<test> skipped  # reason" accept a test that the evidence has only as skipped (a
test that skips by design in that run); they do not expire, and do not accept a test no run has.
A listed gap is reported as ALLOWED. An entry whose evidence folder exists is an error: the run
it waited for is in, so the entry must go. Exit status 1 on an open gap or an expired entry.
"""
import ast, glob, io, json, os, re, subprocess, sys, tarfile, contextlib
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "test"), os.path.join(ROOT, "tools")]
import ci_shards  # noqa: E402


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def run_modules(name, args):
    m = re.search(r"COCOTB_TEST_MODULES=(\S+)", args)
    if m:
        return m.group(1).split(",")
    mk = re.search(r"-f\s+(\S+)", args)
    mk = os.path.join(ROOT, "test", mk.group(1) if mk else "Makefile")
    with open(mk, encoding="utf8") as f:
        m = re.search(r"^\s*COCOTB_TEST_MODULES\s*[?:]?=\s*(\S+)", f.read(), re.M)
    return m.group(1).split(",") if m else [name.split(".")[0]]


def tree_tests(runs):
    from cocotb._decorators import Test, Parameterized
    import importlib, logging, cocotb
    if not hasattr(cocotb, "log"):
        # cocotb.log exists only in a simulation; a module that logs at import (test_thirdparty
        # without its packages) needs it here
        cocotb.log = logging.getLogger("cocotb")
    out = {}
    for name, args in runs:
        names = set()
        for mod in run_modules(name, args):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                x = importlib.import_module(mod)
            for o in vars(x).values():
                if isinstance(o, Test):
                    names.add(o.name)
                elif isinstance(o, Parameterized):
                    names.update(t.name for t in o.generate_tests())
        out[name] = names
    return out


def read_files(name, args):
    """The repository files a run reads (relative paths), as described in the docstring."""
    mk = re.search(r"-f\s+(\S+)", args)
    seen, todo, files = set(), list(run_modules(name, args)), {"test/" + (mk.group(1) if mk else "Makefile")}
    pe = {os.path.basename(p): os.path.relpath(p, ROOT) for p in
          glob.glob(os.path.join(ROOT, "firmware", "*.pe")) + glob.glob(os.path.join(ROOT, "test", "fw_controls", "*.pe"))}
    while todo:
        mod = todo.pop()
        if mod in seen:
            continue
        seen.add(mod)
        for d in ("test", "tools"):
            p = os.path.join(ROOT, d, mod + ".py")
            if os.path.exists(p):
                break
        else:
            continue
        files.add(os.path.relpath(p, ROOT))
        with open(p, encoding="utf8") as f:
            tree = ast.parse(f.read())
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                todo += [a.name.split(".")[0] for a in n.names]
            elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                todo.append(n.module.split(".")[0])
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                # "firmware/can_gen.pe", "can_gen.pe", or the bare stem "can_gen" as the whole string
                for b in re.findall(r"([\w-]+\.pe)\b", n.value) + [n.value + ".pe"]:
                    if b in pe:
                        files.add(pe[b])
    return files


SELECT = ("COCOTB_TESTCASE", "COCOTB_TEST_FILTER", "COCOTB_RANDOM_SEED")


def arg_key(args):
    """The make arguments of a run without its test selection and seed, as a comparable key."""
    a = re.sub(r"(^|\s)-f\s+Makefile(\s|$)", " ", args)     # the default Makefile named or not
    return tuple(sorted(t for t in a.split() if t.split("=", 1)[0] not in SELECT))


def place(stem, make_args, classnames):
    """The runs of the tree a results file counts for (see the docstring)."""
    if stem in RUN_ARGS:
        return [stem]
    a = make_args.get(stem)
    if a is None:
        return []
    k = arg_key(a)
    return [n for n, ra in RUN_ARGS.items()
            if arg_key(ra) == k and classnames and classnames <= set(run_modules(n, ra))]


RUN_ARGS = {}


def xml_tests(folder, make_args=None, keep=lambda stem: True):
    """({run: set(passed test)}, {run: set(skipped test)}) from the results files of a folder
    whose name (without .xml) keep() accepts."""
    out, skip = {}, {}
    make_args = make_args or {}

    def add(fname, data):
        if not keep(os.path.basename(fname)[:-4]):
            return
        root = ET.fromstring(data)
        stem = os.path.basename(fname)[:-4]
        cls = {tc.get("classname") for tc in root.iter("testcase") if tc.get("classname")}
        args = make_args.get(stem, RUN_ARGS.get(stem, ""))
        picks = any(t.split("=", 1)[0] in ("COCOTB_TESTCASE", "COCOTB_TEST_FILTER") for t in args.split())
        for run in place(stem, make_args, cls):
            add_run(run, root, not picks)

    def add_run(run, root, count_skips=True):
        for tc in root.iter("testcase"):
            # only a passed testcase covers a test: skipped (a filter that selected nothing) or failed does not
            if all(tc.find(k) is None for k in ("skipped", "failure", "error")):
                out.setdefault(run, set()).add(tc.get("name"))
            elif tc.find("skipped") is not None and count_skips:
                skip.setdefault(run, set()).add(tc.get("name"))
    for p in glob.glob(os.path.join(folder, "**", "*"), recursive=True):
        if p.endswith(".xml"):
            with open(p, "rb") as f:
                add(p, f.read())
        elif p.endswith(".tar.xz"):
            with tarfile.open(p) as t:
                for m in t.getmembers():
                    if m.isfile() and m.name.endswith(".xml"):
                        add(m.name, t.extractfile(m).read())
    return out, skip


def evidence(head_src):
    ev = []
    for rp in sorted(glob.glob(os.path.join(ROOT, "evidence", "receipts", "*.json"))):
        with open(rp, encoding="utf8") as f:
            r = json.load(f)
        kind = (r.get("artifact") or {}).get("kind") or ""
        if "rtl simulation" not in kind.lower():
            continue
        c = r.get("commit") or {}
        tc = c.get("tests", c.get("id"))
        if tc == "self":
            tc = git("log", "--diff-filter=A", "--format=%H", "-1", "--", os.path.relpath(rp, ROOT)) or "WORKTREE"
        if not tc:
            continue
        if tc != "WORKTREE" and git("rev-parse", "--verify", "-q", tc + ":src") != head_src:
            continue
        folder = os.path.join(ROOT, "evidence", r["run"])
        if os.path.isdir(folder):
            other = r.get("tests_by_file") or {}
            ev.append((r["run"], tc) + xml_tests(folder, r.get("make_args"), lambda st: st not in other))
            for oc in sorted(set(other.values())):
                if git("rev-parse", "--verify", "-q", oc + ":src") != head_src:
                    continue
                ev.append((r["run"], oc) + xml_tests(folder, r.get("make_args"), lambda st, oc=oc: other.get(st) == oc))
    return ev


def changed_since(commit, cache={}):
    if commit not in cache:
        if commit == "WORKTREE":
            s = git("diff", "--name-only", "HEAD")
        else:
            s = git("diff", "--name-only", commit, "--") + "\n" + git("diff", "--name-only", commit, "HEAD", "--")
        cache[commit] = set(x for x in s.split("\n") if x)
    return cache[commit]


def main():
    verbose = "-v" in sys.argv
    head_src = git("rev-parse", "HEAD:src")
    runs = [r for m in ci_shards.modules() for r in ci_shards.runs(m)]
    RUN_ARGS.update(dict(runs))
    tests = tree_tests(runs)
    ev = evidence(head_src)
    allow, bad, skipok = [], [], set()
    ap = os.path.join(ROOT, "tools", "sim_gap_allow.txt")
    if os.path.exists(ap):
        with open(ap, encoding="utf8") as f:
            for i, line in enumerate(f, 1):
                line = line.split("#")[0].strip()
                if not line:
                    continue
                k = re.fullmatch(r"(\S+?)::(\S+)\s+skipped", line)
                if k:
                    skipok.add((k.group(1), k.group(2)))
                    continue
                m = re.fullmatch(r"(\S+?)(?:::(\S+))?\s+until\s+(\S+)", line)
                if not m:
                    bad.append(f"ERROR sim_gap_allow.txt:{i}: not '<run>[::<test>] until <folder>'")
                elif os.path.isdir(os.path.join(ROOT, "evidence", m.group(3))):
                    bad.append(f"ERROR sim_gap_allow.txt:{i}: evidence/{m.group(3)} is in; remove the entry")
                else:
                    allow.append((m.group(1), m.group(2), m.group(3)))

    def allowed(run, t):
        return next((u for r, tt, u in allow if r in ("*", run) and tt in (None, t)), None)
    n_tests = sum(len(v) for v in tests.values())
    lines, n_open, n_allowed = [], 0, 0
    for name, args in runs:
        rf = read_files(name, args)
        for t in sorted(tests[name]):
            cov = [(run, c) for run, c, x, k in ev if t in x.get(name, ())]
            sk = [(run, c) for run, c, x, k in ev if t in k.get(name, ())]
            if not cov and sk and (name, t) in skipok:
                if verbose:
                    print(f"skipped {name}::{t} {sk[-1][0]} (listed as skipped)")
                continue
            if not cov:
                why = f"skipped in {sk[-1][0]}" if sk else "no evidence ran it"
            else:
                fresh = [(run, c) for run, c in cov if not (changed_since(c) & rf)]
                if fresh:
                    if verbose:
                        print(f"ok {name}::{t} {fresh[0][0]}")
                    continue
                run, c = cov[-1]
                why = f"older than {sorted(changed_since(c) & rf)[:3]} (newest run {run}, tests {c[:8]})"
            u = allowed(name, t)
            if u:
                n_allowed += 1
                lines.append(f"ALLOWED {name}::{t}: {why}; until {u}")
            else:
                n_open += 1
                lines.append(f"GAP {name}::{t}: {why}")
    for l in lines if verbose else [l for l in lines if l.startswith("GAP")][:20]:
        print(l)
    for b in bad:
        print(b)
    s = (f"runs={len(runs)} tests={n_tests} evidence_folders={len(ev)} gaps={n_open} allowed={n_allowed}")
    if n_open or bad:
        print(f"SIM_GAP FAIL {s}")
        sys.exit(1)
    print(f"SIM_GAP PASS {s}")


if __name__ == "__main__":
    main()

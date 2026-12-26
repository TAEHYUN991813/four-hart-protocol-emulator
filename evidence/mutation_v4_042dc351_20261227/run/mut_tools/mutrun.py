#!/usr/bin/env python3
# 변이마다 독립 임시 폴더에서 cocotb 시험을 돌려 잡힘 여부를 판정하고, 중간 결과를 파일로 남겨 이어 돌리는 실행기
"""Mutation campaign runner.

Every mutant gets its own sandbox (a copy of src/ with the one edit applied, a copy of
test/ and tools/*.py, links to firmware/ and macro/) and its own sim_build. Each cocotb
test case runs as its own simulation (COCOTB_TEST_FILTER), so the runner can stop at
the first failing case and spread the cases of one mutant over several workers.

Verdict of a mutant:
  invalid     the mutated source does not compile (excluded from the score)
  killed      a test case failed, errored, or exceeded its wall-clock limit
  survived    no test case failed it
  equivalent  survived, and the formal check (mutequiv.py) proved the mutated module
              equivalent to the original (excluded from the adjusted score)

Plan of a mutant (class Mutant):
  quick    the fastest of the test cases selected for the mutated RTL module (SELECT
           below), one at a time, up to QUICK_S seconds of baseline time, stopping at
           the first failure
  shadow   (run --no-rest parks the survivors of quick; the shadow command then runs
           the unmodified chip with a shadow copy of each parked mutant's module and
           records in which test cases the shadow's outputs ever differ, mutshadow.py)
  rest     the other selected cases, then every remaining case of the suite, spread
           over the workers, stopping at the first failure; a case in which the
           shadow never differed is passed without running it ("pass_shadow")
  formal   for a survivor of everything: the equivalence check

All results are appended to <work>/records.jsonl as they happen; a rerun with the same
arguments continues where the last one stopped.

Usage:
  mutrun.py baseline --work DIR [--jobs N] [--tests DIR] [--cases REGEX]
  mutrun.py run      --work DIR --mutants FILE [--jobs N] [--max-minutes M] [--only ID ...] [--no-rest]
  mutrun.py shadow   --work DIR --mutants FILE [--jobs N] [--group N] [--ids ID ... [--killers]]
  mutrun.py report   --work DIR --mutants FILE [--out FILE]
  mutrun.py list     [--tests DIR]   (the cases; stops if a decorator gives no test)
"""

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)

MAX_JOBS = 12  # the server also runs the physical design flow

# Phase 1 test modules for each RTL module: the tests that use the module's function.
# Modules on every path (core, host interface, memories, top level) select every test.
ALL = None
SELECT = {
    "pe_pel": ["test_pel", "test_outputs"],
    "pe_capture": ["test", "test_eth:ethpb", "test_eth_rx:ethpb", "test_net:ethpb", "test_jtag", "test_spi",
                   "test_swd_gen", "test_mem512", "test_usb_gen", "test_capture_deep",
                   "test_outputs", "test_jtag_tap", "test_dual_role"],
    "pe_fifo": ALL, "pe_core": ALL, "pe_hostif": ALL, "pe_hart_regs": ALL,
    "pe_ffmem": ALL, "pe_progmem": ALL, "project": ALL,
    # int5: the register file, the shared SRAM unit (and its SRAM wrapper) and the
    # 1024-word program memory are on every path; the line units of int4 are not.
    "pe_rf": ALL, "pe_shm": ALL, "pe_sram512bm": ALL, "pe_progmem1k": ALL,
    # int6: the debug unit is on the host path, the MBIST engine and its collars sit in front
    # of every SRAM, the tick generators in every hart: every test. The delay lines have
    # their own tests. The units with a test bench of their own also run it (OWN_BENCH).
    "pe_dbg": ALL, "pe_mbist": ALL, "pe_mbist_col": ALL, "pe_tickgen": ALL,
    "pe_dly": ["test_dly", "test_dly_train", "test_outputs", "test_reset_release"],
}
# int8_su: the shift unit of core 0, its own bench (test_su, the lockstep test_su_model) and
# the chip tests whose programs use pbread/pbwrite or count its flip-flops.
_SU_UNIT = ["test_su:unit", "test_su_model:unit", "test_su_line:unit", "test_su_usb_ref:unit", "test_su_pinchk:unit",
            "test_su_rxs:unit", "test_su_pair:unit", "test_su_rx_tail:unit", "test_su_edge_slow:unit",
            "test_su_edge_stuff:unit", "test_su_edge_rz:unit", "test_su_tbl_rxw:unit", "test_su_tbl_slow:unit",
            "test_su_fast:unit", "test_su_flush:unit", "test_su_adv0:adv0"]
SELECT["pe_pblock"] = _SU_UNIT + ["test_su_chip", "test_iss_chip", "test_iss_diff", "test_tickgen_chip",
                                  "test_reset_release"]
# v4: the sub-modules of the Protocol Block, each with its own bench, then the chip tests that load them
SELECT["pe_frule"] = ["test_pe_frule:unit", "test_su_edge", "test_su_chip", "test_su_usb_rx", "test_reset_release"]
SELECT["pe_pulse"] = ["test_pe_pulse:unit", "test_su_chip", "test_ook", "test_reset_release"]
SELECT["pe_sym"] = ["test_pe_sym:unit", "test_su_sym", "test_su_linemode", "test_su_chip", "test_reset_release"]

# Test modules with a test bench of their own (tools/ci_shards.py RUNS): variant -> (make
# arguments, build directory). A case of such a module is listed once per variant as
# module "test_x:variant" ("test_x" for the variant ""); a case that its variant skips in
# a module run is left out of the baseline. Each bench is compiled once per sandbox
# under the sandbox's build_lock before its first case, so cases running side by side never build the
# same directory at once.
def _su(mods):
    return {m: {"unit": (["-f", "Makefile.su"], "sim_build/su")} for m in mods}


_ETH = (["ETH_PB=1"], "sim_build/ethpb")
OWN_BENCH = {
    "test_mbist": {"pdk": (["-f", "Makefile.mbist", "MODEL=pdk"], "sim_build/mbist_pdk"),
                   "fault": (["-f", "Makefile.mbist", "MODEL=fault"], "sim_build/mbist_fault")},
    "test_tickgen": {"unit": (["-f", "Makefile.tickgen"], "sim_build/tickgen")},
    "test_shm_unit": {"unit": (["-f", "Makefile.shmunit"], "sim_build/shmunit")},
    "test_pe_frule": {"unit": (["-f", "Makefile.frule"], "sim_build/frule")},
    "test_pe_pulse": {"unit": (["-f", "Makefile.pulse"], "sim_build/pulse")},
    "test_pe_sym": {"unit": (["-f", "Makefile.sym"], "sim_build/sym")},
    # the Protocol Block alone in test/tb_su.v (test/Makefile.su): one build for all of them
    **_su(["test_su", "test_su_model", "test_su_line", "test_su_usb_ref", "test_su_pinchk", "test_su_rxs",
           "test_su_pair", "test_su_rx_tail", "test_su_edge_slow", "test_su_edge_stuff", "test_su_edge_rz",
           "test_su_tbl_rxw", "test_su_tbl_slow", "test_su_fast", "test_su_flush"]),
    # two chips on one CAN bus: the chip's Makefile with the bench tb2.v, built apart
    "test_can_j7": {"": (["TB_TOP=tb2", "SIM_BUILD=sim_build/tb2"], "sim_build/tb2")},
    # the chip's Makefile with the wired-AND line model, and with the 10BASE-T pin map
    "test_v2_c2": {"": (["WAND=1"], "sim_build/wand")},
    **{m: {"ethpb": _ETH} for m in ("test_eth", "test_eth_rx", "test_net", "test_udp", "test_tcp_echo",
                                    "test_tcp_echo_bounds", "test_tcp_echo_judgecap")},
    "test_clock_duty": {"": ([], None), "ethpb": _ETH},
    "test_rx_arm_void": {"": ([], None), "ethpb": _ETH},
}
# the second Protocol Block (ADV = 0): the five modules of the run test_su_adv0, built apart
for _m in ("test_su_adv0", "test_su", "test_su_pinchk", "test_su_usb_ref", "test_su_model"):
    OWN_BENCH.setdefault(_m, {})["adv0"] = (["-f", "Makefile.su", "SU_ADV0=1", "SIM_BUILD=sim_build/su_adv0"],
                                            "sim_build/su_adv0")


def py_modules(pymod, bench_args):
    """COCOTB_TEST_MODULES of a case: the 10BASE-T benches load eth_pb_mode first (tools/ci_shards.py)."""
    return ("eth_pb_mode," if "ETH_PB=1" in bench_args else "") + pymod


BUILD_LOCKS = {}  # sandbox -> lock: two sandboxes share no build directory
BUILD_LOCKS_GUARD = threading.Lock()


def build_lock(sb):
    with BUILD_LOCKS_GUARD:
        return BUILD_LOCKS.setdefault(sb, threading.Lock())


# v4: every child runs in a session of its own and is listed here, so a SIGTERM to this
# program ends all of them. The records are locked first: a child killed by the stop never
# leaves a verdict.
CHILDREN = set()
SPAWN_LOCK = threading.Lock()
RECORDS_LOCK = threading.Lock()
STOP = threading.Event()


def spawn(cmd, **kw):
    with SPAWN_LOCK:
        p = subprocess.Popen(cmd, start_new_session=True, **kw)
        CHILDREN.add(p)
    return p


def reaped(p):
    with SPAWN_LOCK:
        CHILDREN.discard(p)


def run_proc(cmd, timeout=None, **kw):
    """subprocess.run for a child of spawn(); a timeout ends its whole process group."""
    p = spawn(cmd, **kw)
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        raise
    finally:
        reaped(p)
    return subprocess.CompletedProcess(cmd, p.returncode, out)


def end_all(code):
    """End every child and this program. The two locks are never given back."""
    RECORDS_LOCK.acquire()
    SPAWN_LOCK.acquire()
    for p in CHILDREN:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    print(f"stopped: {len(CHILDREN)} running children ended", flush=True)
    os._exit(code)


def watch_stop():
    """The signal handler only sets the event; a thread does the work, since the handler
    could interrupt the main thread while it holds one of the locks."""
    def wait():
        STOP.wait()
        end_all(143)
    threading.Thread(target=wait, daemon=True).start()
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: STOP.set())

# Environment overrides read by some tests (firmware paths *_FW, deliberate model or
# firmware errors *_MUTANT, the seeds of test_iss_diff ISS_*); the campaign always uses
# the defaults.
CLEAR_ENV = ["COCOTB_TEST_FILTER", "COCOTB_TESTCASE", "COCOTB_TEST_MODULES", "MODULE",
             "TESTCASE", "WAVES", "DSHOT_DEBUG", "GATES", "EDGE_LOG"]
CLEAR_ENV_RE = re.compile(r"(_FW|_MUTANT)$|^ISS_")
# Python's global random generator is seeded by cocotb from the time of day unless this
# is set (test_sent.py draws its jitter from it); a fixed seed keeps every case
# deterministic, which the shadow stage relies on.
RANDOM_SEED = "1"

# Test modules that read or write internal signals of the design (not only the pins and
# u_core.slot): a shadow cannot speak for them, so their cases always run for real.
READS_INTERNALS = {"test_iss_diff"}


def real_only(module):
    """Cases a shadow cannot speak for: they read internals, or run a test bench of their
    own (the shadow instances are built into the chip test bench only)."""
    return module in READS_INTERNALS or module.split(":")[0] in OWN_BENCH


def list_tests(test_dir):
    """[(module, name)] of every cocotb test, in file order."""
    out = []
    for f in sorted(os.listdir(test_dir)):
        if f.startswith("test") and f.endswith(".py"):
            with open(os.path.join(test_dir, f), encoding="utf8") as fh:
                src = fh.read()
            # the decorator's arguments may hold calls (skip=not hart_wired_and()); comment
            # and blank lines may stand between the decorators and the def
            names = re.findall(r"(?m)^@cocotb\.test\b.*\n(?:[ \t]*(?:[@#].*)?\n)*[ \t]*async def (\w+)", src)
            # every decorator must give one test: a test the pattern misses is never run
            n_dec = len(re.findall(r"(?m)^@cocotb\.test\b", src))
            if len(names) != n_dec:
                sys.exit(f"list_tests: {f} has {n_dec} @cocotb.test decorators but {len(names)} tests found")
            for name in names:
                for v in OWN_BENCH.get(f[:-3], {None: None}):
                    out.append((f[:-3] + (f":{v}" if v else ""), name))
    return out


def run_env(cwd):
    env = dict(os.environ)
    for k in list(env):
        if k in CLEAR_ENV or CLEAR_ENV_RE.search(k):
            env.pop(k)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["COCOTB_RANDOM_SEED"] = RANDOM_SEED
    env["PWD"] = cwd  # test/Makefile finds ../src through $(PWD)
    return env


# top-level entries a sandbox does not link: version control, hardening runs and their
# tools (large, not read by any test)
SANDBOX_SKIP = {".git", ".github", ".devcontainer", ".vscode", "runs", "tt", "tt_submission"}


def make_sandbox(sb, test_dir, mutant=None):
    """Private copy of the design and the tests; the repository is only read."""
    if os.path.exists(sb):
        shutil.rmtree(sb)
    os.makedirs(sb)
    shutil.copytree(os.path.join(REPO, "src"), os.path.join(sb, "src"))
    t = os.path.join(sb, "test")
    # the whole test directory (test benches tb2.v, tb_*.v, the other Makefiles, judges/)
    # without build products
    shutil.copytree(test_dir, t, ignore=shutil.ignore_patterns(
        "sim_build", "__pycache__", "out", "results*.xml", "*.fst", "*.vcd"))
    os.makedirs(os.path.join(sb, "tools"))
    for f in os.listdir(os.path.join(REPO, "tools")):
        p = os.path.join(REPO, "tools", f)
        if f.endswith(".py"):
            shutil.copy2(p, os.path.join(sb, "tools"))
        elif os.path.isfile(os.path.join(p, "__init__.py")):  # packages (tools/peiss)
            shutil.copytree(p, os.path.join(sb, "tools", f),
                            ignore=shutil.ignore_patterns("__pycache__"))
    # Everything else of the repository, read-only, as links: firmware/ and macro/ for the
    # simulation, spec/ (timing tables of test_i2c), host/ (pehost, which test_host_bringup
    # imports), the rest of tools/ (judges/, scripts) and of the top level, so that no test
    # finds a path missing in a sandbox that exists in the repository.
    for f in os.listdir(os.path.join(REPO, "tools")):
        if not os.path.exists(os.path.join(sb, "tools", f)) and f not in ("__pycache__", "mutation"):
            os.symlink(os.path.join(REPO, "tools", f), os.path.join(sb, "tools", f))
    for f in os.listdir(REPO):
        if not os.path.exists(os.path.join(sb, f)) and f not in SANDBOX_SKIP:
            os.symlink(os.path.join(REPO, f), os.path.join(sb, f))
    if mutant:
        apply_mutant(os.path.join(sb, "src"), mutant)


class MutantNotApplied(RuntimeError):
    """The mutant's edit does not apply to this source: its old text is not at the edit's
    place, it has no old text recorded, or the edit leaves the file unchanged. A planted bug
    that is not applied is an error of the run, never a caught or a surviving mutant."""


def not_applied(msg):
    # The workers catch every exception and go on, so an exception alone would leave the
    # mutant unjudged while the run ends normally. Stop the whole run instead (exit 3).
    print("MUTANT_NOT_APPLIED " + msg, file=sys.stderr, flush=True)
    end_all(3)


def apply_mutant(src_dir, mutant):
    path = os.path.join(src_dir, mutant["file"])
    with open(path, encoding="utf8") as fh:
        orig = fh.read()
    olds = mutant.get("olds")
    if olds is None or len(olds) != len(mutant["edits"]):
        not_applied(f"{mutant.get('id')}: no old text recorded; regenerate the list "
                               f"with mutgen.py or carry it over with mutmap.py")
    for (s, e, _), old in zip(mutant["edits"], olds):
        if orig[s:e] != old:
            not_applied(f"{mutant.get('id')}: {mutant['file']}[{s}:{e}] is "
                                   f"{orig[s:e]!r}, the mutant expects {old!r}")
    text = orig
    for s, e, new in sorted(mutant["edits"], key=lambda x: -x[0]):
        text = text[:s] + new + text[e:]
    if text == orig:
        not_applied(f"{mutant.get('id')}: the edit leaves {mutant['file']} unchanged")
    with open(path, "w", encoding="utf8") as fh:
        fh.write(text)


def compile_sb(sb, extra=None):
    t = os.path.join(sb, "test")
    cmd = ["make", "-s", "sim_build/rtl/sim.vvp", "FST=-none"]
    if extra:  # more sources and root modules, only for this compile
        cmd.append("EXTRA_ARGS=" + " ".join(extra))
    p = run_proc(cmd, cwd=t, env=run_env(t),
                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300)
    vvp = os.path.join(t, "sim_build", "rtl", "sim.vvp")
    ok = p.returncode == 0 and os.path.exists(vvp)
    if ok:
        # Guard: the simulation must be built from this sandbox's src/, not the repository's.
        with open(vvp, encoding="latin-1") as fh:
            if os.path.join(t, "..", "src", "pe_core.v") not in fh.read():
                raise RuntimeError(f"{vvp} was not compiled from {sb}/src")
    return ok, p.stdout[-20000:]


def build_bench(sb, pymod, variant):
    """Compile the test bench of an own-bench module unless it is there. Returns (ok, log)."""
    t = os.path.join(sb, "test")
    bench_args, build = OWN_BENCH[pymod][variant]
    vvp = os.path.join(t, build, "sim.vvp")
    with build_lock(sb):
        if os.path.exists(vvp):
            return True, ""
        p = run_proc(["make", "-s"] + bench_args + ["FST=-none", f"COCOTB_TEST_MODULES={py_modules(pymod, bench_args)}",
                      f"{build}/sim.vvp"], cwd=t, env=run_env(t), stdin=subprocess.DEVNULL,
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300)
        return p.returncode == 0 and os.path.exists(vvp), p.stdout[-2000:]


class Procs:
    """Running simulations, so a killed mutant can stop its other cases."""

    def __init__(self):
        self.lock = threading.Lock()
        self.by_key = {}

    def add(self, key, p):
        with self.lock:
            self.by_key.setdefault(key, set()).add(p)

    def remove(self, key, p):
        with self.lock:
            self.by_key.get(key, set()).discard(p)

    def stop(self, key):
        with self.lock:
            for p in list(self.by_key.get(key, ())):
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass


PROCS = Procs()


def run_case(sb, module, name, limit_s, key=None, log_path=None, stop_is_error=True, full=False):
    """Run one test case. Returns (verdict, seconds, detail); verdict pass/fail/timeout/error.

    A simulation stopped by $stop (the SRAM model does this when A_DLY is not tied high)
    counts as an error: with stdin closed vvp would print the stop and carry on.
    The log keeps the last 20,000 characters, or everything with full (shadow and weak
    runs parse their marks from it, and a mark early in a long log must not be lost)."""
    t = os.path.join(sb, "test")
    tag = f"{module}.{name}"
    # no ":" of an own-bench variant in the file name: make reads it as a target pattern
    res = os.path.join(t, f"results_{tag.replace(':', '_')}.xml")
    if os.path.exists(res):
        os.remove(res)
    pymod, _, variant = module.partition(":")
    bench_args, build = OWN_BENCH[pymod][variant] if pymod in OWN_BENCH else ([], None)
    if build:
        ok, log = build_bench(sb, pymod, variant)
        if not ok:
            if log_path:
                with open(log_path, "w", encoding="utf8") as fh:
                    fh.write(log)
            return "error", 0.0, "bench does not compile: " + " | ".join(log.strip().splitlines()[-3:])[:300]
    cmd = ["make", "-s"] + bench_args + [
           "FST=-none", f"COCOTB_TEST_MODULES={py_modules(pymod, bench_args)}",
           f"COCOTB_TEST_FILTER=(^|\\.){name}(/.*)?$", f"COCOTB_RESULTS_FILE={res}"]
    t0 = time.time()
    p = spawn(cmd, cwd=t, env=run_env(t), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
              stderr=subprocess.STDOUT, text=True)
    if key:
        PROCS.add(key, p)
    try:
        out, _ = p.communicate(timeout=limit_s)
        timed_out = False
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, _ = p.communicate()
        timed_out = True
    finally:
        reaped(p)
        if key:
            PROCS.remove(key, p)
    dt = time.time() - t0
    if log_path:
        with open(log_path, "w", encoding="utf8") as fh:
            fh.write(out if full else out[-20000:])
    if timed_out:
        return "timeout", dt, f"no result after {limit_s:.0f} s"
    if stop_is_error and "** VVP Stop" in out:
        why = [ln.strip() for ln in out.splitlines() if "ERROR" in ln][:1]
        return "error", dt, "simulation stopped by $stop: " + (why[0][:200] if why else "")
    if p.returncode < 0 or p.returncode == -9:
        return "cancelled", dt, "stopped"
    try:
        root = ET.parse(res).getroot()
    except (OSError, ET.ParseError):
        return "error", dt, "no results file: " + " | ".join(out.strip().splitlines()[-3:])
    # A parametrized case (@cocotb.parametrize) runs as name/param=value, one result each;
    # the case passes when every one of them passes.
    seen = 0
    for tc in root.iter("testcase"):
        if tc.get("name") != name and not tc.get("name", "").startswith(name + "/"):
            continue
        seen += 1
        fail = tc.find("failure")
        if fail is None:
            fail = tc.find("error")
        if fail is not None:
            msg = (fail.get("message") or fail.text or "").strip().splitlines()
            return "fail", dt, (msg[0] if msg else "failure")[:300]
        if tc.find("skipped") is not None:
            return "error", dt, "skipped"
    if seen:
        return "pass", dt, ""
    return "error", dt, "test case not in results"


class Records:
    def __init__(self, path):
        self.path = path
        self.lock = RECORDS_LOCK
        self.rows = []
        if os.path.exists(path):
            with open(path, "rb+") as fh:  # a last line without its newline was cut (power, full disk): drop it
                data = fh.read()
                cut = data.rfind(b"\n") + 1
                if cut < len(data):
                    print(f"WARNING {path}: dropped a cut last line of {len(data) - cut} bytes: {data[cut:][:120]!r}", flush=True)
                    fh.truncate(cut)
            with open(path, encoding="utf8") as fh:
                for line in fh:
                    line = line.strip()
                    if line:
                        self.rows.append(json.loads(line))

    def add(self, row):
        with self.lock:
            size = os.path.getsize(self.path) if os.path.exists(self.path) else 0
            try:
                with open(self.path, "a", encoding="utf8") as fh:
                    fh.write(json.dumps(row) + "\n")
            except OSError:  # a full disk: leave no cut line in front of the next row
                if os.path.exists(self.path):
                    os.truncate(self.path, size)
                raise
            self.rows.append(row)


def load_baseline(work):
    """The baseline, keeping only the cases that pass on the original design: a case
    that fails there would kill every mutant and says nothing about any of them."""
    with open(os.path.join(work, "baseline.json"), encoding="utf8") as fh:
        b = json.load(fh)
    b["excluded"] = [c for c in b["cases"] if c["verdict"] != "pass"]
    b["cases"] = [c for c in b["cases"] if c["verdict"] == "pass"]
    return b


def test_dir(a):
    """The test directory a command copies into its sandboxes: --tests (a frozen copy, so
    the tests can be edited while a campaign runs) or the repository's test/."""
    return getattr(a, "tests", None) or os.path.join(REPO, "test")


def limit_for(base_s):
    return 4 * base_s + 60


# ---------------------------------------------------------------- baseline
BASELINE_LIMIT_S = 21600  # the longest case to measure again took 6,184 s in the evidence


def cmd_baseline(a):
    os.makedirs(a.work, exist_ok=True)
    sb = os.path.join(a.work, "sb_baseline")
    make_sandbox(sb, test_dir(a))
    ok, log = compile_sb(sb)
    if not ok:
        sys.exit("baseline does not compile:\n" + log)
    cases = list_tests(os.path.join(sb, "test"))
    if a.cases:
        cases = [c for c in cases if re.search(a.cases, f"{c[0]}.{c[1]}")]
    # a stopped run goes on: cases.jsonl keeps every finished case; one that neither passed
    # nor was skipped runs again
    rec = Records(os.path.join(a.work, "cases.jsonl"))
    want = {f"{m}.{n}" for m, n in cases}
    results = {f"{r['module']}.{r['name']}": r for r in rec.rows if r["verdict"] == "pass" or r["detail"] == "skipped"}
    results = {k: r for k, r in results.items() if k in want}
    known = {}
    if a.times:
        with open(a.times, encoding="utf8") as fh:
            known = {k: c["time"] for k, c in json.load(fh)["cases"].items()}
    print(f"{len(cases)} test cases, {len(results)} done before, {a.jobs} jobs")
    lock = threading.Lock()
    # longest first, a case without a known time before all others
    queue = sorted((c for c in cases if f"{c[0]}.{c[1]}" not in results),
                   key=lambda c: -known.get(f"{c[0]}.{c[1]}", 1e9))

    def worker():
        while True:
            with lock:
                if not queue:
                    return
                m, n = queue.pop(0)
            try:
                v, dt, d = run_case(sb, m, n, BASELINE_LIMIT_S)
            except Exception as e:
                v, dt, d = "error", 0.0, "runner: " + repr(e)[:300]
            row = {"module": m, "name": n, "verdict": v, "time": round(dt, 2), "detail": d}
            rec.add(row)
            with lock:
                results[f"{m}.{n}"] = row
                print(f"[{len(results)}/{len(cases)}] {m}.{n} {v} {dt:.1f}s {d}", flush=True)

    t0 = time.time()
    ths = [threading.Thread(target=worker) for _ in range(a.jobs)]
    for th in ths:
        th.start()
    for th in ths:
        th.join()
    rows = [results[f"{m}.{n}"] for m, n in cases]
    out = {"cases": rows, "wall_s": round(time.time() - t0, 1),
           "cpu_s": round(sum(r["time"] for r in rows), 1)}
    with open(os.path.join(a.work, "baseline.json"), "w", encoding="utf8") as fh:
        json.dump(out, fh, indent=1)
    bad = [r for r in rows if r["verdict"] != "pass"]
    print(f"baseline: {len(rows) - len(bad)}/{len(rows)} pass, sum {out['cpu_s']} s, wall {out['wall_s']} s")
    for r in bad:
        print("  NOT PASSING:", r)
    shutil.rmtree(sb)


# ---------------------------------------------------------------- campaign
QUICK_S = 120  # phase 1 runs its fastest cases one at a time up to this much baseline time


class Mutant:
    """Plan and state of one mutant.

    quick: the fastest selected cases (up to QUICK_S of baseline time), one at a time
    rest:  the other selected cases, then every remaining case of the suite, spread
           over the workers; the formal check runs between quick and rest
    """

    def __init__(self, m, base, medium=0, first=None):
        self.m = m
        self.id = m["id"]
        sel = SELECT.get(m["module"], ALL)
        cases = sorted(base["cases"], key=lambda c: c["time"])
        selected = [c for c in cases if sel is None or c["module"] in sel]
        others = [c for c in cases if not (sel is None or c["module"] in sel)]
        self.quick, acc = [], 0.0
        for c in selected:
            if self.quick and acc + c["time"] > QUICK_S:
                break
            self.quick.append(c)
            acc += c["time"]
        self.p1 = selected
        self.others = others
        self.rest = selected[len(self.quick):] + others
        self.medium = medium
        self.first = first      # regex: these cases join the quick stage (run one at a time)
        self.done = {}          # case tag -> verdict
        self.shadow = None      # case tag -> diverged (bool), from the shadow stage
        self.shadowed = False   # has module or chip shadow data (not only a weak run)
        self.compiled = None    # None, True, False
        self.equiv = None       # None, "equivalent", "not_proven", "error"
        self.inflight = set()
        self.busy = False       # compile or equiv running

    def apply_medium(self):
        """Medium stage: the short cases of the rest also run one at a time, real, except
        those a shadow has already shown the mutant cannot fail; so do the cases that
        match --first (strong checks worth running before any shadow)."""
        if self.first:
            pick = [c for c in self.rest if re.search(self.first, self.tag(c)) and not self.shadow_pass(c)]
            self.quick += pick
            self.rest = [c for c in self.rest if c not in pick]
        if not self.medium:
            return
        short = [c for c in self.rest if c["time"] <= self.medium and not self.shadow_pass(c)]
        self.quick += short
        self.rest = [c for c in self.rest if c not in short]

    @staticmethod
    def tag(c):
        return f"{c['module']}.{c['name']}"

    def shadow_pass(self, c):
        """True when a shadow or the weak run showed that the mutant cannot fail case c."""
        return self.shadow is not None and self.shadow.get(self.tag(c)) is False

    def killed(self):
        return any(v in ("fail", "timeout", "error") for v in self.done.values())

    def verdict(self):
        if self.compiled is False:
            return "invalid"
        if self.killed():
            return "killed"
        if self.equiv is None or self.rest_todo() or not all(
                self.tag(c) in self.done for c in self.quick + self.rest):
            return None
        return "equivalent" if self.equiv == "equivalent" else "survived"

    def in_quick(self):
        return any(self.tag(c) not in self.done for c in self.quick)

    def rest_todo(self):
        """Cases of the rest stage still to run for real. With shadow data, a case in
        which no shadow output differed is passed without running it."""
        todo = []
        for c in self.rest:
            t = self.tag(c)
            if t in self.done:
                continue
            if self.shadow_pass(c):
                self.done[t] = "pass_shadow"
                continue
            todo.append(c)
        return todo

    def parked(self):
        """Survived quick (and medium), waiting for a shadow stage."""
        return (self.compiled is not False and not self.in_quick() and not self.killed()
                and (not self.shadowed or self.medium > 0 or bool(self.first)))

    def replan(self):
        """With shadow or weak data, the quick stage takes the fastest selected cases the
        mutant can still fail, instead of spending its time on cases it cannot fail."""
        if self.shadow is None:
            return
        live = [c for c in self.p1 if not self.shadow_pass(c)]
        quick, acc = [], 0.0
        for c in live:
            if quick and acc + c["time"] > QUICK_S:
                break
            quick.append(c)
            acc += c["time"]
        self.quick = quick
        self.rest = [c for c in self.p1 + self.others if c not in quick]


class Campaign:
    def __init__(self, a):
        self.a = a
        self.t0 = time.time()
        self.base = load_baseline(a.work)
        with open(a.mutants, encoding="utf8") as fh:
            muts = json.load(fh)["mutants"]
        if a.only:
            muts = [m for m in muts if m["id"] in set(a.only)]
        self.rec = Records(os.path.join(a.work, "records.jsonl"))
        self.muts = [Mutant(m, self.base, getattr(a, "medium", 0), getattr(a, "first", None)) for m in muts]
        by_id = {m.id: m for m in self.muts}
        for r in self.rec.rows:  # resume
            mu = by_id.get(r.get("id"))
            if mu is None:
                continue
            if r["kind"] == "reset":  # judged again from scratch (rule changed)
                by_id[mu.id] = Mutant(mu.m, self.base, getattr(a, "medium", 0), getattr(a, "first", None))
                self.muts[self.muts.index(mu)] = by_id[mu.id]
            elif r["kind"] == "compile" and not r["ok"]:
                mu.compiled = False  # a sandbox that compiled is rebuilt when needed
            elif r["kind"] == "case" and r["verdict"] != "cancelled":
                mu.done[r["case"]] = r["verdict"]
            elif r["kind"] == "equiv":
                mu.equiv = r["result"]
        for mid, sh in load_shadow(self.rec.rows).items():
            if mid in by_id:
                by_id[mid].shadow = sh
        ran = {r["group"] for r in self.rec.rows if r["kind"] == "shadowcase"}
        for r in self.rec.rows:  # a group stopped before its first case gives no data
            if r["kind"] == "shadowgroup" and not r["group"].startswith("check") and r["group"] in ran:
                for i in r["ids"]:
                    if i in by_id:
                        by_id[i].shadowed = True
        # stopped between the verdict of a case (or a failed compile) and its "final" row
        have = set()
        for r in self.rec.rows:
            if r["kind"] == "final":
                have.add(r["id"])
            elif r["kind"] == "reset":
                have.discard(r["id"])
        for mu in self.muts:
            if mu.id not in have and (mu.compiled is False or mu.killed()):
                self.add_final(mu)
        self.failed = []  # mutants given up in this run after a runner error
        if getattr(a, "no_formal", False):
            for mu in self.muts:
                mu.equiv = mu.equiv or "skipped"
        for mu in self.muts:
            mu.replan()
            mu.apply_medium()
        self.pending = [m for m in self.muts if m.verdict() is None
                        and not (a.no_rest and m.parked())]
        self.active = []
        self.cv = threading.Condition()
        self.stop_new = False
        self.logdir = os.path.join(a.work, "logs")
        os.makedirs(self.logdir, exist_ok=True)
        self.max_active = 2 * a.jobs
        self.inflight_total = 0

    def sb(self, mu):
        return os.path.join(self.a.work, "sb", mu.id)

    # --- scheduling, called with self.cv held
    def next_job(self):
        while True:
            for mu in sorted(self.active, key=lambda x: x.in_quick()):
                if mu.busy or mu.verdict() is not None:
                    continue
                if mu.compiled is None:
                    mu.busy = True
                    return ("compile", mu, None)
                if mu.in_quick():
                    if mu.inflight:
                        continue
                    c = next(c for c in mu.quick if mu.tag(c) not in mu.done)
                    mu.inflight.add(mu.tag(c))
                    return ("case", mu, c)
                if self.a.no_rest and mu.parked():
                    if not mu.inflight:
                        self.park(mu)
                    continue
                todo = [c for c in mu.rest_todo() if mu.tag(c) not in mu.inflight]
                if todo:
                    mu.inflight.add(mu.tag(todo[0]))
                    return ("case", mu, todo[0])
                if mu.equiv is None and not mu.inflight:
                    mu.busy = True
                    return ("equiv", mu, None)
            if self.a.max_minutes and time.time() - self.t0 > 60 * self.a.max_minutes:
                self.stop_new = True
            if self.pending and not self.stop_new and len(self.active) < self.max_active:
                mu = self.pending.pop(0)
                self.active.append(mu)
                if mu.compiled is None:
                    mu.busy = True
                    return ("compile", mu, None)
                continue
            if not self.active and (not self.pending or self.stop_new):
                return None
            self.cv.wait(timeout=5)

    def park(self, mu):
        self.active.remove(mu)
        shutil.rmtree(self.sb(mu), ignore_errors=True)
        self.rec.add({"id": mu.id, "kind": "parked", "t": round(time.time() - self.t0, 1)})
        print(f"{time.strftime('%H:%M:%S')} {mu.id} parked for the shadow stage", flush=True)
        self.cv.notify_all()

    def add_final(self, mu):
        killer = next((k for k, x in mu.done.items() if x in ("fail", "timeout", "error")), None)
        n_shadow = sum(1 for x in mu.done.values() if x == "pass_shadow")
        self.rec.add({"id": mu.id, "kind": "final", "verdict": mu.verdict(), "killer": killer,
                      "cases_run": len(mu.done) - n_shadow, "cases_shadow": n_shadow,
                      "t": round(time.time() - self.t0, 1)})
        return killer

    def finish_if_done(self, mu):
        v = mu.verdict()
        if v is None or mu.inflight or mu.busy:
            return
        if mu in self.active:
            self.active.remove(mu)
            killer = self.add_final(mu)
            shutil.rmtree(self.sb(mu), ignore_errors=True)
            n_done = sum(1 for m in self.muts if m.verdict() is not None)
            with open(os.path.join(self.a.work, "progress.txt"), "w", encoding="utf8") as fh:
                counts = {}
                for m in self.muts:
                    st = m.verdict() or ("parked" if m.parked() else "pending")
                    counts[st] = counts.get(st, 0) + 1
                fh.write(f"{time.strftime('%H:%M:%S')} done {n_done}/{len(self.muts)} {counts} "
                         f"elapsed {time.time() - self.t0:.0f}s\n")
            print(f"{time.strftime('%H:%M:%S')} {mu.id} {v} {killer or ''} ({n_done}/{len(self.muts)})", flush=True)

    # --- jobs
    def do(self, job):
        kind, mu, c = job
        if kind == "compile":
            sb = self.sb(mu)
            make_sandbox(sb, test_dir(self.a), mu.m)
            ok, log = compile_sb(sb)
            # invalid needs an error of iverilog at a source line; a warning is not enough
            if not ok and not re.search(r"(?m)\.v:\d+: (?:syntax |internal )?error\b", log):
                raise RuntimeError("the compile failed for another reason than the mutant: " + log[-300:])
            self.rec.add({"id": mu.id, "kind": "compile", "ok": ok, "log": "" if ok else log[-600:]})
            with self.cv:
                mu.compiled = ok
                mu.busy = False
        elif kind == "equiv":
            import mutequiv
            try:
                res, detail = mutequiv.check(mu.m, os.path.join(self.sb(mu), "src"),
                                             os.path.join(self.a.work, "equiv", mu.id))
            except Exception as e:  # a crash of the check is "not proven", never "equivalent"
                res, detail = "error", repr(e)[:300]
            self.rec.add({"id": mu.id, "kind": "equiv", "result": res, "detail": detail})
            with self.cv:
                mu.equiv = res
                mu.busy = False
        else:
            tag = mu.tag(c)
            log = os.path.join(self.logdir, f"{mu.id}__{tag}.log")
            v, dt, d = run_case(self.sb(mu), c["module"], c["name"], limit_for(c["time"]), key=mu.id, log_path=log)
            if v == "pass":
                os.remove(log)
            with self.cv:
                if mu.killed() and v != "pass":
                    v = "cancelled"  # stopped because another case already killed it
                if v != "cancelled":
                    mu.done[tag] = v
                mu.inflight.discard(tag)
            self.rec.add({"id": mu.id, "kind": "case", "case": tag, "verdict": v, "time": round(dt, 2),
                          "detail": d})
            if v in ("fail", "timeout", "error"):
                PROCS.stop(mu.id)
        with self.cv:
            self.finish_if_done(mu)
            self.cv.notify_all()

    def worker(self):
        while True:
            with self.cv:
                job = self.next_job()
            if job is None:
                with self.cv:
                    self.cv.notify_all()
                return
            try:
                self.do(job)
            except Exception as e:
                print("worker error", job[0], job[1].id, repr(e), flush=True)
                # give this mutant up for this run and go on, so the number of workers stays
                with self.cv:
                    job[1].busy = False
                    if job[2] is not None:
                        job[1].inflight.discard(job[1].tag(job[2]))
                    if job[1] in self.active:
                        self.active.remove(job[1])
                    self.failed.append(job[1].id)
                    self.cv.notify_all()

    def run(self):
        print(f"{len(self.muts)} mutants, {len(self.pending)} to do, {self.a.jobs} jobs", flush=True)
        ths = [threading.Thread(target=self.worker, daemon=True) for _ in range(self.a.jobs)]
        for th in ths:
            th.start()
        for th in ths:
            th.join()
        left = sum(1 for m in self.muts if m.verdict() is None)
        # parked mutants wait for a later stage; any other one without a verdict is unfinished
        undone = [m.id for m in self.muts if m.verdict() is None and not (self.a.no_rest and m.parked())]
        print(f"stopped after {time.time() - self.t0:.0f} s, {left} mutants left", flush=True)
        if self.failed or (undone and not self.stop_new):
            sys.exit(f"INCOMPLETE run: runner errors {self.failed}, not finished {undone}")


def load_shadow(rows):
    """{mutant id: {case: diverged}} from the shadow and weak groups (check groups
    excluded). Every case of a group stands on its own, so an interrupted group still
    counts for the cases it finished. A case is False (the mutant cannot fail it) as soon
    as one valid run shows it: a weak run without infection, or a module or chip shadow
    that never differed. Shadows do not count for the test modules that read internal
    signals (READS_INTERNALS); the weak run does, since an uninfected mutant simulates
    exactly like the original. A case that did not pass in a run counts as diverged for
    every mutant of that run."""
    groups, cases = {}, {}
    for r in rows:
        if r["kind"] in ("shadowgroup", "weakgroup"):
            groups[r["group"]] = r
        elif r["kind"] == "shadowcase":
            cases.setdefault(r["group"], {})[r["case"]] = (r["verdict"], set(r["diverged"]))
        elif r["kind"] == "weakcase":
            cases.setdefault(r["group"], {})[r["case"]] = (r["verdict"], set(r["infected"]))
    out = {}
    for g, gr in groups.items():
        if g.startswith("check"):
            continue
        weak = gr["kind"] == "weakgroup"
        cs = cases.get(g, {})
        for i in gr["ids"]:
            d = out.setdefault(i, {})
            for c, (v, div) in cs.items():
                if not weak and real_only(c.split(".")[0]):
                    continue
                d[c] = d.get(c, True) and ((v != "pass") or (i in div))
    return out


def cmd_shadow(a):
    """Shadow stage: run the unmodified chip with shadow copies of mutated modules."""
    import mutshadow
    a.only, a.max_minutes, a.no_rest = None, 0, True
    camp = Campaign(a)
    by_id = {m.id: m for m in camp.muts}
    rec = camp.rec
    finals = {r["id"]: r for r in rec.rows if r["kind"] == "final"}
    all_cases = {f"{c['module']}.{c['name']}": c for c in camp.base["cases"]}
    if a.resume:
        gr = next(r for r in rec.rows if r["kind"] == "shadowgroup" and r["group"] == a.resume)
        chosen = [by_id[i] for i in gr["ids"]]
    elif a.ids:
        chosen = [by_id[i] for i in a.ids]
    elif a.level == "chip":
        # module-level data says these cases could differ; the chip level decides
        chosen = [m for m in camp.muts if m.shadow is not None and not m.killed()
                  and any(m.shadow.get(m.tag(c)) and m.tag(c) not in m.done for c in m.rest)]
    else:
        chosen = [m for m in camp.muts if m.parked()]
    if a.modules and not a.resume:
        chosen = [m for m in chosen if m.m["module"] in a.modules]
    if not chosen:
        print("nothing to shadow")
        return
    if a.resume:
        tags = gr["cases"]
    elif a.killers:
        tags = sorted({finals[m.id]["killer"] for m in chosen})
    elif a.level == "chip" and not a.ids:
        tags = sorted({m.tag(c) for m in chosen for c in m.rest
                       if m.shadow.get(m.tag(c)) and m.tag(c) not in m.done})
    elif a.ids:
        tags = sorted({m.tag(c) for m in chosen for c in m.rest
                       if m.tag(c) not in m.done and not m.shadow_pass(c)})
    else:  # module level: every case some chosen mutant can still fail
        tags = sorted({m.tag(c) for m in chosen for c in m.p1 + m.others
                       if m.tag(c) not in m.done and not m.shadow_pass(c)})
    if a.skip_cases and not a.resume:
        tags = [t for t in tags if t not in set(a.skip_cases)]
    if not a.killers and not a.weak:  # a shadow cannot speak for these cases
        tags = [t for t in tags if not real_only(all_cases[t]["module"])]
    existing = [r["group"] for r in rec.rows if r["kind"] in ("shadowgroup", "weakgroup")]
    if a.resume:
        # finish an interrupted group: same mutants and cases, only the missing cases
        gr = next(r for r in rec.rows if r["kind"] == "shadowgroup" and r["group"] == a.resume)
        chosen = [by_id[i] for i in gr["ids"]]
        tags = gr["cases"]
        a.level = gr.get("level", "module")
        a.chip_ids = gr.get("chip_ids") or []
        a.group = len(chosen)
    for start in range(0, len(chosen), a.group):
        part = chosen[start:start + a.group]
        if a.resume:
            g = a.resume
            have = {r["case"] for r in rec.rows if r["kind"] == "shadowcase" and r["group"] == g}
        else:
            g = ("check" if a.killers else {"chip": "c", "mixed": "x"}.get(a.level, "g")) + f"{len(existing) + 1}p{os.getpid()}"
            existing.append(g)
            have = set()
            rec.add({"kind": "shadowgroup", "group": g, "level": a.level, "ids": [m.id for m in part],
                     "cases": tags, "chip_ids": sorted(set(a.chip_ids or []) & {m.id for m in part})})
        sb = os.path.join(a.work, "sb_shadow_" + g)
        make_sandbox(sb, test_dir(a))
        if a.weak:
            # the same runs also give the weak data: the original chip of the sandbox
            # carries an infection monitor for these mutants (and any --weak-extra)
            import mutinf
            wm = [m.m for m in part] + [by_id[i].m for i in (a.weak_extra or []) if i in by_id]
            kinds = mutinf.instrument(os.path.join(REPO, "src"), os.path.join(sb, "src"), wm)
            if not a.resume:
                rec.add({"kind": "weakgroup", "group": g + "w", "ids": sorted(i for i, k in kinds.items() if k != "always"),
                         "always": sorted(i for i, k in kinds.items() if k == "always"), "cases": tags})
        texts = {}
        for m in part:
            tmp = os.path.join(sb, "mut_" + m.id)
            os.makedirs(tmp)
            shutil.copy2(os.path.join(REPO, "src", m.m["file"]), tmp)
            apply_mutant(tmp, m.m)
            with open(os.path.join(tmp, m.m["file"]), encoding="utf8") as fh:
                texts[m.id] = fh.read()
        files = mutshadow.build([m.m for m in part], texts, os.path.join(REPO, "src"),
                                os.path.join(sb, "shadow"), level=a.level, chip_ids=a.chip_ids or [])
        ok, log = compile_sb(sb, ["-s", "mutshadow"] + files)
        if not ok:
            sys.exit(f"shadow group {g} does not compile:\n{log}")
        print(f"group {g}: {len(part)} mutants, {len(tags)} cases, {len(have)} done before", flush=True)
        # longest first keeps the last straggler short; shortest first checks the most
        # cases when the run may be stopped at a time limit
        sign = 1 if a.order == "short" else -1
        queue = sorted((t for t in tags if t not in have), key=lambda t: sign * all_cases[t]["time"])
        lock = threading.Lock()

        def worker():
            while True:
                with lock:
                    if not queue:
                        return
                    t = queue.pop(0)
                c = all_cases[t]
                lp = os.path.join(sb, f"log_{t}.txt")
                v, dt, d = run_case(sb, c["module"], c["name"], 3 * limit_for(c["time"]), log_path=lp,
                                    stop_is_error=False, full=True)
                with open(lp, encoding="utf8", errors="replace") as fh:
                    text = fh.read()
                div, conv = mutshadow.diverged(text), mutshadow.converged(text)
                os.remove(lp)
                rec.add({"kind": "shadowcase", "group": g, "case": t, "verdict": v, "time": round(dt, 2),
                         "diverged": sorted(div), "converged": sorted(conv - div), "detail": d})
                if a.weak:
                    import mutinf
                    rec.add({"kind": "weakcase", "group": g + "w", "case": t, "verdict": v, "time": round(dt, 2),
                             "infected": sorted(mutinf.infected(text)), "log_chars": len(text), "detail": d})
                print(f"{time.strftime('%H:%M:%S')} {g} {t} {v} {dt:.0f}s diverged {len(div)}", flush=True)

        ths = [threading.Thread(target=worker) for _ in range(a.jobs)]
        for th in ths:
            th.start()
        for th in ths:
            th.join()
        shutil.rmtree(sb, ignore_errors=True)
        if a.killers:
            got = {}
            for r in rec.rows:
                if r["kind"] == "shadowcase" and r["group"] == g:
                    got[r["case"]] = set(r["diverged"])
            miss = [m.id for m in part if m.id not in got.get(finals[m.id]["killer"], set())]
            print(f"check {g}: {len(part) - len(miss)}/{len(part)} killed mutants diverge in their killing case;"
                  f" not: {miss}", flush=True)


def cmd_weak(a):
    """Weak run: every case once on the original design instrumented with an infection
    monitor per mutant (mutinf.py); records in which cases each mutant is infected."""
    import mutinf
    rec = Records(os.path.join(a.work, "records.jsonl"))
    base = load_baseline(a.work)
    all_cases = {f"{c['module']}.{c['name']}": c for c in base["cases"]}
    with open(a.mutants, encoding="utf8") as fh:
        muts = json.load(fh)["mutants"]
    if a.ids:
        muts = [m for m in muts if m["id"] in set(a.ids)]
    if a.resume:
        gr = next(r for r in rec.rows if r["kind"] == "weakgroup" and r["group"] == a.resume)
        g, ids = a.resume, set(gr["ids"]) | set(gr["always"])
        muts = [m for m in muts if m["id"] in ids]
        have = {r["case"] for r in rec.rows if r["kind"] == "weakcase" and r["group"] == g}
        tags = gr["cases"]
    else:
        n = sum(1 for r in rec.rows if r["kind"] in ("shadowgroup", "weakgroup"))
        g = f"w{n + 1}p{os.getpid()}"
        have = set()
        tags = sorted(t for t in all_cases if not a.cases or re.search(a.cases, t))
    sb = os.path.join(a.work, "sb_weak_" + g)
    make_sandbox(sb, test_dir(a))
    kinds = mutinf.instrument(os.path.join(REPO, "src"), os.path.join(sb, "src"), muts)
    ok, log = compile_sb(sb)
    if not ok:
        sys.exit(f"weak group {g} does not compile:\n{log}")
    if not a.resume:  # after the compile: a group that does not compile leaves no record
        rec.add({"kind": "weakgroup", "group": g, "ids": sorted(i for i, k in kinds.items() if k != "always"),
                 "always": sorted(i for i, k in kinds.items() if k == "always"), "cases": tags})
    queue = sorted((t for t in tags if t not in have), key=lambda t: -all_cases[t]["time"])
    print(f"weak group {g}: {len(kinds)} mutants ({sum(k != 'always' for k in kinds.values())} with a monitor), "
          f"{len(queue)} cases", flush=True)
    lock = threading.Lock()

    def worker():
        while True:
            with lock:
                if not queue:
                    return
                tag = queue.pop(0)
            c = all_cases[tag]
            lp = os.path.join(sb, f"log_{tag}.txt")
            try:
                v, dt, d = run_case(sb, c["module"], c["name"], 3 * limit_for(c["time"]), log_path=lp, full=True)
                with open(lp, encoding="utf8", errors="replace") as fh:
                    text = fh.read()
            except Exception as e:  # no record: the case counts as left
                print("worker error", tag, repr(e), flush=True)
                continue
            inf = mutinf.infected(text)
            os.remove(lp)
            rec.add({"kind": "weakcase", "group": g, "case": tag, "verdict": v, "time": round(dt, 2),
                     "infected": sorted(inf), "log_chars": len(text), "detail": d})
            print(f"{time.strftime('%H:%M:%S')} {g} {tag} {v} {dt:.0f}s infected {len(inf)}", flush=True)

    ths = [threading.Thread(target=worker) for _ in range(a.jobs)]
    for th in ths:
        th.start()
    for th in ths:
        th.join()
    shutil.rmtree(sb, ignore_errors=True)
    left = set(tags) - {r["case"] for r in rec.rows if r["kind"] == "weakcase" and r["group"] == g}
    if left:
        sys.exit(f"INCOMPLETE weak group {g}: {sorted(left)}")


def cmd_monitor_check(a):
    """Before any long stage: do the sources with every mutant's infection monitor compile, in
    the chip's bench and in every own bench? The weak runs monitor a subset of these."""
    import mutinf
    with open(a.mutants, encoding="utf8") as fh:
        muts = json.load(fh)["mutants"]
    os.makedirs(a.work, exist_ok=True)
    sb = os.path.join(a.work, "sb_monitor")
    make_sandbox(sb, test_dir(a))
    kinds = mutinf.instrument(os.path.join(REPO, "src"), os.path.join(sb, "src"), muts)
    ok, log = compile_sb(sb)
    bad = [] if ok else ["chip bench:\n" + log]
    builds = {}
    for pymod, vs in OWN_BENCH.items():
        for v, (_, build) in vs.items():
            if build:
                builds.setdefault(build, (pymod, v))
    for build, (pymod, v) in builds.items():
        ok, log = build_bench(sb, pymod, v)
        if not ok:
            bad.append(f"{build}:\n{log}")
    shutil.rmtree(sb, ignore_errors=True)
    if bad:
        sys.exit("MONITORS DO NOT COMPILE\n" + "\n".join(bad))
    n = sum(k == "always" for k in kinds.values())
    print(f"monitors of {len(kinds) - n} mutants compile in the chip bench and {len(builds)} own benches; "
          f"{n} mutants without a monitor")


def cmd_weak_check(a):
    """Check of the weak run: a mutant killed by a case must be infected in that case."""
    rec = Records(os.path.join(a.work, "records.jsonl"))
    killers = {}
    for r in rec.rows:
        if r["kind"] == "case" and r["verdict"] in ("fail", "timeout", "error"):
            killers.setdefault(r["id"], set()).add(r["case"])
    groups = {r["group"]: r for r in rec.rows if r["kind"] == "weakgroup"}
    inf = {}
    for r in rec.rows:
        if r["kind"] == "weakcase" and r["verdict"] == "pass":
            for i in r["infected"]:
                inf.setdefault((r["group"], r["case"]), set()).add(i)
            inf.setdefault((r["group"], r["case"]), set())
    n, bad = 0, []
    for g, gr in groups.items():
        for i in gr["ids"]:
            for c in killers.get(i, ()):
                if (g, c) in inf:
                    n += 1
                    if i not in inf[(g, c)]:
                        bad.append((i, c))
    print(f"{n} (killed mutant, killing case) pairs covered by weak runs; not infected: {bad}")


def cmd_verify_timeouts(a):
    """Rerun the killing case of every mutant killed by a wall-clock timeout, with a
    limit of 20 x baseline + 600 s, so the test's own time limit (or a pass) decides.
    v4: also of every mutant killed by an error (no result file, a bench that does not
    compile, $stop), which a fault of the machine can cause too."""
    rec = Records(os.path.join(a.work, "records.jsonl"))
    base = {f"{c['module']}.{c['name']}": c for c in load_baseline(a.work)["cases"]}
    with open(a.mutants, encoding="utf8") as fh:
        muts = {m["id"]: m for m in json.load(fh)["mutants"]}
    done = {r["id"] for r in rec.rows if r["kind"] == "tverify"}
    todo = []
    for r in rec.rows:
        if r["kind"] == "final" and r["verdict"] == "killed" and r["id"] not in done:
            kc = [x for x in rec.rows if x["kind"] == "case" and x["id"] == r["id"]
                  and x["case"] == r["killer"]]
            if kc and kc[-1]["verdict"] in ("timeout", "error"):
                todo.append((r["id"], r["killer"]))
    print(f"{len(todo)} timeout and error kills to verify", flush=True)
    want = {i for i, _ in todo}
    lock = threading.Lock()

    def worker():
        while True:
            with lock:
                if not todo:
                    return
                mid, case = todo.pop(0)
            sb = os.path.join(a.work, "sb_tv", mid)
            c = base[case]
            try:
                make_sandbox(sb, test_dir(a), muts[mid])
                ok, log = compile_sb(sb)
                if not ok:  # it compiled in the campaign
                    raise RuntimeError("does not compile: " + log[-300:])
                v, dt, d = run_case(sb, c["module"], c["name"], 20 * c["time"] + 600,
                                    log_path=os.path.join(a.work, "logs", f"{mid}__tverify.log"))
                if v == "cancelled":
                    raise RuntimeError("the simulation was killed from outside")
            except Exception as e:  # no record: the mutant counts as left
                print("worker error", mid, repr(e), flush=True)
                continue
            rec.add({"id": mid, "kind": "tverify", "case": case, "verdict": v, "time": round(dt, 2), "detail": d})
            print(f"{time.strftime('%H:%M:%S')} {mid} {case} {v} {dt:.0f}s {d[:80]}", flush=True)
            shutil.rmtree(sb, ignore_errors=True)

    ths = [threading.Thread(target=worker) for _ in range(a.jobs)]
    for th in ths:
        th.start()
    for th in ths:
        th.join()
    rows = [r for r in rec.rows if r["kind"] == "tverify"]
    bad = [r["id"] for r in rows if r["verdict"] == "pass"]
    print(f"verified {len(rows)}: {len(rows) - len(bad)} still fail, passed: {bad}", flush=True)
    left = want - {r["id"] for r in rows}
    if left:
        sys.exit(f"INCOMPLETE verify-timeouts: {sorted(left)}")


def cmd_equiv(a):
    """Run the formal check ahead of time for mutants that are still alive (parked or in
    the rest stage), so the end of the campaign does not wait for it.
    v4: an error is tried once more. If it stays and yosys still proves an unchanged module
    equal to itself, the error belongs to the mutant: "not_proven", detail "equiv_error: ...".
    If that self check fails, the environment is broken and the command stops."""
    import mutequiv
    mutequiv.RUN = run_proc
    a.only, a.max_minutes, a.no_rest = None, 0, True
    camp = Campaign(a)
    todo = [m for m in camp.muts if m.equiv in (None, "error") and m.verdict() is None and not m.killed()
            and m.compiled is not False and (not a.modules or m.m["module"] in a.modules)
            and (not a.ids or m.id in a.ids)]
    print(f"{len(todo)} mutants to check", flush=True)
    lock = threading.Lock()
    errors = {}  # mutant id -> detail of its last error in this run

    def self_check():
        try:
            res, detail = mutequiv.check({"module": "pe_frule"}, os.path.join(REPO, "src"),
                                         os.path.join(a.work, "equiv", "self_check"))
        except Exception as e:
            res, detail = "error", repr(e)[:300]
        print(f"self check of yosys on an unchanged pe_frule: {res} {detail}", flush=True)
        if res != "equivalent":
            sys.exit("EQUIV ENVIRONMENT: yosys does not prove an unchanged module, no error is charged to a mutant")

    if todo:
        self_check()

    def worker():
        while True:
            with lock:
                if not todo:
                    return
                mu = todo.pop(0)
            src = os.path.join(a.work, "equiv_src", mu.id)
            try:
                shutil.rmtree(src, ignore_errors=True)
                shutil.copytree(os.path.join(REPO, "src"), src)
                apply_mutant(src, mu.m)
                res, detail = mutequiv.check(mu.m, src, os.path.join(a.work, "equiv", mu.id))
            except Exception as e:  # a crash of the check is "not proven", never "equivalent"
                res, detail = "error", repr(e)[:300]
            shutil.rmtree(src, ignore_errors=True)
            camp.rec.add({"id": mu.id, "kind": "equiv", "result": res, "detail": detail})
            with lock:
                errors.pop(mu.id, None)
                if res == "error":
                    errors[mu.id] = detail
            print(f"{time.strftime('%H:%M:%S')} {mu.id} {res} {detail[:80]}", flush=True)

    for _ in range(2):  # the second round takes the errors of the first one
        ths = [threading.Thread(target=worker) for _ in range(a.jobs)]
        for th in ths:
            th.start()
        for th in ths:
            th.join()
        todo += [m for m in camp.muts if m.id in errors]
    if errors:
        self_check()
        for i, detail in sorted(errors.items()):
            camp.rec.add({"id": i, "kind": "equiv", "result": "not_proven", "detail": "equiv_error: " + detail})
        print(f"not proven after two errors {len(errors)}: {sorted(errors)}", flush=True)
    last = {r["id"]: r for r in camp.rec.rows if r["kind"] == "equiv"}
    bad = {i: r["detail"][:120] for i, r in last.items() if r["result"] == "error"}
    print(f"equiv results {len(last)}, errors {len(bad)}", flush=True)
    if bad:
        sys.exit(f"EQUIV ERRORS (run again to repeat only these): {bad}")


def cmd_run(a):
    if a.jobs > MAX_JOBS:
        sys.exit(f"at most {MAX_JOBS} jobs")
    Campaign(a).run()


# ---------------------------------------------------------------- report
def cmd_report(a):
    import mutreport
    mutreport.report(a.work, a.mutants, a.out)


def cmd_list(a):
    cases = list_tests(a.tests or os.path.join(REPO, "test"))
    for m, n in cases:
        print(f"{m}.{n}")
    print(f"{len(cases)} cases", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("baseline")
    b.add_argument("--work", required=True)
    b.add_argument("--jobs", type=int, default=8)
    b.add_argument("--tests", default=None, help="test directory (default: repository test/)")
    b.add_argument("--cases", default=None, help="only test cases whose module.name matches")
    b.add_argument("--times", default=None, help="JSON with known times (baseline_seed.json): longest first")
    r = sub.add_parser("run")
    r.add_argument("--work", required=True)
    r.add_argument("--tests", default=None, help="test directory (default: repository test/)")
    r.add_argument("--mutants", required=True)
    r.add_argument("--jobs", type=int, default=8)
    r.add_argument("--max-minutes", type=float, default=0, help="start no new mutant after this")
    r.add_argument("--only", nargs="*", default=None)
    r.add_argument("--no-rest", action="store_true",
                   help="park survivors of quick for the shadow stage")
    r.add_argument("--no-formal", action="store_true", help="skip the formal check (rerun with new tests)")
    r.add_argument("--first", default=None,
                   help="cases matching this regex join the quick stage (e.g. strong checks)")
    r.add_argument("--medium", type=float, default=0,
                   help="also run every case up to this baseline time one at a time before parking")
    eq = sub.add_parser("equiv")
    eq.add_argument("--work", required=True)
    eq.add_argument("--mutants", required=True)
    eq.add_argument("--jobs", type=int, default=2)
    eq.add_argument("--modules", nargs="*", default=None)
    eq.add_argument("--ids", nargs="*", default=None)
    tv = sub.add_parser("verify-timeouts")
    tv.add_argument("--work", required=True)
    tv.add_argument("--tests", default=None, help="test directory (default: repository test/)")
    tv.add_argument("--mutants", required=True)
    tv.add_argument("--jobs", type=int, default=4)
    sh = sub.add_parser("shadow")
    sh.add_argument("--work", required=True)
    sh.add_argument("--tests", default=None, help="test directory (default: repository test/)")
    sh.add_argument("--mutants", required=True)
    sh.add_argument("--jobs", type=int, default=8)
    sh.add_argument("--group", type=int, default=40, help="mutants per shadow simulation")
    sh.add_argument("--ids", nargs="*", default=None, help="these mutants instead of the parked ones")
    sh.add_argument("--level", choices=["module", "chip", "mixed"], default="module",
                    help="mixed: chip shadows for top-level mutants, module shadows for the others")
    sh.add_argument("--chip-ids", nargs="*", default=None,
                    help="mixed level: these mutants get chip shadows too (reset values rewritten soon)")
    sh.add_argument("--skip-cases", nargs="*", default=None,
                    help="leave these cases out (e.g. finished by an earlier group of the same mutants)")
    sh.add_argument("--weak", action="store_true",
                    help="also instrument the original chip with weak monitors (same runs)")
    sh.add_argument("--weak-extra", nargs="*", default=None,
                    help="more mutants to monitor in the weak part (e.g. killed ones, as a check)")
    sh.add_argument("--modules", nargs="*", default=None, help="only mutants of these RTL modules")
    sh.add_argument("--resume", default=None, help="finish this interrupted group")
    sh.add_argument("--order", choices=["long", "short"], default="long",
                    help="run the longest or the shortest cases first")
    sh.add_argument("--killers", action="store_true",
                    help="check: run only the killing case of each (killed) mutant")
    wk = sub.add_parser("weak")
    wk.add_argument("--work", required=True)
    wk.add_argument("--mutants", required=True)
    wk.add_argument("--tests", default=None, help="test directory (default: repository test/)")
    wk.add_argument("--jobs", type=int, default=6)
    wk.add_argument("--ids", nargs="*", default=None, help="only these mutants")
    wk.add_argument("--cases", default=None, help="only test cases whose module.name matches")
    wk.add_argument("--resume", default=None, help="finish this interrupted group")
    mc = sub.add_parser("monitor-check", help="compile the sources with every mutant's infection monitor")
    mc.add_argument("--work", required=True)
    mc.add_argument("--mutants", required=True)
    mc.add_argument("--tests", default=None, help="test directory (default: repository test/)")
    wc = sub.add_parser("weak-check")
    wc.add_argument("--work", required=True)
    lt = sub.add_parser("list", help="print the test cases (a check: each decorator gives one test)")
    lt.add_argument("--tests", default=None, help="test directory (default: repository test/)")
    p = sub.add_parser("report")
    p.add_argument("--work", required=True)
    p.add_argument("--mutants", required=True)
    p.add_argument("--out", default=None)
    a = ap.parse_args()
    if a.cmd != "report" and getattr(a, "jobs", 1) > MAX_JOBS:
        sys.exit(f"at most {MAX_JOBS} jobs")
    watch_stop()
    {"baseline": cmd_baseline, "monitor-check": cmd_monitor_check, "run": cmd_run, "shadow": cmd_shadow, "report": cmd_report,
     "verify-timeouts": cmd_verify_timeouts, "equiv": cmd_equiv, "weak": cmd_weak,
     "weak-check": cmd_weak_check, "list": cmd_list}[a.cmd](a)


if __name__ == "__main__":
    main()

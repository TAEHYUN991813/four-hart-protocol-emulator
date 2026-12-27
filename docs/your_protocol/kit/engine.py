#!/usr/bin/env python3
# 지어낸 프로토콜 하나의 폴더를 만들고, 그 시험을 노드 모형, 빈 프로그램의 칩, 제출 회로에서 돌리는 도구
"""What new.sh, task.sh, check.sh and the ./run of the two authors do. Python 3 with the cocotb of test/requirements.txt.

  engine.py new NAME [--draw]          a folder with the outline of the text
  engine.py task tests NAME [again]    the folder of the author of the tests, and the text to give to this author
  engine.py task program NAME          the same for the author of the program
  engine.py check NAME                 the tests on the submitted circuit with the program
  engine.py run FOLDER [MODE [TEST]]   ./run in the folder of an author

Files are written only to ~/your_protocol (or $YOUR_PROTOCOL_DIR) and to temporary folders that are deleted at the end."""
import ast
import fcntl
import hashlib
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections import namedtuple
from importlib import metadata
from pathlib import Path
from xml.etree import ElementTree

sys.dont_write_bytecode = True              # nothing is written into the repository, not even __pycache__
KIT = Path(__file__).resolve().parent
HERE, REPO = KIT.parent, KIT.parents[2]
BENCH = REPO / "heldout/invented_fast/kit"  # node.py, node_model.py, wires.py, model_chip.v: the bench of the invented protocols, unchanged
WORK = Path(os.path.abspath(os.path.expanduser(os.environ.get("YOUR_PROTOCOL_DIR") or "~/your_protocol")))
SELF = os.environ.get("CALLED_AS", "docs/your_protocol")     # as the user typed it, so that the next command can be copied
EXAMPLE = "example"
MAX_WORDS = 2000                            # of the text, as limits.md says

# The submitted circuit as git names it (heldout/invented/rules.md): two folders and a file.
SUBMITTED = {"src": "8c316b21ae05f4262fd10074bb8f46d7e16cbb9e", "macro": "76c290dff1275bee3991beecb7588d27855916d9",
             "info.yaml": "82190b6939326a850a77a847db3294f620640de2"}
FROM_TEST = ["Makefile", "tb.v", "test.py", "fw_host.py", "hart_slot.py", "late_check.py", "late_trace.py"]
OF_THE_BENCH = {"node.py", "node_bench.py", "wires.py", *(f for f in FROM_TEST if f.endswith(".py"))}
VERILATOR_FLAGS = "--timing -O3 -Wno-fatal -Wno-lint -Wno-style"
EMPTY = "hart1:\n  halt\n"
MODEL_MAKEFILE = """SIM = icarus
TOPLEVEL_LANG = verilog
COMPILE_ARGS = -DGL_TEST -DNODUMP
VERILOG_SOURCES = tb.v model_chip.v
TOPLEVEL = tb
include $(shell cocotb-config --makefiles)/Makefile.sim
"""


class Stop(Exception):
    """A failure. Its text is one line that says what to do."""


Result = namedtuple("Result", "message error ms seconds")   # message is "" if the test passed; ms of simulated time


# ---- names, folders, files

def folder(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,30}", name):
        raise Stop(f"'{name}' is not a name: use letters, digits, _ and -, at most 31")
    if REPO == WORK or REPO in WORK.parents:
        raise Stop(f"{WORK} lies inside the repository: set YOUR_PROTOCOL_DIR to a folder outside")
    if " " in str(WORK):
        raise Stop(f"make cannot work in {WORK}, because of the space: set YOUR_PROTOCOL_DIR to another folder")
    return WORK / name


def existing(name):
    f = folder(name)
    if not (f / "spec.md").is_file():
        raise Stop(f"there is no {f}/spec.md: {SELF}/new.sh {name} makes it")
    return f


def write(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)


def copy(sources, target):
    """Copies files and folders into a folder that this tool owns; what was there before is replaced."""
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    for s in sources:
        shutil.copytree(s, target / s.name) if s.is_dir() else shutil.copy(s, target)


def git_hash(path):
    """The hash that git gives a file or a folder. It is worked out from the files, so it also shows local changes."""
    if path.is_dir():
        parts = sorted((p.name + "/" * p.is_dir(), p) for p in path.iterdir())
        body = b"".join(b"%s %s\0" % (b"40000" if p.is_dir() else b"100644", p.name.encode()) + bytes.fromhex(git_hash(p)) for _, p in parts)
        return hashlib.sha1(b"tree %d\0" % len(body) + body).hexdigest()
    body = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(body) + body).hexdigest()


def fingerprints(spec, tests):
    """The SHA-256 of the text and of each file of the tests, by name."""
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (spec, *sorted(tests.glob("*.py"))) if p.is_file()}


def differing(a, b):
    return sorted(name for name in {*a, *b} if a.get(name) != b.get(name))


def shown(prints):
    return ", ".join(f"{name} {h[:12]}" for name, h in prints.items())


def circuit():
    for name, wanted in SUBMITTED.items():
        if not (REPO / name).exists() or git_hash(REPO / name) != wanted:
            raise Stop(f"{name} is not that of the submitted circuit: \"git -C '{REPO}' checkout HEAD -- {name}\" brings it back; move files away that you added")


# ---- the simulators

def tools():
    """Stops if something is missing that every run needs."""
    wanted = re.search(r"^cocotb==(\S+)", (REPO / "test/requirements.txt").read_text(), re.M)[1]
    try:
        found = metadata.version("cocotb")
    except metadata.PackageNotFoundError:
        found = None
    if found != wanted:
        raise Stop(f"{sys.executable} has {'no cocotb' if found is None else 'cocotb ' + found}, but {wanted} is needed: python3 -m venv ~/pe-venv && "
                   f". ~/pe-venv/bin/activate && pip install -r '{REPO}/test/requirements.txt'")
    for program in ("make", "iverilog"):
        if not shutil.which(program):
            raise Stop(f"{program} is missing. On Ubuntu: sudo apt-get install {program}")
    if " " in tempfile.gettempdir():
        raise Stop(f"make cannot work in {tempfile.gettempdir()}, because of the space: set TMPDIR to another folder")


def output(*command):
    try:
        return subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace").stdout
    except OSError:
        return ""


def simulator():
    """The simulator for the chip, and a line that tells which one it is."""
    verilator = re.match(r"Verilator (\d+)\.(\d+)", output("verilator", "--version"))
    good = verilator and (int(verilator[1]), int(verilator[2])) >= (5, 36) and any(map(shutil.which, ("g++", "clang++")))
    want = os.environ.get("SIM", "")
    if want not in ("", "icarus", "verilator"):
        raise Stop(f"SIM={want} is not known: unset SIM, or set it to icarus or verilator")
    if want == "verilator" and not good:
        raise Stop("SIM=verilator needs Verilator 5.036 or newer and g++ on the PATH: install them, or unset SIM")
    if good and want != "icarus":
        return "verilator", f"{verilator[0]}, the faster one of the two"
    icarus = re.search(r"version (\S+)", output(os.path.join(os.environ.get("ICARUS_BIN_DIR", ""), "iverilog"), "-V"))
    return "icarus", f"Icarus Verilog {icarus[1] if icarus else ''}; {'chosen with SIM' if good else 'Verilator 5.036 or newer would be faster'}"


def duration(ms, speed=None):
    """How long the chip needs for so much simulated time. speed: simulated ms in a second, if it was measured."""
    speed = speed or (0.2 if simulator()[0] == "verilator" else 0.05)
    return f"about {max(1, round(ms / speed / 60))} min"


def verilated():
    """The folder with the chip compiled by Verilator. It is made once and kept; every later run only reads it."""
    parts = [output("verilator", "--version"), VERILATOR_FLAGS, sys.prefix, metadata.version("cocotb"), git_hash(REPO / "src"), git_hash(REPO / "macro"),
             git_hash(REPO / "test/tb.v"), git_hash(REPO / "test/Makefile")]
    base = WORK / ".verilator" / hashlib.sha256("\n".join(parts).encode()).hexdigest()[:12]
    if (base / "ready").exists():
        return base
    base.parent.mkdir(parents=True, exist_ok=True)
    with open(base.parent / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)                    # a second run waits here until the first one has compiled
        if (base / "ready").exists():
            return base
        print("Verilator compiles the chip. This takes a few minutes, once.")
        copy([REPO / "src", REPO / "macro"], base)
        copy([REPO / "test/tb.v", REPO / "test/Makefile"], base / "test")
        goal = base / "build/Vtop"
        with open(base / "log", "w") as log:
            cores = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
            subprocess.run(["make", f"-j{min(4, cores)}", *verilator_arguments(base), str(goal)], cwd=base / "test",
                           env=environment(base / "test"), stdout=log, stderr=subprocess.STDOUT)
        if not goal.exists():
            raise Stop(f"Verilator could not compile the chip ({base}/log): SIM=icarus takes the other simulator")
        (base / "ready").touch()
    return base


def verilator_arguments(base):
    return ["SIM=verilator", "NODUMP=1", "FST=", f"SIM_BUILD={base}/build", f"EXTRA_ARGS={VERILATOR_FLAGS}"]


def environment(folder, **more):
    """The user's environment without the variables that would change the bench, and with the Python that runs this file."""
    drop = (r"(COCOTB|MAKE|LATE_TRACE|CLK_|ETH_PB|EDGE_LOG|WAND|GPI_|PYGPI_).*|SIM|SIM_BUILD|SIM_ARGS|EXTRA_ARGS|COMPILE_ARGS|MFLAGS|"
            r"GATES|SDF|TB_TOP|NODUMP|FST|WAVES|PE_CORE|INV_ID|MISTAKE|FW")
    env = {k: v for k, v in os.environ.items() if not re.fullmatch(drop, k)}
    env.update(PATH=f"{Path(sys.executable).parent}{os.pathsep}{env.get('PATH', os.defpath)}", PWD=str(folder), PYTHONDONTWRITEBYTECODE="1",
               COCOTB_RANDOM_SEED="1", COCOTB_ANSI_OUTPUT="0", INV_ID="model", **more)
    return env


def simulate(tests, program, log, only=None, mistake=None, show=False):
    """Runs test_protocol.py of the folder `tests`. program: None for the author's model of the node in the place of the
    chip, "" for a program that only halts, or the folder with program.pe.
    Returns {test: Result}."""
    for name in ("test_protocol.py", "node_model.py"):
        if not (tests / name).is_file():
            raise Stop(f"there is no {tests / name}: this file is still to be written")
    taken = OF_THE_BENCH & {f.name for f in tests.glob("*.py")}
    if taken:
        raise Stop(f"{tests / taken.pop()} has the name of a file of the bench: take another name")
    use_verilator = program is not None and simulator()[0] == "verilator"
    base = verilated() if use_verilator else REPO
    with tempfile.TemporaryDirectory(prefix="your_protocol.") as tmp:
        tmp = Path(tmp).resolve()
        t, firmware = tmp / "test", tmp / "firmware"
        t.mkdir()
        firmware.mkdir()
        (tmp / "tools").symlink_to(REPO / "tools")
        for name in ("src", "macro"):
            (tmp / name).symlink_to(base / name)
        for name in FROM_TEST:                              # copy2 keeps the times, so that make compiles nothing again
            shutil.copy2((base if name in ("Makefile", "tb.v") else REPO) / "test" / name, t)
        for f in [*tests.glob("*.py"), BENCH / "wires.py", BENCH / "model_chip.v", KIT / "node.py"]:
            shutil.copy2(f, t)
        shutil.copy2(BENCH / ("node_model.py" if program is None else "node.py"), t / "node_bench.py")
        if program is None:
            (t / "Makefile").write_text(MODEL_MAKEFILE)
            arguments = ["-B"]
        else:
            arguments = verilator_arguments(base) if use_verilator else ["-B", "SIM=icarus", "NODUMP=1"]
            if program == "":
                (firmware / "program.pe").write_text(EMPTY)
            else:
                words(program)                              # says what is wrong with the program, before a long run
                for f in [*program_files(program), program / "program.host"]:
                    if f.is_file():
                        shutil.copy2(f, firmware)
        command = ["make", *arguments, "COCOTB_TEST_MODULES=test_protocol"] + ([f"COCOTB_TESTCASE={only}"] if only else [])
        log.parent.mkdir(parents=True, exist_ok=True)
        run = subprocess.Popen(command, cwd=t, env=environment(t, **({"MISTAKE": mistake} if mistake else {})), stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
        begin, errors = {}, []
        try:
            with open(log, "w", buffering=1, encoding="utf-8") as out:
                for line in run.stdout:
                    out.write(line)
                    m = re.match(r"\s*([\d.]+)ns \w+\s+cocotb\.regression\s+(running )?test_protocol\.(\S+)(?: (passed|failed)| \()", line)
                    if m and m[2]:
                        begin[m[3]] = float(m[1]), time.time()
                    elif m and show and m[3] in begin:
                        at, clock = begin[m[3]]
                        print(f"  {m[3]:40} {m[4]:8} {(float(m[1]) - at) / 1e6:7.2f} ms simulated, {time.time() - clock:5.0f} s")
                    elif "Unable to open lib" in line:      # the simulators of some tool collections bring libraries of their own
                        errors.append("this Icarus Verilog cannot load the Python of cocotb: set ICARUS_BIN_DIR to the folder of another one, such as /usr/bin")
                    elif re.match(r"\s*[\w.]*(Error|Exception)\b", line) or "error:" in line:
                        errors.append(line.strip())
        except BaseException:                               # stopped by hand: the simulator is not left behind
            if run.poll() is None:
                os.killpg(run.pid, signal.SIGKILL)
            raise
        finally:
            run.wait()
        results, ended = {}, (t / "results.xml").exists()
        for case in ElementTree.parse(t / "results.xml").iter("testcase") if ended else ():
            if only and case.get("name") != only:
                continue
            message = error = ""
            if case.find("failure") is not None:
                error = case.find("failure").get("error_type") or "failure"
                first = (case.find("failure").get("error_msg") or "").strip().partition("\n")[0][:300]     # the other lines are in the log
                message = first if first and error == "AssertionError" else f"{error}: {first}"
            elif case.find("skipped") is not None:
                message = error = "skipped"
            results[case.get("name")] = Result(message, error, float(case.get("sim_time_ns")) / 1e6, float(case.get("time")))
    if not results:
        reason = (f"there is no test {only}" if only else "it has no test") if ended else errors[0] if errors else "the simulation stopped early"
        raise Stop(f"no result from {tests}/test_protocol.py: {reason} (the whole log is {log})")
    return results


# ---- the program and the mistakes of the node model

def program_files(program):
    if not (program / "program.pe").is_file():
        raise Stop(f"there is no {program / 'program.pe'}: this file is still to be written")
    return [f for f in (program / "program.pe", program / "program_core1.pe") if f.is_file()]


def words(program):
    """The number of words of each file of the program. Stops with the message of the assembler."""
    sys.path.insert(0, str(REPO / "tools"))
    import peasm
    size = {}
    for f in program_files(program):
        try:
            size[f.name] = len(peasm.assemble(f.read_text(encoding="utf-8"))[0])
        except (peasm.AsmError, ValueError) as e:
            raise Stop(f"{f}: {e}")
    return size


def mistakes(tests):
    """The dictionary MISTAKES of node_model.py, read without running the file."""
    if not (tests / "node_model.py").is_file():
        raise Stop(f"there is no {tests / 'node_model.py'}: this file is still to be written")
    try:
        tree = ast.parse((tests / "node_model.py").read_text(encoding="utf-8"))
        found = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "MISTAKES")
        if found and all(isinstance(k, str) and isinstance(v, str) for k, v in found.items()):
            return found
    except SyntaxError as e:
        raise Stop(f"{tests / 'node_model.py'} line {e.lineno}: {e.msg}")
    except (StopIteration, ValueError, AttributeError):
        pass
    raise Stop(f"{tests / 'node_model.py'} has no MISTAKES = {{\"name\": \"test_...\", ...}} at its top: read/BENCH.md says what it is")


# ---- the runs. Each prints what it found and stops if this is not as it must be

def failures(results):
    return [f"{test}: {r.message}" for test, r in results.items() if r.message]


def on_the_model(tests, out, only=None, show=False):
    results = simulate(tests, None, out / "model.log", only, show=show)
    bad = failures(results)
    if bad:
        print("\n".join("  " + b for b in bad))
        raise Stop(f"{len(bad)} of {len(results)} tests fail on the stand-in for the chip that their author wrote: correct node_model.py or the tests ({out}/model.log)")
    print(f"  {len(results)} of {len(results)} pass, {sum(r.ms for r in results.values()):.1f} ms of simulated time")
    return results


def with_mistakes(tests, out, only=None):
    planted, missed = mistakes(tests), []
    if only and only not in planted:
        raise Stop(f"MISTAKES of node_model.py has no {only}: it has {', '.join(planted)}")
    if only:
        planted = {only: planted[only]}
    for mistake, test in planted.items():
        r = simulate(tests, None, out / f"mistake_{mistake}.log", test, mistake)[test]
        noticed = r.error == "AssertionError" or "Timeout" in r.error       # a model that breaks shows nothing
        print(f"  {mistake}: {'noticed by' if noticed else 'NOT noticed by'} {test}{': ' + r.message[:120] if r.message else ', which passes'}")
        if not noticed:
            missed.append(mistake)
    if missed:
        raise Stop(f"{len(missed)} of {len(planted)} mistakes are not noticed, first {missed[0]}: make the test stricter, or the mistake real ({out}/mistake_{missed[0]}.log)")
    print(f"  {len(planted)} of {len(planted)} mistakes noticed")


def on_an_empty_chip(tests, out, only=None, show=False):
    results = simulate(tests, "", out / "empty.log", only, show=show)
    good = [test for test, r in results.items() if not r.message]
    if good:
        raise Stop(f"{', '.join(good)} passes on a chip that does nothing: let it ask for something that only a working node does ({out}/empty.log)")
    print(f"  {len(results)} of {len(results)} fail, as they must")
    return results


# ---- the commands

def new(name, draw=False):
    f = folder(name)
    if name == EXAMPLE or f.exists():
        raise Stop(f"{'the example has this name' if name == EXAMPLE else f'{f} is there already'}: take another name")
    write(f / "spec.md", (KIT / "outline.md").read_text(encoding="utf-8").replace("NAME", name, 1))
    shutil.copy(HERE / "limits.md", f)
    if draw:
        write(f / "features.txt", drawn())
        print((f / "features.txt").read_text(encoding="utf-8"))
    print(f"""Your text goes into {f}/spec.md, which has the outline. limits.md, beside it, says what it may and must contain.
Write it yourself, or start a coding agent in this folder and tell it:

    Read limits.md{', features.txt' if draw else ''} and the outline in spec.md, and no other file. Then invent a protocol{' with these features' if draw else ''}
    and write it into spec.md. Work out both examples with a short script.

When it is written:  {SELF}/task.sh tests {name}""")


def drawn():
    """The features of one protocol from the table of the lottery, with a random value of this computer."""
    import secrets
    sys.path.insert(0, str(REPO / "heldout/invented"))
    import draw_features as lottery
    table = lottery.read_table(REPO / lottery.TABLE)
    slow = ("b8u", "b26u", "b104u", "c10u", "k36", "k56", "k100")       # these speeds only make the simulation long
    while True:
        protocol = secrets.choice(lottery.draw(table, "0" * 64, 0, secrets.token_hex(32)))
        if protocol["rate"] not in slow:
            text = lottery.show(protocol, table).split("\n", 2)[2]
            return f"Features drawn at random. Use them as they are; where two disagree, say in one sentence how you joined them.\n\n{text}\n"


def task(who, name, *again):
    if name == EXAMPLE:
        raise Stop(f"the example has its tests and its program already: {SELF}/new.sh makes a protocol of your own")
    f = existing(name)
    circuit()
    tools()
    here = f / who
    settings = {"YOUR_PROTOCOL_DIR": str(WORK), **{k: os.environ[k] for k in ("SIM", "ICARUS_BIN_DIR", "PATH") if k in os.environ}}
    run = f"""#!/bin/bash
# 이 폴더의 시험이나 프로그램을 시뮬레이션으로 돌리는 실행기
# usage: ./run   (says what it can do)
export {" ".join(f"{k}={shlex.quote(v)}" for k, v in settings.items())}
exec {shlex.quote(sys.executable)} {shlex.quote(str(KIT / "engine.py"))} run "$(cd "$(dirname "$0")" && pwd)" "$@"
"""
    notes = {"tests": task_tests, "program": task_program}[who](name, f, here, *again)
    write(here / "run", run, 0o755)
    text = f"Your folder is {here}\n\n" + (KIT / f"{who.upper()}.md").read_text(encoding="utf-8")
    write(here / "TASK.md", text)
    after = f"read {here}/questions.md, then {SELF}/task.sh program {name}" if who == "tests" else f"{SELF}/check.sh {name}"
    print(f"""
Start a new session of your coding agent in this folder:

    {here}

and give it the text between the lines, or say "Do what TASK.md says": the text is in this file too.
------------------------------------------------------------------------------------------------------------------------
{text.rstrip()}
------------------------------------------------------------------------------------------------------------------------
{notes}When it is done:  {after}""")


def task_tests(name, f, here, *again):
    spec = (f / "spec.md").read_text(encoding="utf-8")
    for number, line in enumerate(spec.splitlines(), 1):
        if "TODO" in line:
            raise Stop(f"{f}/spec.md line {number} still says TODO: write this part, or delete the line")
    old = here / "spec.md"
    replaced = any(here.glob("*.py")) and old.is_file() and old.read_text(encoding="utf-8") != spec
    if replaced and not again:
        raise Stop(f"{here} has tests for the text as it was before you changed it: \"{SELF}/task.sh tests {name} again\" gives their author the new text and keeps the tests")
    if simulator()[0] == "verilator":
        verilated()                                         # now, because the agent may be locked into its folder
    here.mkdir(exist_ok=True)
    shutil.copy(f / "spec.md", here)
    code = tuple((REPO / "test/test.py").read_text(encoding="utf-8").partition("\nclass Bench:")[1:])
    copy([HERE / "limits.md", KIT / "BENCH.md", KIT / "node.py", BENCH / "wires.py", REPO / "test/fw_host.py", REPO / "test/tb.v"], here / "read")
    shutil.copy(BENCH / "node.py", here / "read/node_bench.py")
    write(here / "read/bench_of_test.py", "# class Bench of test/test.py, to read\n" + "".join(code).split("\nasync def ")[0].strip() + "\n")
    copy([HERE / "example/spec.md", *sorted((HERE / "example/tests").glob("*.py"))], here / "read/example")
    count = len(spec.split())
    return ((f"WARNING: spec.md has {count} words, and limits.md asks for {MAX_WORDS} at most: the longer the text, the more the two authors miss.\n" if count > MAX_WORDS else "")
            + ("The tests in this folder were written for the text as it was: tell their author what you changed.\n" if replaced else ""))


def task_program(name, f, here):
    tests = f / "tests"
    if not (tests / "test_protocol.py").is_file():
        raise Stop(f"there are no tests in {tests}: {SELF}/task.sh tests {name} makes the task for their author")
    print("The tests are tried first, on the stand-in for the chip that their author wrote (node_model.py):")
    model = on_the_model(tests, f / "out")
    print("With a mistake in this stand-in:")
    with_mistakes(tests, f / "out")
    print(f"On the chip with an empty program, {duration(len(model))} ({simulator()[1]}):")
    on_an_empty_chip(tests, f / "out")
    here.mkdir(exist_ok=True)
    questions = tests / "questions.md"
    copy([f / "spec.md", *sorted(tests.glob("*.py")), *([questions] if questions.exists() else [])], here / "frozen")
    copy([KIT / "BENCH.md", *(REPO / "docs" / d for d in ("architecture.md", "isa3.md", "tickgen.md", "pblock.md", "petime.md", "first_protocol"))], here / "read")
    if not (here / "program.pe").exists():                  # until then the text and the tests may still change
        now = fingerprints(f / "spec.md", tests)
        write(f / "frozen.sha256", "".join(f"{h}  {file}\n" for file, h in now.items()))
        print(f"The text and the tests before the program, SHA-256: {shown(now)}\nThe whole hashes are in {f}/frozen.sha256")
    write(here / "read/peasm.txt", ast.get_docstring(ast.parse((REPO / "tools/peasm.py").read_text(encoding="utf-8"))) + "\n")
    copy([HERE / "example/spec.md", HERE / "example/program/program.pe"], here / "read/example")
    notes = ""
    if questions.exists():
        notes += (f"Read {questions} first: the places where your text was not clear, how the tests read them, and what they ask for each statement.\n"
                  f"If you meant something else, correct {f}/spec.md and call {SELF}/task.sh tests {name} again\n")
    if (tests / "spec.md").read_bytes() != (f / "spec.md").read_bytes():
        notes += f"spec.md has changed since the author of the tests got it. If a rule or a number changed: {SELF}/task.sh tests {name} again\n"
    return notes


def check(name):
    circuit()
    tools()
    history = ""
    if name == EXAMPLE:
        tests, program, out = HERE / "example/tests", HERE / "example/program", folder(name) / "out"
    else:
        f = existing(name)
        tests, program, out = f / "tests", f / "program", f / "out"
        if not (program / "program.pe").is_file():
            raise Stop(f"there is no {program}/program.pe: {SELF}/task.sh program {name} makes the task for its author")
        now, record = fingerprints(f / "spec.md", tests), f / "frozen.sha256"
        other = differing(now, fingerprints(program / "frozen/spec.md", program / "frozen"))
        if other:
            raise Stop(f"{other[0]} is not the one that the author of the program got: {SELF}/task.sh program {name} tries the new one and hands it over")
        before = dict(line.split("  ", 1)[::-1] for line in record.read_text(encoding="utf-8").splitlines()) if record.is_file() else {}
        changed = differing(now, before)
        history = f"SHA-256: {shown(now)}. " + ("There is no record from before the program." if not before else "The text and the tests are as they were before the program."
                                                if not changed else f"Changed after the program was begun: {', '.join(changed)}.") + "\n"
    size = sum(words(program).values())
    print(f"The circuit is the submitted one (git trees src {SUBMITTED['src'][:8]}, macro {SUBMITTED['macro'][:8]}). Simulator: {simulator()[1]}.")
    print("1 of 3: the tests on a simple stand-in for the chip, which their author wrote. All must pass.")
    model = on_the_model(tests, out)
    print(f"2 of 3: the tests on the chip with an empty program, {duration(len(model))}. All must fail.")
    empty = on_an_empty_chip(tests, out)
    ms = sum(r.ms for r in model.values()) + len(model) * (0.06 + 0.005 * size)     # and the time to load the program
    speed = sum(r.ms for r in empty.values()) / sum(r.seconds for r in empty.values())
    print(f"3 of 3: the tests on the chip with the program, {size} words, {duration(ms, speed)}. All must pass.")
    results = simulate(tests, program, out / "check.log", show=True)
    bad = failures(results)
    print(f"The whole log is {out}/check.log")
    if bad and name != EXAMPLE:
        print(f"If a test asks for something else than spec.md, let its author correct it in {tests}, and call\n"
              f"{SELF}/task.sh program {name} again: it takes over the new tests and keeps the program.")
    if (program / "problems.md").is_file():
        print(f"The author of the program wrote down what seemed wrong in the tests or in the text: {program}/problems.md")
    print(history, end="")
    return (f"FAIL {len(results) - len(bad)} of {len(results)}, first {bad[0]}", 1) if bad else (f"PASS {len(results)} of {len(results)}", 0)


def run(here, mode=None, only=None):
    """./run in the folder of an author."""
    here = Path(here)
    modes = {"words": "assembles program.pe and program_core1.pe and counts their words",
             "petime": "looks for a twait that can come too late, without a simulation (read/petime.md)",
             "chip": "the tests in frozen/ on the chip with your program: every test must pass"} if (here / "frozen").is_dir() else {
             "model": "the tests on your own model of the node, without the chip: every test must pass",
             "mistakes": "the model makes each mistake of MISTAKES: the test that is named there must fail",
             "empty": "the tests on the chip with a program that does nothing: every test must fail"}
    if mode not in modes:
        print("usage: ./run MODE [NAME]     NAME is one test, or one mistake\n" + "\n".join(f"  {m:10}{text}" for m, text in modes.items()) + "\nThe logs go to out/.")
        return 2
    out = here / "out"
    if mode == "words":
        print(", ".join(f"{name}: {n} words" for name, n in words(here).items()))
        return 0
    if mode == "petime":
        words(here)
        return max(subprocess.run([sys.executable, "-B", str(REPO / "tools/petime.py"), str(f)]).returncode for f in program_files(here))
    tools()
    if mode == "chip":
        results = simulate(here / "frozen", here, out / "chip.log", only, show=True)
        bad = failures(results)
        if bad:
            print("\n".join("  " + b for b in bad))
            raise Stop(f"{len(bad)} of {len(results)} tests fail ({out}/chip.log)")
        print(f"  {len(results)} of {len(results)} pass")
    elif mode == "mistakes":
        with_mistakes(here, out, only)
    else:
        {"model": on_the_model, "empty": on_an_empty_chip}[mode](here, out, only, show=True)
    print("AS WANTED")
    return 0


def main(arguments):
    command, *rest = arguments or [""]
    usage = {"new": f"{SELF}/new.sh NAME [--draw]", "task": f"{SELF}/task.sh tests NAME [again] | {SELF}/task.sh program NAME", "check": f"{SELF}/check.sh NAME   (NAME = example tries the tools)"}
    try:
        if command == "new" and len(rest) in (1, 2) and rest[1:] in ([], ["--draw"]) and not rest[0].startswith("-"):
            return new(rest[0], len(rest) == 2)
        if command == "task" and (len(rest) == 2 and rest[0] in ("tests", "program") or rest[:1] == ["tests"] and rest[2:] == ["again"]):
            return task(*rest)
        if command == "check" and len(rest) == 1 and not rest[0].startswith("-"):
            try:
                verdict, code = check(rest[0])
            except Stop as e:
                verdict, code = f"NO RESULT: {e}", 2
            print(f"YOUR_PROTOCOL {rest[0]} {verdict}")
            return code
        if command == "run":
            return run(*rest)
    except Stop as e:
        print(f"NOT AS WANTED: {e}" if command == "run" else f"STOP: {e}", file=sys.stderr)
        return 1 if command == "run" else 2
    print("usage: " + usage.get(command, " | ".join(usage.values())), file=sys.stderr)
    return 2


def stopped(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)             # each line is seen at once, also through a pipe
    for s in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(s, stopped)                           # so that the temporary folder is deleted then too
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit("STOP: stopped by hand")

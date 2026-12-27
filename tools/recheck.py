#!/usr/bin/env python3
# 첫 화면(README.md)과 docs/writeup.md 의 숫자를 원자료에서 다시 세어, 글의 값과 나란히 표로 보여 주는 도구
"""Count the numbers of README.md (and a few of docs/writeup.md) again from the files of the repository.

  recheck.py                 every check
  recheck.py NAME [NAME..]   only these checks
  recheck.py --list          the names
  recheck.py --find          count nothing: only look for every number in the texts (under a second)

Options: --root DIR (another copy of the repository; default: the parent of tools/).

Every number is read from a text with the pattern around it in the table NUMBERS below. A sentence that changed
gives NOT FOUND, which fails: then change its pattern there. The recount runs the counting tools of the
evidence folders where they exist.

Column `text`: the number is read from README.md (README), docs/writeup.md (writeup) or heldout/invented/README.md (invented).
Column `counted from`:
  raw lines          serial logs, board logs, simulator logs or run records, line by line
  table of results   a list with one entry per test, row or candidate; the entries are counted
Python 3.8 or later, standard library only. Exit status 0 only if nothing differs.
"""
import collections
import functools
import glob
import gzip
import importlib.util
import json
import lzma
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = r"(\d+(?:,\d{3})*(?:\.\d+)?)"
RAW, TABLE = "raw lines", "table of results"
CHECKS = collections.OrderedDict()   # name -> function returning {key: (counted, kind, file)}
TEXTS = {"README": "README.md", "writeup": "docs/writeup.md", "invented": "heldout/invented/README.md"}


# ----------------------------------------------------------------------------- where each number stands
# (label, key of the count, text, pattern[, group]). The text is read without comments, pictures, link
# targets and bold marks. N matches one number and captures it; group picks one of several captures.
def _row(start, rest):
    return r"^\| " + start + r".*\| " + rest


_OFF = N + " ns off on average, " + N + " ns at worst"
_ZYNQ, _ZYNQ_I2C, _ZYNQ_SPI = "CAN controller of an AMD Zynq", "I2C controller of the same Zynq", "SPI controller of the same Zynq"
_SD = "SD card host, Zephyr on a microcontroller"
_WORD = r"(\d+|[Oo]ne|[Tt]wo|[Tt]hree|[Ff]our|[Ff]ive|[Ss]ix|[Ss]even|[Ee]ight|[Nn]ine|[Tt]en)"
_SOAK_HEAD, _SOAK_TEXT = r"- " + _WORD + " of " + N + r"\.", _WORD + " of " + N + " test runs had lost or wrong"
_CELL = r"\| (not run|\d+(?:,\d{3})*) "
_SIGROK = N + " of the " + N + " wire decoders of sigrok"

NUMBERS = collections.OrderedDict()
NUMBERS["sealed"] = [
    ("trials", "n", "README", r"^\| " + N + " trials over real wires"),
    ("trials with a false hash", "false", "README", "In " + N + " of the first the hash was false on purpose"),
    ("false hashes noticed", "false", "README", "the hash was false on purpose, and all " + N + " were noticed"),
    ("first screen, trials with a true hash", "true", "README", "In " + N + " trials with a host that kept its moment secret, the answers were"),
    ("first screen, mean error, ns", "mean", "README", r"In [\d,]+ trials with a host that kept its moment secret, the answers were " + N + " ns off on average"),
    ("mean error, ns", "mean", "README", r"^\| " + _OFF + r" \| " + _OFF, 0),
    ("worst error, ns", "worst", "README", r"^\| " + _OFF + r" \| " + _OFF, 1),
    ("false hashes in the longer text", "false", "writeup", "In " + N + " trials the hash was of false numbers, on purpose: the comparison noticed every one"),
    ("true hashes in the longer text", "true", "writeup", r"In the " + N + " others the chip was off by")]
NUMBERS["sealed-near-clock"] = [
    ("trials", "n", "README", r"^\| [\d,]+ trials over real wires \| " + N + " more, with the read close to the rise of the clock"),
    ("mean error, ns", "mean", "README", r"^\| " + _OFF + r" \| " + _OFF, 2),
    ("worst error, ns", "worst", "README", r"^\| " + _OFF + r" \| " + _OFF, 3),
    ("both sealed runs", "total", "writeup", r"[Tt]he " + N + " trials ran at")]
NUMBERS["zynq-can"] = [
    ("CAN searches", "searches", "writeup", _row(_ZYNQ, N + r" searches, [\d,]+ settings")),
    ("CAN settings", "settings", "writeup", _row(_ZYNQ, r"[\d,]+ searches, " + N + " settings")),
    ("CAN largest difference, ns", "diff", "writeup", _row(_ZYNQ, "within " + N + " ns of the moment that is set"))]
NUMBERS["zynq-spi-i2c"] = [
    ("SPI clock speeds", "spi", "writeup", _row(_ZYNQ_SPI, N + " clock speeds")),
    ("SPI largest difference, ns", "diff", "writeup", _row(_ZYNQ_SPI, "both ends within " + N + " ns of such a sweep")),
    ("I2C searches", "searches", "writeup", _row(_ZYNQ_I2C, N + r" searches, \d+ clock speeds")),
    ("I2C clock speeds", "rates", "writeup", _row(_ZYNQ_I2C, r"[\d,]+ searches, " + N + " clock speeds")),
    ("I2C largest difference, ns", "diff", "writeup", _row(_ZYNQ_I2C, "the read moment within " + N + " ns of a slow sweep in which the host judged every step"))]
NUMBERS["sdcard"] = [
    ("SD card clock speeds", "speeds", "writeup", _row(_SD, N + " clock speeds")),
    ("SD card largest difference, ns", "diff", "writeup", _row(_SD, "both ends within " + N + " ns of what a host program of ours found"))]
NUMBERS["selftune"] = [
    ("%s MHz, %s" % (mhz, title), "%s_%d" % (kind, khz), "writeup",
     r"^\| " + re.escape(mhz) + " MHz " + _CELL * 4 + r"\|$", k)
    for mhz, khz in (("2.25", 2250), ("3.0", 3000), ("4.5", 4500), ("5.0", 5000))
    for k, (kind, title) in enumerate((("fall", "waits"), ("rise", "half a bit early"), ("shifter", "shifter"), ("tuned", "searches")))] + [
    ("highest clock with the search, MHz", "best", "README", r"It was right as an SPI device up to " + N + " MHz, the fastest clock that we tried"),
    ("first errors, waits, MHz", "first_fall", "README", r"made their first errors at " + N + r", [\d.]+ and [\d.]+ MHz"),
    ("first errors, half a bit early, MHz", "first_rise", "README", r"made their first errors at [\d.]+, " + N + r" and [\d.]+ MHz"),
    ("first errors, shifter, MHz", "first_shifter", "README", r"made their first errors at [\d.]+, [\d.]+ and " + N + " MHz"),
    ("SPI row, after the search, MHz", "best", "README", r"up to " + N + r" MHz with the edge launcher \|")]
NUMBERS["uart"] = [
    ("characters right", "n", "README", r"\| " + N + r" characters, up to [\d.]+ Mbaud, none wrong"),
    ("fastest, Mbaud", "top", "README", r"characters, up to " + N + " Mbaud, none wrong")]
NUMBERS["spi"] = [
    ("transfers right", "n", "README", r"device: " + N + " transfers at"),
    ("clock, MHz", "top", "README", r"transfers at " + N + " MHz, none wrong")]
NUMBERS["i2c"] = [
    ("messages right", "n", "README", r"\| " + N + " messages, up to"),
    ("fastest, kHz", "top", "README", r"messages, up to " + N + " kHz")]
NUMBERS["can"] = [
    ("frames right", "n", "README", r"\| " + N + " frames, up to"),
    ("fastest, kbit/s", "top", "README", r"frames, up to " + N + " kbit/s, none wrong")]
NUMBERS["wires"] = [
    ("exchanges on real wires", "n", "README", "in " + N + " exchanges the chip always did what the text says"),
    ("exchanges with a mistake on purpose, page of the twelve", "faulty", "invented", "exchanges were right, " + N + " of them with a mistake made on purpose"),
    ("exchanges with a mistake on purpose", "faulty", "writeup", N + " of them with a mistake made on purpose, and in every one")]
NUMBERS["ps2"] = [("key codes right", "right", "README", r"keyboard: " + N + " key codes, none wrong")]
NUMBERS["soak"] = [
    ("rows with an error, heading", "failed", "README", _SOAK_HEAD, 0), ("rows, heading", "rows", "README", _SOAK_HEAD, 1),
    ("rows with an error", "failed", "README", _SOAK_TEXT, 0), ("rows", "rows", "README", _SOAK_TEXT, 1)]
NUMBERS["tests"] = [
    ("tests", "tests", "README", r"\| " + N + " tests in"),
    ("simulation runs", "runs", "README", r"tests in " + N + " simulation runs: none fails"),
    ("skipped", "skipped", "README", r"simulation runs: none fails, " + N + " are skipped"),
    ("runs repeated on GitHub", "ci", "README", N + " of the runs again on GitHub")]
NUMBERS["controls"] = [("planted errors found", "caught", "README", r"All " + N + " mistakes that we planted ourselves were found")]
NUMBERS["mutation"] = [
    ("changes", "valid", "README", r"changed the circuit at random in " + N + " ways"),
    ("caught", "caught_all", "README", r"one at a time\. The tests caught " + N + ","),
    ("caught only by added tests", "later", "README", r"The tests caught [\d,]+, " + N + " of them only after we had added tests"),
    ("no effect", "no_effect", "README", r"added tests; " + N + " change nothing"),
    ("still open", "open", "README", "change nothing, and " + N + " are open"),
    ("caught by the first tests", "killed", "writeup", r"one at a time\. The tests caught " + N),
    ("proven to change nothing", "same", "writeup", N + " are proven to change nothing"),
    ("in an unused module", "unused", "writeup", r"and " + N + " are in a module that the chip does not use")]
NUMBERS["sigrok"] = [
    ("decoders that read the chip", "read", "README", _SIGROK + ", a public program for logic analyzers, read what the chip sends", 0),
    ("wire decoders", "all", "README", _SIGROK + ", a public program for logic analyzers, read what the chip sends", 1),
    ("longer text: decoders that read the chip", "read", "writeup", "read the recorded wires directly, and " + N + " of them read what the chip sends"),
    ("longer text: wire decoders", "all", "writeup", "It has " + N + " decoders that read the recorded wires directly")]
NUMBERS["replay"] = [
    ("simulated tests played", "played", "README", r"We played " + N + " simulated tests into an FPGA"),
    ("right outputs", "right", "README", N + " gave the right outputs")]
NUMBERS["draws"] = [
    ("drawn, invented and faster", "run", "README", N + " others were drawn with a public random number"),
    ("all of them pass", "run", "README", "All " + N + " pass their tests in simulation, with new programs only"),
    ("first screen: did not exist", "invented_all", "README", "from our own list, and " + N + " that had not existed before"),
    ("only the features drawn", "invented_all", "README", "The other " + N + " did not exist: the number drew only their features"),
    ("table: drawn", "drawn", "README", r"\| " + N + r" from our list of \d+,"),
    ("list length", "list", "README", r"\| \d+ from our list of " + N + ","),
    ("table: drawn, pass", "drawn_pass", "README", r"^\| \d+ from our list of .*\| all " + N + r" \|"),
    ("table: invented", "invented", "README", r"^\| " + N + r" that did not exist, each"),
    ("table: invented, pass", "invented_pass", "README", r"^\| \d+ that did not exist, each .*\| all " + N + r" \|"),
    ("table: faster", "fast", "README", r"^\| " + N + r" that did not exist and are faster,"),
    ("table: faster, pass", "fast_pass", "README", r"^\| \d+ that did not exist and are faster, .*\| all " + N + r" \|")]

NUMBERS["uart-moment"] = [
    ("UART reads found, all of them within 40 ns", "reads", "writeup", N + " reads, an early and a late end of each, all within 40 ns"),
    ("FT4232H look that decides", "which", "writeup", r"samples the line " + N + " times in each bit, and sample " + N + ", " + N + " % into the bit, decides", 1),
    ("FT4232H looks in a bit", "looks", "writeup", r"samples the line " + N + " times in each bit, and sample " + N + ", " + N + " % into the bit, decides", 0),
    ("FT4232H place of that sample, % of the bit", "pct", "writeup", r"samples the line " + N + " times in each bit, and sample " + N + ", " + N + " % into the bit, decides", 2)]


def check(f):
    CHECKS[f.__name__.replace("_", "-")] = f
    return f


def path(p):
    return os.path.join(ROOT, p)


def read(p):
    o = gzip.open if p.endswith(".gz") else open
    with o(path(p), "rt", encoding="utf8", errors="replace") as f:
        return f.read()


@functools.lru_cache(maxsize=None)
def tool(script, *args):
    """Standard output of a counting script of the repository."""
    r = subprocess.run([sys.executable, "-I", "-B", path(script)] + list(args), stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, universal_newlines=True)
    if r.returncode:
        raise RuntimeError("%s: %s" % (script, (r.stderr.strip().splitlines() or ["exit %d" % r.returncode])[-1]))
    return r.stdout


def find(pattern, text):
    m = re.search(pattern, text, re.M)
    if not m:
        raise RuntimeError("the counting tool did not print /%s/" % pattern)
    return m.groups()


def need(ok, what):
    if not ok:
        raise RuntimeError(what)


def members(p):
    """(name, bytes) of every file in a tar archive, without unpacking it to disk."""
    with tarfile.open(path(p)) as t:
        for m in t:
            if m.isfile():
                yield m.name, t.extractfile(m).read()


# ----------------------------------------------------------------------------- the search against hidden timing
def sealed_errors(vcp):
    """Error of the read moment, in ns, of every trial whose hash was of the setting really used."""
    trials, const = {}, None
    for line in read(vcp).split("\n"):
        w = line.split()
        if line.startswith("#") and "CONST" in w:
            const = float(w[w.index("c_hi") + 1])
        if len(w) > 3 and w[0] == "KA" and w[1].isdigit():
            t = trials.setdefault(int(w[1]), {})
            if w[2] == "CHIP":
                v = bytes.fromhex(w[3])[8]
                t["late"] = v - 256 if v > 127 else v
            elif w[2] == "ENV":
                t["env"] = (bytes.fromhex(w[3]), int(w[5]), int(w[6]))
    out, step = [], 50 / 144          # one unit of the host's read time, in chip clocks of 20 ns
    for t in trials.values():
        if "env" not in t or "late" not in t:
            continue
        env, bit, at = t["env"]
        pairs = [(int.from_bytes(env[12:14], o), int.from_bytes(env[14:16], o)) for o in ("big", "little")]
        sealed = [p for p in pairs if 128 <= p[0] <= 256]
        if sealed and sealed[0] == (bit, at):
            out.append((t["late"] - (step * at + const)) / step * 1000 / 144)
    return out


KA = "evidence/board_known_answer_c16c4d8b_20261225"
KZ = "evidence/board_known_answer_zone_c16c4d8b_20261225"


@check
def sealed():
    f = KA + "/run/run_main/vcp.txt.gz"
    o = tool(KA + "/tools/recount.py", path(f))
    n, = find(r"^sealed trials (\d+)", o)
    true, ok, false, noticed = find(r"^true seals (\d+) matched (\d+) \| false seals (\d+) noticed (\d+)", o)
    need(true == ok and false == noticed, "a trial did not fit or a false hash passed")
    opened, = find(r"seals that open (\d+)", o)
    need(opened == n, "a hash did not open")
    e = sealed_errors(f)
    need(len(e) == int(true), "two counts of the true trials differ")
    mean, worst = sum(map(abs, e)) / len(e), max(map(abs, e))
    asked = collections.defaultdict(set)                # every trial that was set up must have the chip's answer
    for num, what in re.findall(r"^KA (\d+) (SET|SEAL|CHIP) ", read(f), re.M):
        asked[num].add(what)
    lost = [k for k, v in asked.items() if "CHIP" not in v]
    need(not lost, "%d trials of the log have no answer of the chip" % len(lost))
    return {"n": (n, RAW, f), "false": (noticed, RAW, f), "true": (true, RAW, f), "mean": (mean, RAW, f),
            "worst": (worst, RAW, f)}


@check
def sealed_near_clock():
    f = KZ + "/run/run_main/vcp.txt.gz"
    o = tool(KZ + "/tools/recount_zone.py", path(f))
    n, = find(r"^sealed trials (\d+)", o)
    true, ok, false, noticed = find(r"^true envelopes (\d+) matched (\d+) \| false envelopes (\d+) rejected (\d+)", o)
    need(true == ok and false == noticed, "a trial did not fit or a false hash passed")
    e = sealed_errors(f)
    need(len(e) == int(true), "two counts of the true trials differ")
    total = int(n) + int(find(r"^sealed trials (\d+)", tool(KA + "/tools/recount.py",
                                                              path(KA + "/run/run_main/vcp.txt.gz")))[0])
    return {"n": (n, RAW, f), "true": (true, RAW, f), "mean": (sum(map(abs, e)) / len(e), RAW, f), "worst": (max(e), RAW, f),
            "total": (total, RAW, f)}


# ----------------------------------------------------------------------------- hosts inside the Zynq
def load(script):
    """A counting script of the repository as a module, for its parsing functions."""
    spec = importlib.util.spec_from_file_location("counting_tool", path(script))
    mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    return mod


@check
def zynq_can():
    """Uses the line parser and the predictions of recount_can_sp.py, without its slow decoding of every search."""
    d = "evidence/board_can_sp_27f8cb46_20261225"
    m = load(d + "/tools/recount_can_sp.py")
    logs = sorted(glob.glob(path(d + "/run/03_logs/cansp_run*.txt")))
    need(logs, "no logs")
    settings, other = m.parse(logs)
    need(not other["bad"] and other["done"] == len(settings), "a run did not end cleanly")
    searches, worst = 0, 0.0
    for key, x in settings.items():
        regs = m.regs(x["cfg"])
        need(regs, key + ": the controller's registers were not read back")
        predicted = m.predict(regs)
        for p in x["sp"]:
            searches += 1
            worst = max([worst] + [abs(p[v] - predicted[v]) * 40 for v in ("LO", "HI", "SL")])     # a tick is 40 ns
    f = d + "/run/03_logs/cansp_run*.txt"
    return {"searches": (searches, RAW, f), "settings": (len(settings), RAW, f), "diff": (worst, RAW, f)}


@check
def zynq_spi_i2c():
    s, i = "evidence/board_ps_spi_v2_27f8cb46_20261225", "evidence/board_i2c_window_27f8cb46_20261225"
    o = tool(s + "/tools/recount_ps_spi_v2.py", path(s + "/run"))
    find(r"^RECOUNT stage 2 against stage 1: (AGREES)", o)
    pairs = re.findall(r"^STAGE2 (BR\d) +lo ([+-]\d+) hi ([+-]\d+) .*\n.*window ([+-]\d+)/([+-]\d+) ", o, re.M)
    need(len({p[0] for p in pairs}) == 2, "expected two SPI clock speeds")
    spi = max(max(abs(int(a) - int(c)), abs(int(b) - int(e))) for _, a, b, c, e in pairs)
    p = tool(i + "/tools/recount_i2c_window.py", path(i + "/run"))
    low, up = find(r"^lower end, chip minus sweep, clocks: (\{.*?\}); upper end: (\{.*?\});", p)
    i2c = max(abs(int(k)) for k in re.findall(r"(-?\d+):", low + up))
    rates, searches = find(r"^SCL rates (\d+),.*searches of the chip (\d+)", p)
    files = "%s/run, %s/run/03_logs" % (s, i)
    f = i + "/run/03_logs/i2cw_*.txt"
    return {"spi": (len({p[0] for p in pairs}), RAW, s + "/run"), "searches": (searches, RAW, f),
            "rates": (rates, RAW, f), "diff": (max(spi, i2c) * 20, RAW, files)}


# ----------------------------------------------------------------------------- SD card
SD = "evidence/board_sdcard_c16c4d8b_20261226"


def s8(v):
    return v - 256 if v > 127 else v


@check
def sdcard():
    """A speed counts if the range in the chip's memory is within 1 clock of the range of our own host program."""
    speeds, worst = set(), 0
    for truth, card in (("truth_664", "find_664"), ("truth_1328", "find_1328"), ("truth_2656", "find_2656")):
        t = read("%s/run/run_main/%s.txt" % (SD, truth))
        khz, = find(r"^TUNE SPEED .*khz=(\d+) ", t)
        ranges = []
        for rec in re.findall(r"^TUNE RECORD 2((?: [0-9a-f]{2}){4})$", t, re.M):
            b = [int(x, 16) for x in rec.split()]
            ranges.append((s8(b[2]), s8(b[3])))
        b = read("%s/run/run_main/%s_board.txt" % (SD, card))
        mem = {}
        for at, data in re.findall(r"DUMP 1 core 0 addr 0x([0-9a-f]{2}) ([0-9a-f ]+)", b):
            for k, v in enumerate(data.split()):
                mem[int(at, 16) + k] = int(v, 16)
        found = (s8(mem[0x14]), s8(mem[0x15]))      # fields `first` and `last` of tools/board/card_layout.tsv
        need(mem[0x13] == 3, "%s: the card did not find both ends" % card)
        need(ranges and all(abs(found[0] - a) <= 1 and abs(found[1] - z) <= 1 for a, z in ranges),
             "%s: card %s, host program %s" % (card, found, ranges))
        speeds.add(int(khz))
        worst = max([worst] + [max(abs(found[0] - a), abs(found[1] - z)) for a, z in ranges])
    f = SD + "/run/run_main"
    return {"speeds": (len(speeds), RAW, f), "diff": (worst * 20, RAW, f)}           # a clock is 20 ns


# ----------------------------------------------------------------------------- the table of wrong reads
TUNE = "evidence/board_selftune_c16c4d8b_20261226"


def wrong_reads(row):
    """Wrong reads among the first 2,000 write and read pairs of a row; None if the row was not run."""
    p = "%s/run/run_main/%s.txt" % (TUNE, row)
    if not os.path.exists(path(p)):
        return None
    pairs = re.findall(r"^TUNE D (\d+) ([0-9a-f]{8}) ([0-9a-f]{8})$", read(p), re.M)[:2000]
    need([int(x[0]) for x in pairs] == list(range(2000)), row + ": not 2,000 pairs")
    return sum(w != r for _, w, r in pairs)


@check
def selftune():
    f = TUNE + "/run/run_main"
    out, best, without = {}, [], []
    for khz in (1125, 2250, 3000, 4500, 5000, 5500):
        for kind in ("fall", "rise", "shifter", "tuned"):
            v = wrong_reads("%s_%d" % (kind, khz))
            out["%s_%d" % (kind, khz)] = ("not run" if v is None else v, RAW, f)
        if wrong_reads("tuned_%d" % khz) == 0:
            best.append(khz / 1000)
        if any(wrong_reads("%s_%d" % (kind, khz)) == 0 for kind in ("fall", "rise", "shifter")):
            without.append(khz / 1000)
    out["best"], out["without"] = (max(best), RAW, f), (max(without), RAW, f)
    for kind in ("fall", "rise", "shifter"):     # the slowest clock with a wrong read
        out["first_" + kind] = (min(k for k in (1125, 2250, 3000, 4500, 5000, 5500) if wrong_reads("%s_%d" % (kind, k))) / 1000, RAW, f)
    return out


# ----------------------------------------------------------------------------- the microcontroller
UNITS = "evidence/board_g474_units_c16c4d8b_20261226"
UNIT_CACHE = {}


def units_rows(plan, pcs, boards):
    """{row: record} of the second count of the G474 rows."""
    with tempfile.TemporaryDirectory() as t:
        out = os.path.join(t, "r.json")
        r = subprocess.run([sys.executable, "-I", "-B", path(UNITS + "/tools/recount_units.py"), plan, pcs, boards,
                            "--json", out], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        need(os.path.exists(out), "recount_units.py: " + (r.stderr.strip().splitlines() or ["no output"])[-1])
        with open(out) as f:
            return {x["row"]: x for x in json.load(f)["rows"]}


def units():
    if not UNIT_CACHE:
        UNIT_CACHE.update(units_rows(path(UNITS + "/tools/plan_main.tsv"), path(UNITS + "/run/run_main"),
                                     path(UNITS + "/run/03_logs")))
    return UNIT_CACHE


def total(pattern):
    """(items right, names) over the rows whose name matches; a wrong item is missing from the sum."""
    names = [n for n in units() if re.fullmatch(pattern, n)]
    need(names, "no row matches " + pattern)
    return sum(units()[n]["right"] or 0 for n in names), names


@check
def uart():
    n, names = total(r"uart_\d+_8[NOE]1(_gap)?")
    top = max(int(x.split("_")[1]) for x in names) / 1e6
    f = UNITS + "/run/run_main/uart_*.txt"
    return {"n": (n, RAW, f), "top": (top, RAW, f)}


@check
def spi():
    n, names = total(r"spi_m\d_\d+")
    top = max(int(x.split("_")[2]) for x in names) / 1000
    f = UNITS + "/run/run_main/spi_m*.txt"
    return {"n": (n, RAW, f), "top": (top, RAW, f)}


@check
def i2c():
    n, names = total(r"i2c_\d+")
    top = max(int(x.split("_")[1]) for x in names)
    f = UNITS + "/run/run_main/i2c_*.txt"
    return {"n": (n, RAW, f), "top": (top, RAW, f)}


@check
def can():
    n, names = total(r"can_\d+(_arb)?")
    top = max(int(x.split("_")[1]) for x in names)
    f = UNITS + "/run/run_main/can_*.txt"
    return {"n": (n, RAW, f), "top": (top, RAW, f)}


@check
def ps2():
    d = "evidence/board_g474_lottery_c16c4d8b_20261226"
    plan = [l.split("\t") for l in read(d + "/tools/plan_main.tsv").split("\n") if l.startswith("ps2_rx")]
    right = 0
    for c in plan:
        b = dict(x.split("=") for x in c[6].split())
        pc, bd = "%s/run/run_main/%s.txt" % (d, c[0]), "%s/run/03_logs/board_%s.txt" % (d, c[0])
        find(r"^COUNT2_AGREE (yes)$", tool(d + "/tools/count2_ps2.py", path(pc), path(bd), "rx", b["seed"], b["n"]))
        right += int(find(r"P_RX frames=\d+ right=(\d+) ", read(pc))[0])
    return {"right": (right, RAW, d + "/run/run_main/ps2_rx*.txt")}


@check
def wires():
    d = "evidence/board_invented_c16c4d8b_20261227"
    r = subprocess.run([sys.executable, "-B", path(d + "/tools/judge_inv.py"), path(d + "/tools/plan_main.tsv"), path(d + "/run")],
                       stdout=subprocess.PIPE, universal_newlines=True)
    rows = re.findall(r"^ROW (?!ctl_)\S+ PASS INV \S+ \S+ PASS exchanges=(\d+) right=(\d+)(?: faulty=(\d+)/(\d+))?", r.stdout, re.M)
    need(len(rows) == 16 and all(a == b and c == e for a, b, c, e in rows), "not every row of the real wires is right")
    f = d + "/run/run_main/*/partner.log"
    return {"n": (sum(int(x[0]) for x in rows), RAW, f), "faulty": (sum(int(x[3] or 0) for x in rows), RAW, f)}


@check
def soak():
    d = "evidence/board_g474_soak_c16c4d8b_20261226"
    rows = failed = 0
    archives = sorted(glob.glob(path(d + "/rounds/round_*.tar.xz")))
    need(archives, "no rounds")
    for a in archives:
        name = os.path.basename(a).split(".")[0]
        with tempfile.TemporaryDirectory() as t:
            for member, data in members(os.path.relpath(a, ROOT)):
                p = os.path.normpath(member)
                need(not p.startswith(("/", "..")), "unexpected entry " + member)
                os.makedirs(os.path.dirname(os.path.join(t, p)), exist_ok=True)
                with open(os.path.join(t, p), "wb") as f:
                    f.write(data)
            r = units_rows(path("%s/plans/%s.tsv" % (d, name)), t + "/run_main", t + "/03_logs")
        own = [x for n, x in r.items() if not n.startswith("ctl_")]
        rows += len(own)
        failed += sum(x["verdict"] != "PASS" for x in own)
    f = d + "/rounds/round_*.tar.xz"
    return {"failed": (failed, RAW, f), "rows": (rows, RAW, f)}


# ----------------------------------------------------------------------------- simulation
# ----------------------------------------------------------------------------- when a UART receiver reads
@check
def uart_moment():
    d = "evidence/board_uart_moment_8c316b21_20261227"
    t = [x for x in ("tools", "tools_g474") if os.path.exists(path(d + "/" + x + "/judge/judge_um.py"))]
    need(t, "no judge in " + d)
    out = {}
    for p in ("g474", "conv"):
        out[p] = subprocess.run([sys.executable, "-B", path("%s/%s/judge/judge_um.py" % (d, t[0] if p == "g474" or len(t) == 1 else "tools_conv")), p, path(d + "/" + p)],
                                stdout=subprocess.PIPE, universal_newlines=True).stdout
    need(out["g474"].rstrip().endswith("UM_JUDGE g474 PASS") and out["conv"].rstrip().endswith("UM_JUDGE conv PASS"), "the judge does not say PASS for both")
    ends = [(int(k), int(n)) for row, e in re.findall(r"^SETTING (?!ctl_)(\S+)\s+\d+ runs: ends (.*?);", out["g474"], re.M) for k, n in re.findall(r"([+-]\d+): (\d+)", e)]
    rows = re.findall(r"^SETTING (?!ctl_)\S+ ", out["g474"], re.M)
    f = d + "/g474/run_main"
    got = {"reads": (sum(n for _, n in ends) // 2, RAW, f), "near": (sum(n for k, n in ends if abs(k) <= 2), RAW, f), "settings": (len(rows), RAW, f)}
    m = re.search(r"^ANSWER looks: (\d+) in a bit", out["conv"], re.M)
    w = re.search(r"^ANSWER which look: look (\d+) of", out["conv"], re.M)
    p = re.search(r"^ANSWER place: .*? \((\S+) % of the bit\)", out["conv"], re.M)
    g = d + "/conv/run_main"
    got.update({k: (v, RAW, g) for k, v in (("looks", m and int(m.group(1))), ("which", w and int(w.group(1))), ("pct", p and float(p.group(1)))) if v is not None})
    return got


@check
def tests():
    d = "evidence/regression_r6_8c316b21_20261225"
    picks = {}
    for line in read(d + "/summary.tsv").split("\n")[1:]:
        c = line.split("\t")
        m = re.search(r"COCOTB_TESTCASE=(\S+)", c[1] if len(c) > 1 else "")
        if m:
            picks[c[0]] = set(m.group(1).split(","))
    runs, count = 0, collections.Counter()
    for name, data in members(d + "/results_xml.tar.xz"):
        runs += 1
        run = os.path.basename(name)[:-len(".xml")]
        for case in ET.fromstring(data).iter("testcase"):
            if case.find("failure") is not None or case.find("error") is not None:
                count["fail"] += 1
            elif case.find("skipped") is None:
                count["pass"] += 1
            elif run not in picks or case.get("name") in picks[run]:
                count["skip"] += 1            # else: a test of a split module that another run of it ran
    need(count["fail"] == 0, "%d tests failed" % count["fail"])
    ci = "evidence/ci_test_all_51777783606/results_xml.tar.xz"
    f = d + "/results_xml.tar.xz"
    return {"tests": (sum(count.values()), TABLE, f), "runs": (runs, TABLE, f), "skipped": (count["skip"], TABLE, f),
            "ci": (sum(1 for _ in members(ci)), TABLE, ci)}


@check
def controls():
    f = "evidence/controls_e80d7aa8_20261225/logs.tar.xz"
    caught = 0
    for name, data in members(f):
        if name.endswith(".log") and "first_run_cut_off" not in name:
            caught += any(int(x) for x in re.findall(rb"\*\* TESTS=\d+ PASS=\d+ FAIL=(\d+)", data))
    return {"caught": (caught, RAW, f)}


@check
def mutation():
    d = "evidence/mutation_v4_042dc351_20261227/data"
    sample = len(json.loads(read(d + "/mutants.json"))["mutants"])
    ids = collections.defaultdict(set)
    with lzma.open(path(d + "/records.jsonl.xz"), "rt") as f:
        for line in f:
            if '"verdict": "pass"' in line and '"kind": "case"' in line:
                continue
            r = json.loads(line)
            kind, verdict = r.get("kind"), r.get("verdict")
            if kind == "case" and verdict in ("fail", "error", "timeout"):
                ids["killed"].add(r["id"])
            elif kind == "tverify" and verdict == "pass":     # a time limit that passed when run again
                ids["passed_again"].add(r["id"])
            elif kind == "equiv" and r.get("result") == "equivalent":
                ids["equivalent"].add(r["id"])
            elif kind == "final" and verdict == "invalid":
                ids["invalid"].add(r["id"])
    valid = sample - len(ids["invalid"])
    killed = ids["killed"] - ids["passed_again"] - ids["invalid"]
    f, t = d + "/records.jsonl.xz", "evidence/mutation_open252_8c316b21_20261227/account_1650.tsv"
    account = dict(l.split("\t")[::2] for l in read(t).splitlines()[1:])        # one line for each mutant: how it was settled
    need({i for i, o in account.items() if o == "caught in the registered run"} == killed, "the table and the records differ")
    need("open" not in account.values() or 8, "the table has open mutants")
    n = lambda outcome: (sum(o == outcome for o in account.values()), TABLE, t)
    return {"valid": (valid, RAW, f), "killed": (len(killed), RAW, f),
            "later": n("caught by a later test"), "same": n("same behavior, proven"), "unused": n("module not in the chip"), "open": n("open"),
            "caught_all": (len(killed) + n("caught by a later test")[0], RAW, f + ", " + t),
            "no_effect": (n("same behavior, proven")[0] + n("module not in the chip")[0], TABLE, t)}


@check
def sigrok():
    d = "heldout/sigrok_list"
    runs = "evidence/sigrok_list_27e9ec60_20261226/runs"
    decoders = [l for l in read(d + "/decoders_logic.tsv").split("\n")[1:] if l.strip()]
    judged = {}
    for p in sorted(glob.glob(path(runs + "/*/judge.json"))):
        j = json.loads(read(os.path.relpath(p, ROOT)))
        if j.get("match") and j.get("flip_differs"):
            judged[j["row"]] = j
    earlier = re.findall(r"^\| \d+ \| `(\w+)` \|.*\| earlier record \| read by sigrok", read(d + "/README.md"), re.M)
    need(not set(earlier) & set(judged), "a decoder is counted twice")
    f = "%s/README.md (%d rows), %s/*/judge.json (%d)" % (d, len(earlier), runs, len(judged))
    return {"read": (len(earlier) + len(judged), TABLE, f), "all": (len(decoders), TABLE, d + "/decoders_logic.tsv")}


# ----------------------------------------------------------------------------- replay on the FPGA
@check
def replay():
    def rows(files):
        out = {}
        for p in files:
            for verdict, run in re.findall(r"^ALLPROTO \S+ (\S+) run=(\S+)", read(p), re.M):
                out[run] = verdict in ("PASS", "BOARD_OWN_JUDGE:PASS")    # the last line of a row counts
        return out

    b = "evidence/board_v4_8ead8296_20261223/runs/"
    first = rows([b + "board_v4_8ead8296_B_20261223_0855/B_all.out", b + "board_v4_8ead8296_B_20261223_0855/B_2nd.out",
                  b + "board_v4_8ead8296_Brerun_20261223_1216/rerun.out"])
    controls_ = {"055_jtag_idcode", "000_abz"}      # fixed controls, run again in every later set
    r1 = rows(["evidence/board_rest1_8ead8296_20261225/run1/RESULT_lines.txt"])
    later = []
    for d in ("evidence/board_rest2_8ead8296_20261225", "evidence/board_rest3_8ead8296_20261226"):
        a, z = rows([d + "/runs/run1/RESULT_lines.txt"]), rows([d + "/runs/run2/RESULT_lines.txt"])
        later.append({k: a[k] and z.get(k, False) for k in a})     # right in both runs
    for d in ("evidence/board_invented_8ead8296_20261227/runs/board_inv5a4", "evidence/board_invented_8ead8296_20261227/runs/board_inv5b8a",
              "evidence/board_fast_second_8ead8296_20261227/runs/board_inv6g"):      # protocols that did not exist
        a, z = rows([d + "/run1/RESULT_lines.txt"]), rows([d + "/run2/RESULT_lines.txt"])
        later.append({k: a[k] and z.get(k, False) for k in a})
    more = set(r1).union(*later) - controls_
    need(not more & set(first), "a test is in two sets")
    passed = sum(first.values()) + sum(any(s.get(k) for s in later) for k in more)
    f = "evidence/board_{v4,rest1,rest2,rest3,invented,fast_second}_8ead8296_*"
    return {"played": (len(first) + len(more), TABLE, f), "right": (passed, TABLE, f)}


# ----------------------------------------------------------------------------- the draws
@check
def draws():
    candidates = [l for l in read("heldout/candidates.tsv").split("\n") if l.strip() and not l.startswith("#")][1:]
    picks = json.loads(read("heldout/record.json"))["picks"] + json.loads(read("heldout/record_r4.json"))["picks"]
    d = "evidence/regression_r6_8c316b21_20261225/results_xml.tar.xz"
    result = {}
    for name, data in members(d):
        m = os.path.basename(name)[:-len(".xml")]
        cases = list(ET.fromstring(data).iter("testcase"))
        result[m] = (sum(c.find("skipped") is None for c in cases),
                     sum(c.find("failure") is not None or c.find("error") is not None for c in cases))
    passed = 0
    for p in picks:
        mods = [v for m, v in result.items() if re.fullmatch(r"test_%s([_.].*)?" % p, m)]
        passed += bool(mods) and sum(v[0] for v in mods) > 0 and sum(v[1] for v in mods) == 0
    invented = 0
    for p in sorted(glob.glob(path("heldout/invented/inv_*/judge.log"))):
        ends = re.findall(r"\*\* TESTS=(\d+) PASS=(\d+) FAIL=0 SKIP=0", read(os.path.relpath(p, ROOT)))
        invented += bool(ends) and ends[-1][0] == ends[-1][1]
    n = len(glob.glob(path("heldout/invented/inv_*/spec.md")))
    fast = 0
    for p in sorted(glob.glob(path("heldout/invented_fast/inv_*/judge.log"))):
        ends = re.findall(r"\*\* TESTS=(\d+) PASS=(\d+) FAIL=0 SKIP=0", read(os.path.relpath(p, ROOT)))
        fast += bool(ends) and ends[-1][0] == ends[-1][1]
    n_fast = len(glob.glob(path("heldout/invented_fast/inv_*/spec.md")))
    rec, inv = "heldout/record.json, record_r4.json", "heldout/invented/inv_*/judge.log"
    spec = "heldout/invented/inv_*/spec.md"
    return {"drawn": (len(picks), TABLE, rec), "invented": (n, TABLE, spec), "run": (passed + invented + fast, RAW, d + ", " + inv + ", heldout/invented_fast/inv_*/judge.log"),
            "invented_all": (n + n_fast, TABLE, spec + ", heldout/invented_fast/inv_*/spec.md"),
            "list": (len(candidates), TABLE, "heldout/candidates.tsv"), "drawn_pass": (passed, TABLE, d),
            "invented_pass": (invented, RAW, inv), "fast": (n_fast, TABLE, "heldout/invented_fast/inv_*/spec.md"),
            "fast_pass": (fast, RAW, "heldout/invented_fast/inv_*/judge.log")}


# ----------------------------------------------------------------------------- report
def plain_text(p):
    """A text as the patterns of NUMBERS see it; empty if the file is not there."""
    if not os.path.exists(path(p)):
        return ""
    t = read(p)
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)                 # pictures and their text
    t = re.sub(r"\[((?:[^\[\]])*)\]\([^)]*\)", r"\1", t)       # links keep their text
    return t.replace("**", "")


def look_up(texts, doc, pattern, group=0):
    """(the number as the text shows it, None), or (None, why it was not found)."""
    found = list(re.finditer(pattern, texts[doc], re.M))
    if len(found) != 1:
        return None, "NOT FOUND" if not found else "FOUND %d TIMES" % len(found)
    return found[0].group(group + 1), None


def find_only(texts, names):
    numbers, lost = 0, 0
    for name in names:
        for label, _, doc, pattern, *group in NUMBERS[name]:
            shown, why = look_up(texts, doc, pattern, *group)
            if why:
                lost += 1
                print("%s: %s: %s in %s" % (name, label, why, TEXTS[doc]))
            numbers += shown != "not run"
    if lost:
        print("RECHECK FIND FAIL (%d numbers, %d not found)" % (numbers, lost))
        return 1
    print("RECHECK FIND PASS (%d numbers)" % numbers)
    return 0


def compare(shown, counted):
    """(same, counted as printed): a count is rounded to the decimals that the text shows."""
    words = "zero one two three four five six seven eight nine ten".split()
    if shown.lower() in words:                                   # a number written as a word
        return words.index(shown.lower()) == int(counted), words[int(counted)] if int(counted) < len(words) else str(counted)
    if isinstance(counted, str) and not re.fullmatch(r"\d+", counted):
        return shown == counted, counted
    if not re.fullmatch(N, shown):
        return False, str(counted)
    places = len(shown.partition(".")[2])
    value = round(float(counted), places)
    text = "{:,.{}f}".format(value, places)
    return float(shown.replace(",", "")) == value, text


def main(argv):
    global ROOT
    names, only_find, it = [], False, iter(argv)
    for a in it:
        if a == "--root":
            ROOT = os.path.abspath(next(it))
        elif a == "--list":
            print("\n".join(CHECKS))
            return 0
        elif a == "--find":
            only_find = True
        elif a in CHECKS:
            names.append(a)
        else:
            print(__doc__)
            return 2
    names = names or list(CHECKS)
    texts = {doc: plain_text(p) for doc, p in TEXTS.items()}
    if only_find:
        return find_only(texts, names)
    table = [("check", "number", "text", "value", "recounted", "same", "counted from", "file")]
    numbers, differ = 0, 0
    for name in names:
        try:
            counts = CHECKS[name]()
            rows = [(row, counts[row[1]]) for row in NUMBERS[name]]
        except Exception as e:  # noqa: BLE001 - a missing or changed raw file is a failed check
            differ += 1
            table.append((name, "ERROR: %s" % e, "-", "-", "-", "NO", "-", "-"))
            continue
        for (label, _, doc, pattern, *group), (counted, kind, source) in rows:
            shown, why = look_up(texts, doc, pattern, *group)
            if why:
                numbers += 1
                differ += 1
                table.append((name, label, doc, why, str(counted), "NO", kind, source))
                continue
            same, printed = compare(shown, counted)
            if same and shown == "not run":
                continue                       # not a number
            numbers += 1
            differ += not same
            table.append((name, label, doc, shown, printed, "yes" if same else "NO", kind, source))
    width = [max(len(r[i]) for r in table if not r[1].startswith("ERROR")) for i in range(7)]
    for r in table:
        print("  ".join(r[i].ljust(width[i]) for i in range(7)) + "  " + r[7])
    print("RECHECK %s (%d numbers, %d differ)" % ("PASS" if not differ else "FAIL", numbers, differ))
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
# JTAG 찾기 시험(칩이 손대지 않은 OpenOCD 가 TDO 를 읽는 때를 스스로 찾음)의 실행 폴더·개발 폴더·등록문으로 저장소의 증거 폴더, facts.json, starts.csv, receipt, evidence/README.md 의 한 줄을 만드는 도구
"""usage: python3 -B build_evidence_jfind.py <repository> <run folder> <folders of the development runs, joined by commas, or -> [first=<run folder of a first attempt that a tool ended>] [kit=<folder of the harness; default: two above this one>] [sim=<results of the registered plan in the simulation>]

The verdict may be FAIL: the folder is made all the same, and summary.md and facts.json name every row that did not pass. A run whose judge did not
speak to the end is not evidence of a result: the tool stops with exit code 2 and writes nothing."""
import csv, datetime, gzip, hashlib, io, json, os, re, shutil, subprocess, sys, tarfile
sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__))
a = [x for x in sys.argv[1:] if not re.match(r"(first|kit|sim)=", x)]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if re.match(r"(first|kit|sim)=", x))
if len(a) != 3:
    sys.exit(__doc__)
repo, run, devs = os.path.abspath(a[0]), os.path.abspath(a[1]), [os.path.abspath(x) for x in a[2].split(",") if x not in ("", "-")]
KIT = os.path.abspath(opt.get("kit", H + "/../..")); SIM = os.path.abspath(opt.get("sim", f"{KIT}/jtag_search/sim/main")); PRE = "PREREG_dap_jfind.md"; first = os.path.abspath(opt["first"]) if "first" in opt else ""
BIT = "<work>/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"
rd = lambda p: open(p, "rb").read(); txt = lambda p: rd(p).decode("utf8", "replace"); sha = lambda b: hashlib.sha256(b).hexdigest()
need = [f"{run}/judge.txt", f"{run}/RESULT_lines.txt", f"{run}/run_main", f"{run}/board.log", f"{run}/05_scripts/jtag_search/judge_jfind.py", f"{KIT}/jtag_search/{PRE}", f"{KIT}/jtag_search/{PRE}.ots", f"{SIM}/judge.txt", f"{KIT}/notes/jfind_notes.txt",
        f"{H}/fig/jtag_search_en.png", BIT, *(f"{d}/05_scripts" for d in devs)]
lost = [x for x in need if not os.path.exists(x)] or ([] if re.search(r"^JFIND_JUDGE (PASS|FAIL) ", txt(f"{run}/judge.txt"), re.M) else [f"{run}/judge.txt: the line JFIND_JUDGE"])
if lost:
    print("STOP: missing", lost, "- nothing was written"); sys.exit(2)
DAY = re.search(r"_(\d{8})_\d{4}$", run)[1]; NAME = "board_dapjfind_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"; DATE = f"{DAY[:4]}-{DAY[4:6]}-{DAY[6:]}"
if os.path.exists(EV): shutil.rmtree(EV)
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"), (re.compile(rb"<bench PC>"), b"<bench PC>"), (re.compile(rb"<second PC>"), b"<second PC>"), (re.compile(rb"<home>\b"), b"<home>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>"), (re.compile(rb"<work>"), b"<work>"), (re.compile(rb"<work> \"'\n:]*"), b"<work>"), (re.compile(rb"<tmp>"), b"<tmp>")]
orig, red = [], []


def clean(src, dst, where=""):             # the bytes without addresses and serial numbers; the sum of the original goes into the list
    b = c = rd(src); n = 0
    for p, r in SUBS: c, k = p.subn(r, c); n += k
    if n and dst.startswith("registration/"): sys.exit(f"STOP: {src} holds a string that must not be shown, and a stamped text cannot be changed")
    orig.append(f"{sha(b)}  ./{dst}{where if b else '   (empty: not copied)'}")
    if n: red.append(f"{dst}\t{sha(b)}\t{n}\t{sha(c)}")
    return c


def put(src, dst, limit=400_000):
    c = clean(src, dst)
    if not c: return
    os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True)
    if len(c) > limit or "/04_capture_data/" in dst: dst += ".gz"; c = gzip.compress(c, 9, mtime=0)
    open(f"{EV}/{dst}", "wb").write(c)


BEFORE_FLASH = "   (the program that was in the G474 before, 512 KiB: not copied)"


def tree(base, dst, limit=400_000):
    for d, _, fs in sorted(os.walk(base)):
        for f in sorted(fs):
            q = os.path.join(d, f); rel = os.path.relpath(q, base)
            if f == "g474_flash_before.bin": orig.append(f"{sha(rd(q))}  ./{dst}/{rel}{BEFORE_FLASH}")
            else: put(q, f"{dst}/{rel}", limit)


def plan_of(base):
    p = [f for f in os.listdir(base + "/05_scripts/jtag_search") if re.fullmatch(r"plan_\w+\.tsv", f)]
    assert len(p) == 1, f"not one plan in {base}/05_scripts/jtag_search: {p}"
    return p[0]


def before(base):                          # a development run: its results plain, the logs of its rows in one archive, and the sums of the files that it used
    dst = "development/" + os.path.basename(base); out = io.BytesIO()
    for f in ("RESULT_lines.txt", "judge.txt", "chip_guard.log", "board.log", "board.txt", "05_scripts/jtag_search/" + plan_of(base)):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{os.path.basename(f)}")
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for part in ("03_logs", "run_main"):
            for d, _, fs in sorted(os.walk(f"{base}/{part}")):
                for f in sorted(fs):
                    q = os.path.join(d, f); rel = os.path.relpath(q, base)
                    if f == "g474_flash_before.bin": orig.append(f"{sha(rd(q))}  ./{dst}/{rel}{BEFORE_FLASH}"); continue
                    c = clean(q, f"{dst}/{rel}", "   (in logs.tar.gz)"); i = tarfile.TarInfo(rel); i.size = len(c); tar.addfile(i, io.BytesIO(c))
    open(f"{EV}/{dst}/logs.tar.gz", "wb").write(gzip.compress(out.getvalue(), 9, mtime=0))
    open(f"{EV}/{dst}/files_used.sha256", "w").write("".join(f"{sha(rd(os.path.join(d, f)))}  {os.path.relpath(os.path.join(d, f), base + '/05_scripts')}\n" for d, _, fs in sorted(os.walk(base + "/05_scripts")) for f in sorted(fs)))


# the copy
for f in (PRE, PRE + ".ots"): put(f"{KIT}/jtag_search/{f}", "registration/" + f)
for base, dst in ((run, "run"), (first, "first_attempt")) if first else ((run, "run"),):
    for f in ("RESULT_lines.txt", "judge.txt", "chip_guard.log", "board.log", "board.txt"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    for d in ("03_logs", "04_capture_data", "run_main"): tree(f"{base}/{d}", f"{dst}/{d}", 400_000)
BESIDE = [d for d in sorted(os.listdir(os.path.dirname(run))) if re.fullmatch(r"dapjfind_c16c4d8b_\d{8}_\d{4}", d) and d not in (os.path.basename(run), os.path.basename(first))]
tree(run + "/05_scripts", "tools")
for f in sorted(os.listdir(H)):
    if f.endswith(".py"): put(f"{H}/{f}", "tools/jtag_search/evidence/" + f)
for e in ("png", "drawio"): put(f"{H}/fig/jtag_search_en.{e}", f"jtag_search.{e}", 4_000_000)
for d in ("sim", "jtag_search/sim"):            # the simulator: the files beside, not the folders with results
    for f in sorted(os.listdir(f"{KIT}/{d}")):
        if os.path.isfile(f"{KIT}/{d}/{f}"): put(f"{KIT}/{d}/{f}", f"simulation/bench/{d}/{f}")
put(f"{KIT}/jtag_search/sim_plan.sh", "simulation/bench/jtag_search/sim_plan.sh"); put(f"{KIT}/notes/jfind_notes.txt", "simulation/notes.txt"); put(SIM + "/judge.txt", "simulation/judge.txt")
bit = rd(BIT); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b")
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")
PLAN = plan_of(run); rows = [l.split("\t") for l in txt(f"{run}/05_scripts/jtag_search/{PLAN}").split("\n") if l.strip() and l[0] != "#"]
OCDV = txt(f"{run}/03_logs/openocd_version.txt").split("\n"); OCDS = [x for x in OCDV if re.fullmatch(r"[0-9a-f]{64}", x)][0]

# the judge once more, on this copy
os.makedirs(EV + "/rerun"); J = subprocess.run([sys.executable, "-B", EV + "/tools/jtag_search/judge_jfind.py", f"{EV}/tools/jtag_search/{PLAN}", EV + "/run"], stdout=subprocess.PIPE, universal_newlines=True).stdout
open(EV + "/rerun/judge.txt", "w").write(J); SAME = J == txt(run + "/judge.txt")
open(EV + "/rerun/same.txt", "w").write(("yes: the judge run again on this copy prints the same lines as run/judge.txt" if SAME else "NO: the judge run again on this copy prints other lines than run/judge.txt") + "\n")
for d in devs: before(d)

# registration: its table of files against the files that ran
pre = txt(f"{KIT}/jtag_search/{PRE}"); tab, out, ok = re.findall(r"^\| (\S+) \| `([0-9a-f]{64})` \|$", pre, re.M), [], 0
for n, h in tab:
    q = f"{run}/05_scripts/{n}"; got = sha(bit) if n.endswith(".bit") else OCDS if n == "openocd" else sha(rd(q)) if os.path.exists(q) else ""
    ok += got == h; out.append(f"{'OK ' if got == h else 'BAD'} {h}  {n}")
open(EV + "/registration/check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran\n" + "\n".join(out) + "\n")

# the numbers: read from the raw records by the functions of the judge, from this copy
sys.path.insert(0, EV + "/tools/jtag_search")
import judge_jfind as F, judge_dap as JD  # noqa: E402
_, truth, groups, _ = F.load(f"{EV}/tools/jtag_search/{PLAN}", EV + "/run"); FAST, SLOW = max(truth), min(truth)
SAID = re.search(r"^JFIND_JUDGE (\w+)", J, re.M); SAID = SAID[1] if SAID else "nothing"
ends = lambda v: [min(v), max(v)] if v else [0, 0]
real = {}
for r in rows:
    if not r[0].startswith("map") and int(r[3]) not in real:
        for what, khz, _, log in JD.parts(f"{EV}/run/run_main/{r[0]}/dap.log")[0]:
            if what == "list": real[khz] = round(JD.clock(log))
P = {}
for (kind, khz), g in groups.items():
    P.setdefault(kind, {})[str(khz)] = {k: g[k] for k in ("blocks", "right", "asked", "answers", "lists", "scans", "full")}
S = {}
for khz, (both, m, each) in truth.items():
    f = [x for (kind, k), g in groups.items() if k == khz and not kind.startswith("ctl") for x in g["found"]]
    S[str(khz)] = {"real": real.get(khz, 0), "truth": list(both) if both else [0, 0], "tests_at_each_place": min([n for _, n in m.values()] or [0]), "searches": [sum(x["near"] and not x["against"] for x in f), len(f)],
                   "starts": ends([len(x["tries"]) for x in f]), "early": ends([x["early"] for x in f]), "late": ends([x["late"] for x in f]), "setting": ends([x["setting"] for x in f]),
                   "farthest": max([max(abs(x["early"] - both[0]), abs(x["late"] - both[1])) for x in f] or [0]) if both else -1}
CT = {}
for (kind, khz), g in sorted(groups.items()):
    if kind.startswith("ctl"):
        CT[kind] = {"blocks": g["blocks"], "right": g["right"], "asked": g["asked"], "early": ends([x["early"] for x in g["found"]]), "late": ends([x["late"] for x in g["found"]]), "noticed": bool(re.search(r"^PASS  %s, " % kind, J, re.M))}
PRINTED = {}                                            # what OpenOCD printed in the first connection of the first block of each kind at the fast clock
for r in rows:
    kind = r[0].rstrip("0123456789")
    if kind in ("plain", "find") and r[3] == str(FAST) and kind not in PRINTED:
        text = [c[4] for c in JD.connections(f"{EV}/run/run_main/{r[0]}/openocd.txt") if c[:2] == (FAST, 0)]
        PRINTED[kind] = {"row": r[0], "lines": re.findall(r"^(?:Info : JTAG tap: chip\.tap tap/device found|Error: ).*$", text[0] if text else "", re.M)[:5]}
REV = bool(re.search(r"^RTL_REV 0x10$", txt(run + "/RESULT_lines.txt"), re.M))
MISSED = [("judge", l[6:]) for l in J.split("\n") if l.startswith("FAIL  ")]
MISSED += ([("circuit", "the circuit did not report version 0x10")] if not REV else []) + ([("copy", "the judge run again on the copy prints other lines")] if not SAME else []) + ([("registration", f"{len(tab) - ok} of its {len(tab)} files are not the ones that ran")] if ok != len(tab) else [])
VERDICT = "PASS" if SAID == "PASS" and REV and SAME and ok == len(tab) and not MISSED else "FAIL"
FACTS = {"name": NAME, "verdict": VERDICT, "date": DATE, "step_ns": 40, "limit_places": F.LIMIT, "programs": P, "searches": S, "controls": CT, "printed": PRINTED, "openocd": {"version": OCDV[0], "sha256": OCDS}, "missed": [f"{n}: {w}" for n, w in MISSED]}
open(EV + "/facts.json", "w", encoding="utf8").write(json.dumps(FACTS, indent=1, ensure_ascii=False) + "\n")
with open(EV + "/starts.csv", "w", newline="") as f:
    w = csv.writer(f, lineterminator="\n"); w.writerow(["row", "clock_asked_kHz", "start_of_OpenOCD", "place_of_the_change_40ns", "accepted", "tests_of_ARM_code_right_at_this_place", "tests"])
    for (kind, khz), g in sorted(groups.items()):
        for x in g["found"]:
            for i, (p, yes) in enumerate(x["tries"]): w.writerow([x["row"], khz, i, p, int(yes), *truth[khz][1].get(p, ["", ""])])
with open(EV + "/map.csv", "w", newline="") as f:
    w = csv.writer(f, lineterminator="\n"); w.writerow(["clock_asked_kHz", "place_of_the_change_40ns", "tests_right", "tests"])
    for khz, (_, m, _) in sorted(truth.items()):
        for p in sorted(m): w.writerow([khz, p, *m[p]])

# the text
of = lambda x: f"{x[0]:,} of {x[1]:,}"; enum = lambda x: ", ".join(x[:-1]) + " and " + x[-1] if len(x) > 1 else "".join(x); rng_ = lambda v: f"{v[0]}" if v[0] == v[1] else f"{v[0]} to {v[1]}"; mhz = lambda k: f"{real.get(k, 0) / 1000:.2f}"
con = lambda kind, k: of([P[kind][str(k)]["right"], P[kind][str(k)]["asked"]]) if str(k) in P.get(kind, {}) else "-"; ans = lambda kind, k: of([P[kind][str(k)]["answers"], P[kind][str(k)]["lists"]]) if str(k) in P.get(kind, {}) else "-"
LONG = [(int(k), v) for k, v in P.get("long", {}).items()]
if VERDICT == "PASS":
    HEAD = f"At a JTAG clock of {mhz(FAST)} MHz OpenOCD could not work with the chip's ordinary program: {con('plain', FAST)} connections were right. With a program that first searches for the moment at which the debug probe reads, {con('find', FAST)} were right. Nothing was changed on the PC or in the probe."
else:
    HEAD = f"The registered test failed. At {mhz(FAST)} MHz {con('plain', FAST)} connections were right with the ordinary program and {con('find', FAST)} after a search."
NAMES = {"plain": "the ordinary program, no search", "find": "the program with the search, after its search", "fixed": "the same program, search switched off, TDO as early as it can be"}
TABLE = "\n".join(f"| {NAMES[kind]} | {mhz(k)} | {P[kind][str(k)]['blocks']} | {con(kind, k)} | {ans(kind, k)} |" for kind in NAMES if kind in P for k in (FAST, SLOW) if str(k) in P[kind])
SEARCH = "\n".join(f"| {k} | {mhz(int(k))} | {of(s['searches'])} | {rng_(s['starts'])} | {rng_(s['truth'])} | {rng_(s['late'])} | {rng_(s['early'])} | {rng_([x + 2 for x in s['setting']])} |" for k, s in S.items())
WHAT = {"ctl_swap": "The chip takes the extra reset for a good sign and its absence for a bad one.", "ctl_ignore": "The chip takes every start for a refused one, whatever OpenOCD does."}
CONTROLS = "\n".join(f"| `{n}` | {WHAT.get(n, '')} | {c['blocks']} | {of([c['right'], c['asked']])} | {'noticed' if c['noticed'] else '**not as expected**'} |" for n, c in CT.items())
FAILS = "" if not MISSED else "## What did not pass\n\n" + "".join(f"- `{n}`: {w}\n" for n, w in MISSED) + "\nThe judge's lines are in [run/judge.txt](run/judge.txt).\n\n"
FIXED = "" if "fixed" not in P else f"- The third program shows that the search is not the only way: with TDO as early as this program can put it, and no search, {con('fixed', FAST)} connections were right at {mhz(FAST)} MHz. Somebody who knows how the probe reads can choose that by hand. The search does without this knowledge.\n"


def earlier(base):
    j = txt(base + "/judge.txt") if os.path.exists(base + "/judge.txt") else ""; b = os.path.basename(base); v = re.search(r"^JFIND_JUDGE (\w+)", j, re.M)
    x = {k: re.search(r"^\w+ +%s, asked %d kHz: \d+ blocks, (\d+ of \d+) connections" % (k, FAST), j, re.M) for k in ("plain", "find")}
    return f"| `{b}` | {b[-4:-2]}:{b[-2:]} | {v[1] if v else 'none'} | {x['plain'][1] if x['plain'] else '-'} | {x['find'][1] if x['find'] else '-'} |"


block = lambda kind: "```\n" + "\n".join(PRINTED[kind]["lines"]) + "\n```\n"
TOLD = "" if not all(PRINTED.get(kind, {}).get("lines") for kind in ("plain", "find")) else f"""
What OpenOCD printed about the chain at {mhz(FAST)} MHz, in the first connection of `{PRINTED['plain']['row']}`, with the ordinary program:

{block('plain')}
and in the first connection of `{PRINTED['find']['row']}`, after the search:

{block('find')}"""
BEFORE = "" if not devs else f"""## What ran on the board before

These runs came before the registration. No number of theirs is used for a claim.

| Folder in `development/` | Began | Verdict of the judge | Right at {FAST} kHz without a search | Right at {FAST} kHz after a search |
|---|---|---|---|---|
{chr(10).join(earlier(d) for d in sorted(devs, key=lambda d: d[-13:]))}

"""
stamp = datetime.datetime.fromtimestamp(os.stat(f"{KIT}/jtag_search/{PRE}.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d"); t = [datetime.datetime.fromtimestamp(os.stat(f"{run}/{f}").st_mtime).strftime("%H:%M") for f in ("03_logs/load.txt", "judge.txt")]
SJ = re.search(r"^JFIND_JUDGE (\w+) (\d+) rows", txt(SIM + "/judge.txt"), re.M)
SIMTEXT = f"The registered plan ran in the simulation before, all {SJ[2]} rows, verdict {SJ[1]}." if SJ else "The simulation of the registered plan has no verdict."
JC = re.search(r"^JUDGE_CONTROLS (\d+) of (\d+) planted", txt(KIT + "/jtag_search/sim/judge_controls.txt"), re.M)
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}

**{HEAD}** The probe runs ARM's code and the PC runs OpenOCD, both unchanged. The chip was the submitted design in an FPGA, not silicon.

## What this is about

A debugger on a PC reaches a chip through a probe, here over JTAG. The probe drives the clock, TCK, and reads the chip's data from the wire TDO, one bit in every clock cycle. The ordinary program puts each bit out after the falling edge of TCK, as IEEE 1149.1 says. On this bench a 1 from the chip arrives about 120 ns later than a 0. At {mhz(SLOW)} MHz that does not matter. At {mhz(FAST)} MHz the probe reads before the 1 is there, and OpenOCD believes in a second device that does not exist.

The usual remedy is a slower clock. The other one is to put the bits out earlier. But too early is wrong as well: then the probe misses the bit before. The chip cannot see when the probe reads, so it finds out by trying:

![The chip's data wire over two clock cycles, for six cases. The probe must read 1 at the first red line and 0 at the second. At first the wire falls after the second reading, and OpenOCD sends one more reset. At each new start the wire falls 40 ns earlier. As soon as it falls before the second reading, OpenOCD goes on: this is the late end. It goes on until the wire falls before the first reading and the extra reset comes again: the early end was the case before. From then on the chip changes its data in the middle.](jtag_search.png)

*The chip moves the change of TDO until it has seen both ends. The picture shows fewer tries than a search needs, and it is not to scale.*

**The chip's only evidence is one reset.** At each start OpenOCD checks the chain with a short scan that must begin with 1, 0, 0, 0. After a right one it goes on. After a wrong one it reports an error and sends one more reset. OpenOCD does this with every chip; nothing was added for this test. During a search nobody writes to the chip, and nobody tells it the clock.

**The probe said by itself where the ends are.** In the rows `map1` and `map2` no search ran. We set the moment by hand, 40 ns further each time, and ARM's code sent the same commands. What it read, {min(s['tests_at_each_place'] for s in S.values())} times at each place, is the truth for the searches.

**What counts.** The rows, their order, their amounts and the rules were [registered](registration/{PRE}) before the run. The judge says `JFIND_JUDGE {SAID}`; the verdict of the run is **{VERDICT}**.

## What was counted

| The chip's program | Real clock, MHz | Blocks | Connections of OpenOCD right | Commands to ARM's code answered right |
|---|---|---|---|---|
{TABLE}

- A connection was right only if OpenOCD had no complaint, read the right identification number and the right bits through the chip, and exchanged two values with it.
- Each block began with the program loaded afresh, and the blocks ran in an order that a hash gave.
{"".join(f"- After one more search ARM's code made {v['scans']:,} scans of a random list at {mhz(k)} MHz: {of([v['answers'], v['lists']])} answers were right.{chr(10)}" for k, v in LONG)}{FIXED}{TOLD}
## The searches

Places are counted in ticks of the chip, 40 ns, from the falling edge of TCK to the change of TDO.

| Clock asked for, kHz | Real clock, MHz | Searches right | Starts of OpenOCD | ARM's code reads right at the places | The chip's late end | The chip's early end | Place that it chose |
|---|---|---|---|---|---|---|---|
{SEARCH}

- A search was right only if OpenOCD refused its last place and both ends lay at most {F.LIMIT} places from the ends that ARM's code saw. The largest distance was {max(s['farthest'] for s in S.values())}.
- The chip sees TCK once in 40 ns, so near an end some tries are taken and some are not.
- At {mhz(FAST)} MHz the chosen place is a little earlier than the program can be in its ordinary scans. There it is as early as it can.
- Every start of every search is in [starts.csv](starts.csv), the readings of ARM's code at every place in [map.csv](map.csv).

## The controls

| Row | What was wrong on purpose | Blocks | Connections right after the search | Result |
|---|---|---|---|---|
{CONTROLS}

{FAILS}{BEFORE}## What this run does not show

- It does not show that a search is needed. A fixed early setting is enough here, if somebody knows that it is right.
- The setting leaves the rule of IEEE 1149.1 for TDO on purpose. In a chain with other devices, or with a host that reads after the rising edge of TCK, the ordinary program may be the right one.
- One probe firmware and one PC program were used. The search needs a host that behaves differently after a right and a wrong check of the chain.
- The slow rise belongs to this bench. With another wire the ordinary program may work at {mhz(FAST)} MHz.
- One microcontroller, one FPGA, short wires, 3.3 V. An FPGA is not the chip.

## How it was done

- The time stamp of the [registration](registration/{PRE}) was made at {stamp}; the bit was loaded at {t[0]} and the judge spoke at {t[1]} (KST). {f"Not the only run (not copied here: {enum([f'`{d}`' for d in BESIDE])})" if BESIDE else 'Run once'}{', after a first attempt that a tool ended (`first_attempt/`)' if first else ''}.
- The files of ARM (`tools/g474/arm/`) are the ones of the release 2.1.2 of CMSIS-DAP, under the Apache License 2.0 (text beside them). Our program around them (`tools/g474/dap_main.c`) passes the commands of the PC on.
- OpenOCD is `{OCDV[0]}`, SHA-256 `{OCDS}`, from the [xPack release 0.12.0-7](https://github.com/xpack-dev-tools/openocd-xpack/releases/tag/v0.12.0-7). It is under the GPL and not copied here.
- The chip's program is [`jtag_tap.pe`](../../docs/jtag_tap.md) with the search and with loops that can change TDO earlier (`tools/jtag_search/jtag_tap_find.pe`). The ordinary program has the pins of TMS and TDO exchanged and is unchanged otherwise.
- {SIMTEXT} Everything that failed on the way is in the [notes](simulation/notes.txt).
- The judge was tested with copies of simulated raw data in which one thing was wrong: {JC[1]} of {JC[2]} such mistakes gave FAIL ([list](simulation/bench/jtag_search/sim/judge_controls.txt)).
- The judge run again on this copy prints {'the same lines' if SAME else '**other lines**'} as in the run ([`rerun/`](rerun/judge.txt)).

## Files

| File | What |
|---|---|
| `starts.csv`, `map.csv` | every start of OpenOCD in the searches with its place and answer; what ARM's code read at each place |
| `registration/` | the registration and its proof; `check.txt`: {ok} of {len(tab)} files of its table are the ones that ran |
| `run/` | the run: for each row every command to ARM's code with its answer (`dap.log`, in a search `find.log`), what the PC noted (`found.txt`, `map.txt`) and what OpenOCD printed (`openocd.txt`, `find_openocd.txt`); `board.log` is what the FPGA board saw |
{'| `first_attempt/` | the attempt that a tool ended |' + chr(10) if first else ''}{'| `development/` | what ran on the board before the registration: results and logs, and the SHA-256 of the files used |' + chr(10) if devs else ''}| `simulation/` | the verdict of the same plan in the simulation, the simulator and the notes |
| `tools/` | the programs of the probe, the chip and the PC, the plan, the runner and the judge |
| `facts.json` | the numbers of the tables |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/jtag_search/judge_jfind.py tools/jtag_search/{PLAN} run`. The bit is not copied (`bitstream.sha256`).
""")
for d, ds, _ in os.walk(EV):
    if "__pycache__" in ds: shutil.rmtree(f"{d}/__pycache__")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# receipt, and one row of the table in evidence/README.md behind the last run of this kind
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
SHORT = f"at {mhz(FAST)} MHz {con('plain', FAST)} connections right with the ordinary program, {con('find', FAST)} after a search; {of([sum(s['searches'][i] for s in S.values()) for i in (0, 1)])} searches with both ends at most {F.LIMIT} places of 40 ns from the truth; controls: " + ", ".join(f"{n} {'noticed' if c['noticed'] else 'NOT as expected'}" for n, c in CT.items())
ABOUT = "A debugger that fails, and works after the chip has searched: over JTAG the chip finds by itself when an unchanged OpenOCD reads TDO. Its only evidence: OpenOCD sends one more reset after a wrong check of the chain"
rec = {"run": NAME, "claims": ["C7"], "date": DATE, "proves": ("" if VERDICT == "PASS" else "Verdict FAIL. ") + ABOUT + ". " + SHORT,
       "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": m},
       "result": {"summary": f"{VERDICT}: " + (re.search(r"^JFIND_JUDGE .*$", J, re.M) or [f"JFIND_JUDGE {SAID}"])[0] + (" (" + "; ".join(f"{n}: {w}" for n, w in MISSED)[:600] + ")" if MISSED else "")},
       "reproduce": f"tools/jtag_search/run_jfind.sh with the registered files; python3 tools/jtag_search/judge_jfind.py tools/jtag_search/{PLAN} run", "outside": [], "notes": f"The partner, not written by us: ARM CMSIS-DAP 2.1.2 (DAP.c, SW_DP.c, JTAG_DP.c, unchanged, in tools/g474/arm/) and {OCDV[0]} (xPack release 0.12.0-7, SHA-256 of the program {OCDS}, not copied).", "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))
row = f"| `{NAME}` | C7 | {ABOUT}; rows, amounts and rules registered before the run | bit `c16c4d8b`, `src/` `8c316b21` | {VERDICT}: {SHORT} |"
L = [x for x in txt(f"{repo}/evidence/README.md").split("\n") if not x.startswith(f"| `{NAME}` |")]; at = [n for n, x in enumerate(L) if x.startswith(("| `board_g474_", "| `board_dap"))]
L.insert(at[-1] + 1, row); open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(L))
if BESIDE: print("NOTE: other runs beside this one, named in summary.md but not copied:", ", ".join(BESIDE))
print("EVIDENCE_DONE", NAME, "files", len(fl), "bytes", sum(os.path.getsize(f"{EV}/{f}") for f in fl), "redacted", len(red), "verdict", VERDICT, "rerun_same", "yes" if SAME else "NO", "registration", f"{ok}/{len(tab)}", "missed", len(MISSED), "over 1 MB:", [f for f in fl if os.path.getsize(f"{EV}/{f}") > 1_000_000])

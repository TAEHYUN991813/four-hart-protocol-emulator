#!/usr/bin/env python3
# 찾기 시험(칩이 디버그 탐침의 읽는 때를 스스로 찾음)의 실행 폴더·개발 폴더·등록문으로 저장소의 증거 폴더, facts.json, tries.csv, receipt, evidence/README.md 의 한 줄을 만드는 도구
"""usage: python3 -B build_evidence_find.py <repository> <run folder> <folders of the development runs, joined by commas, or -> [first=<run folder of a first attempt that a tool ended>] [kit=<folder of the harness; default: two above this one>] [sim=<results of the registered plan in the simulation>]

The verdict may be FAIL: the folder is made all the same, and summary.md and facts.json name every row that did not pass. A run whose judge did not
speak to the end is not evidence of a result: the tool stops with exit code 2 and writes nothing."""
import csv, datetime, gzip, hashlib, io, json, os, re, shutil, subprocess, sys, tarfile
sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__))
a = [x for x in sys.argv[1:] if not re.match(r"(first|kit|sim)=", x)]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if re.match(r"(first|kit|sim)=", x))
if len(a) != 3:
    sys.exit(__doc__)
repo, run, devs = os.path.abspath(a[0]), os.path.abspath(a[1]), [os.path.abspath(x) for x in a[2].split(",") if x not in ("", "-")]
KIT = os.path.abspath(opt.get("kit", H + "/../..")); SIM = os.path.abspath(opt.get("sim", f"{KIT}/search/sim/main")); PRE = "PREREG_dap_find.md"; first = os.path.abspath(opt["first"]) if "first" in opt else ""
BIT = "<work>/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"
rd = lambda p: open(p, "rb").read(); txt = lambda p: rd(p).decode("utf8", "replace"); sha = lambda b: hashlib.sha256(b).hexdigest()
need = [f"{run}/judge.txt", f"{run}/RESULT_lines.txt", f"{run}/run_main", f"{run}/05_scripts/search/judge_find.py", f"{KIT}/search/{PRE}", f"{KIT}/search/{PRE}.ots", f"{SIM}/judge.txt", f"{KIT}/notes/find_notes.txt",
        f"{H}/fig/swd_search_en.png", BIT, *(f"{d}/05_scripts" for d in devs)]
lost = [x for x in need if not os.path.exists(x)] or ([] if re.search(r"^FIND_JUDGE (PASS|FAIL) ", txt(f"{run}/judge.txt"), re.M) else [f"{run}/judge.txt: the line FIND_JUDGE"])
if lost:
    print("STOP: missing", lost, "- nothing was written"); sys.exit(2)
DAY = re.search(r"_(\d{8})_\d{4}$", run)[1]; NAME = "board_dapfind_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"; DATE = f"{DAY[:4]}-{DAY[4:6]}-{DAY[6:]}"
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
    p = [f for f in os.listdir(base + "/05_scripts/search") if re.fullmatch(r"plan_\w+\.tsv", f)]
    assert len(p) == 1, f"not one plan in {base}/05_scripts/search: {p}"
    return p[0]


def before(base):                          # a development run: its results plain, the logs of its rows in one archive, and the sums of the files that it used
    dst = "development/" + os.path.basename(base); out = io.BytesIO()
    for f in ("RESULT_lines.txt", "judge.txt", "chip_guard.log", "05_scripts/search/" + plan_of(base)):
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
for f in (PRE, PRE + ".ots"): put(f"{KIT}/search/{f}", "registration/" + f)
for base, dst in ((run, "run"), (first, "first_attempt")) if first else ((run, "run"),):
    for f in ("RESULT_lines.txt", "judge.txt", "chip_guard.log"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    for d in ("03_logs", "04_capture_data", "run_main"): tree(f"{base}/{d}", f"{dst}/{d}", 900_000)
BESIDE = [d for d in sorted(os.listdir(os.path.dirname(run))) if re.fullmatch(r"dapfind_c16c4d8b_\d{8}_\d{4}", d) and d not in (os.path.basename(run), os.path.basename(first))]
tree(run + "/05_scripts", "tools")
for f in sorted(os.listdir(H)):
    if f.endswith(".py"): put(f"{H}/{f}", "tools/search/evidence/" + f)
for e in ("png", "drawio"): put(f"{H}/fig/swd_search_en.{e}", f"swd_search.{e}", 4_000_000)
for d in ("sim", "search/sim"):            # the simulator: the files beside, not the folders with results
    for f in sorted(os.listdir(f"{KIT}/{d}")):
        if os.path.isfile(f"{KIT}/{d}/{f}"): put(f"{KIT}/{d}/{f}", f"simulation/bench/{d}/{f}")
put(f"{KIT}/search/row.sh", "simulation/bench/search/row.sh"); put(f"{KIT}/notes/find_notes.txt", "simulation/notes.txt"); put(SIM + "/judge.txt", "simulation/judge.txt")
bit = rd(BIT); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b")
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")
PLAN = plan_of(run); rows = [l.split("\t") for l in txt(f"{run}/05_scripts/search/{PLAN}").split("\n") if l.strip() and l[0] != "#"]
OCDV = txt(f"{run}/03_logs/openocd_version.txt").split("\n"); OCDS = [x for x in OCDV if re.fullmatch(r"[0-9a-f]{64}", x)][0]

# the judge once more, on this copy
os.makedirs(EV + "/rerun"); J = subprocess.run([sys.executable, "-B", EV + "/tools/search/judge_find.py", f"{EV}/tools/search/{PLAN}", EV + "/run"], stdout=subprocess.PIPE, universal_newlines=True).stdout
open(EV + "/rerun/judge.txt", "w").write(J); SAME = J == txt(run + "/judge.txt")
open(EV + "/rerun/same.txt", "w").write(("yes: the judge run again on this copy prints the same lines as run/judge.txt" if SAME else "NO: the judge run again on this copy prints other lines than run/judge.txt") + "\n")
for d in devs: before(d)

# registration: its table of files against the files that ran
pre = txt(f"{KIT}/search/{PRE}"); tab, out, ok = re.findall(r"^\| (\S+) \| `([0-9a-f]{64})` \|$", pre, re.M), [], 0
for n, h in tab:
    q = f"{run}/05_scripts/{n}"; got = sha(bit) if n.endswith(".bit") else OCDS if n == "openocd" else sha(rd(q)) if os.path.exists(q) else ""
    ok += got == h; out.append(f"{'OK ' if got == h else 'BAD'} {h}  {n}")
open(EV + "/registration/check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran\n" + "\n".join(out) + "\n")

# the numbers: read from the raw records by the functions of the judge, from this copy
sys.path.insert(0, EV + "/tools/search")
import judge_find as F, judge_dap as JD  # noqa: E402
_, clocks, truth, got, part = F.load(f"{EV}/tools/search/{PLAN}", EV + "/run"); constant = sum(part) / max(1, len(part))
V = dict(re.findall(r"^ROW (\w+) (PASS|FAIL)$", J, re.M)); SAID = re.search(r"^FIND_JUDGE (\w+)", J, re.M); SAID = SAID[1] if SAID else "nothing"
finds = [r for r in rows if not r[0].startswith(("ctl", "moment"))]; ctl = [r for r in rows if r[0].startswith("ctl")]; first_row = next(r[0] for r in rows if r[0].startswith("moment"))
real = {khz: round(JD.clock(log)) for what, khz, _, log in JD.parts(f"{EV}/run/run_main/{first_row}/dap.log")[0] if what == "moment"}
whole = [(r[0], k, s, *F.verdict(s, constant, truth)) for r in finds for k, s in enumerate(got[r[0]][0])]
ends = lambda v: [round(min(v)), round(max(v))] if v else [0, 0]
C = {}
for khz in clocks:
    g = [(s, right, d) for _, _, s, right, d in whole if s[0] == khz]; t = truth[khz]
    d = [x for *_, x in g if x]
    C[str(khz)] = {"real": real.get(khz, 0), "searches": [sum(right for _, right, _ in g), len(g)], "reading_ns": [round(F.NS * sum(x) / 2) for x in t] if t else [0, 0],
                   "early_ns": ends([x[0] for x in d]), "late_ns": ends([-x[1] for x in d]), "early_timer_ns": ends([x[2] for x in d]), "late_timer_ns": ends([-x[3] for x in d]),
                   "early_place": ends([s[1][-1][5] for s, _, x in g if x]), "late_place": ends([s[1][-1][6] for s, _, x in g if x]),
                   "refused": sum(a != 1 for s, *_ in g for _, a in s[2]), "taken": sum(a == 1 for s, *_ in g for _, a in s[2])}
FIRST = [(F.NS * (sum(truth[s[0]][0]) / 2 - s[2][0][0]), next((i for i, (_, a) in enumerate(s[2]) if a == 1), 0)) for _, _, s, *_ in whole if truth[s[0]] and s[2]]          # ns from the first try to the reading, replies refused before the early end
BEGAN, STEPS = ends([x[0] for x in FIRST]), ends([x[1] for x in FIRST])
CT = {}
for r in ctl:
    ss = got[r[0]][0]; bad = [not F.verdict(s, constant, truth)[0] for s in ss]; must = [r[5] != "1" or s[0] != clocks[0] for s in ss]
    CT[r[0]] = {"searches": len(ss), "must_be_wrong": sum(must), "judged_wrong": sum(bad), "noticed": V.get(r[0]) == "PASS"}
REV = bool(re.search(r"^RTL_REV 0x10$", txt(run + "/RESULT_lines.txt"), re.M))
LINES = {n: l for l in J.split("\n") for n in [l.split(":")[0].split(" ")[0]] if n}
MISSED = [(r[0], LINES.get(r[0], "no verdict")) for r in rows if not r[0].startswith("moment") and V.get(r[0]) != "PASS"] + [("moment", f"no clear moments at {k} kHz") for k in clocks if not truth[k]]
MISSED += ([("circuit", "the circuit did not report version 0x10")] if not REV else []) + ([("copy", "the judge run again on the copy prints other lines")] if not SAME else []) + ([("registration", f"{len(tab) - ok} of its {len(tab)} files are not the ones that ran")] if ok != len(tab) else [])
VERDICT = "PASS" if SAID == "PASS" and REV and SAME and ok == len(tab) and not MISSED else "FAIL"
ALL = [sum(x[3] for x in whole), sum(int(r[4]) for r in finds)]; WORST = max((abs(v) for *_, d in whole if d for v in d), default=0); LIMIT, NOTED = round(F.LIMIT * F.STEP * F.NS), round(F.NOTED * F.NS)
FACTS = {"name": NAME, "verdict": VERDICT, "date": DATE, "searches": ALL, "starts": sum(len(s[1]) for _, _, s, *_ in whole), "worst_ns": round(WORST), "limit_ns": NOTED, "limit_chip_ns": LIMIT, "delay_ns": round(F.NS * constant), "falls": len(part), "began_ns_before_reading": BEGAN, "refused_before_early_end": STEPS,
         "clocks": C, "controls": CT, "openocd": {"version": OCDV[0], "sha256": OCDS}, "missed": [f"{n}: {w}" for n, w in MISSED]}
open(EV + "/facts.json", "w", encoding="utf8").write(json.dumps(FACTS, indent=1, ensure_ascii=False) + "\n")
with open(EV + "/tries.csv", "w", newline="") as f:
    w = csv.writer(f, lineterminator="\n"); w.writerow(["row", "search", "clock_asked_kHz", "try", "place_of_the_fall_20ns", "fall_after_SWCLK_ns", "answer_of_ARM_code", "taken"])
    for name, k, s, *_ in whole:
        for i, ((t, x), p) in enumerate(zip(s[2], F.places(s) or [""] * len(s[2]))): w.writerow([name, k, s[0], i, p, round(F.NS * t, 1), x, int(x == 1)])

# the text
WORD = {2: "two", 3: "three", 4: "four"}
of = lambda x: f"{x[0]:,} of {x[1]:,}"; signed = lambda v: f"{v:+d}" if v else "0"; pair = lambda v: f"{signed(v[0])} to {signed(v[1])}"; enum = lambda x: ", ".join(x[:-1]) + " and " + x[-1] if len(x) > 1 else "".join(x)
if VERDICT == "PASS":
    HEAD = f"The chip found out by itself when a debug probe reads its reply, in {of(ALL)} searches. No result was more than {round(WORST)} ns away from the moments that the probe measured on its own side."
else:
    HEAD = f"The registered test failed. {of(ALL)} searches were right."
TABLE = "\n".join(f"| {k} | {c['real']} | {of(c['searches'])} | {c['reading_ns'][0]:,} | {pair(c['early_ns'])} | {c['reading_ns'][1]:,} | {pair(c['late_ns'])} | {c['refused']:,} |" for k, c in C.items())
TIMER = "; ".join(f"at {k} kHz {pair(c['early_timer_ns'])} ns and {pair(c['late_timer_ns'])} ns" for k, c in C.items())
WHAT = {"ctl_no_search": "The chip takes every reply for a good one, so it does not search.", "ctl_polarity": "The chip takes a refused reply for a good one, and a good one for a refused one.",
        "ctl_frozen": f"The PC leaves the clock at {clocks[0]} kHz, whatever the list says. Where the list has another clock, the chip's result must not fit it."}
CONTROLS = "\n".join(f"| `{n}` | {WHAT.get(n, '')} | {c['searches']} | {c['must_be_wrong']} | {c['judged_wrong']} | {'noticed' if c['noticed'] else '**not as expected**'} |" for n, c in CT.items())
FAILS = "" if not MISSED else "## What did not pass\n\n" + "".join(f"- `{n}`: {w}\n" for n, w in MISSED) + "\nThe judge's lines are in [run/judge.txt](run/judge.txt).\n\n"


def earlier(base):
    j = txt(base + "/judge.txt") if os.path.exists(base + "/judge.txt") else ""; v = re.findall(r"^ROW (\w+) (PASS|FAIL)$", j, re.M); b = os.path.basename(base); bad = [n for n, x in v if x != "PASS"]
    x = re.search(r"^FIND_JUDGE .*largest distance .* (\d+) ns \(limit", j, re.M); s = [[int(i) for i in y] for y in re.findall(r"^find\w*: (\d+) of (\d+) searches right", j, re.M)]
    return f"| `{b}` | {b[-4:-2]}:{b[-2:]} | {len(v) - len(bad)} of {len(v)}{' (not: ' + ', '.join(bad) + ')' if bad else ''} | {of([sum(i) for i in zip(*s)]) if s else '-'} | {x[1] if x else '-'} |"


BEFORE = "" if not devs else f"""## What ran on the board before

These runs came before the registration. No number of theirs is used for a claim.

| Folder in `development/` | Began | Rows as they must be | Searches right | Largest distance, ns |
|---|---|---|---|---|
{chr(10).join(earlier(d) for d in sorted(devs, key=lambda d: d[-13:]))}

"""
stamp = datetime.datetime.fromtimestamp(os.stat(f"{KIT}/search/{PRE}.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d"); t = [datetime.datetime.fromtimestamp(os.stat(f"{run}/{f}").st_mtime).strftime("%H:%M") for f in ("03_logs/load.txt", "judge.txt")]
SJ = re.search(r"^FIND_JUDGE (\w+) \d+ rows: (\d+) searches .* (\d+) ns \(limit", txt(SIM + "/judge.txt"), re.M)
SIMTEXT = f"The registered plan ran in the simulation before: {SJ[2]} searches, the largest distance {SJ[3]} ns, verdict {SJ[1]}." if SJ else "The simulation of the registered plan has no verdict."
JC = re.search(r"^JUDGE_CONTROLS (\d+) of (\d+) planted", txt(KIT + "/search/sim/judge_controls.txt"), re.M)
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}

**{HEAD}** The probe runs ARM's code and the PC runs OpenOCD, both unchanged. The chip was the submitted design in an FPGA, not silicon.

## What this is about

A debugger on a PC reaches a microcontroller through a probe, over two wires (SWD). The probe drives the clock, SWCLK. The other wire, SWDIO, carries the data both ways. When the microcontroller replies, the probe looks at SWDIO once in every clock cycle. A reply that changes too close to that moment is read wrong, and the side that replies cannot see the moment on the wires.

Here the chip plays the microcontroller. It finds the moment by trying:

![The chip's data wire over two clock cycles, for seven replies. The probe must read 1 at the first red line and 0 at the second. In the first tries the wire falls before the first reading, and OpenOCD asks again. When it falls just behind that reading, OpenOCD goes on: this is the early end. Then the wire falls after the second reading and moves earlier, until OpenOCD goes on again: the late end. From then on the chip changes its data in the middle.](swd_search.png)

*The reply begins with 1, 0. The chip moves the fall between the two bits until OpenOCD goes on. The picture shows fewer tries than a search needs, and it is not to scale.*

**The chip's only evidence is what OpenOCD does next.** Its first question is a read of the identification number, DPIDR. After a wrong reply it resets the line and asks again. After a right one it goes on with a write to the register ABORT. OpenOCD does this with every microcontroller; nothing was added for this test.

**Nobody tells the chip the clock.** A hash chose one of {WORD.get(len(clocks), len(clocks))} clocks for every search, and the chip got the same eight bytes from us before each one. It sees SWCLK on its wire, and it takes the length of a low phase to know where to begin. Its first try fell {BEGAN[0]} to {BEGAN[1]} ns before the probe's first reading. From there it needed {STEPS[0]} to {STEPS[1]} refused replies to the early end.

**The probe measured the true moments by itself.** ARM's source shows only the order of the steps for a bit: clock low, wait, read, clock high (`SW_READ_BIT` in `tools/g474/arm/SW_DP.c`). In the rows `moment1` and `moment2` the chip was silent. A timer of the probe's microcontroller pulled SWDIO low, {F.NS:.2f} ns later each time, while ARM's code read. What that code returned told whether a bit was read before or after the fall. A second timer noted the time from the fall of SWCLK to the fall of SWDIO, there and in every try of the searches.

**What counts.** The rows, their amounts and the rules were [registered](registration/{PRE}) before the run. The judge says `FIND_JUDGE {SAID}`; the verdict of the run is **{VERDICT}**.

## What was counted

| Clock asked for, kHz | Real clock, kHz | Searches right | The probe reads the first bit, ns after SWCLK falls | The chip's early end against it, ns | The probe reads the second bit, ns after SWCLK falls | The chip's late end against it, ns | Replies refused on the way |
|---|---|---|---|---|---|---|---|
{TABLE}

- A search was right only if both ends were at most {LIMIT} ns (three steps of the chip) from the readings by the chip's own numbers, and at most {NOTED} ns by the notes of the probe's timer, which counts whole clocks of 7 ns. Plus means later than the reading, minus means earlier.
- The chip counts its places from the moment at which it sees SWCLK fall. The way through the chip and the wires takes {FACTS['delay_ns']} ns: the mean of {len(part):,} falls that the timer noted. This number was added to the chip's places. The readings of the probe were not used for it.
- Without that number, from the timer's notes of the two replies that OpenOCD took, the ends lie this far from the readings: {TIMER}.
- At the end of a search the chip computed its reply time from the two ends. With it OpenOCD had to write 64 bytes into the chip and read them back right.
- Every try of every search is in [tries.csv](tries.csv).

## The controls

| Row | What was wrong on purpose | Searches | Had to be judged wrong | Were judged wrong | Result |
|---|---|---|---|---|---|
{CONTROLS}

{FAILS}{BEFORE}## What this run does not show

- One probe firmware and one PC program were used. The search needs a host that asks again after a wrong reply and does something else after a right one.
- Only the change from 1 to 0 was moved. On this bench a change from 0 to 1 takes about 120 ns longer.
- The first try fell at most {BEGAN[1]} ns before the reading. A probe that reads still earlier in the low phase would need another place to begin.
- One microcontroller, one FPGA, short wires, 3.3 V. An FPGA is not the chip.

## How it was done

- The rows, their amounts and the rules were fixed in the [registration](registration/{PRE}). Its time stamp was made at {stamp}; the bit was loaded at {t[0]} and the judge spoke at {t[1]} (KST). {f"Not the only run (not copied here: {enum([f'`{d}`' for d in BESIDE])})" if BESIDE else 'Run once'}{', after a first attempt that a tool ended (`first_attempt/`)' if first else ''}.
- The files of ARM (`tools/g474/arm/`) are the ones of the release 2.1.2 of CMSIS-DAP, under the Apache License 2.0 (text beside them). Our program around them (`tools/search/g474/find_main.c`) passes the commands of the PC on and sets the two timers.
- OpenOCD is `{OCDV[0]}`, SHA-256 `{OCDS}`, from the [xPack release 0.12.0-7](https://github.com/xpack-dev-tools/openocd-xpack/releases/tag/v0.12.0-7). It is under the GPL and not copied here.
- The chip's program is [`swd_target_gen.pe`](../../docs/swd.md) with the search added (`tools/search/swd_target_find.pe`).
- {SIMTEXT} Everything that failed on the way is in the [notes](simulation/notes.txt).
- The judge was tested with copies of simulated raw data in which one value was wrong: {JC[1]} of {JC[2]} such mistakes gave FAIL ([list](simulation/bench/search/sim/judge_controls.txt)).
- The judge run again on this copy prints {'the same lines' if SAME else '**other lines**'} as in the run ([`rerun/`](rerun/judge.txt)).

## Files

| File | What |
|---|---|
| `tries.csv` | every try of the searches: place of the fall, time noted by the probe's timer, what ARM's code answered |
| `registration/` | the registration and its proof; `check.txt`: {ok} of {len(tab)} files of its table are the ones that ran |
| `run/` | the run: for each row every command to ARM's code with its answer (`dap.log`), the sweeps (`moment.txt`), what the PC noted (`found.txt`), what OpenOCD printed (`openocd.txt`), what the FPGA board saw (`board.log`) |
{'| `first_attempt/` | the attempt that a tool ended |' + chr(10) if first else ''}{'| `development/` | what ran on the board before the registration: results and logs, and the SHA-256 of the files used |' + chr(10) if devs else ''}| `simulation/` | the verdict of the same plan in the simulation, the simulator and the notes |
| `tools/` | the programs of the probe, the chip and the PC, the plan, the runner and the judge |
| `facts.json` | the numbers of the table |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/search/judge_find.py tools/search/{PLAN} run`. The bit is not copied (`bitstream.sha256`).
""")
for d, ds, _ in os.walk(EV):
    if "__pycache__" in ds: shutil.rmtree(f"{d}/__pycache__")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# receipt, and one row of the table in evidence/README.md behind the last run of this kind
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
SHORT = f"{of(ALL)} searches right, the largest distance {round(WORST)} ns (limit {NOTED} ns); controls: " + ", ".join(f"{n} {c['judged_wrong']} of {c['must_be_wrong']} noticed" for n, c in CT.items())
ABOUT = "The chip as the target of a debugger over SWD finds by itself when the probe reads its reply. Its only evidence: OpenOCD asks again after a wrong reply and goes on after a right one. The true moments were measured by the probe's own timers"
rec = {"run": NAME, "claims": ["C7"], "date": DATE, "proves": ("" if VERDICT == "PASS" else "Verdict FAIL. ") + ABOUT + ". " + SHORT,
       "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": m},
       "result": {"summary": f"{VERDICT}: " + (re.search(r"^FIND_JUDGE .*$", J, re.M) or [f"FIND_JUDGE {SAID}"])[0] + (" (" + "; ".join(f"{n}: {w}" for n, w in MISSED)[:600] + ")" if MISSED else "")},
       "reproduce": f"tools/search/run_find.sh with the registered files; python3 tools/search/judge_find.py tools/search/{PLAN} run", "outside": [], "notes": f"The partner, not written by us: ARM CMSIS-DAP 2.1.2 (DAP.c, SW_DP.c, JTAG_DP.c, unchanged, in tools/g474/arm/) and {OCDV[0]} (xPack release 0.12.0-7, SHA-256 of the program {OCDS}, not copied).", "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))
row = f"| `{NAME}` | C7 | {ABOUT}; rows, amounts and rules registered before the run | bit `c16c4d8b`, `src/` `8c316b21` | {VERDICT}: {SHORT} |"
L = [x for x in txt(f"{repo}/evidence/README.md").split("\n") if not x.startswith(f"| `{NAME}` |")]; at = [n for n, x in enumerate(L) if x.startswith(("| `board_g474_", "| `board_dap_"))]
L.insert(at[-1] + 1, row); open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(L))
if BESIDE: print("NOTE: other runs beside this one, named in summary.md but not copied:", ", ".join(BESIDE))
print("EVIDENCE_DONE", NAME, "files", len(fl), "bytes", sum(os.path.getsize(f"{EV}/{f}") for f in fl), "redacted", len(red), "verdict", VERDICT, "rerun_same", "yes" if SAME else "NO", "registration", f"{ok}/{len(tab)}", "missed", len(MISSED), "over 1 MB:", [f for f in fl if os.path.getsize(f"{EV}/{f}") > 1_000_000])

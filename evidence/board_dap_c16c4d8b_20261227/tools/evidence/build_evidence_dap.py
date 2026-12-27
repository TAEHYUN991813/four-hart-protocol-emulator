#!/usr/bin/env python3
# 칩을 SWD·JTAG 디버그 대상으로 둔 시험의 실행 폴더·개발 폴더·등록문으로 저장소의 증거 폴더, facts.json, receipt, evidence/README.md 의 표 한 줄을 만드는 도구 (build_evidence_inv.py 의 꼴)
"""usage: python3 -B build_evidence_dap.py <repository> <run folder> <folders of the development runs, joined by commas, or -> [first=<run folder of a first attempt that a tool ended>] [kit=<folder of the harness; default: the one above this script>] [sim=<folder with the rows of the main plan in the simulation>]
The verdict may be FAIL: the folder is made all the same, and README.md and facts.json name every row that did not pass. A run whose judge did not
speak to the end (the runner stopped before) is not evidence of a result: the tool stops with exit code 2 and writes nothing."""
import datetime, gzip, hashlib, io, json, os, re, shutil, subprocess, sys, tarfile
sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__))
OPT = r"(first|kit|sim)="
a = [x for x in sys.argv[1:] if not re.match(OPT, x)]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if re.match(OPT, x))
if len(a) != 3:
    sys.exit(__doc__)
repo, run, devs = os.path.abspath(a[0]), os.path.abspath(a[1]), [os.path.abspath(x) for x in a[2].split(",") if x not in ("", "-")]
KIT = os.path.abspath(opt.get("kit", os.path.dirname(H))); PRE = "PREREG_dap.md"; first = os.path.abspath(opt["first"]) if "first" in opt else ""; SIM = os.path.abspath(opt.get("sim", f"{KIT}/sim/main"))
BIT = "<work>/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"
rd = lambda p: open(p, "rb").read(); txt = lambda p: rd(p).decode("utf8", "replace"); sha = lambda b: hashlib.sha256(b).hexdigest()
need = [f"{run}/judge.txt", f"{run}/RESULT_lines.txt", f"{run}/run_main", f"{run}/05_scripts/judge_dap.py", f"{KIT}/{PRE}", f"{KIT}/{PRE}.ots", f"{KIT}/notes/limits_sim.txt", f"{KIT}/notes/notes_public.txt", f"{SIM}/judge.txt", BIT, *(f"{d}/05_scripts" for d in devs)]
lost = [x for x in need if not os.path.exists(x)] or ([] if re.search(r"^DAP_JUDGE (PASS|FAIL) ", txt(f"{run}/judge.txt"), re.M) else [f"{run}/judge.txt: the line DAP_JUDGE"])
if lost:
    print("STOP: missing", lost, "- nothing was written"); sys.exit(2)
DAY = re.search(r"_(\d{8})_\d{4}$", run)[1]; NAME = "board_dap_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"; DATE = f"{DAY[:4]}-{DAY[4:6]}-{DAY[6:]}"
if os.path.exists(EV): shutil.rmtree(EV)
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"), (re.compile(rb"<bench PC>"), b"<bench PC>"), (re.compile(rb"<second PC>"), b"<second PC>"), (re.compile(rb"<home>\b"), b"<home>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>"), (re.compile(rb"<work>"), b"<work>"), (re.compile(rb"<tmp>"), b"<tmp>")]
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


def tree(base, dst, limit=400_000):
    for d, _, fs in sorted(os.walk(base)):
        for f in sorted(fs):
            q = os.path.join(d, f); rel = os.path.relpath(q, base)
            if f == "g474_flash_before.bin": orig.append(f"{sha(rd(q))}  ./{dst}/{rel}   (the program that was in the G474 before, 512 KiB: not copied)")
            else: put(q, f"{dst}/{rel}", limit)


def folder(base, dst):                     # a run folder without its scripts; a log of more than 900 kB is packed; the judge reads both
    for f in ("RESULT_lines.txt", "judge.txt", "chip_guard.log"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    tree(f"{base}/03_logs", f"{dst}/03_logs"); tree(f"{base}/04_capture_data", f"{dst}/04_capture_data"); tree(f"{base}/run_main", f"{dst}/run_main", 900_000)


def plan_of(base):
    p = [f for f in os.listdir(base + "/05_scripts") if re.fullmatch(r"plan_\w+\.tsv", f)]
    assert len(p) == 1, f"not one plan in {base}/05_scripts: {p}"
    return p[0]


def before(base):                          # a development run: its results plain, the logs of its rows in one archive, and the sums of the files that it used
    dst = "development/" + os.path.basename(base); out = io.BytesIO()
    for f in ("RESULT_lines.txt", "judge.txt", "chip_guard.log", "05_scripts/" + plan_of(base)):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{os.path.basename(f)}")
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for part in ("03_logs", "run_main"):
            for d, _, fs in sorted(os.walk(f"{base}/{part}")):
                for f in sorted(fs):
                    rel = os.path.relpath(os.path.join(d, f), base)
                    if f == "g474_flash_before.bin": orig.append(f"{sha(rd(os.path.join(d, f)))}  ./{dst}/{rel}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
                    c = clean(os.path.join(d, f), f"{dst}/{rel}", "   (in logs.tar.gz)"); i = tarfile.TarInfo(rel); i.size = len(c); tar.addfile(i, io.BytesIO(c))
    open(f"{EV}/{dst}/logs.tar.gz", "wb").write(gzip.compress(out.getvalue(), 9, mtime=0))
    open(f"{EV}/{dst}/files_used.sha256", "w").write("".join(f"{sha(rd(os.path.join(d, f)))}  {os.path.relpath(os.path.join(d, f), base + '/05_scripts')}\n" for d, _, fs in sorted(os.walk(base + "/05_scripts")) for f in sorted(fs)))


# the copy
for f in (PRE, PRE + ".ots"): put(f"{KIT}/{f}", "registration/" + f)
folder(run, "run")
if first: folder(first, "first_attempt")
BESIDE = [d for d in sorted(os.listdir(os.path.dirname(run))) if re.fullmatch(r"dap_c16c4d8b_\d{8}_\d{4}", d) and d not in (os.path.basename(run), os.path.basename(first))]
tree(run + "/05_scripts", "tools")
for f in ("make_prereg.py", "chip/make_images.py"): put(f"{KIT}/{f}", "tools/" + f)
for f in ("build_evidence_dap.py", "apply_dap_docs.py", "tdo_bits.py"): put(f"{H}/{f}", "tools/evidence/" + f)
for f in sorted(os.listdir(KIT + "/sim")):
    if os.path.isfile(f"{KIT}/sim/{f}"): put(f"{KIT}/sim/{f}", "simulation/bench/" + f)
put(f"{KIT}/notes/limits_sim.txt", "simulation/limits_sim.txt"); put(f"{KIT}/notes/notes_public.txt", "simulation/notes.txt")
bit = rd(BIT); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b")
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")
PLAN = plan_of(run); rows = [l.split("\t") for l in txt(f"{run}/05_scripts/{PLAN}").split("\n") if l.strip() and l[0] != "#"]
OCDV = txt(f"{run}/03_logs/openocd_version.txt").split("\n"); OCDS = [x for x in OCDV if re.fullmatch(r"[0-9a-f]{64}", x)][0]

# the judge once more, on this copy
judge = lambda plan, where: subprocess.run([sys.executable, "-B", EV + "/tools/judge_dap.py", plan, where], stdout=subprocess.PIPE, universal_newlines=True).stdout
os.makedirs(EV + "/rerun"); J = judge(f"{EV}/tools/{PLAN}", EV + "/run"); open(EV + "/rerun/judge.txt", "w").write(J); SAME = J == txt(run + "/judge.txt")
open(EV + "/rerun/same.txt", "w").write(("yes: the judge run again on this copy prints the same lines as run/judge.txt" if SAME else "NO: the judge run again on this copy prints other lines than run/judge.txt") + "\n")
for d in devs: before(d)


def rising(plan, row, out):                # the bits of TDO in the JTAG lists of a run, counted one by one: {kHz: (rising bits right, rising bits wrong, others right, others wrong)}
    t = subprocess.run([sys.executable, "-B", EV + "/tools/evidence/tdo_bits.py", plan, row], stdout=subprocess.PIPE, universal_newlines=True).stdout; r = {}
    assert t.endswith("TDO_BITS_DONE\n"), f"tdo_bits.py on {row}: {t[-200:]}"
    for l in t.split("\n")[:-2]:
        c = {k: (int(a), int(b)) for k, a, b in re.findall(r"(\S to \d): (\d+) right, (\d+) wrong", l)}
        r[int(re.match(r"asked for (\d+)", l)[1])] = (*c["0 to 1"], *(sum(v[i] for k, v in c.items() if k != "0 to 1") for i in (0, 1)))
    open(f"{EV}/{out}", "w").write(t)
    return r

# the same lists in the simulation: the judge's lines there, beside the ones of the board
SJ = txt(SIM + "/judge.txt"); put(SIM + "/judge.txt", "simulation/judge.txt")
for r in rows:
    for f in ("openocd.txt", "dap.log", "board.log", "sim.log"):
        if os.path.exists(f"{SIM}/{r[0]}/{f}"): put(f"{SIM}/{r[0]}/{f}", f"simulation/rows/{r[0]}/{f}", 100_000)

# registration: its table of files against the files that ran
pre = txt(f"{KIT}/{PRE}"); tab, out, ok = re.findall(r"^\| (\S+) \| `([0-9a-f]{64})` \|$", pre, re.M), [], 0
for n, h in tab:
    q = f"{run}/05_scripts/{n}"; got = sha(bit) if n.endswith(".bit") else OCDS if n == "openocd" else sha(rd(q)) if os.path.exists(q) else ""
    ok += got == h; out.append(f"{'OK ' if got == h else 'BAD'} {h}  {n}")
open(EV + "/registration/check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran\n" + "\n".join(out) + "\n")

# what the judge said: every number below comes from these lines
N = lambda s: int(s.replace(",", "")); LINE = re.compile(r"^DAP (\w+) asked (\d+) kHz: (.*)$", re.M)


def numbers(j):
    """row -> {kHz: numbers}, and row -> PASS or FAIL, from the judge's lines"""
    R, V = {}, dict(re.findall(r"^DAP_ROW (\w+) (PASS|FAIL)$", j, re.M))
    for name, khz, l in LINE.findall(j):
        f = {}
        for k, p in (("connects", r"OpenOCD (\d+) of (\d+) connections right"), ("clock", r"clock (\d+) kHz, average with the pauses (\d+) kHz")):
            x = re.search(p, l); f[k] = [int(x[1]), int(x[2])] if x else [0, 0]
        x = re.search(r"ARM's code: (\d+) (transfers|scans) in (\d+) commands, (-?\d+) answers right", l)
        f["list"] = [int(x[1]), x[2], int(x[3]), max(0, int(x[4]))] if x else [0, "", 0, 0]
        x = re.search(r"USER both ways: (\d+) exchanges (right|WRONG)", l); f["user"] = [int(x[1]) if x[2] == "right" else 0, int(x[1])] if x else [0, 0]
        f["ends"] = "WRONG" not in l and "SEEN" not in l
        R.setdefault(name, {})[int(khz)] = f
    return R, V


R, V = numbers(J); SR, SV = numbers(SJ); C = {n: l for n, l in re.findall(r"^DAP (ctl_\w+): (.*)$", J, re.M)}
good = [r for r in rows if not r[0].startswith("ctl_")]; ctl = [r for r in rows if r[0].startswith("ctl_")]
REV = bool(re.search(r"^RTL_REV 0x10$", txt(run + "/RESULT_lines.txt"), re.M)); SAID = re.search(r"^DAP_JUDGE (\w+)", J, re.M); SAID = SAID[1] if SAID else "nothing"
MISSED = [(r[0], next((l for l in J.split("\n") if l.startswith(f"DAP {r[0]}")), "no verdict")) for r in rows if V.get(r[0]) != "PASS"]
MISSED += ([("circuit", "the circuit did not report version 0x10")] if not REV else []) + ([("copy", "the judge run again on the copy prints other lines")] if not SAME else []) + ([("registration", f"{len(tab) - ok} of its {len(tab)} files are not the ones that ran")] if ok != len(tab) else [])
VERDICT = "PASS" if SAID == "PASS" and REV and SAME and ok == len(tab) else "FAIL"
tot = lambda rs, k, i: sum(f[k][i] for r in rs for f in R.get(r[0], {}).values())
swd, jtag = [r for r in good if r[2] != "-"], [r for r in good if r[2] == "-"]
F = {"name": NAME, "verdict": VERDICT, "date": DATE, "openocd": {"version": OCDV[0], "sha256": OCDS},
     "swd": {"connections": [tot(swd, "connects", 0), tot(swd, "connects", 1)], "transfers": tot(swd, "list", 0), "commands": [tot(swd, "list", 3), tot(swd, "list", 2)], "clock_max": max((f["clock"][0] for r in swd for f in R.get(r[0], {}).values()), default=0)},
     "jtag": {"connections": [tot(jtag, "connects", 0), tot(jtag, "connects", 1)], "scans": tot(jtag, "list", 0), "commands": [tot(jtag, "list", 3), tot(jtag, "list", 2)], "user": [tot(jtag, "user", 0), tot(jtag, "user", 1)], "clock_max": max((f["clock"][0] for r in jtag for f in R.get(r[0], {}).values()), default=0)},
     "rows": {n: {str(k): f for k, f in v.items()} for n, v in R.items()}, "controls": [sum(V.get(r[0]) == "PASS" for r in ctl), len(ctl)], "missed": [f"{n}: {w}" for n, w in MISSED]}
F["failed_before"] = [{"run": os.path.basename(d), "row": r, "asked": int(k), "clock": f["clock"][0]} for d in devs for r, x in numbers(txt(d + "/judge.txt"))[0].items() for k, f in x.items() if f["list"][3] != f["list"][2]]
open(EV + "/facts.json", "w", encoding="utf8").write(json.dumps(F, indent=1, ensure_ascii=False) + "\n")

# the text
of = lambda x: f"{x[0]:,} of {x[1]:,}"; num = lambda x: f"{x:,}"; enum = lambda x: ", ".join(x[:-1]) + " and " + x[-1] if len(x) > 1 else "".join(x)
WORD = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight"}
WHAT = {"swd": "SWD, `swd_target_gen.pe` unchanged", "swd_s2": "SWD, the copy with SWCLK on the third wire", "jtag": "JTAG, `jtag_tap.pe` with TMS and TDO exchanged"}
BUG = {w[1]: w[6] for w in (l.split(None, 6) for l in txt(f"{run}/05_scripts/chip/images_dap.txt").split("\n") if l.startswith("image"))}
S, T = F["swd"], F["jtag"]
if VERDICT == "PASS":
    HEAD = f"A debugger that we did not write accepts the chip as its target, over SWD and over JTAG. OpenOCD connected {S['connections'][1] + T['connections'][1]:,} times, and every connection was right. ARM's probe code made {S['transfers']:,} SWD transfers and {T['scans']:,} JTAG scans, and every answer was the expected one."
else:
    HEAD = f"The registered test failed. {of([S['connections'][0] + T['connections'][0], S['connections'][1] + T['connections'][1]])} connections of OpenOCD were right, and {of(S['commands'])} commands with SWD transfers and {of(T['commands'])} with JTAG scans. What went wrong is listed below."


def line(r, khz, f):
    n, kind, cmds, right = f["list"]
    s = SR.get(r[0], {}).get(khz)
    same = "not run" if not s else "the same" if [s[k] for k in ("connects", "list", "user")] == [f[k] for k in ("connects", "list", "user")] else "**different**"
    return f"| {WHAT[r[1]]} | {khz:,} | {f['clock'][0]:,} | {f['clock'][1]:,} | {of(f['connects'])} | {n:,} {kind} | {right:,} of {cmds:,} | {of(f['user']) if f['user'][1] else '-'} | {'right' if f['ends'] else '**wrong**'} | {same} |"


TABLE = "\n".join(line(r, k, f) for r in good for k, f in sorted(R.get(r[0], {}).items()))


def noticed(name):
    """OpenOCD's side and ARM's side of a control, from the judge's line"""
    l = C.get(name, ""); x = re.match(r"OpenOCD exit codes ([\d ]+), first complaint: (.*); ARM's code: (.*); broken frames \d+$", l)
    if not x: return "no result", "no result"
    return ("nothing" if x[2] == "none" and set(x[1].split()) == {"0"} else f"`{x[2]}`"), ("nothing" if x[3] == "nothing refused" else re.sub(r"(\d+) x (.+?)(?: \+ |$)", r"\2 (\1), ", x[3]).rstrip(", ").replace("0x3 ", "acknowledge 011 "))


CONTROLS = "\n".join("| `%s` | %s | %s | %s | %s |" % (r[0], BUG.get(r[1], "").strip(), *noticed(r[0]), "noticed" if V.get(r[0]) == "PASS" else "**not noticed**") for r in ctl)
FAILS = "" if not MISSED else "## What did not pass\n\n" + "".join(f"- `{n}`: {w}\n" for n, w in MISSED) + "\nThe judge's lines are in [run/judge.txt](run/judge.txt).\n\n"


def earlier(base):
    j = txt(base + "/judge.txt") if os.path.exists(base + "/judge.txt") else ""; v = dict(re.findall(r"^DAP_ROW (\w+) (PASS|FAIL)$", j, re.M)); r, _ = numbers(j)
    b = os.path.basename(base); f = [x for q in r.values() for x in q.values()]; bad = [n for n, x in v.items() if x != "PASS"]
    return f"| `{b}` | {b[-4:-2]}:{b[-2:]} | {sum(x == 'PASS' for x in v.values())} of {len(v)}{' (not: ' + ', '.join(bad) + ')' if bad else ''} | {of([sum(x['connects'][i] for x in f) for i in (0, 1)])} | {of([sum(x['list'][i] for x in f) for i in (3, 2)])} |"


def failed_clocks(base):                   # what a development run did not get right over JTAG, told with the numbers of its raw log
    r, _ = numbers(txt(base + "/judge.txt")); b = os.path.basename(base); out = ""
    bad = [(k, f) for k, f in r.get("jtag", {}).items() if f["list"][3] != f["list"][2]]
    if not bad: return out
    bits = rising(f"{base}/05_scripts/{plan_of(base)}", base + "/run_main/jtag", f"development/{b}/tdo_bits.txt")
    sim = rising(f"{base}/05_scripts/{plan_of(base)}", KIT + "/sim/dev/jtag", "simulation/tdo_bits_development_plan.txt") if os.path.isdir(KIT + "/sim/dev/jtag") else {}
    for k, f in bad:
        a, w, o, x = bits[int(k)]
        out += (f"**One clock failed there: JTAG asked for {num(int(k))} kHz**, {num(f['clock'][0])} kHz in a run of bits. {of(f['connects'])} connections and {of((f['list'][3], f['list'][2]))} commands were right. "
                f"Of the {num(a + w)} bits that change from 0 to 1 the microcontroller read {num(w)} wrong, and of the {num(o + x)} others {num(x) if x else 'none'} ([counted bit by bit](development/{b}/tdo_bits.txt)). So a 1 came too late. "
                f"The pins of our FPGA lift a line to about 1.4 V only, and the resistor does the rest ([measured the day before](../board_pin_drive_c16c4d8b_20261226/summary.md)).\n\n"
                f"Our simulation had not shown this, because in it a 1 of the chip rose at once. We corrected it with one number, a rise of 120.5 ns, which fits this run"
                + (f": now it reads {num(sim[int(k)][0])} of the {num(sum(sim[int(k)][:2]))} rising bits right, against {num(a)} on the board, and {num(sim[int(k)][3]) if sim[int(k)][3] else 'none'} of the others wrong" if sim else "")
                + ". The registered run asks JTAG for at most " + num(max(int(q) for x_ in rows if x_[0] == "jtag" for q in x_[3].split(","))) + " kHz.\n\n")
    return out


BEFORE = "" if not devs else f"""## What ran on the board before

These runs came before the registration. No number of theirs is used for a claim.

| Folder in `development/` | Began | Rows as they must be | OpenOCD's connections right | Commands of the lists right |
|---|---|---|---|---|
{chr(10).join(earlier(d) for d in sorted(devs, key=lambda d: d[-13:]))}

{"".join(failed_clocks(d) for d in sorted(devs, key=lambda d: d[-13:]))}"""
stamp = datetime.datetime.fromtimestamp(os.stat(f"{KIT}/{PRE}.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d"); t = [datetime.datetime.fromtimestamp(os.stat(f"{run}/{f}").st_mtime).strftime("%H:%M") for f in ("03_logs/load.txt", "judge.txt")]
SIMS = [f for r in good for f in SR.get(r[0], {}).values()]
SIMTEXT = f"The same lists ran in the simulation before: {of([sum(f['list'][3] for f in SIMS), sum(f['list'][2] for f in SIMS)])} commands right, {of([sum(f['connects'][0] for f in SIMS), sum(f['connects'][1] for f in SIMS)])} connections right, {sum(SV.get(r[0]) == 'PASS' for r in ctl)} of {len(ctl)} controls noticed ([judge's lines](simulation/judge.txt))." if SIMS else ""
SHOWN = "" if VERDICT != "PASS" else "\n**What it shows.** Until now the SWD target had met one outside probe, which read its ID, and the JTAG port had run only in simulation. Now both have been read and written over wires by code of others.\n"
open(EV + "/README.md", "w", encoding="utf8").write(f"""# {NAME}

**{HEAD}** The chip was the submitted design in an FPGA, not silicon.

**The question.** Two programs of the repository let the chip play the part of a microcontroller that is being debugged: [`swd_target_gen.pe`](../../docs/swd.md) and [`jtag_tap.pe`](../../docs/jtag_tap.md). Does a debugger that we did not write accept the chip as a target, find what is there, and read and write it without a single mistake?

**The partner.** ARM's CMSIS-DAP firmware 2.1.2 made every edge on the wires. It ran unchanged on an STM32G474 microcontroller. OpenOCD on the PC spoke to it, also unchanged. Ours are only the pin file that ARM leaves to the maker of a probe, and the code that carries packets between the two.
{SHOWN}
**What counts.** The rows, their amounts and the rules were [registered](registration/{PRE}) before the run. The judge says `DAP_JUDGE {SAID}`; the verdict of the run is **{VERDICT}**.

## What was counted

| Port and program of the chip | Clock asked for, kHz | Real clock in a run of bits, kHz | Average with the pauses, kHz | OpenOCD: connections right | ARM's code alone | Commands answered right | USER exchanges right | Memory or pins at the end | The same list in the simulation |
|---|---|---|---|---|---|---|---|---|---|
{TABLE}

- **A connection of OpenOCD** is a new start of the program. Over SWD it identifies the port and the memory behind it, writes 64 random bytes and reads them back; the FPGA board reads the same memory from the inside. Over JTAG it checks the chain, reads the IDCODE, sends 60 random bits through BYPASS and exchanges two values with the register USER.
- **ARM's code alone** gets long lists of random transfers, made from seeds that come from a hash. A command holds several transfers or scans.
- **A USER exchange** is one value from the scan to the chip's pins and one value from its pins back to the scan.

## The controls

In a control the chip runs a copy of its program with one planted mistake.

| Row | The mistake | What OpenOCD said first | What ARM's code said | Result |
|---|---|---|---|---|
{CONTROLS}

{FAILS}{BEFORE}## What this run does not show

- One probe firmware and one PC program were used. Other probes sample SWDIO at another moment, and other programs may ask for something that the chip's programs do not do.
- There is a memory behind the access port and no processor: nothing was halted, stepped or flashed.
- The SWD program takes words only. It never answers WAIT, it does not decode the number of the access port, and it does not know the sequence that wakes a sleeping port.
- One microcontroller, one FPGA, short wires, 3.3 V. An FPGA is not the chip.
- In this FPGA build one input of the chip is wired to the first wire. So the unchanged SWD program replied 16 steps later than it could, and bit 4 of USER, which reads TCK there, was not compared.

## How it was done

- The rows, their amounts and the rules were fixed in the [registration](registration/{PRE}). Its time stamp was made at {stamp}; the bit was loaded at {t[0]} and the judge spoke at {t[1]} (KST). {f"Not the only run (not copied here: {enum([f'`{d}`' for d in BESIDE])})" if BESIDE else 'Run once'}{', after a first attempt that a tool ended (`first_attempt/`)' if first else ''}.
- The three files of ARM that make the edges (`tools/g474/arm/`: `DAP.c`, `SW_DP.c`, `JTAG_DP.c`) are the ones of the release 2.1.2 of CMSIS-DAP, under the Apache License 2.0 (text beside them). The build stops when one of them differs from its published hash.
- OpenOCD is `{OCDV[0]}`, SHA-256 `{OCDS}`, from the [xPack release 0.12.0-7](https://github.com/xpack-dev-tools/openocd-xpack/releases/tag/v0.12.0-7). It is under the GPL and not copied here.
- The programs of the chip are those of the repository. In the JTAG program the pin numbers of TMS and TDO changed places, because the chip can drive only two of the four wires; the second SWD program has one pin number changed ([every changed line and word](tools/chip/images_dap.txt)).
- {SIMTEXT} How far the clocks can go was looked for in the same simulation ([limits](simulation/limits_sim.txt)).
- The judge run again on this copy prints {'the same lines' if SAME else '**other lines**'} as in the run ([`rerun/`](rerun/judge.txt)).

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `check.txt`: {ok} of {len(tab)} files of its table are the ones that ran |
| `run/` | the run: for each row every command to ARM's code with its answer (`dap.log`), what OpenOCD printed (`openocd.txt`), what the FPGA board saw (`board.log`); the board's logs (`03_logs/`); the judge's lines |
{'| `first_attempt/` | the attempt that a tool ended |' + chr(10) if first else ''}{'| `development/` | what ran on the board before the registration: results and logs, and the SHA-256 of the files used |' + chr(10) if devs else ''}| `simulation/` | the same rows in the co-simulation, the search for the highest clock, the bench, and notes on what went wrong on the way |
| `tools/` | the partner's program (`g474/`), the bridge and the lists (`pc/`), the program beside the chip (`board/`), the chip's programs (`chip/`), the runner and the judge |
| `facts.json` | the numbers of the table |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/judge_dap.py tools/{PLAN} run`. The bit is not copied (`bitstream.sha256`).
""")
for d, ds, _ in os.walk(EV):
    if "__pycache__" in ds: shutil.rmtree(f"{d}/__pycache__")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# receipt, and one row of the table in evidence/README.md after the last board run against the STM32G474
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
SHORT = f"OpenOCD: {of([S['connections'][0] + T['connections'][0], S['connections'][1] + T['connections'][1]])} connections right. ARM's code: {S['transfers']:,} SWD transfers ({of(S['commands'])} commands right) and {T['scans']:,} JTAG scans ({of(T['commands'])} right); {of(F['controls'])} controls noticed"
WHY = "; ".join(f"{n}: {w}" for n, w in MISSED)
rec = {"run": NAME, "claims": ["C2", "C7"], "date": DATE, "proves": ("" if VERDICT == "PASS" else "Verdict FAIL. ") + "The chip (the submitted RTL as an FPGA emulation) as the target of a debugger over SWD and JTAG; the debugger is ARM's CMSIS-DAP firmware on an STM32G474 and OpenOCD on a PC, both unchanged: " + SHORT,
       "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": m},
       "result": {"summary": f"{VERDICT}: " + (re.search(r"^DAP_JUDGE .*$", J, re.M) or [f"DAP_JUDGE {SAID}"])[0] + (f" ({WHY[:600]})" if WHY else "")},
       "reproduce": f"tools/run_dap.sh with the registered files; python3 tools/judge_dap.py tools/{PLAN} run", "outside": [], "notes": f"The partner, not written by us: ARM CMSIS-DAP 2.1.2 (DAP.c, SW_DP.c, JTAG_DP.c, unchanged, in tools/g474/arm/) and {OCDV[0]} (xPack release 0.12.0-7, SHA-256 of the program {OCDS}, not copied).", "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))
row = f"| `{NAME}` | C2, C7 | The chip as the target of a debugger, over SWD and over JTAG. The debugger is ARM's CMSIS-DAP firmware on an STM32G474 with OpenOCD on a PC, both unchanged; rows, amounts and rules registered before the run | bit `c16c4d8b`, `src/` `8c316b21` | {VERDICT}. {SHORT} |"
L = [x for x in txt(f"{repo}/evidence/README.md").split("\n") if not x.startswith(f"| `{NAME}` |")]; at = [n for n, x in enumerate(L) if x.startswith("| `board_g474_")]
L.insert(at[-1] + 1, row); open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(L))
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > 1_000_000]
if BESIDE: print("NOTE: other runs beside this one, named in README.md but not copied:", ", ".join(BESIDE))
print("EVIDENCE_DONE", NAME, "files", len(fl), "bytes", sum(os.path.getsize(f"{EV}/{f}") for f in fl), "redacted", len(red), "verdict", VERDICT, "rerun_same", "yes" if SAME else "NO", "registration", f"{ok}/{len(tab)}", "missed", len(MISSED), "over 1 MB:", big or "none")

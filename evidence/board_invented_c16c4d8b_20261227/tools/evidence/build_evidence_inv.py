#!/usr/bin/env python3
# 지어낸 프로토콜 시험의 실행 폴더·개발 폴더·등록문으로 저장소의 증거 폴더, facts.json, receipt, evidence/README.md 의 표 한 줄을 만드는 도구 (build_evidence_selftune.py 의 꼴, 가림 목록은 그것과 같음)
"""usage: python3 -B build_evidence_inv.py <repository> <run folder> <folders of the development runs and of the recording, joined by commas, or -> [first=<run folder of a first attempt that a tool ended>] [kit=<folder of the harness; default: the one above this script>] [authors=<text on what the partner's authors opened; becomes authors.md>]
The verdict may be FAIL: the folder is made all the same, and README.md and facts.json name every row that did not pass. A run whose judge did not
speak to the end (the runner stopped before) is not evidence of a result: the tool stops with exit code 2 and writes nothing.
Beside this script lies first_runs.tsv: for each protocol, one line on the partner's first complete runs in the simulation (or why it was left out)."""
import ast, datetime, gzip, hashlib, io, json, os, re, shutil, subprocess, sys, tarfile
sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__))
a = [x for x in sys.argv[1:] if not re.match(r"(first|kit|authors)=", x)]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if re.match(r"(first|kit|authors)=", x))
if len(a) != 3:
    sys.exit(__doc__)
repo, run, devs = os.path.abspath(a[0]), os.path.abspath(a[1]), [os.path.abspath(x) for x in a[2].split(",") if x not in ("", "-")]
KIT = os.path.abspath(opt.get("kit", os.path.dirname(H))); PRE = "PREREG_inv_wires.md"; first = os.path.abspath(opt["first"]) if "first" in opt else ""
BIT = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read(); txt = lambda p: open(p, encoding="utf8", errors="replace").read()
need = [f"{run}/judge.txt", f"{run}/RESULT_lines.txt", f"{run}/run_main", f"{run}/05_scripts/judge_inv.py", f"{KIT}/{PRE}", f"{KIT}/{PRE}.ots", f"{KIT}/sim/runs/RUNS.txt", f"{H}/first_runs.tsv", BIT, *(f"{d}/05_scripts" for d in devs), *([opt["authors"]] if "authors" in opt else [])]
lost = [x for x in need if not os.path.exists(x)] or ([] if re.search(r"^INV_JUDGE (PASS|FAIL) ", txt(f"{run}/judge.txt"), re.M) else [f"{run}/judge.txt: the line INV_JUDGE"])
if lost:
    print("STOP: missing", lost, "- nothing was written"); sys.exit(2)
DAY = re.search(r"_(\d{8})_\d{4}$", run)[1]; NAME = "board_invented_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"; DATE = f"{DAY[:4]}-{DAY[4:6]}-{DAY[6:]}"
if os.path.realpath(opt.get("authors", "/")).startswith(os.path.realpath(EV) + "/"):
    print("STOP: authors= is a file of the older evidence folder, which is emptied first; copy it to another place - nothing was written"); sys.exit(2)
for f in os.listdir(EV) if os.path.exists(EV) else []:     # an older copy goes, but not picture/: the recording behind the picture in docs/board, put there by hand
    if f != "picture": (shutil.rmtree if os.path.isdir(f"{EV}/{f}") else os.remove)(f"{EV}/{f}")
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"), (re.compile(rb"<bench PC>"), b"<bench PC>"), (re.compile(rb"<second PC>"), b"<second PC>"), (re.compile(rb"<home>\b"), b"<home>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>")]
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


def folder(base, dst):                     # a run folder without its scripts; the logs that the judges read stay plain
    for f in ("RESULT_lines.txt", "judge.txt", "chip_guard.log"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    tree(f"{base}/03_logs", f"{dst}/03_logs"); tree(f"{base}/04_capture_data", f"{dst}/04_capture_data"); tree(f"{base}/run_main", f"{dst}/run_main", 4_000_000)


def before(base):                          # a development run or the recording: its results plain, the logs of its rows in one archive, and the sums of the files that it used
    dst = "development/" + os.path.basename(base); out = io.BytesIO()
    for f in ("RESULT_lines.txt", "judge.txt", "chip_guard.log", "05_scripts/" + plan_of(base)):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{os.path.basename(f)}")
    for part in ("03_logs", "04_capture_data"):
        for f in sorted(os.listdir(f"{base}/{part}")):
            if f.startswith("g474_"): orig.append(f"{sha(rd(f'{base}/{part}/{f}'))}  ./{dst}/{part}/{f}   (the debugger's side of a row: not copied)")
            elif part == "04_capture_data" and not ("_ila_" in base and f.endswith(".csv")): orig.append(f"{sha(rd(f'{base}/{part}/{f}'))}  ./{dst}/{part}/{f}   (not copied)")
            else: put(f"{base}/{part}/{f}", f"{dst}/{part}/{f}")
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for d, _, fs in sorted(os.walk(base + "/run_main")):
            for f in sorted(fs):
                rel = os.path.relpath(os.path.join(d, f), base); c = clean(os.path.join(d, f), f"{dst}/{rel}", "   (in run_main.tar.gz)"); i = tarfile.TarInfo(rel); i.size = len(c); tar.addfile(i, io.BytesIO(c))
    open(f"{EV}/{dst}/run_main.tar.gz", "wb").write(gzip.compress(out.getvalue(), 9, mtime=0))
    open(f"{EV}/{dst}/files_used.sha256", "w").write("".join(f"{sha(rd(os.path.join(d, f)))}  {os.path.relpath(os.path.join(d, f), base + '/05_scripts')}\n" for d, _, fs in sorted(os.walk(base + "/05_scripts")) for f in sorted(fs)))


def plan_of(base):
    p = [f for f in os.listdir(base + "/05_scripts") if re.fullmatch(r"plan_\w+\.tsv", f)]
    assert len(p) == 1, f"not one plan in {base}/05_scripts: {p}"
    return p[0]


PLAN = plan_of(run); rows = [l.split("\t") for l in txt(f"{run}/05_scripts/{PLAN}").split("\n") if l.strip() and l[0] != "#"]; IDS = list(dict.fromkeys(r[1] for r in rows))
OLD = f"superseded/{PRE}"; REPLACED = os.path.exists(f"{KIT}/{OLD}")
for f in (PRE, PRE + ".ots", *((OLD, OLD + ".ots") if REPLACED else ())): put(f"{KIT}/{f}", "registration/" + f)
folder(run, "run")
if first: folder(first, "first_attempt")
if "authors" in opt: put(opt["authors"], "authors.md")
BESIDE = [d for d in sorted(os.listdir(os.path.dirname(run))) if re.fullmatch(r"inv_wires_c16c4d8b_\d{8}_\d{4}", d) and d not in (os.path.basename(run), os.path.basename(first))]
tree(run + "/05_scripts", "tools")
if os.path.exists(EV + "/tools/board/build/pump.gz"):      # a static ARM program with the C library in it: only its hash; tools/board/build.sh makes it from pump.c
    os.remove(EV + "/tools/board/build/pump.gz"); open(EV + "/tools/board/build/pump.sha256", "w").write(sha(rd(run + "/05_scripts/board/build/pump")) + "  pump\n")
for f in ("make_prereg.py", "dev_notes.py", "INTERFACE.md"): put(f"{KIT}/{f}", "tools/" + f)
for f in ("build_evidence_inv.py", "first_runs.tsv"): put(f"{H}/{f}", "tools/evidence/" + f)
tree(f"{KIT}/chip/fd_proof", "tools/chip/fd_proof")
bit = rd(BIT); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b")
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")

# simulation: the list of its runs, the bench, and the logs of some runs. Since 09:28 on 27 December it runs the partner's image itself (iwsim.out then says how the FPGA sees a rise); before, the
# partner's source was compiled for the PC and only the calls of wires.h took time. Copied: for each protocol and each kind the longest run of both, the list of each control, and each list that also ran on the board.
images = json.load(open(f"{KIT}/chip/images_inv.json")); put(f"{KIT}/sim/runs/RUNS.txt", "simulation/RUNS.txt"); SIMS = f"{KIT}/sim/runs"
for f in ("README.md", "build.sh", "iwsim.cpp", "arm.h", "arm2cpp.py", "run.sh", "run_rise.sh", "build_lm.sh", "run_lm.sh"): put(f"{KIT}/sim/{f}", "simulation/bench/" + f)
for f in ("rise.txt", "long_holds.tsv", "fd_exchange_33.txt", "w1_stop_bit.txt", "computer_pace.txt", "named_runs.tsv"):
    if os.path.exists(f"{KIT}/sim/{f}"): put(f"{KIT}/sim/{f}", "simulation/" + f)
TRIO = lambda i: {f"inv_{i}.c": f"g474/inv_{i}.c", f"lists_{i}.py": f"lists/{i}.py", f"judge_{i}.py": f"judge/{i}.py"}; BIN = lambda base, i: f"{base}/05_scripts/g474/build/inv_{i}_flash.bin"
sims = [dict(zip(("id", "kind", "seed", "n", "bug", "judge", "folder"), l.split()[2:8] + [l.split()[11]])) for l in txt(SIMS + "/RUNS.txt").split("\n") if len(l.split()) >= 12 and l.split()[9] != "late=?"]     # late=?: stopped before its end
sims = [s for s in sims if s["id"] in IDS and os.path.exists(f"{SIMS}/{s['folder']}/iwsim.out") and s["judge"] != "judge=none"]
for s in sims:
    q = f"{SIMS}/{s['folder']}/"; s["rise"] = (re.findall(r"rise (.*?) ns", txt(q + "iwsim.out")[:300]) + ["100"])[0]; s["seen"] = (re.findall(r"for the FPGA (.*?) ns", txt(q + "iwsim.out")[:300]) + [""])[0]
    s["image"] = txt(q + "image.txt").split()[0] if os.path.exists(q + "image.txt") else ""       # SHA-256 of the partner's image that was simulated; without it the source was compiled for the PC
    s["other"] = [b for a, b in TRIO(s["id"]).items() if not os.path.exists(q + a) or rd(q + a) != rd(f"{run}/05_scripts/{b}")]
    if s["image"] and s["image"] != sha(rd(BIN(run, s["id"]))): s["other"].append(f"g474/build/inv_{s['id']}_flash.bin")
    s["right"] = (re.findall(r" right=(\d+)", txt(q + "judge.txt")) + ["-"])[0]
LISTS = {(r[1], r[3], r[4], r[5]) for r in rows}; listed = lambda s: (s["id"], s["kind"], s["seed"], s["n"])
best = lambda v: sorted(v, key=lambda s: (not s["other"], listed(s) in LISTS, int(s["n"])))[-1:]    # the last one of: registered files, a list of this run, most exchanges
picked, twins = {}, []
number = lambda i, key: "-" if key == i else str(sorted(k for k in images if k.startswith(i + "_")).index(key) + 1)
for i in IDS:
    for kind in ("good", "faults"):
        for real in (True, False): picked[f"{i}_{kind}, " + ("the partner's image" if real else "the partner's source compiled for the PC")] = best([s for s in sims if (s["id"], s["kind"], s["bug"]) == (i, kind, "-") and bool(s["image"]) == real])
    for r in rows:
        if r[0].startswith("ctl_") and r[1] == i:
            v = [s for s in sims if (s["id"], s["kind"], s["seed"], s["n"], s["bug"]) == (i, r[3], r[4], r[5], number(i, r[2]))]; picked[r[0]] = best([s for s in v if s["image"]]) or best(v)
for base in (*devs, run):
    for r in [l.split("\t") for l in txt(f"{base}/05_scripts/{plan_of(base)}").split("\n") if l.strip() and l[0] != "#"]:
        got = re.search(rf"^ROW {r[0]} \w+ INV .*? right=(\d+)", txt(base + "/judge.txt"), re.M)
        for s in {s["seen"]: s for s in sims if s["image"] and s["rise"] == "108,160" and (s["id"], s["kind"], s["seed"], s["n"], s["bug"]) == (r[1], r[3], r[4], r[5], number(r[1], r[2])) and s["image"] == sha(rd(BIN(base, r[1])))}.values():
            twins.append((os.path.basename(base), r[0], r[5], got[1] if got else "-", s["right"], s["seen"], s["folder"])); picked[f"{r[0]} of {os.path.basename(base)}\0{s['seen']}"] = [s]
for l in txt(f"{KIT}/sim/named_runs.tsv").split("\n"):                  # the runs behind single numbers of the registration
    if l and l[0] != "#" and l.split("_")[0] in IDS: picked[l.split("\t")[1]] = [s for s in sims if s["folder"] == l.split("\t")[0]]
NOSIM = [k for k, v in picked.items() if not v]; why = {}
for k, v in picked.items():
    if v: why.setdefault(v[-1]["folder"], (v[-1], []))[1].append(k)
for d, (s, _) in why.items():             # the lists are not copied: lists/<id>.py makes them again from the seed
    for f in ("iwsim.out", "judge.txt", "partner.log", "computer.log", *(a for a, b in TRIO(s["id"]).items() if b in s["other"])): put(f"{SIMS}/{d}/{f}", f"simulation/runs/{d}/{f}", 20_000)
os.makedirs(EV + "/simulation", exist_ok=True); open(EV + "/simulation/runs.tsv", "w").write("folder in runs/\tid\tkind\tseed\texchanges\tnumber of the planted mistake\tright\tjudge\twhat ran\trise of W0,W1 in ns\tas the FPGA sees it\tfiles that differ from the registered ones\tcopied as\n" + "".join(
    "\t".join([d, s["id"], s["kind"], s["seed"], s["n"], s["bug"], s["right"], s["judge"][6:], "the partner's image" if s["image"] else "the source, compiled for the PC", s["rise"], s["seen"] or "the same", " ".join(s["other"]) or "none", "; ".join(x.split("\0")[0] for x in w)]) + "\n" for d, (s, w) in sorted(why.items())))
open(EV + "/simulation/board_against_simulation.tsv", "w").write("run on the board\trow\texchanges\tright on the board\tright in the simulation\trise of W0,W1 in ns as the FPGA sees it in the simulation\tfolder in runs/\n" + "".join("\t".join(t) + "\n" for t in twins))

# the judge once more, on this copy
judge = lambda plan, where: subprocess.run([sys.executable, "-B", EV + "/tools/judge_inv.py", plan, where], stdout=subprocess.PIPE, universal_newlines=True).stdout
os.makedirs(EV + "/rerun"); J = judge(f"{EV}/tools/{PLAN}", EV + "/run"); open(EV + "/rerun/judge.txt", "w").write(J); SAME = J == txt(run + "/judge.txt")
open(EV + "/rerun/same.txt", "w").write(("yes: the judges run again on this copy print the same lines as run/judge.txt" if SAME else "NO: the judges run again on this copy print other lines than run/judge.txt") + "\n")
for d in devs: before(d)

# registration: its table of files against the files that ran
pre = txt(f"{KIT}/{PRE}"); tab, out, ok = re.findall(r"^\| (\S+) \| `([0-9a-f]{64})` \|$", pre, re.M), [], 0
for n, h in tab:
    q = f"{run}/05_scripts/{n}"; got = sha(bit) if n.endswith(".bit") else sha(rd(q)) if os.path.exists(q) else ""
    ok += got == h; out.append(f"{'OK ' if got == h else 'BAD'} {h}  {n}")
open(EV + "/registration/check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran\n" + "\n".join(out) + "\n")

# what the judges said: every number below comes from these lines
WHAT = ast.literal_eval(re.search(r"^WHAT = (\{.*?\n?.*?\})\nsha", txt(f"{KIT}/make_prereg.py"), re.M | re.S)[1])
TITLE = {i: re.sub(r" \(inv_\w+\)$", "", WHAT[i][0]) for i in WHAT}; both = lambda i: TITLE[i] if TITLE[i].startswith("inv_") else f"{TITLE[i]} (`inv_{i}`)"
FIRST = dict(l.split("\t", 1) for l in txt(H + "/first_runs.tsv").split("\n") if l.strip() and l[0] != "#")
R, last = {}, None
for l in J.split("\n"):
    if l.startswith("ROW "): _, last, v, inv = l.split(" ", 3); R[last] = {"ok": v == "PASS", "inv": inv, "f": dict(x.split("=", 1) for x in inv.split() if "=" in x), "more": []}
    elif l.startswith("  ") and last: R[last]["more"].append(l.strip())
    else: last = None
num = lambda f, k: int(f[k]) if re.fullmatch(r"\d+", f.get(k, "")) else 0
two = lambda f, k: [int(x) for x in f[k].split("/")] if re.fullmatch(r"\d+/\d+", f.get(k, "")) else [0, 0]
P = {}
for i, v, rest in re.findall(r"^PROTOCOL (\w+) (PASS|FAIL) (.*)$", J, re.M):
    f = dict(x.split("=", 1) for x in rest.split()); mine = [r for r in rows if r[1] == i and not r[0].startswith("ctl_")]
    add = lambda ps: [sum(p[0] for p in ps), sum(p[1] for p in ps)]
    P[i] = {"title": TITLE[i], "wires": int(WHAT[i][1]), "exchanges": add([two(f, "good"), two(f, "faults")]), "good": two(f, "good"), "faults": add([two(R[r[0]]["f"], "faulty") for r in mine if r[3] == "faults"]), "controls": two(f, "controls"), "times": num(f, "times"),
            "outside": num(f, "outside"), "words": sum(len(images[i][c]["words"]) for c in ("core0", "core1") if images[i].get(c)), "first": FIRST.get(i, "")}
    P[i]["ok"], P[i]["mixed"] = v == "PASS", two(f, "faults")
REV = bool(re.search(r"^RTL_REV 0x10$", txt(run + "/RESULT_lines.txt"), re.M)); SAID = re.search(r"^INV_JUDGE (\w+)", J, re.M); SAID = SAID[1] if SAID else "nothing"
MISSED = [(n, (r["more"] or ["the judge says FAIL"])[0]) for n, r in R.items() if not r["ok"]] + ([("circuit", "the circuit did not report version 0x10")] if not REV else []) + ([("copy", "the judges run again on the copy print other lines")] if not SAME else [])
LEFT = [i for i in WHAT if i not in P]
VERDICT = "PASS" if SAID == "PASS" and REV and SAME else "FAIL"
open(EV + "/facts.json", "w", encoding="utf8").write(json.dumps({"name": NAME, "verdict": VERDICT, "date": DATE, "protocols": {i: {k: x for k, x in p.items() if k not in ("ok", "mixed")} for i, p in P.items()},
                                                                "missed": [f"{n}: {w}" for n, w in MISSED + [(i, "not in the plan") for i in LEFT]]}, indent=1, ensure_ascii=False) + "\n")

# how long Linux held the computer's program in this run: the largest number of all rows
held = [(int(u), r[0]) for r in rows if os.path.exists(f"{run}/run_main/{r[0]}/board.txt") for u in re.findall(r"longest_pause_us=(\d+)", txt(f"{run}/run_main/{r[0]}/board.txt"))]
rt = [int(x) for r in rows if os.path.exists(f"{run}/run_main/{r[0]}/board.txt") for x in re.findall(r" real_time=(\d)", txt(f"{run}/run_main/{r[0]}/board.txt"))]
HELD = f" In this run the longest time between two of its looks at the chip was {max(held)[0] / 1000:.2f} ms (row `{max(held)[1]}`, `longest_pause_us` in `board.txt`); the lists are made for up to 18 ms. It had real-time priority in {sum(rt)} of {len(rt)} rows." if held else ""

# the text
tot = lambda k: [sum(p[k][0] for p in P.values()), sum(p[k][1] for p in P.values())]; of = lambda x: f"{x[0]:,} of {x[1]:,}"; enum = lambda x: ", ".join(x[:-1]) + " and " + x[-1] if len(x) > 1 else "".join(x)
GOOD, FAULTS, MIXED, CTL, TIMES, OUT = tot("good"), tot("faults"), tot("mixed"), tot("controls"), sum(p["times"] for p in P.values()), sum(p["outside"] for p in P.values())
WORD = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six", 7: "Seven", 8: "Eight"}; good_ids = [i for i in P if P[i]["ok"]]
COUNTED = f"{of(GOOD)} exchanges without a fault came out right, {of(FAULTS)} faults of the partner or the computer were handled as the texts say, and {'none' if not OUT else f'{OUT:,}'} of {TIMES:,} times of the chip {'was' if OUT < 2 else 'were'} outside its limits"
low = lambda n: WORD.get(n, str(n)).lower(); bad_ids = [i for i in P if not P[i]["ok"]]; ALL = [GOOD[0] + MIXED[0], GOOD[1] + MIXED[1]]; ELSE = [w for n, w in MISSED if n in ("circuit", "copy")]
HEAD = (f"All {low(len(P))} protocols passed." if not bad_ids else f"{WORD[len(good_ids)]} of the {low(len(P))} protocols passed, and {enum([both(i) for i in bad_ids])} did not." if good_ids else f"None of the {low(len(P))} protocols passed.")
HEAD += "" if VERDICT == "PASS" else f" The registered test as a whole failed{': ' + '; '.join(ELSE) if ELSE else ''}."
COUNT = (f"{of(ALL)} exchanges came out right. {TIMES:,} times of the chip were checked, and {'none was outside its limits' if not OUT else 'one was outside its limits' if OUT == 1 else f'{OUT:,} were outside their limits'}. "
         f"The judges noticed {of(CTL)} planted mistakes.{' What went wrong is listed below.' if MISSED else ''}")
TABLE = "\n".join(f"| {both(i)} | {p['wires']} | {WHAT[i][2]} | {p['words']} | {of(p['good'])} | {of(p['faults'])} | {of(p['mixed'])} | {p['times']:,} | {p['outside']:,} | {of(p['controls'])} | {'passed' if p['ok'] else '**failed**'} |" for i, p in P.items())
WRONG = {"w1_bug_65": "lets a payload of 65 bytes pass when the last one is written as a single byte", "w1_bug_gap": "gives up 351 us after the last start edge, not 402", "w1_bug_start": "clears the wrong flag, so the wire counts as free for ever",
         "w2_check_in_load": "writes the check of an answer without data into the bytes of the next answer", "w2_late_sample": "looks at the bits of the header too late, at 720 to 760 ns of 800", "w2_zero_at_end": "counts the time from the end of the last exchange, not from its start",
         "cd_bug2_free_44us": "takes 44 us of a high data wire for a free line", "cd_bug3_len_64": "refuses an answer with 64 bytes, which is allowed", "od_bug_65_bytes": "lets a payload of 65 bytes pass", "od_bug_check_ff": "sends FF where the check is 00",
         "od_bug_late_abort": "gives up a held bit after 125 us, not after 110", "cb_bug1_answer_stays": "keeps an answer that was sent, and sends it again", "cb_bug3_one_byte_more": "lets a request of 65 bytes pass", "dp_gap_core1": "takes 29 us with both wires low for the gap that needs 35",
         "dp_store": "does not empty the store after an answer was sent", "ds_bug_gap": "waits 4.4 us without a change before it says that the answer has ended", "ds_bug_len": "takes a length of 65 as allowed", "ds_bug_return": "leaves its strobe high after a request that ends high",
         "fd_bug_65th_clock": "pulls its data wire low at the 65th clock and does not let it go", "fd_bug_drop_early": "throws an answer away after 999 us, 1 us too early"}
USED = [r[2] for r in rows if r[0].startswith("ctl_")]; MADE = [k for k in images if k.split("_")[0] in IDS and "_" in k]
UNUSED = "" if len(USED) >= len(MADE) else f" {len(USED)} of the {len(MADE)} planted mistakes for these protocols were used. The [registration](registration/{PRE}) names the others and says why they were not."
STEP = "After a wrong exchange the computer's script can be one step ahead of the chip, and the exchanges behind it then count as wrong too. So the number of wrong exchanges is not the number of mistakes."
CONTROLS = "\n".join(f"| `{r[2]}` | {WRONG.get(r[2], 'see `heldout/invented/`')} | {'noticed' if R[r[0]]['ok'] else '**not noticed**' if R[r[0]]['f'] else '**no result**'} |" for r in rows if r[0].startswith("ctl_"))
FAILS = "" if not MISSED else "## Rows that did not pass\n\n" + "".join(f"- `{n}`: {w}\n" for n, w in MISSED) + "\nThe lines of the judges are in [run/judge.txt](run/judge.txt). " + STEP + "\n\n"
LEFTOUT = "" if not LEFT else " Not in the plan: " + enum([both(i) for i in LEFT]) + "."
rise = [re.search(r"RISE (W\d) last_low=(\w+) first_high=(\w+) n=(\d+)", l) for l in txt(run + "/RESULT_lines.txt").split("\n") if l.startswith("RISE W")]
RISE = "" if not rise else "\n- The microcontroller's pins on the two wires with a resistor had their internal pull-ups on. Before the first row each of these wires was let go 2,000 times: " + "; ".join(f"{x[1]} was read low up to {x[2]} ns after that and high from {x[3]} ns on" for x in rise) + ". These numbers have no verdict." + (" The same program timed the partner's own calls (the lines `SPEED`). The numbers after `simulation=` in these lines are old ones; what the present simulation gives is in [simulation/rise.txt](simulation/rise.txt)." if os.path.exists(f"{KIT}/sim/rise.txt") else "")
def earlier(base, n):
    t = txt(base + "/judge.txt"); j = re.search(r"^INV_JUDGE \w+ rows=(\d+) controls=\d+ pass=(\d+)", t, re.M); p = re.findall(r"^PROTOCOL (\w+) \w+ good=(\d+)/(\d+) faults=(\d+)/(\d+) \S+ times=(\d+) outside=(\d+)", t, re.M)
    b = os.path.basename(base); ila = "_ila_" in b; many = lambda k: "/".join(dict.fromkeys(x[k] for x in p))
    right = ", ".join(f"{i} {g}" + ("" if ila else f" and {x}") for i, g, _, x, _, _, _ in p) + f"; of {many(2)}" + ("" if ila else f" and {many(4)}")
    return f"| `{b}` | {b[-4:-2]}:{b[-2:]} | {'recording' if ila else f'development run {n}'} | {j[2]} of {j[1]} | {right} | {sum(int(x[5]) for x in p):,} | {sum(int(x[6]) for x in p):,} |"
order = sorted(devs, key=lambda d: d[-13:]); plain = [d for d in order if "_ila_" not in d]
BEFORE = "" if not devs else f"""## What ran on the board before

These runs came before the registration, and no number of theirs is used for a claim. The recording was made for pictures of the signals inside the FPGA. It had the files of the first run and is no test. The third run had only the three protocols that had still failed.

| Folder in `development/` | Began | What | Rows as they must be | Right exchanges: list without faults and list with faults | Times of the chip checked | Outside |
|---|---|---|---|---|---|---|
{chr(10).join(earlier(d, plain.index(d) + 1 if d in plain else 0) for d in order)}

As far as the causes are known, the partner's program was late in the first two runs, and not the chip. Its code ran from slow memory, and the calls for the wires took longer than the author of the bench had counted. Linux also held the program that plays the computer for up to 15.1 ms. After these runs four things were changed:

- The partner's code runs from fast memory. In `inv_od`, `inv_ds` and `inv_fd` it is compiled without calls for the wires. `inv_od` also notes the rise of its clock wire more exactly, and the clock of `inv_fd` follows fixed times.
- The program that plays the computer gets real-time priority.
- The lists of `inv_w2`, `inv_dp` and `inv_cb` wait longer.
- A control may have errors in the computer's script, because a chip with a planted mistake may refuse a command.

The texts, the chip's programs and the eight judges with their limits stayed as they were. The [registration](registration/{PRE}) tells all of this in full, under "What was measured before".

"""
sums = lambda p: dict(re.findall(r"^\| (\S+) \| `([0-9a-f]{64})` \|$", txt(p), re.M)); clock = lambda p: datetime.datetime.fromtimestamp(os.stat(p).st_mtime).strftime("%H:%M:%S")
FIRSTTEXT = ""
if REPLACED:
    x, y = sums(f"{KIT}/{OLD}"), sums(f"{KIT}/{PRE}"); changed = [n for n in dict.fromkeys([*y, *x]) if x.get(n) != y.get(n)]
    FIRSTTEXT = (f"\n- A [first text](registration/{OLD}) was stamped at {clock(f'{KIT}/{OLD}.ots')} and replaced before the run, because three notes of the authors still named old waits and one sentence was wrong. Of the {len(y)} files in its table, {len(changed)} differ from the final one: {enum([f'`{n}`' for n in changed])}."
                 + (" The rows, the rules, the programs, the lists and the judges are the same." if all(n.startswith("notes/") for n in changed) else ""))
pairs = [t for t in twins if t[5] == "50,75" and "-" not in t[3:5]]; ours = [t for t in pairs if t[0] == os.path.basename(run)]; theirs = [t for t in pairs if t not in ours]
CLOSE = {"ctl_w1_bug_start": "With this mistake the chip starts as soon as it has its command and does not wait until the wire has been free for 1,500 us. The simulated computer is a little faster than the real one, so in exchange 1 the chip starts after 1,498 us there, which is too early, and after 1,658 us on the board, which is allowed. All later exchanges are wrong in both.",
         "ctl_w2_zero_at_end": "In this control the chip's time stamps are wrong, and four exchanges lie so close to the judge's limit that one count of 100 us decides. The board itself gave 70 in the second development run, with the same list.",
         "ctl_dp_gap_core1": "The chip gave the same 1,899 reports in both, but six of them at another place in the order, because the simulated computer does not keep the pace of the real one ([three paces compared](simulation/computer_pace.txt)). After an exchange that the planted mistake spoils, the judge depends on this order."}
two_numbers = lambda t: f"{t[3]} on the board, {t[4]} in the simulation" + "".join(f", {o[4]} there if the FPGA sees W0 rise after {o[5].split(',')[0]} ns and not after 50" for o in twins if o[:2] == t[:2] and o[5] != t[5])
same = lambda v: "all of them" if all(t[3] == t[4] for t in v) else f"{sum(t[3] == t[4] for t in v)} of them"
D = [t for t in ours if t[3] != t[4]]; NOTICED = all(t[1].startswith("ctl_") and int(t[3]) < int(t[2]) and int(t[4]) < int(t[2]) for t in D)
TWINS = "" if not ours else f"\n- {'All' if len(ours) == len(rows) else f'{len(ours)} of the'} {len(rows)} lists of this run also ran in the simulation, with the same image of the partner. In {same(ours)} the number of right exchanges is the same ([table](simulation/board_against_simulation.tsv))." + (
    "" if not D else f" {WORD.get(len(D), str(len(D)))} {'is' if len(D) == 1 else 'are'} different" + ((", a control" if len(D) == 1 else ", both controls" if len(D) == 2 else ", all of them controls") + "; the planted mistake was noticed in both places" if NOTICED else "") + ":" + "".join(f"\n  - `{t[1]}`: {two_numbers(t)}. {CLOSE.get(t[1], '')}".rstrip() for t in D))
Q = [f"`{t[1]}` of `{t[0]}` ({two_numbers(t)})" for t in theirs if t[3] != t[4]]
TWINS += "" if not theirs else f"\n- {len(theirs)} lists of the development runs ran in the simulation too, each with the image that the board had. In {same(theirs)} the number is the same{'; it differs in ' + enum(Q) if Q else ''}."
# lists that ran only in the simulation, with the registered files and the partner's image
MORE = list({listed(s): s for s in sims if s["image"] and not s["other"] and s["bug"] == "-" and s["seen"] == "50,75" and s["folder"] not in {t[6] for t in twins}}.values())
SUM = [sum(int(s["right"]) for s in MORE), sum(int(s["n"]) for s in MORE)]; WHERE = [s for s in MORE if s["right"] != s["n"]]
REST = "" if "cb" in {s["id"] for s in MORE} else " None ran for `inv_cb`: one list of that protocol takes 30 to 50 minutes of computing."
LATER = "" if not MORE else f"""## More lists in the simulation

{len(MORE)} more lists ran only in the simulation, with the registered files. {of(SUM)} exchanges came out right{'' if not WHERE else '; the judge marked ' + enum([f"{int(s['n']) - int(s['right'])} of {s['n']} wrong in `{s['id']}_{s['kind']}` with seed {s['seed']}" for s in WHERE])}.{REST}

""" + ("" if ("w1", "faults", "e201", "200") not in {listed(s) for s in WHERE} else """**A mistake in the partner's program of inv_w1, found after the registered run.** It is behind the wrong exchange in the list with seed e201; the chip was right. In this kind of exchange the partner sends the chip's own header, but with a low stop bit. At the stop bit only the partner pulls the wire, because the chip rightly sends a 1. The partner's program still waits there for the chip to pull. When that does not happen, it writes down that the chip was late. [The recorded wires](simulation/w1_stop_bit.txt) show who pulled at which bit.

This can only mark a right chip as wrong. The registered list with faults has one exchange of this kind, and so has the list of the three controls. Both headers end in 0, so the wire does not fall at the stop bit, and nothing was counted wrongly. By calculation, 7 to 10 of 100 such lists would meet the mistake. The program is a registered file and was not changed.

""")
stamp = datetime.datetime.fromtimestamp(os.stat(f"{KIT}/{PRE}.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d"); t = [datetime.datetime.fromtimestamp(os.stat(f"{run}/{f}").st_mtime).strftime("%H:%M") for f in ("03_logs/load.txt", "judge.txt")]
open(EV + "/README.md", "w", encoding="utf8").write(f"""# {NAME}

**{HEAD}** {COUNT} The chip was the submitted design in an FPGA, not silicon.

**The question.** A public random number put together twelve protocols that did not exist when the circuit was fixed. One author wrote each text, another one wrote the chip's program from the text alone, and all of that ran only in simulation. Do these programs also work over wires, against a partner whose program a third author wrote from the same text?

**What counts.** A protocol passes only if every exchange is right, no checked time is outside its limits, and each planted mistake is noticed. The rows, their amounts and these rules were [registered](registration/{PRE}) before the run. The common judge says `INV_JUDGE {SAID}`; the verdict of the run is **{VERDICT}**.{LEFTOUT}

## What was counted

The partner is an STM32G474 microcontroller. It sent, received and timed every exchange, and wrote down what it saw.

| Protocol | Wires | What it is | Words of the chip's program | Exchanges without a fault, right | Faults handled | Exchanges right in the list with faults | Times of the chip checked | Outside | Controls noticed | Result |
|---|---|---|---|---|---|---|---|---|---|---|
{TABLE}

A fault is a mistake of the partner or of the computer for which the text says how the chip must react. In the lists with faults {FAULTS[1]:,} of the {MIXED[1]:,} exchanges have one. A time is checked when the text limits it and the microcontroller can see it.

Four of the twelve protocols need five wires or more, or three that the chip drives. This bench has four, and the chip can drive two of them.

## The controls

In a control the chip runs a copy of its program with one planted mistake.{UNUSED}

| Planted mistake | What the program does wrong | The judge |
|---|---|---|
{CONTROLS}

The judges' own lines are in [run/judge.txt](run/judge.txt). {STEP}

{FAILS}{BEFORE}## The first runs in the simulation

Before the board, each partner's program ran with the chip's RTL in a co-simulation. This is what the first complete runs showed:

{chr(10).join(f"- {both(i)}: {p['first'] or 'not written down'}" for i, p in P.items())}

{LATER}## What this run does not show

- An FPGA is not the chip. The microcontroller and the wires are one example each, with 3.3 V levels, at one room temperature.
- Two authors can misread the same sentence in the same way. Then the chip and the partner agree, and the text is still not followed.
- The partner sees a change on a wire up to 0.1 us after it happened. A time of the chip that is wrong by less than that is not noticed. The program on the FPGA board that plays the computer can be held for a moment now and then, and the wires do not show that.{HELD} So a single late report, or a single start that waited for that program, is only counted; in inv_w1, inv_cd, inv_od, inv_ds and inv_fd many late ones are a mistake of the chip, and in the other three they are not judged.
- The lists hold only mistakes that this partner and this computer can make.

## How it was done

- The rows, their amounts and the rules were fixed in the [registration](registration/{PRE}) before the run. Its time stamp was made at {stamp}; the bit was loaded at {t[0]} and the judge spoke at {t[1]} (KST). {f"Not the only run (not copied here: {enum([f'`{d}`' for d in BESIDE])})" if BESIDE else 'Run once'}{', after a first attempt that a tool ended (`first_attempt/`)' if first else ''}.{FIRSTTEXT}
- The three authors of the partner's programs, lists and judges had the texts, the examples and [a description of the wires and tools](tools/INTERFACE.md) (here in its last version), and not the chip's programs, their notes or their tests{' ([what they opened](authors.md), read from the records of their sessions)' if 'authors' in opt else ''}. The author of the bench has the chip's programs at hand. After the first runs on the board this author changed the waits in the lists of `inv_w2`, `inv_dp` and `inv_cb`, and in the partner's programs of `inv_od` and `inv_ds` only how the calls are compiled and when `inv_od` notes one rise. All authors are AI agents, each in a session of its own. What they found unclear in the texts is in [their notes](tools/notes/).
- The seeds of the right and the faulty rows come from a hash ([`make_plans.py`](tools/make_plans.py)), so nobody picked them. Each control has a fixed list with which the judge had noticed the mistake in the simulation.
- The chip's programs are the judged ones, unchanged{', except that in `inv_fd` the numbers of two pins differ ([proof](tools/chip/fd_proof/))' if 'fd' in P else ''}. The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz.{RISE}{TWINS}
- The judges run again on this copy print {'the same lines' if SAME else '**other lines**'} as in the run ([`rerun/`](rerun/judge.txt)).

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `check.txt`: {ok} of {len(tab)} files of its table are the ones that ran |
| `run/` | the run: for each row the lists, what the partner and the computer wrote (`run_main/`), the board's logs (`03_logs/`), the judges' lines |
{'| `first_attempt/` | the attempt that a tool ended |' + chr(10) if first else ''}{'| `development/` | what ran on the board before the registration: results and logs, and the SHA-256 of the files used |' + chr(10) if devs else ''}| `simulation/` | the co-simulation: the list of its runs, trials included (`RUNS.txt`), the logs of some of them and what they are for (`runs.tsv`), and the bench |
| `tools/` | the partner's programs (`g474/`), the lists, the judges, the program beside the chip (`board/`), the runner, the chip's programs (`chip/`) |
{'| `authors.md` | what the authors of the partner opened, read from the records of their sessions |' + chr(10) if 'authors' in opt else ''}{'| `picture/` | one exchange from the recording of 08:44, shown in [the page on the board runs](../../docs/board/README.md), and the program that reads it |' + chr(10) if os.path.exists(EV + '/picture') else ''}| `facts.json` | the numbers of the table |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/judge_inv.py tools/{PLAN} run`. The bit is not copied (`bitstream.sha256`), nor is the compiled program beside the chip (`tools/board/build/pump.sha256`; `tools/board/build.sh` makes it from `pump.c`).
""")
for d, ds, _ in os.walk(EV):
    if "__pycache__" in ds: shutil.rmtree(f"{d}/__pycache__")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# receipt, and one row of the table in evidence/README.md after the last board run against the STM32G474
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
SHORT = f"{len(good_ids)} of {len(P)} protocols passed ({', '.join('inv_' + i for i in good_ids) or 'none'}): {COUNTED}; {of(CTL)} controls noticed"
WHY = "; ".join(f"{n}: {w}" for n, w in MISSED)
rec = {"run": NAME, "claims": ["C3", "C7"], "date": DATE, "proves": ("" if VERDICT == "PASS" else "Verdict FAIL. ") + "Programs of the chip (the submitted RTL as an FPGA emulation) for protocols that did not exist when the RTL was fixed, over wires against an STM32G474 whose programs other authors wrote from the same texts: " + SHORT,
       "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": m},
       "result": {"summary": f"{VERDICT}: " + (re.search(r"^INV_JUDGE .*$", J, re.M) or [f"INV_JUDGE {SAID}"])[0] + (f" ({WHY[:600]})" if WHY else "")},
       "reproduce": f"tools/run_inv.sh with the registered files; python3 tools/judge_inv.py tools/{PLAN} run", "outside": [], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))
line = (f"| `{NAME}` | C3, C7 | Protocols that did not exist when the circuit was fixed, over wires against an STM32G474 whose programs other authors wrote from the same texts, without seeing the chip's programs; rows, amounts and rules registered before the run | bit `c16c4d8b`, `src/` `8c316b21` | {VERDICT}. {SHORT} |")
L = [x for x in txt(f"{repo}/evidence/README.md").split("\n") if not x.startswith(f"| `{NAME}` |")]; at = [n for n, x in enumerate(L) if x.startswith("| `board_g474_")]
L.insert(at[-1] + 1, line); open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(L))
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > 1_000_000]
if BESIDE: print("NOTE: other runs beside this one, named in README.md but not copied:", ", ".join(BESIDE))
if NOSIM: print("NOTE: no kept simulation run for", ", ".join(NOSIM))
print("EVIDENCE_DONE", NAME, "files", len(fl), "bytes", sum(os.path.getsize(f"{EV}/{f}") for f in fl), "redacted", len(red), "verdict", VERDICT, "rerun_same", "yes" if SAME else "NO", "registration", f"{ok}/{len(tab)}", "missed", len(MISSED), "over 1 MB:", big or "none")

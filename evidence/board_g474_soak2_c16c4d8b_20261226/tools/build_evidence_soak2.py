#!/usr/bin/env python3
# 두 번째 8시간 바깥 장치 시험(soak3)의 바퀴 폴더들로 저장소의 증거 폴더 board_g474_soak2_c16c4d8b_<날>과 receipt 를 만드는 도구(첫 시험 도구의 고친 사본, PASS·FAIL·도구 탓 멈춤을 모두 씀)
"""usage: build_evidence_soak2.py <repository> <soak folder> [first=<soak folder of a first attempt that a tool ended>]
The soak folder holds SOAK_lines.txt, JUDGE_soak.txt, PREREG_soak.md(.ots), plans/, plans_run/, out/ and the registered files.
Three outcomes are written as they are: PASS, FAIL with the rows that were wrong, and a run that a tool ended (no wrong row, but
not every round finished or not eight hours). Last line: EVIDENCE_DONE <name> ... or REFUSED <why>."""
import collections, datetime, hashlib, io, json, os, re, shutil, subprocess, sys, tarfile
a = [x for x in sys.argv[1:] if "=" not in x]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x)
repo, SK = os.path.abspath(a[0]), a[1].rstrip("/")
HERE = os.path.dirname(os.path.abspath(__file__)); G = os.path.dirname(os.path.dirname(HERE)); J = os.path.dirname(os.path.dirname(G))
SE = G + "/board_g474_soak_evidence_director_20261226"; UE = G + "/board_g474_units_evidence_director_20261226"
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read(); txt = lambda p: open(p, encoding="utf8", errors="replace").read()
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"), (re.compile(rb"<bench PC>"), b"<bench PC>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>")]
lines = txt(SK + "/SOAK_lines.txt").splitlines()
DAY = lines[0].split()[1].replace("-", ""); NAME = "board_g474_soak2_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"
FIRST = sorted(os.path.basename(p) for p in __import__("glob").glob(repo + "/evidence/board_g474_soak_c16c4d8b_*"))
if len(FIRST) != 1: sys.exit(f"REFUSED: the evidence of the first run, evidence/board_g474_soak_c16c4d8b_*: {len(FIRST)} folders")
FIRST = FIRST[0]; FJ = re.search(r"SOAK_JUDGE (\w+) rounds finished (\d+), with a wrong row (\d+), not finished (\d+); rows (\d+), controls (\d+); ([\d.]+) hours", txt(f"{repo}/evidence/{FIRST}/run/JUDGE_soak.txt"))
FW = json.load(open(f"{repo}/evidence/{FIRST}/recount.json"))["wrong"]; F_WRONG = sum(not w["row"].startswith("ctl_") for w in FW)
if not os.path.exists(SK + "/JUDGE_soak.txt"): sys.exit("REFUSED: no JUDGE_soak.txt: the run has not ended")
if os.path.exists(EV): shutil.rmtree(EV)
orig, red = [], []


def clean(b, name):
    c, n = b, 0
    for p, r in SUBS: c, k = p.subn(r, c); n += k
    orig.append(f"{sha(b)}  ./{name}")
    if n: red.append(f"{name}\t{sha(b)}\t{n}\t{sha(c)}")
    return c


def put(src, dst, keep=False):
    b = rd(src); os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True)
    if keep: orig.append(f"{sha(b)}  ./{dst}")
    open(f"{EV}/{dst}", "wb").write(b if keep else clean(b, dst))


def pack(folder, dst):
    """one archive a round: what the judges, the second count and the two classifiers read, and the logs of the programming steps"""
    os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True); n = 0
    with tarfile.open(f"{EV}/{dst}", "w:xz", format=tarfile.USTAR_FORMAT) as t:
        for sub in ("", "03_logs", "run_main"):
            for f in sorted(os.listdir(f"{folder}/{sub}")):
                q = f"{folder}/{sub}/{f}"
                if not os.path.isfile(q) or (not sub and f not in ("judge.txt", "RESULT_lines.txt", "chip_guard.log", "plan_judged.tsv")): continue
                p = f"{sub}/{f}" if sub else f
                if f == "g474_flash_before.bin": orig.append(f"{sha(rd(q))}  ./{dst}: {p}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
                b = clean(rd(q), f"{dst}: {p}"); i = tarfile.TarInfo(p); i.size = len(b); i.mtime = int(os.stat(q).st_mtime); t.addfile(i, io.BytesIO(b)); n += 1
    return n


def run(*c):
    return subprocess.run([sys.executable, "-B", *c], capture_output=True, text=True).stdout


for f in ("PREREG_soak.md", "PREREG_soak.md.ots"): put(f"{SK}/{f}", "registration/" + f, keep=True)
for f in ("SOAK_lines.txt", "JUDGE_soak.txt"): put(f"{SK}/{f}", "run/" + f)
for d in ("plans", "plans_run"):
    for f in sorted(os.listdir(f"{SK}/{d}")): put(f"{SK}/{d}/{f}", f"{d}/{f}")
for f in ("run_soak.sh", "judge_soak.py", "run_units.sh", "judge_units.py", "make_plan_units.py", "make_soak3.py", "bench_patch.py", "bench_fix.sh.in", "s3_lock.cfg", "classify_spic.py", "classify_scope.py"):
    put(f"{SK}/{f}", "tools/" + f)
for f in ("g474/g474_spic_diag_unit.c", "g474/g474_uart_scope3_unit.c", "g474/g474_uart_scope_unit.c", "pc/spic_diag_pc.py", "pc/uart_scope_pc2.py", "board/uart_scope_board.py"):
    put(f"{SK}/{f}", "tools/changed_programs/" + f)
put(UE + "/recount_units.py", "tools/recount_units.py"); put(os.path.abspath(__file__), "tools/build_evidence_soak2.py"); put(SE + "/check_rounds.py", "tools/check_rounds.py")
R = [re.match(r"SOAK_ROUND (round_\d+) from_s (\d+) to_s (\d+) folder (\S+) (.*)", l) for l in lines]; R = [m.groups() for m in R if m]
BENCH = {}
for n, s, e, d, rest in R:
    out = f"{SK}/out/{n}.txt"
    if d != "-": pack(d, f"rounds/{n}.tar.xz"); res = txt(d + "/RESULT_lines.txt")
    else:
        res = txt(out) if os.path.exists(out) else ""
        if os.path.exists(out): put(out, f"rounds/{n}_not_finished.txt")
    sl = re.findall(r"^F446_SLEEP .* (OK|FAIL) ", res, re.M); st = re.findall(r"^S3_LOW \S+ (START|END) (OK|FAIL)", res, re.M)
    volt = "not reached"
    if d != "-" and os.path.exists(d + "/run_main/volt_scope.txt"):
        c = run(f"{SK}/classify_scope.py", d + "/run_main/volt_scope.txt"); g = lambda k: (re.search(r"^WET_MINUTES " + k + r" min=(-?\d+)", c, re.M) or [None, None])[1]
        sm = re.search(r"^SUMMARY classes (.*?); (.*)$", c, re.M)
        volt = (f"{sm[2].replace('SCOPE_DONE ', '')}, classes {sm[1]}" if sm else "no SUMMARY") + (f"; lowest S0 {int(g('s0_min_mv')) / 1000:.2f} V, S1 {int(g('s1_min_mv')) / 1000:.2f} V while characters ran" if g("s0_min_mv") and g("s1_min_mv") else "")
    elif d != "-": volt = "no record"
    BENCH[n] = {"f446": f"{sl.count('OK')} of {len(sl)}" if sl else "none recorded", "s3": f"{st.count(('START', 'OK'))} and {st.count(('END', 'OK'))} OK" + (f", {sum(x[1] == 'FAIL' for x in st)} not" if any(x[1] == "FAIL" for x in st) else "") if st else "none recorded",
                "volt": volt, "stop": re.sub(r".*UNITS_STOP ", "", rest).strip() if "UNITS_STOP" in rest else ""}
if "first" in opt:
    F1 = opt["first"].rstrip("/")
    for f in ("PREREG_soak.md", "PREREG_soak.md.ots", "SOAK_lines.txt", "JUDGE_soak.txt"):
        if os.path.exists(f"{F1}/{f}"): put(f"{F1}/{f}", "first_attempt/" + f, keep=f.startswith("PREREG"))

# the registration against the files that ran
tab = re.findall(r"^\| ([^|`]+) \| `([0-9a-f]{64})` \|$", txt(SK + "/PREREG_soak.md"), re.M); out, ok = [], 0
BIT = J + "/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"; bit = rd(BIT); m5 = hashlib.md5(bit).hexdigest(); assert m5.startswith("c16c4d8b")
for n, h in tab:
    n = n.strip(); good = sha(bit if n.endswith(".bit") else rd(f"{SK}/{n}")) == h; ok += good; out.append(f"{'OK ' if good else 'BAD'} {h}  {n}")
n_registered = len(tab)
open(EV + "/registration_check.txt", "w").write(f"# {ok} of {n_registered} files of the registration are the ones that ran\n" + "\n".join(out) + "\n")
if ok != len(tab): sys.exit(f"REFUSED: {len(tab) - ok} registered files differ (registration_check.txt)")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# judge and second count on the copy; the totals of the text come from it
fin = [r for r in R if r[3] != "-"]; bad = [r for r in R if r[3] == "-"]
verdict = re.search(r"SOAK_JUDGE (\w+) rounds finished (\d+), with a wrong row (\d+), not finished (\d+); rows (\d+), controls (\d+); ([\d.]+) hours", txt(SK + "/JUDGE_soak.txt"))
if not verdict: sys.exit("REFUSED: no SOAK_JUDGE line in JUDGE_soak.txt")
hours = float(verdict[7]); T = {"kinds": {}, "rounds": {}, "controls": 0, "controls_ok": 0, "controls_a_round": 0, "wrong": []}
if fin:
    c = subprocess.run([sys.executable, "-B", EV + "/tools/check_rounds.py", EV, "--json", EV + "/recount.json"], capture_output=True, text=True); open(EV + "/check_out.txt", "w").write(c.stdout)
    if c.returncode: sys.exit("REFUSED: check_rounds.py: " + (c.stdout + c.stderr)[-600:])
    T = json.load(open(EV + "/recount.json"))
W = [w for w in T["wrong"] if not w["row"].startswith("ctl_")]; WC = [w for w in T["wrong"] if w["row"].startswith("ctl_")]
CASE = "fail" if W or WC else "pass" if verdict[1] == "PASS" else "stop"
if (verdict[1] == "PASS") != (CASE == "pass") or int(verdict[2]) != len(fin) or int(verdict[4]) != len(bad): sys.exit(f"REFUSED: JUDGE_soak.txt ({verdict[0][:80]}) and the second count do not agree")
G_ = collections.OrderedDict((("uart", ("UART", "characters, sent and sent back")), ("can", ("CAN, both ends", "frames in both directions")), ("i2c", ("I2C controller", "messages")), ("smb", ("SMBus host", "messages")), ("smbt", ("SMBus device", "messages")),
    ("spi", ("SPI device, by a program", "transfers")), ("pbspi", ("SPI device, by the Protocol Block", "transfers")), ("spic", ("SPI controller, by a program", "transfers of 16 bytes")), ("pbspic", ("SPI controller, by the Protocol Block", "transfers of 16 bytes")),
    ("lin", ("LIN slave", "frames")), ("card", ("Smart card", "commands and answers to reset")), ("dmx", ("DMX512, sender and receiver", "packets of 512 slots")), ("modbus", ("Modbus RTU device", "requests")), ("enc", ("Encoder signals A and B", "edges")), ("pwm", ("Servo pulse", "pulses"))))
K = T["kinds"]
rows = "\n".join(f"| {G_[k][0]} | {K[k]['rows']} | {K[k]['all']:,} {G_[k][1]} | {K[k].get('rows_wrong', 0)} |" for k in G_ if k in K)
NW = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen".split(); nw = lambda v: NW[v] if v < len(NW) else f"{v:,}"
P_OK = 1 - int(FJ[3]) / int(FJ[2]); NR2 = len(fin); ONCE = round(1 / P_OK ** NR2) if NR2 else 0
CHANCE = (f"In the first run {nw(int(FJ[3]))} of {nw(int(FJ[2]))} rounds had errors. If errors still came at that rate and nothing had been corrected, {nw(NR2)} clean rounds in a row would still happen about once in {nw(ONCE)} runs "
          f"({P_OK:.1f} to the power of {NR2}), as the registration says. So a clean run does not prove that the two causes were the right ones.")
FIRSTLINE = f"`{FJ[0]}`, {F_WRONG} rows of {int(FJ[5]):,} wrong"


def rnd(n, s, e, d, rest):
    b = BENCH[n]; mid = f"{T['rounds'][n]['pass']} of {T['rounds'][n]['of']} rows as wanted" if d != "-" else "not finished: " + (b["stop"] or rest.replace("NOT_FINISHED", "").strip() or "no reason recorded")
    return f"| {n[6:]} | {int(s) / 3600:.2f} to {int(e) / 3600:.2f} | {mid} | {b['f446']} | {b['s3']} | {b['volt']} |"


when = "\n".join(rnd(*r) for r in R)
stamp = datetime.datetime.fromtimestamp(os.stat(SK + "/PREREG_soak.md.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d")
FOLD = {r[0]: r[3] for r in R}; FAILED = ""
FA = (re.search(r"SOAK_JUDGE .*", txt(opt["first"].rstrip("/") + "/JUDGE_soak.txt")) or [""])[0] if "first" in opt and os.path.exists(opt["first"].rstrip("/") + "/JUDGE_soak.txt") else ""
FA = f"| [A first attempt of this one](first_attempt/), ended by a tool of the bench | `{FA}` |\n" if FA else ("| A first attempt of this one, ended by a tool of the bench | no judge line |\n" if "first" in opt else "")
if CASE == "fail":
    ft = []
    for w in T["wrong"]:
        n = int(w["round"][6:]); raw = FOLD[w["round"]] + "/run_main/" + w["row"] + ".txt"; cl = "not a row of the SPI controller: no record of single transfers"
        if re.match(r"(pb)?spic_", w["row"]):
            c = run(f"{SK}/classify_spic.py", raw)
            if "NO_DIAG" in c: cl = "no record of single transfers (`NO_DIAG`)"
            else:
                cc = (re.search(r"^CLASS_COUNT (.*)$", c, re.M) or [0, "none"])[1]; nb = (re.search(r"^NUMBERING (\w+)", c, re.M) or [0, "?"])[1]; mx = (re.search(r"^VOLT transfer maximum: (.*)$", c, re.M) or [0, "-"])[1]
                one = [re.sub(r" \| rx=.*", "", x[6:]) for x in c.splitlines() if x.startswith("CLASS ")][:3]
                cl = f"`classify_spic.py`: {cc}; numbering {nb}; data line, highest level a transfer: {mx}" + "".join(f"<br>`{x}`" for x in one)
        cell = lambda x: x.replace("|", "\\|")
        ft.append(f"| {n} | `{w['row']}` | {cell(w['judge'][len('ROW ' + w['row'] + ' '):][:260])} | {cell(cl)} | {cell(BENCH[w['round']]['volt'])} |")
    FAILED = f"""## The rows that failed

By the rule written before, one row with an error makes the whole run fail. The class of a wrong transfer and the voltage row of the same round are told beside it; neither changes the verdict, and neither proves a cause.

| Round | Row | What the judge counted | Class of the wrong transfers | Voltage row of that round |
|---:|---|---|---|---|
{chr(10).join(ft)}

"""
if CASE == "pass":
    HEAD = f"Every row of the {nw(NR2)} rounds that finished was right, and every control was noticed. {CHANCE} The first run failed, and this run does not take that back."
elif CASE == "fail":
    HEAD = f"{nw(len(W)).capitalize()} of {sum(k['rows'] for k in K.values()):,} rows had errors, in {nw(len({w['round'] for w in T['wrong']}))} of the {nw(NR2)} rounds that finished" + (f", and {nw(len(WC))} control{'s were' if len(WC) > 1 else ' was'} not noticed" if WC else "") + ". So the errors did not stay away with both likely causes removed. Both runs failed; what was wrong is [below](#the-rows-that-failed)."
else:
    why = [l for l in lines if l.startswith("SOAK_BREAK")]; why = why[0][11:] if why else f"it ended after {hours:.2f} hours, before eight" if hours < 8 else "not every rule was met"
    rs = "; ".join(f"round {r[0][6:]}: {BENCH[r[0]]['stop'] or 'no reason recorded'}" for r in bad)
    HEAD = (f"The run did not reach its end: {why}, each time because a tool on our bench failed ({rs}). "
            f"In the {nw(NR2)} round{'s' if NR2 != 1 else ''} that finished no row was wrong, but that is not a result of the registered test. By the rules written before, a run that ended in this way is started once again, and both are told.")
if CASE != "fail" and W: sys.exit("REFUSED: wrong rows in a run that was not judged FAIL")
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}

The [first run of this kind]({'../' + FIRST}/summary.md) failed: in the list of eleven protocols against an STM32G474, some of what the chip sent did not arrive, or arrived wrong. Later tests pointed to two causes in our test bench, likely but not proved. This second run repeats the list for eight hours with new data, with both causes removed: the chip as an FPGA emulation of the submitted RTL, the same programs on both sides, the same judge.

**Result: `{verdict[0]}`**

{HEAD}

## Both runs

| Run | Result |
|---|---|
| [First]({'../' + FIRST}/summary.md), 2026-12-26 | {FIRSTLINE} |
{FA}| This one, from {lines[0].split()[1]} {lines[0].split()[2][:5]} | `{verdict[0]}` |

The registration said that both runs are told, whatever this one shows, and that a pass here does not take back the failure of the first one.

| The chip as | Rows | Amount | Rows with an error |
|---|---:|---|---:|
{rows}

{f"In each round {T['controls_a_round']} more rows had something wrong on purpose, {T['controls']} in all." if T['controls_a_round'] * len(fin) == T['controls'] else f"{T['controls']} more rows had something wrong on purpose."} {'Each one showed.' if T['controls_ok'] == T['controls'] else str(T['controls_ok']) + ' of them showed.'}

## The rounds

| Round | Hours | Judged | Second board asleep | S3 low, start and end | Voltage row (recorded only) |
|---|---|---|---|---|---|
{when}

{'Every round finished.' if not bad else 'A round that did not finish counts for nothing; the registration allows one, and only for a tool that failed.' + (' After two in a row the run ends.' if len(bad) > 1 else '')}

The last three columns are not part of the verdict. The judges read the list `plans/`, which does not hold the row `volt_scope`; the runner judged each round with its list less that row (`plan_judged.tsv` in each archive). "Second board asleep": twice a round the microcontroller put the debug port of the NUCLEO-F446RE on the same wires back in JTAG mode, and the port had to leave ten reads unanswered. "S3 low": the pin PA4 of the microcontroller held the line S3 low and locked, read at the start and at the end of every program that does not use S3 (the programs of the SPI device and of the smart card use it and were left alone). If either check had failed, that round would have stopped and not finished. The voltage row watched the two wires for about two minutes after the last row of each round.

{FAILED}## How it was done

- The rows, the seeds, the rules, the changes of the bench and the end were fixed in the [registration](registration/PREREG_soak.md) before the run. Its time stamp was made at {stamp} (KST); the run began at {lines[0].split()[2]}{'.' if 'first' not in opt else ', after a first attempt that a tool ended (`first_attempt/`).'}
- After eight hours no round starts, and the one that runs then is finished.
- The judge and its rules are byte for byte those of the first run. A second script, which shares no code with the judge, counts the same lines again and says the same for each row.
- What changed is on the bench side only (the registration lists it): the second board put back to sleep, S3 held low, a wait of 12 ms instead of 3 ms for a late byte in the rows of the SPI controller, whose program also keeps each wrong transfer and the voltage of the data line, and the voltage row.

## What it does not show

- No silicon, and one microcontroller with one set of wires.
- Every row loads its program anew. No single program ran for eight hours without a pause.
- {CHANCE}

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: {ok} of {n_registered} files of its table are the ones that ran |
| `run/` | one line for each round, and the judge |
| `rounds/` | one archive for each round: the raw lines of the microcontroller and of the board, and the lines of the bench checks |
| `plans/`, `plans_run/` | the judged list of each round, with its seeds, and the list that ran (the same and the voltage row) |
| `tools/` | the scripts, and in its folder changed_programs the programs that differ from the first run. The other programs of both sides are those of the registered test |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/check_rounds.py .` It unpacks every round into a temporary folder and calls the judge and the second count.
""")
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
PROVES = {"pass": "worked for {h:.1f} hours with the hardware units of an STM32G474 a second time, with the bench corrected", "fail": "had errors again in an 8-hour run against the hardware units of an STM32G474, with the bench corrected",
          "stop": "ran against the hardware units of an STM32G474 until a tool of the bench ended the run"}[CASE].format(h=hours)
rec = {"run": NAME, "claims": ["C7"], "proves": f"The submitted RTL as an FPGA emulation {PROVES}: {verdict[0]}", "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"},
       "artifact": {"kind": "FPGA board run", "bit": m5}, "result": {"summary": verdict[0]}, "reproduce": "python3 tools/check_rounds.py . counts every round again", "outside": [], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > 1_000_000]
print("EVIDENCE_DONE", NAME, "files", len(fl), "bytes", sum(os.path.getsize(f"{EV}/{f}") for f in fl), "redacted", len(red), "case", CASE, "verdict", verdict[1], "registration", f"{ok}/{n_registered}", "over 1 MB:", big or "none")

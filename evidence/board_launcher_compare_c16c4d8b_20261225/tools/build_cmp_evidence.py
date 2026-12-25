# 발사기 비교 보드 시험의 실행 폴더를 저장소 증거 폴더 모양과 receipt json 으로 옮기는 도구: 판정과 독립 재계산을 다시 돌려 기록과 같을 때만 만들고, 숫자는 그 출력에서만 읽음
# usage: build_cmp_evidence.py <run folder launcher_compare_<md5 8>_<yyyymmdd>_<hhmm>> <output dir> [--dry-names]
# writes <output dir>/evidence/board_launcher_compare_<md5 8>_<yyyymmdd>/ and <output dir>/evidence/receipts/<same>.json (built as .partial, renamed at the end); inputs are only read
# exit 0 done, 2 refused, 3 a private string remains outside registration/
import datetime, gzip, hashlib, json, os, re, shutil, subprocess, sys
sys.dont_write_bytecode = True
RUN, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); HERE = os.path.dirname(os.path.abspath(__file__))
R = "/mnt" + "/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102"; G = R + "/GATE/v3v4_20261222"
LC = G + "/board_launcher_compare_20261225"; NL = G + "/board_nolauncher_20261225"; PRE = "PREREG_launcher_compare.md"
BIT = R + "/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03"; W = R + "/07_WT/v2_docs_wip_20261222/fpga/zcu104_demo"
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read(); fsha = lambda p: sha(rd(p)); isf = os.path.isfile


def refuse(why, rc=2):
    print("CMP_EVIDENCE_REFUSED", why); sys.exit(rc)


def need(rx, text, what):
    m = re.search(rx, text, re.M)
    return m or refuse(f"{what} was not found")


def run(*a):
    r = subprocess.run([sys.executable, "-B", *a], capture_output=True, text=True)
    return r.stdout + r.stderr


# 1. inputs, the judge again, the registered table, the independent recount
m = need(r"launcher_compare_([0-9a-f]{8})_(\d{8})_(\d{4})$", RUN, "the run folder's name"); NAME = f"board_launcher_compare_{m[1]}_{m[2]}"
res = open(RUN + "/RESULT_lines.txt", errors="replace").read(); need(r"^CMP_BOARD_DONE ", res, "CMP_BOARD_DONE")
J = open(RUN + "/judge.txt", errors="replace").read(); again = run(LC + "/judge_cmp.py", RUN)
if again != J: refuse("the judge run again differs from judge.txt")
V = need(r"^CMP_JUDGE (\w+): misses (\d+) of (\d+) with the launcher, (\d+) of (\d+) without; mean \|error\| ([\d.]+) and ([\d.]+) ns", J, "verdict")
prereg = open(f"{LC}/{PRE}", encoding="utf8").read(); table = re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|$", prereg, re.M)
if len(table) != 22: refuse(f"{len(table)} files in the registered table, not 22")
where = lambda f: os.path.normpath(os.path.join(LC, f)) if not f.startswith(("pel_auto/", "board_k3b", "zcu104_demo_v4")) else {"p": W, "b": G, "z": R + "/02_FPGA_BUILD"}[f[0]] + "/" + f
for f, h in table:
    if fsha(where(f)) != h: refuse(f"{f} is not the registered file")
for f in ("run_cmp.sh", "ka_common.py", "ka_loop.py", "judge_cmp.py", PRE, PRE + ".ots"):
    if fsha(f"{RUN}/05_scripts/{f}") != fsha(f"{LC}/{f}"): refuse(f"05_scripts/{f} is not the file of the registration's folder")
RC = run(HERE + "/recount_cmp.py", RUN); need(r"^RECOUNT OK$", RC, "RECOUNT OK")
q = {f: need(rf"^{f}: trials (\d+), right (\d+); true (\d+), false (\d+); maps not equal (\d+); read moment from the late end mean ([\d.]+) worst ([\d.]+) ns", RC, "recount " + f) for f in "LE"}
for f, a, n, e in (("L", 2, 3, 6), ("E", 4, 5, 7)):
    if (int(q[f][1]), int(q[f][1]) - int(q[f][2]), q[f][6]) != (int(V[n]), int(V[a]), V[e]): refuse(f"the recount of {f} differs from the judge")

EV = f"{OUT}/evidence/{NAME}"; P = EV + ".partial"
if os.path.exists(EV): refuse(EV + " exists")
shutil.rmtree(P, ignore_errors=True); os.makedirs(P); orig = []


def put(src, dst):
    os.makedirs(os.path.dirname(f"{P}/{dst}"), exist_ok=True); shutil.copyfile(src, f"{P}/{dst}"); orig.append((dst, fsha(src)))


def text(dst, s):
    os.makedirs(os.path.dirname(f"{P}/{dst}"), exist_ok=True); open(f"{P}/{dst}", "w", encoding="utf8").write(s)


# 2. copies
put(f"{LC}/{PRE}", "registration/" + PRE); put(f"{LC}/{PRE}.ots", f"registration/{PRE}.ots"); put(HERE + "/SUMMARY_en.md", "registration/SUMMARY_en.md")
text("registration_check.txt", f"# the sha256 table of registration/{PRE} (section 9) against the files when this folder was made: {len(table)} of {len(table)} the same\n" + "".join(f"OK   {h}  {f}\n" for f, h in table))
for n in ("RESULT_lines.txt", "judge.txt", "chip_guard.log"): put(f"{RUN}/{n}", "run/" + n)
blocks = sorted((d for d in os.listdir(RUN) if re.fullmatch(r"run_\d_[LE]", d)), key=lambda d: int(d[4]))
for d in blocks + ["03_logs", "04_capture_data"]:
    for f in sorted(os.listdir(f"{RUN}/{d}")):
        if isf(f"{RUN}/{d}/{f}") and not f.endswith((".bin", ".ila", ".pyc", ".elf")): put(f"{RUN}/{d}/{f}", f"run/{d}/{f}")
put(LC + "/runs/run1_stdout.txt", "run/runner_stdout.txt"); text("run/judge_rerun.txt", again); text("recount/recount.txt", RC); put(HERE + "/recount_cmp.py", "recount/recount_cmp.py")
for f, h in table:
    if f.startswith("../board_nolauncher") and f.endswith(".pe"): put(where(f), "tools/" + os.path.basename(f))
    elif f.startswith("selftest/result"): put(where(f), f)
    elif not f.startswith(("../", "zcu104_demo_v4")): put(where(f), "tools/" + (f if f.startswith(("g474_ka/", "selftest/")) else os.path.basename(f)))
put(os.path.abspath(__file__), "tools/build_cmp_evidence.py"); put(BIT + "/built_from.txt", "built_from.txt")
bit = rd(BIT + "/zcu104_demo_e3_strip.bit"); md5 = hashlib.md5(bit).hexdigest(); text("bitstream.sha256", f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{md5}  zcu104_demo_e3_strip.bit (md5)\n")
text("original_files.sha256", "".join(f"{h}  ./{d}\n" for d, h in orig))

# 3. private strings out (not in registration/); .gz is filtered inside
SER = b"003A0050" + b"3233511739363634"; ACC = b"auto" + b"nics"; IP = rb"(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}"
SUBS = [(rb"[A-Za-z0-9_.]+-Think" rb"Pad-P14s-Gen-6-AMD", b"linux-notebook"), (re.escape(R.encode()), b"<work>"), (rb"/mnt" rb"/ext/60_CONTEST_WORK/[A-Za-z0-9_.-]+", b"<other work>"),
        (rb"/home" rb"/xilinx\b", b"<board home>"), (rb"/home" rb"/[A-Za-z0-9_.-]+", b"<home>"), (rb"\b[A-Za-z0-9_.+-]+@(?:\d{1,3}\.){3}\d{1,3}\b", b"<account>@<address>"),
        (rb"\b[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b", b"<account>@<address>"), (rb"\b" + IP + rb"\b", b"<private address>"), (SER, b"<ST-LINK serial>"),
        (rb"(xilinx_tcf/Xilinx/)[0-9A-Za-z]+", rb"\1<JTAG cable serial>"), (ACC, b"linux-mini")]
CHECK = [rb"/home" rb"/[A-Za-z0-9_]", rb"Think" rb"Pad", ACC, rb"@(?:\d{1,3}\.){3}\d{1,3}", rb"\b" + IP + rb"\b", SER, rb"xilinx_tcf/Xilinx/(?!<JTAG)[0-9A-Za-z]", rb"/mnt" rb"/ext/"]
rows, left = [], []
for d, _, fs in os.walk(P):
    for f in sorted(fs):
        p = os.path.join(d, f); rel = os.path.relpath(p, P)
        if rel.startswith("registration/"): continue
        raw = rd(p); b = gzip.decompress(raw) if f.endswith(".gz") else raw; k = 0
        for a, new in SUBS: b, c = re.subn(a, new, b); k += c
        if k: b2 = gzip.compress(b, 9, mtime=0) if f.endswith(".gz") else b; open(p, "wb").write(b2); rows.append((rel, sha(raw), k, sha(b2)))
        left += [f"{rel}: {x[0][:40]!r}" for c in CHECK for x in re.finditer(c, b)]
if left: print("\n".join(left[:20])); refuse(f"{len(left)} private strings remain (kept {P})", 3)
text("redactions.tsv", "file\tsha256_before\treplacements\tsha256_after\n" + "".join("%s\t%s\t%d\t%s\n" % r for r in rows))

# 4. summary: every number comes from judge.txt, recount.txt, the raw text or the registration
c = lambda x: f"{int(x):,}"; F = {}
for f in "LE":
    t = J[J.index(f"\n{f} (with"):]; a = need(r"hidden trials (\d+), misses (\d+); true envelopes (\d+) \((\d+) different settings\), both ends within 2\.5 clocks (\d+); false envelopes noticed (\d+) of (\d+); chip's map not the host's (\d+); unreadable (\d+)", t, "counts")
    e = need(r"from the upper end: mean \|error\| ([\d.]+) ns \(standard error ([\d.]+)\), largest ([\d.]+) ns; from the lower end: ([\d.]+), ([\d.]+) ns", t, "errors")
    s = need(r"lower end ([-+\d.]+) to ([-+\d.]+), sd ([\d.]+); upper end ([-+\d.]+) to ([-+\d.]+), sd ([\d.]+)", t, "distances"); F[f] = (a, e, s)
B = re.findall(r"^block (\d) ([LE]): c_lo ([-+\d.]+) c_hi ([-+\d.]+), trials (\d+), misses (\d+), mean \|error\| ([\d.]+) ns", J, re.M)
D = need(r"without minus with: ([-+\d.]+) ns \(95 % interval ([-+\d.]+) to ([-+\d.]+)\); from the lower end ([-+\d.]+) ns", J, "difference")
ep = [float(x) for d in blocks for x in re.findall(r"^# (\d{9,}\.\d+) ", gzip.open(f"{RUN}/{d}/vcp.txt.gz", "rt", errors="replace").read(), re.M)]
fmt = lambda x: datetime.datetime.fromtimestamp(x).strftime("%Y-%m-%d %H:%M:%S"); reg = need(r"`(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)`", prereg, "registration time")[1]
ots = datetime.datetime.fromtimestamp(os.path.getmtime(f"{LC}/{PRE}.ots")).strftime("%Y-%m-%d %H:%M:%S"); st = open(LC + "/selftest/result_20261225.txt", errors="replace").read()
row = lambda name, g: f"| {name} | {g('L')} | {g('E')} |\n"
MEAN = {"SAME": "the two firmwares found the window equally well, as predicted", "LAUNCHER_BETTER": "the firmware with the launcher did better; the prediction (`SAME`) was wrong", "EDGE_BETTER": "the firmware without the launcher did better; the prediction (`SAME`) was wrong",
        "NEITHER": "neither firmware found the window; the prediction (`SAME`) was wrong", "TOO_FEW": "too few trials for a verdict", "INVALID": "the record breaks a rule of the registration"}[V[1]]
PRED = [("mean error of the read moment [ns]", (5.4, 6.1), (5.2, 6.3), lambda f: float(F[f][1][1]), "{:.2f}"), ("largest error [ns]", (25, 36), (25, 40), lambda f: float(F[f][1][3]), "{:.1f}"),
        ("end farthest from its line [clock]", (1.3, 2.0), (1.3, 2.2), lambda f: max(abs(float(F[f][2][i])) for i in (1, 2, 4, 5)), "{:.2f}"), ("spread of the early end [clock]", (0.3, 0.4), (0.4, 0.5), lambda f: float(F[f][2][3]), "{:.2f}")]   # ranges: section 3 of the registration
for x in ("5.4 ~ 6.1 ns", "5.2 ~ 6.3 ns", "25 ~ 36 ns", "25 ~ 40 ns", "1.3 ~ 2.0 clock", "1.3 ~ 2.2 clock", "0.3 ~ 0.4 clock", "0.4 ~ 0.5 clock", "-0.6, -5.9 (각 ±0.3)", "-0.6, -5.5 (각 ±0.5)"):
    if x not in prereg: refuse(f"the registration does not hold the range {x}")
PT = ""; off = []
for name, pl, pe, g, k in PRED:
    PT += f"| {name} | {pl[0]} to {pl[1]} | {k.format(g('L'))} | {pe[0]} to {pe[1]} | {k.format(g('E'))} |\n"
    off += [f"{name.split(' [')[0]} {w} the launcher, {k.format(g(f))} against {r[0]} to {r[1]} ({'below' if g(f) < r[0] else 'above'} it)" for f, w, r in (("L", "with", pl), ("E", "without", pe)) if not r[0] <= float(k.format(g(f))) <= r[1]]
for i, name, cl, ce in ((2, "constant of the early end [clock]", -0.6, -0.6), (3, "constant of the late end [clock]", -5.9, -5.5)):
    v = {f: [float(b[i]) for b in B if b[1] == f] for f in "LE"}; PT += f"| {name} | {cl} \u00b1 0.3 | {min(v['L']):.2f} to {max(v['L']):.2f} | {ce} \u00b1 0.5 | {min(v['E']):.2f} to {max(v['E']):.2f} |\n"
    off += [f"{name} {f}" for f, m0, t in (("L", cl, 0.3), ("E", ce, 0.5)) if any(abs(x - m0) > t + 1e-9 for x in v[f])]
OUTSIDE = "All measured values lie in their predicted ranges." if not off else f"Outside its predicted range: {'; '.join(off)}."
S = f"""# The search with and without the launcher, on the board

The chip finds when its host reads by moving its own reply edge. Our firmware does that with the predictive edge launcher. This run asks whether the launcher is needed: the same search, once with the launcher and once with a program that has no launcher instruction and only counts clocks from the host's earlier clock edge. Both met the same host, an STM32G474 that hides its bit length and its read moment in a sealed envelope until the chip has answered.

**`CMP_JUDGE {V[1]}`: {MEAN}.** The registration predicted `SAME` from simulation and says that this outcome speaks against a claim that the launcher is needed.

The circuit is the submitted one (v4, `src/` tree `8c316b21`) as an FPGA emulation on the ZCU104, not a made chip. Plan written {reg}, time stamp {ots}, run {fmt(min(ep))} to {fmt(max(ep))}. An English summary of the Korean plan: [registration/SUMMARY_en.md](registration/SUMMARY_en.md).

## Result

| | With the launcher | Without it |
|---|---|---|
| Firmware | `spi_device_pel_auto2.pe` | `spi_device_edge_auto2.pe` |
| Harts | 1 | 2 |
| Program | 274 words | 751 words |
""" + row("Hidden settings tried", lambda f: c(F[f][0][1])) + row("**Wrong answers**", lambda f: f"**{c(F[f][0][2])}**") + row("True envelopes with both ends within 2.5 clocks (50 ns) of the line", lambda f: f"{c(F[f][0][5])} of {c(F[f][0][3])}") \
    + row("False envelopes noticed", lambda f: f"{c(F[f][0][6])} of {c(F[f][0][7])}") + row("Chip's record of right and wrong reads differs from the host's", lambda f: c(F[f][0][8])) + row("Unreadable trials", lambda f: c(F[f][0][9])) \
    + row("**Error of the read moment, mean**", lambda f: f"**{F[f][1][1]} ns** (standard error {F[f][1][2]})") + row("the same, largest", lambda f: F[f][1][3] + " ns") + row("the same from the early end, mean and largest", lambda f: f"{F[f][1][4]} and {F[f][1][5]} ns") \
    + row("Early end minus its line, in clocks of 20 ns (spread)", lambda f: f"{F[f][2][1]} to {F[f][2][2]} ({F[f][2][3]})") + row("Late end, the same", lambda f: f"{F[f][2][4]} to {F[f][2][5]} ({F[f][2][6]})") + f"""
Difference of the two means, without minus with: {D[1]} ns, 95 % interval {D[2]} to {D[3]} ns. That interval holds the scatter from trial to trial but not that of the two constants, which every block sets anew from 64 open settings; the plan therefore counts means within 1.0 ns as the same.

The verdict uses the late end only, as registered. From the early end the mean error without the launcher is {abs(float(D[4])):.2f} ns {'larger: there the launcher is the more exact one' if float(D[4]) > 0 else 'smaller'}.

Predicted in the plan, and measured:

| | Predicted with | Measured with | Predicted without | Measured without |
|---|---|---|---|---|
""" + PT + f"""
{OUTSIDE}

Block by block:

| Block | Firmware | Constants, early and late end [clock] | Wrong | Mean error [ns] |
|---|---|---|---|---|
""" + "".join(f"| {k} | {'with' if f == 'L' else 'without'} | {lo}, {hi} | {miss} of {c(n)} | {e} |\n" for k, f, lo, hi, n, miss, e in B) + f"""
## How it ran

- Order: with, without, without, with, with, without, without, with; 1,250 hidden settings each. A slow drift hits both alike.
- Every block loaded its firmware anew, measured 64 open settings to fix the two constants, wrote them down, and only then began the hidden trials.
- A trial: the host draws a bit length from 128 to 256 ticks of 6.94 ns (0.56 to 1.1 MHz) and a read moment, sends the SHA-256 of both, the chip searches, the PC writes down the guess, and only then the envelope opens. One envelope in 16 holds a setting that was not used.
- Host firmware, bit, wiring and the rules of a trial are those of the [first known-answer test](../board_known_answer_c16c4d8b_20261225).

## Checks

- The judge was run again on the raw text for this folder and gave the same output (`run/judge_rerun.txt`).
- An independent recount that shares no code with the judge gives the same counts and means (`recount/`).
- Before the time stamp the judge was tried on thirteen made-up records with known faults (`selftest/result_20261225.txt`: {need(r'^(.*PASS.*)$', st[st.rstrip().rfind(chr(10)):], 'self-test line')[1].split(' (')[0].strip()}). The plan tells which three of the first twelve did not behave as expected and why.

## What it does not show

- Bits shorter than 44 clocks or longer than 89: there the two differ in [simulation](../sim_without_launcher_20261225) only.
- A host whose clock is uneven. The G474 makes its clock with a timer.
- Another board, host, wiring or temperature, or a made chip.
- What a PIO or another device can do. The program without the launcher is ours, for this chip.

## Files

`registration/`: the plan and its time stamp, byte for byte; `registration_check.txt` compares its table of 22 files with the files used. `run/`: raw text of every block (`run_<block>_<L with, E without>/vcp.txt.gz`), logs, currents, the judge's output. `tools/`: runner, judge, host program, both firmwares. `original_files.sha256`: every file before private strings (paths, addresses, serial numbers) were replaced; `redactions.tsv` lists those replacements. The flash backup of the G474 is not here.
"""
for a, new in SUBS: S = re.sub(a, new, S.encode()).decode()
S = re.sub(r"(?<!\[)`(tools/[^`\s<]+)`(?!\])", lambda x: f"`evidence/{NAME}/{x[1]}`", S); text("summary.md", S)

# 5. hashes, receipt, rename
fs = sorted(os.path.relpath(os.path.join(d, f), P) for d, _, x in os.walk(P) for f in x); text("files.sha256", "".join(f"{fsha(f'{P}/{f}')}  ./{f}\n" for f in fs)); fs.append("files.sha256"); os.rename(P, EV)
rec = {"run": NAME, "claims": ["C7"], "proves": "The submitted RTL (v4, src/ 8c316b21) as an FPGA emulation on the ZCU104 finds both ends of a host's sampling window with the predictive edge launcher on one hart and, equally well by the registered rule, with a program on two harts that has no launcher instruction and counts clocks from the host's earlier clock edge; hidden settings sealed by the host, 0.56 to 1.1 MHz. So the launcher is not needed for this search at these speeds."
       if V[1] == "SAME" else "The submitted RTL (v4, src/ 8c316b21) as an FPGA emulation on the ZCU104 searched the sampling window of a host with hidden settings with and without the predictive edge launcher; the verdict is in the summary.",
       "date": f"{m[2][:4]}-{m[2][4:6]}-{m[2][6:]}", "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the K3b bit c16c4d8b built from it (built_from.txt)"}, "artifact": {"kind": "FPGA board run", "bit": md5},
       "result": {"summary": f"CMP_JUDGE {V[1]}; wrong answers {V[2]} of {V[3]} with the launcher, {V[4]} of {V[5]} without; read moment mean |error| {V[6]} and {V[7]} ns, largest {F['L'][1][3]} and {F['E'][1][3]} ns; difference {D[1]} ns (95 % interval {D[2]} to {D[3]})"},
       "reproduce": f"run_cmp.sh with the registered files (sha256 in registration/{PRE} section 9); judge_cmp.py <run folder>", "outside": [], "files": {f"{NAME}/{f}": fsha(f"{EV}/{f}") for f in fs}}
os.makedirs(f"{OUT}/evidence/receipts", exist_ok=True); json.dump(rec, open(f"{OUT}/evidence/receipts/{NAME}.json", "w", encoding="utf8"), indent=1, ensure_ascii=False)
print(f"CMP_EVIDENCE_DONE {EV} files {len(fs)} redacted {len(rows)} verdict {V[1]}")

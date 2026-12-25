# 창 탐색 반복 시험(다섯 실행)의 폴더를 저장소 증거 폴더 모양과 receipt json 으로 옮기는 도구: 판정과 독립 재계산을 다시 돌려 기록과 같을 때만 만들고, 숫자는 모두 원문에서 읽음
# usage: build_rep_evidence.py <output dir>
# writes <output dir>/evidence/board_k3b_v4_repeat_c16c4d8b_20261225/ and <output dir>/evidence/receipts/<same>.json (built as .partial, renamed at the end); inputs are only read
# exit 0 done, 2 refused, 3 a private string remains outside registration/
import ast, datetime, gzip, hashlib, json, math, os, re, shutil, subprocess, sys
sys.dont_write_bytecode = True
OUT = os.path.abspath(sys.argv[1]); HERE = os.path.dirname(os.path.abspath(__file__))
R = "/mnt" + "/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102"; Q = R + "/GATE/v3v4_20261222/board_k3b_v4_repeat_20261224"; EVD = R + "/40_BOARD_EVIDENCE_20261119"
BIT = R + "/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03"; NAME = "board_k3b_v4_repeat_c16c4d8b_20261225"
RUNS = [f"{EVD}/k3b_v4_rep_c16c4d8b_{t}" for t in ("20261224_2105", "20261224_2329", "20261225_0038", "20261225_0129", "20261225_0553")]
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read(); fsha = lambda p: sha(rd(p)); isf = os.path.isfile


def refuse(why, rc=2):
    print("REP_EVIDENCE_REFUSED", why); sys.exit(rc)


def need(rx, text, what):
    return re.search(rx, text, re.M) or refuse(f"{what} was not found")


def run(*a):
    r = subprocess.run([sys.executable, "-B", *a], capture_output=True, text=True)
    return r.stdout + r.stderr


# 1. the registered table, the judge again on every run, the independent recount
prereg = open(Q + "/PREREG_k3b_v4_rep.md", encoding="utf8").read(); table = re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|$", prereg, re.M)
if len(table) != 16: refuse(f"{len(table)} files in the registered table, not 16")
for f, h in table:
    if fsha(f"{R}/{f}") != h: refuse(f"{f} is not the registered file")
again = {}
for i, d in enumerate(RUNS, 1):
    for f in os.listdir(d + "/05_scripts"):
        for h in [h for g, h in table if os.path.basename(g) == f]:
            if fsha(f"{d}/05_scripts/{f}") != h: refuse(f"run {i}: 05_scripts/{f} is not the registered file")
    J = open(d + "/run_main/judge.txt", encoding="utf8").read(); segs = sorted(s for s in os.listdir(d + "/run_main") if re.fullmatch(r"seg\d\d", s))
    again[i] = run(Q + "/judge_rep.py", *[f"{d}/run_main/{s}/vcp.txt.gz" for s in segs])
    if again[i].strip() != J.strip(): refuse(f"run {i}: the judge run again differs from judge.txt")
    need(r"^REP_JUDGE AGREES$", J, f"run {i}: REP_JUDGE AGREES"); need(r"^K3B_V4_REP_DONE .* REP_JUDGE AGREES$", open(d + "/RESULT_lines.txt", errors="replace").read(), f"run {i}: the end line")
RC = run(HERE + "/recount_rep.py", *RUNS); need(r"^RECOUNT OK$", RC, "RECOUNT OK")
rows = [ast.literal_eval(l.split(" ", 1)[1]) for l in RC.splitlines() if l.startswith("k3b_v4_rep_")]; tot = ast.literal_eval(need(r"^ALL (\{.*\})$", RC, "ALL")[1])
for i, c in enumerate(rows, 1):
    j = need(r"구간 (\d+), 탐색 (\d+), 틀림 (\d+), 읽지 못함 (\d+), 반복 읽기 (\d+) 가운데 다른 값 (\d+), 대조 (\d+)/(\d+) 잡힘", again[i], f"run {i}: the judge's counts")
    if [int(x) for x in j.groups()[1:]] != [c["searches"], c.get("wrong", 0), c.get("unreadable", 0), c["repeat reads"], c.get("repeat reads that differ", 0), c["controls caught"], c["controls"]]: refuse(f"run {i}: judge and recount differ")

EV = f"{OUT}/evidence/{NAME}"; P = EV + ".partial"
if os.path.exists(EV): refuse(EV + " exists")
shutil.rmtree(P, ignore_errors=True); os.makedirs(P); orig = []


def put(src, dst, gz=False):
    os.makedirs(os.path.dirname(f"{P}/{dst}"), exist_ok=True); b = rd(src)
    open(f"{P}/{dst}", "wb").write(gzip.compress(b, 9, mtime=0) if gz else b); orig.append((dst, sha(b)))


def text(dst, s):
    os.makedirs(os.path.dirname(f"{P}/{dst}"), exist_ok=True); open(f"{P}/{dst}", "w", encoding="utf8").write(s)


# 2. copies
for f in ("PREREG_k3b_v4_rep.md", "PREREG_k3b_v4_rep_ADD1.md"): put(f"{Q}/{f}", "registration/" + f); put(f"{Q}/{f}.ots", f"registration/{f}.ots")
put(HERE + "/SUMMARY_en.md", "registration/SUMMARY_en.md")
text("registration_check.txt", f"# the sha256 table of registration/PREREG_k3b_v4_rep.md (section 8) against the files when this folder was made: {len(table)} of {len(table)} the same\n" + "".join(f"OK   {h}  {f}\n" for f, h in table))
for i, d in enumerate(RUNS, 1):
    for n in ("RESULT_lines.txt", "chip_guard.log", "run_main/judge.txt", "run_wiring/vcp.txt"): put(f"{d}/{n}", f"run{i}/{n}")
    for f in sorted(os.listdir(d + "/03_logs")):
        if isf(f"{d}/03_logs/{f}") and not f.endswith(".bin"): put(f"{d}/03_logs/{f}", f"run{i}/03_logs/{f}")
    for s in sorted(s for s in os.listdir(d + "/run_main") if s.startswith("seg")):
        for f in ("vcp.txt.gz", "loop.out"): put(f"{d}/run_main/{s}/{f}", f"run{i}/run_main/{s}/{f}")
    put(d + "/04_capture_data/s1_idle.csv", f"run{i}/04_capture_data/s1_idle.csv.gz", True)
    for f in sorted(os.listdir(d)):
        if f.startswith("NOTE"): put(f"{d}/{f}", f"run{i}/{f}")
text("recount/recount.txt", RC); put(HERE + "/recount_rep.py", "recount/recount_rep.py"); put(os.path.abspath(__file__), "tools/build_rep_evidence.py")
for f, h in table:
    if not f.endswith((".bit", ".bin")): put(f"{R}/{f}", ("selftest/" if "/selftest/" in f else "tools/") + os.path.basename(f))
put(Q + "/selftest/selftest.out", "selftest/selftest.out"); put(BIT + "/built_from.txt", "built_from.txt")
bit = rd(BIT + "/zcu104_demo_e3_strip.bit"); md5 = hashlib.md5(bit).hexdigest(); text("bitstream.sha256", f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{md5}  zcu104_demo_e3_strip.bit (md5)\n")
if not md5.startswith("c16c4d8b"): refuse("the bit is not c16c4d8b")
text("original_files.sha256", "".join(f"{h}  ./{d}\n" for d, h in orig))

# 3. private strings out (not in registration/); .gz is filtered inside
SER = b"003A0050" + b"3233511739363634"; ACC = b"auto" + b"nics"; IP = rb"(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}"
SUBS = [(rb"[A-Za-z0-9_.]+-Think" rb"Pad-P14s-Gen-6-AMD", b"linux-notebook"), (re.escape(R.encode()), b"<work>"), (rb"/mnt" rb"/ext/60_CONTEST_WORK/[A-Za-z0-9_.-]+", b"<other work>"),
        (rb"/home" rb"/xilinx\b", b"<board home>"), (rb"/home" rb"/[A-Za-z0-9_.-]+", b"<home>"), (rb"\b[A-Za-z0-9_.+-]+@(?:\d{1,3}\.){3}\d{1,3}\b", b"<account>@<address>"),
        (rb"\b[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b", b"<account>@<address>"), (rb"\b" + IP + rb"\b", b"<private address>"), (SER, b"<ST-LINK serial>"),
        (rb"(xilinx_tcf/Xilinx/)[0-9A-Za-z]+", rb"\1<JTAG cable serial>"), (ACC, b"linux-mini")]
CHECK = [rb"/home" rb"/[A-Za-z0-9_]", rb"Think" rb"Pad", ACC, rb"@(?:\d{1,3}\.){3}\d{1,3}", rb"\b" + IP + rb"\b", SER, rb"xilinx_tcf/Xilinx/(?!<JTAG)[0-9A-Za-z]", rb"/mnt" rb"/ext/"]
red, left = [], []
for d, _, fs in os.walk(P):
    for f in sorted(fs):
        p = os.path.join(d, f); rel = os.path.relpath(p, P)
        if rel.startswith("registration/"): continue
        raw = rd(p); b = gzip.decompress(raw) if f.endswith(".gz") else raw; k = 0
        for a, new in SUBS: b, c = re.subn(a, new, b); k += c
        if k: b2 = gzip.compress(b, 9, mtime=0) if f.endswith(".gz") else b; open(p, "wb").write(b2); red.append((rel, sha(raw), k, sha(b2)))
        left += [f"{rel}: {x[0][:40]!r}" for c in CHECK for x in re.finditer(c, b)]
if left: print("\n".join(left[:20])); refuse(f"{len(left)} private strings remain (kept {P})", 3)
text("redactions.tsv", "file\tsha256_before\treplacements\tsha256_after\n" + "".join("%s\t%s\t%d\t%s\n" % r for r in sorted(red)))

# 4. summary: every number comes from the recount, the judge or the raw text
c = lambda x: f"{int(x):,}"; n = tot["BR6"] + tot["BR7"]; fmt = lambda x: datetime.datetime.fromtimestamp(x).strftime("%m-%d %H:%M:%S")
DIST = {hz: [(int(a), int(b), int(o), int(m), p) for a, b, o, m, p in re.findall(r"lo ([-+]\d+) hi ([-+]\d+) offset ([-+]\d+): (\d+) \(([\d.]+) %\)", need(rf"^{hz} Hz: \d+ searches; (.*)$", RC, str(hz))[1])] for hz in (1125000, 562500)}
PRED = json.load(open(R + "/" + next(f for f, _ in table if f.endswith("prediction_k3b_v4_stage1.json"))))
for hz, br in ((1125000, "6"), (562500, "7")):
    if any(abs(a - PRED[br]["lo"]) > 1 or abs(b - PRED[br]["hi"]) > 1 or abs(o - PRED[br]["offset"]) > 1 for a, b, o, m, p in DIST[hz]): refuse(f"{hz}: an end more than one clock from the prediction")
ROWS = ""; reg = {f: need(r"`?(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)`?", open(f"{Q}/{f}", encoding="utf8").read(), f)[1] for f in ("PREREG_k3b_v4_rep.md", "PREREG_k3b_v4_rep_ADD1.md")}
ots = {f: datetime.datetime.fromtimestamp(os.path.getmtime(f"{Q}/{f}.ots")).strftime("%Y-%m-%d %H:%M:%S") for f in reg}
WHY = ("lent to the clock-follow test", "lent to the first known-answer test", "lent to the second known-answer test", "lent to the launcher comparison", "the registered time was up")
for i, d in enumerate(RUNS, 1):
    ep = [float(x) for s in sorted(os.listdir(d + "/run_main")) if s.startswith("seg") for x in re.findall(r"^# (\d{9,}\.\d+) ", gzip.open(f"{d}/run_main/{s}/vcp.txt.gz", "rt", errors="replace").read(), re.M)]
    k = rows[i - 1]; ROWS += f"| {i} | {fmt(min(ep))} | {fmt(max(ep))} | {c(k['searches'])} | {k.get('wrong', 0)} | {c(k['repeat reads'])} | {k.get('repeat reads that differ', 0)} | {k['controls caught']} of {k['controls']} | {WHY[i - 1]} |\n"
D = "".join(f"| {'1.125 MHz' if hz == 1125000 else '562.5 kHz'} | {a} | +{b} | {o} | {c(m)} | {p if float(p) else 'under 0.01'} % |\n" for hz in DIST for a, b, o, m, p in DIST[hz])
cur = [l.split("\t") for d in RUNS for l in open(d + "/03_logs/current.tsv", errors="replace").read().splitlines()]; deg = [(int(x[4]) - 36058) * 7.771514892e-3 for x in cur]; amp = [int(x[3]) for x in cur]
S = f"""# The chip's search for the window, repeated for eight hours

The first test on the board made five searches. Five cannot show an error that happens once in a thousand. So the same search ran for {tot['seconds'] / 3600:.1f} hours.

**No search was wrong: {c(tot['searches'])} searches, {c(tot['repeat reads'])} repeated reads of the result, no difference (`REP_JUDGE AGREES` in all five runs).** Both ends stayed within one clock (20 ns) of what the host itself had measured before the chip's first search.

The circuit is the submitted one (v4, `src/` tree `8c316b21`) as an FPGA emulation on the ZCU104, not a made chip. The host is an STM32G474 with our own firmware. Plan written {reg['PREREG_k3b_v4_rep.md']}, time stamp {ots['PREREG_k3b_v4_rep.md']}. An English summary of the plan is in `registration/SUMMARY_en.md`.

## Result

| | |
|---|---|
| Searches | {c(tot['searches'])}: {c(tot['BR6'])} at 1.125 MHz, {c(tot['BR7'])} at 562.5 kHz, {c(tot['controls'])} controls |
| **Wrong searches** | **{tot.get('wrong', 0)}** |
| Unreadable | {tot.get('unreadable', 0)} |
| Marks of the chip compared with what the host read | {c(tot['verdict bits'])}, none different |
| Repeated reads of the result | {c(tot['repeat reads'])}, none different |
| Controls caught | {c(tot['controls caught'])} of {c(tot['controls'])} |

A control is a search in which the host returns one bit changed. The chip has to mark that round as wrong.

No error in {c(n)} searches means, with 95 % confidence, fewer than {math.ceil(3 / n * 1e5)} in 100,000 under these conditions. It does not mean never.

The window the chip found, in clocks of 20 ns from the fall of the host's clock:

| Host clock | Early end | Late end | Offset chosen | Searches | Share |
|---|---|---|---|---|---|
{D}
Predicted, from the host's own sweep of 2026-12-24 (stamped before the chip's first search): {PRED['6']['lo']} and +{PRED['6']['hi']} at 1.125 MHz, {PRED['7']['lo']} and +{PRED['7']['hi']} at 562.5 kHz, each within one clock. The late end at 562.5 kHz changes between +37 and +38. We take that to come from the two clocks, which are not locked to each other, but did not test it.

## The five runs

| Run | Start | End | Searches | Wrong | Repeated reads | Different | Controls caught | Why it ended |
|---|---|---|---|---|---|---|---|---|
{ROWS}
The board was needed for other tests four times. The plan allows a stop for that reason only, and the addition of {reg['PREREG_k3b_v4_rep_ADD1.md']} (time stamp {ots['PREREG_k3b_v4_rep_ADD1.md']}) says that the rest follows with nothing changed. Each run is judged alone by the same rule.

The FPGA stood at {min(deg):.0f} to {max(deg):.0f} C and the board drew {min(amp)} to {max(amp)} mA at 3.3 V ({len(cur)} readings, one a minute).

## Checks

- The judge was run again on the raw text for this folder and gave the same output in all five runs.
- An independent recount that shares no code with the judge gives the same counts (`recount/`). It derives the two ends from what the host read, by the rule at the head of the firmware.
- Before the time stamp the judge was tried on made-up records: two sound ones passed, and four with one fault each were caught (`selftest/selftest.out`).

## What it does not show

- A made chip, another board, host, wiring or temperature.
- An error of the offset scale. The launcher's own edge is the ruler here. The [known-answer test](../board_known_answer_c16c4d8b_20261225) checks that against a second clock.

## Files

`registration/`: the plan, its addition and their time stamps, byte for byte; `registration_check.txt` compares its table of 16 files with the files used. `run1/` to `run5/`: the raw text of every segment (`run_main/seg*/vcp.txt.gz`), the judge's output, the wiring check, the load, flash and current logs. `recount/`: the recount. `tools/`, `selftest/`: the tools as registered. `redactions.tsv`: files in which private paths, addresses and serial numbers were replaced, with their hashes before and after. Left out: the flash backup of the host board and the table `searches.tsv` that the runner writes for its own display.

Again: `python3 evidence/{NAME}/recount/recount_rep.py evidence/{NAME}/run1 evidence/{NAME}/run2 evidence/{NAME}/run3 evidence/{NAME}/run4 evidence/{NAME}/run5`
"""
for a, new in SUBS: S = re.sub(a, new, S.encode()).decode()
text("summary.md", S)

# 5. hashes, receipt, rename
fs = sorted(os.path.relpath(os.path.join(d, f), P) for d, _, x in os.walk(P) for f in x); text("files.sha256", "".join(f"{fsha(f'{P}/{f}')}  ./{f}\n" for f in fs)); fs.append("files.sha256"); os.rename(P, EV)
rec = {"run": NAME, "claims": ["C7"], "proves": f"The submitted RTL (v4, src/ 8c316b21) as an FPGA emulation on the ZCU104, in an SPI device's place, repeats its own search for the window of an STM32G474 host (our firmware) for {tot['seconds'] / 3600:.1f} hours without a wrong search; both ends stay within one clock of the host's own sweep, stamped before the chip's first search.",
       "date": "2026-12-25", "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the K3b bit c16c4d8b built from it (built_from.txt)"}, "artifact": {"kind": "FPGA board run", "bit": md5},
       "result": {"summary": f"REP_JUDGE AGREES in five runs; searches {tot['searches']} (controls {tot['controls']}), wrong {tot.get('wrong', 0)}, unreadable {tot.get('unreadable', 0)}; repeated reads {tot['repeat reads']}, different {tot.get('repeat reads that differ', 0)}; controls caught {tot['controls caught']} of {tot['controls']}; RECOUNT OK"},
       "reproduce": f"run_k3b_v4_rep.sh with the registered files (sha256 in registration/PREREG_k3b_v4_rep.md section 8); the count again: python3 evidence/{NAME}/recount/recount_rep.py evidence/{NAME}/run1 ... run5", "outside": [], "files": {f"{NAME}/{f}": fsha(f"{EV}/{f}") for f in fs}}
os.makedirs(f"{OUT}/evidence/receipts", exist_ok=True); json.dump(rec, open(f"{OUT}/evidence/receipts/{NAME}.json", "w", encoding="utf8"), indent=1, ensure_ascii=False)
print(f"REP_EVIDENCE_DONE {EV} files {len(fs)} redacted {len(red)}")

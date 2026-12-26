#!/usr/bin/env python3
# 찾기 옆 세 하트(search_beside) 보드 시험의 실행 폴더·개발 폴더·등록 문서로 저장소의 증거 폴더, receipt, evidence/README.md 의 표 한 줄을 만드는 도구(build_evidence_lottery.py 의 꼴, 보드 주소·홈 폴더·일련번호를 가리고 판정기와 둘째 세기를 사본에서 다시 돌려 규칙마다 대조)
"""usage: build_evidence_search_beside.py <repository> <run folder> <development folders, joined by commas> [<runner stdout>] [first=<run folder of a first attempt>] [kit=<folder with PREREG_search_beside_board.md; default search_beside_board>]

The run folder is the one run_beside.sh makes (40_BOARD_EVIDENCE_20261119/search_beside_<bit md5>_<YYYYmmdd_HHMM>):
RESULT_lines.txt, judge_beside.txt, count2_beside.txt, chip_guard.log, 03_logs/, 04_capture_data/, 05_scripts/, run_main/, run_solo/.
The verdict may be DIFFERS: the folder is made all the same, and summary.md names every rule that did not pass, with the judge's line.
Last line: EVIDENCE_DONE <name> ..."""
import datetime, gzip, hashlib, json, os, re, shutil, subprocess, sys, tempfile

a = [x for x in sys.argv[1:] if "=" not in x]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x)
if len(a) < 3:
    sys.exit(__doc__)
repo, run, devs = os.path.abspath(a[0]), a[1].rstrip("/"), [x.rstrip("/") for x in a[2].split(",") if x]
J = "<work>/"; G = J + "GATE/v3v4_20261222/"
KIT = opt.get("kit", G + "board_g474_hw_units_20261226/search_beside_board").rstrip("/"); KA = G + "board_known_answer_20261225"
H = os.path.dirname(os.path.abspath(__file__)); PRE = "PREREG_search_beside_board.md"
m_ = re.search(r"search_beside_([0-9a-f]{8})_(\d{8})_\d{4}$", run)
if not m_:
    sys.exit("the run folder is not named search_beside_<bit md5>_<YYYYmmdd_HHMM>: " + run)
DAY = m_.group(2); NAME = "board_search_beside_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"
if os.path.exists(EV):
    shutil.rmtree(EV)
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read()
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"),
        (re.compile(rb"<bench PC>"), b"<bench PC>"), (re.compile(rb"<work>"), b"<work>"), (re.compile(rb"<home>\b"), b"<home>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>")]
LIMIT = 1_000_000
orig, red, split = [], [], []


def put(src, dst, gz=False):
    """copy src to EV/dst: personal strings replaced (not in registration/), gzip when asked, a .gz over 1 MB cut into gzip members"""
    b = rd(src); c, n = b, 0
    if not dst.startswith("registration/"):
        if dst.endswith(".gz"):
            t = gzip.decompress(b)
            for p, r in SUBS: t, k = p.subn(r, t); n += k
            if n: c = gzip.compress(t, 9, mtime=0)
        else:
            for p, r in SUBS: c, k = p.subn(r, c); n += k
    os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True); orig.append(f"{sha(b)}  ./{dst}")
    if n: red.append(f"{dst}\t{sha(b)}\t{n}\t{sha(c)}")
    if gz: dst += ".gz"; c = gzip.compress(c, 9, mtime=0)
    if dst.endswith(".gz") and len(c) > LIMIT:
        t = gzip.decompress(c); ls = t.splitlines(True); parts, cur = [], []
        per = max(1, len(ls) * (LIMIT * 8 // 10) // len(c))
        for i in range(0, len(ls), per):
            parts.append(gzip.compress(b"".join(ls[i:i + per]), 9, mtime=0))
        for i, pc in enumerate(parts):
            open(f"{EV}/{dst}.{i:02d}", "wb").write(pc)
        split.append((dst, len(parts)))
        return
    open(f"{EV}/{dst}", "wb").write(c)


def folder(base, dst, full=True):
    for f in ("RESULT_lines.txt", "judge_beside.txt", "count2_beside.txt", "chip_guard.log"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    for sub in ("03_logs", "run_main", "run_solo", "04_capture_data"):
        for f in sorted(os.listdir(f"{base}/{sub}")) if os.path.isdir(f"{base}/{sub}") else ():
            q = f"{base}/{sub}/{f}"
            if not os.path.isfile(q):
                continue
            if f == "g474_flash_before.bin":
                orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
            if f.endswith(".ila") or (not full and f.startswith("s1_idle")):
                orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (Vivado ILA file{'' if f.endswith('.ila') else ' of a development run'}: not copied)"); continue
            put(q, f"{dst}/{sub}/{f}", gz=not f.endswith(".gz") and os.path.getsize(q) > 1_000_000)


for f in (PRE, PRE + ".ots"):
    if os.path.exists(f"{KIT}/{f}"): put(f"{KIT}/{f}", "registration/" + f)
for f in sorted(os.listdir(KIT)):
    if re.match(r"PREREG_search_beside_board_ADD.*\.md(\.ots)?$", f): put(f"{KIT}/{f}", "registration/" + f)
STAMPED = os.path.exists(f"{KIT}/{PRE}.ots")
folder(run, "run")
if "first" in opt: folder(opt["first"].rstrip("/"), "first_attempt")
for d in devs: folder(d, "development/" + re.sub(r"search_beside_dev_[0-9a-f]{8}_", "", os.path.basename(d)), full=False)
if len(a) > 3: put(a[3], "run/runner_stdout.txt")
for f in sorted(os.listdir(run + "/05_scripts")):
    if f.startswith(PRE[:-3]): continue
    put(f"{run}/05_scripts/{f}", "tools/" + f)
for f in ("make_images.py", "prediction_summary.txt", "make_hashes.py", "PLAN_board.md", "desk_result.txt", "sim/test_beside_board.py", "sim/summarize.py", "sim/compare_gaps.py", "desk/pe_demo.py", "desk/run_desk.sh"):
    if os.path.exists(f"{KIT}/{f}") and not os.path.exists(f"{EV}/tools/{f}"): put(f"{KIT}/{f}", "tools/" + f)
put(H + "/build_evidence_search_beside.py", "tools/build_evidence_search_beside.py")
bit = rd(J + "02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b") and m.startswith(m_.group(1))
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")


# the registered judge, judge_ka.py and the second count once more, on this copy (a cut .gz joined in a temporary folder)
def path_of(rel):
    q = f"{EV}/{rel}"
    if os.path.exists(q):
        return q
    ps = sorted(x for x in os.listdir(os.path.dirname(q)) if x.startswith(os.path.basename(q) + "."))
    if not ps:
        return q
    tq = f"{TMP}/{rel.replace('/', '_')}"; b = b"".join(rd(f"{os.path.dirname(q)}/{x}") for x in ps)
    # 원래 이름이 .gz 가 아닌데 크기 때문에 압축한 기록이면 판정기가 읽게 풀어 둠
    if ps == [os.path.basename(q) + ".gz"] and not rel.endswith(".gz"):
        b = gzip.decompress(b)
    open(tq, "wb").write(b); return tq


TMP = tempfile.mkdtemp(prefix="beside_ev_", dir=os.environ.get("TMPDIR"))
T, C4 = EV + "/tools", "run/04_capture_data"
CAPS = [f"{C4}/beside_cap_{r}.jsonl" for r in ("joint", "solo_uart", "solo_i2c", "ctl_nop")]
need = [f"{T}/judge_search_beside.py", f"{T}/count2_beside.py", f"{T}/ka_common.py", f"{T}/judge_ka.py", f"{T}/prediction_beside_board.json", f"{T}/images_beside.json"]
assert all(os.path.exists(x) for x in need), "missing in 05_scripts: " + str([os.path.basename(x) for x in need if not os.path.exists(x)])
os.makedirs(EV + "/rerun"); os.makedirs(EV + "/recount")
env = dict(os.environ, KA_DIR=T, PYTHONDONTWRITEBYTECODE="1")
jcmd = [sys.executable, "-B", f"{T}/judge_search_beside.py", "--pred", f"{T}/prediction_beside_board.json", "--images", f"{T}/images_beside.json", "--together", path_of(f"{C4}/beside_together.jsonl")]
for c in CAPS: jcmd += ["--cap", path_of(c)]
jcmd += ["--ka-solo", path_of("run/run_solo/vcp.txt.gz"), "--ka-joint", path_of("run/run_main/vcp.txt.gz"), "--ka-judge", path_of("run/run_main/judge.txt")]
r = subprocess.run(jcmd, capture_output=True, text=True, env=env); JOUT = r.stdout + r.stderr
open(EV + "/rerun/judge_beside.txt", "w").write(JOUT)
orig_j = open(f"{run}/judge_beside.txt").read() if os.path.exists(f"{run}/judge_beside.txt") else None
SAME_J = orig_j == JOUT
k = subprocess.run([sys.executable, "-B", f"{T}/judge_ka.py", "--tsv", f"{TMP}/trials.tsv", path_of("run/run_main/vcp.txt.gz")], capture_output=True, text=True, env=env); KOUT = k.stdout + k.stderr
open(EV + "/rerun/judge_ka.txt", "w").write(KOUT)
SAME_K = KOUT == open(f"{run}/run_main/judge.txt").read()
tsv0 = f"{run}/run_main/trials.tsv"
SAME_T = None if not os.path.exists(tsv0) or not os.path.exists(f"{TMP}/trials.tsv") else rd(tsv0) == rd(f"{TMP}/trials.tsv")
open(EV + "/rerun/same.txt", "w").write(
    ("yes" if SAME_J else "NO") + ": judge_search_beside.py run again on this copy prints " + ("the same lines as" if SAME_J else "other lines than") + " run/judge_beside.txt\n"
    + ("yes" if SAME_K else "NO") + ": judge_ka.py run again on run/run_main/vcp.txt.gz prints " + ("the same lines as" if SAME_K else "other lines than") + " run/run_main/judge.txt\n"
    + ("" if SAME_T is None else ("yes" if SAME_T else "NO") + ": and writes " + ("the same" if SAME_T else "another") + " trials.tsv\n"))
c = subprocess.run([sys.executable, "-I", "-B", f"{T}/count2_beside.py", f"{T}/prediction_beside_board.json", path_of(f"{C4}/beside_together.jsonl"), path_of("run/run_solo/vcp.txt.gz"),
                    path_of("run/run_main/vcp.txt.gz"), path_of("run/run_main/judge.txt")] + [path_of(x) for x in CAPS], capture_output=True, text=True)
COUT = c.stdout + c.stderr; open(EV + "/recount/count2_beside.txt", "w").write(COUT)
SAME_C = os.path.exists(f"{run}/count2_beside.txt") and open(f"{run}/count2_beside.txt").read() == COUT
shutil.rmtree(TMP)

# rule lines of the judge, rule by rule against the lines of the second count
LINES = [(mm.group(1), mm.group(2), mm.group(3)) for mm in re.finditer(r"^(PASS|FAIL) (R\d[^:]*): (.*)$", JOUT, re.M)]
JV = (re.search(r"^BESIDE_JUDGE (\w+) (\d+) of (\d+)", JOUT, re.M) or re.search("()()()", "")).groups()
CV = (re.search(r"^COUNT2 (AGREES|DIFFERS) (\d+) of (\d+)", COUT, re.M) or re.search("()()()", "")).groups()
C2 = [(mm.group(1).strip(), mm.group(2)) for mm in re.finditer(r"^COUNT2 (ok   |WRONG) (.*)$", COUT, re.M)]
MAP = {"R1 KA_JUDGE": ["judge_ka.py line"], "R2 alone=together": ["open settings"], "R3 capture together_start": ["t_start:"], "R3 capture together_end": ["t_end:"],
       "R3 capture joint": ["joint:"], "R3 capture solo_uart": ["solo_uart:"], "R3 capture solo_i2c": ["solo_i2c:"], "R3 joint=alone": ["board joint against board alone"],
       "R4 control": ["ctl_nop:", "control:"], "R5 late": ["late flags"], "R6 refill": ["refill"], "R7 pads": ["PADS[15:8]"]}
cmp_rows, NDIFF, NRULED = [], [], 0
for v, name, text in LINES:
    keys = MAP.get(name)
    if not keys:
        cmp_rows.append(f"{name}\t{v}\tnot ruled\tnot ruled"); continue
    got = [ok for ok, t in C2 if any(t.startswith(x) for x in keys)]
    c2 = "none" if not got else "ok" if all(x == "ok" for x in got) else "WRONG"
    same = (v == "PASS") == (c2 == "ok"); NRULED += 1
    if not same: NDIFF.append(name)
    cmp_rows.append(f"{name}\t{v}\t{c2}\t{'same' if same else 'DIFFERENT'}")
open(EV + "/recount/compare.txt", "w").write("# rule line of judge_search_beside.py, its verdict, the lines of count2_beside.py for it (ok or WRONG), same\n" + "\n".join(cmp_rows)
                                            + f"\n# {NRULED - len(NDIFF)} of {NRULED} rule lines the same; {len(LINES) - NRULED} not ruled by the second count\n")
RULES = ["R0", "R1", "R2", "R3", "R4", "R5", "R6", "R7"]
BYR = {rr: [x for x in LINES if x[1].split()[0] == rr] for rr in RULES}
RV = {rr: ("PASS" if BYR[rr] and all(x[0] == "PASS" for x in BYR[rr]) else "FAIL" if BYR[rr] else "MISSING") for rr in RULES}
BAD = [rr for rr in RULES if RV[rr] != "PASS"]
verdict = JV[0] or "NONE"; c2v = CV[0] or "NONE"
SHOWN = verdict == "AGREES" and c2v == "AGREES" and not NDIFF and not BAD

# registration table against the files that ran
tab = re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|$", open(f"{KIT}/{PRE}", encoding="utf8").read(), re.M); out, ok = [], 0
for n, h in tab:
    p = re.sub(r" \(.*\)$", "", n).strip(); q = f"{run}/05_scripts/{os.path.basename(p)}"
    cand = [x for x in (q, f"{KIT}/{p}", f"{KA}/{p}") if os.path.exists(x)]
    got = sha(bit) if p.endswith(".bit") else sha(rd(cand[0])) if cand else ""
    where = "" if p.endswith(".bit") or (cand and cand[0] == q) else "   (not in the run's copy; checked in the kit)" if cand and cand[0].startswith(KIT) else "   (not in the run's copy; checked in the sealed folder)" if cand else "   (not found)"
    good = got == h; ok += good; out.append(f"{'OK ' if good else 'BAD'} {h}  {n}{where}")
open(EV + "/registration_check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran" + ("" if STAMPED else "; the registration has no time stamp proof (.ots) in the kit") + "\n" + "\n".join(out) + "\n")
for dst, n in split:
    orig.append(f"{'-' * 64}  ./{dst}   (cut into {n} gzip members {os.path.basename(dst)}.00 to .{n - 1:02d}, each under 1 MB; join them with cat)")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n")
open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# the text: every number below comes from the judge's lines (JOUT, judge.txt) or the second count (COUT)
pre_txt = open(f"{KIT}/{PRE}", encoding="utf8").read()
st = re.search(r"등록 시각[^`]*`(\d{4}-\d\d-\d\d \d\d:\d\d(?::\d\d)?)", pre_txt)
stamp = st.group(1) if st else datetime.datetime.fromtimestamp(os.stat(f"{KIT}/{PRE}.ots").st_mtime).strftime("%Y-%m-%d %H:%M:%S") if STAMPED else None
tt = lambda f: datetime.datetime.fromtimestamp(os.stat(f"{run}/{f}").st_mtime).strftime("%H:%M") if os.path.exists(f"{run}/{f}") else "?"
t0, t1 = tt("03_logs/load.txt"), tt("judge_beside.txt")
LT = {x[1]: x[2] for x in LINES}
g = lambda pat, s, d=None: (re.search(pat, s).groups() if re.search(pat, s) else d)
KAJ = open(f"{run}/run_main/judge.txt", encoding="utf8").read()
ka_line = ([l for l in KAJ.splitlines() if l.startswith("KA_JUDGE")] or ["no KA_JUDGE line"])[-1]
hidden = g(r"숨긴 시험 (\d+), 못 읽음 (\d+)", KAJ, ("?", "?"))
r2 = g(r"64 open settings (\d+)/(\d+) rows, largest \|dlo\| (\S+) \|dhi\| (\S+), settings over 1 clock (\d+)", LT.get("R2 alone=together", ""), None)
r6 = g(r"rounds (\d+), I2C replies right (\d+) .*?, wrong (\d+), host errors (\d+)", LT.get("R6 refill", ""), None)
r7 = g(r"read back in (\d+) of (\d+) logs", LT.get("R7 pads", ""), None)
same_ends = bool(r2) and r2[2] == "0" and r2[3] == "0"
fmt = lambda x: f"{int(x):,}" if str(x).isdigit() else str(x)
WHAT = {"R0": "The chip image: core 0 holds the sealed search program word for word (words 0 to 273)",
        "R1": "The sealed test's own judge (`judge_ka.py`, unchanged) on the run with all four harts",
        "R2": "The search alone and with the three others: the same 64 open settings, both ends within one clock of each other",
        "R3": "The chip's capture of P4 to P7, at the start and the end of the run with all four harts and in three short runs: every edge of each UART frame and I2C transaction at the clock the simulation predicted, the bytes right; the board's run of all four the same as its runs of each side alone",
        "R4": "Control: one `nop` before the target's ACK must move the I2C edges, and only them",
        "R5": "Late flags at the end: none on core 0; on core 1 only the I2C controller's wait for the host",
        "R6": f"During the {fmt(hidden[0])} hidden trials: every I2C reply right in every refill round, no host error",
        "R7": "The host's pins do not hold P4 to P7: PADS[15:8] read back as 0 in every log"}
cnt = lambda rr: f"{sum(x[0] == 'PASS' for x in BYR[rr])} of {len(BYR[rr])} lines" if len(BYR[rr]) > 1 else ""
short = lambda rr: "; ".join(re.sub(r"\s+", " ", x[2])[:150].replace("|", "\\|") for x in BYR[rr][:1]) if rr != "R3" else ("every capture as predicted" if RV[rr] == "PASS" else "; ".join(f"`{x[1]}`" for x in BYR[rr] if x[0] != "PASS"))
c2col = lambda rr: "not ruled" if rr == "R0" else ("same" if not [x for x in NDIFF if x.split()[0] == rr] else "**different**")
RT = "\n".join(f"| {rr} | {WHAT[rr]} | **{RV[rr]}**{' (' + cnt(rr) + ')' if cnt(rr) else ''} | {short(rr) if BYR[rr] else 'no line from the judge'} | {c2col(rr)} |" for rr in RULES)
if SHOWN:
    ends = "the same two ends as alone in all 64 open settings" if same_ends else f"two ends within one clock of those found alone in all 64 open settings (largest difference {r2[2]} and {r2[3]} clocks)"
    head = (f"Yes. While one hart searched for the moment at which the STM32G474 host reads, the other three ran a UART sender, an I2C controller and an I2C target, and the search found {ends}; "
            "every UART and I2C edge that the chip recorded came at the clock the simulation predicted. On the FPGA board, not only in simulation.")
else:
    SHORT = {"R0": "the chip image", "R1": "the sealed test's judge", "R2": "alone against together", "R3": "the captured edges against the prediction",
             "R4": "the control", "R5": "the late flags", "R6": "the refill rounds", "R7": "the host's pins"}
    why = ", ".join(f"{rr} ({SHORT[rr]})" for rr in BAD) or "none"
    head = (f"Not shown. The board run failed rule{'s' if len(BAD) > 1 else ''} {why}" if BAD else "Not shown.") + \
           (f"; the second count differs from the judge on {', '.join(NDIFF)}" if NDIFF else "") + (f"; the second count says {c2v}" if c2v != "AGREES" and not NDIFF and not BAD else "") + \
           ". So this run does not show that the search keeps its answer on the board while three harts run other protocols."
FAILS = "" if not (BAD or NDIFF) else "## Rules that did not pass\n\n" + "".join(f"- `{x[1]}`: **{x[0]}**. The judge's line: `{x[2][:600]}`\n" for x in LINES if x[0] != "PASS") + \
    "".join(f"- `{rr}`: no line from the judge\n" for rr in RULES if RV[rr] == "MISSING") + \
    "".join(f"- `{x}`: the judge and the second count do not say the same (`recount/compare.txt`)\n" for x in NDIFF) + \
    "\nA rule that failed stays failed (registration, section 5): the result is not counted as shown.\n\n"
CUT = "" if not split else "first join the cut files: " + "; ".join(f"`cat {d}.?? > {d}`" for d, n in split) + ". "
hd = lambda s: s if s else "not stamped"
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}

**The question.** The chip has four harts. On 2026-12-25 hart 0 alone found the moment at which an STM32G474 host reads, in a sealed test ([`board_known_answer_c16c4d8b_20261225`](../board_known_answer_c16c4d8b_20261225/summary.md)). In simulation the search gave the same answers while the other three harts ran other protocols ([`search_beside_three_20261226`](../search_beside_three_20261226/README.md)). Does that hold on the FPGA board too?

**The answer.** {head}

**Result: `BESIDE_JUDGE {verdict}`** ({JV[1] or '?'} of {JV[2] or '?'} rule lines pass); the second count says `COUNT2 {c2v}` ({CV[1] or '?'} of {CV[2] or '?'}). The sealed test's judge on the same run: `{ka_line}`. The chip is the submitted design in an FPGA, not silicon.

| Rule | What it asks | Result | The judge's line | Second count |
|---|---|---|---|---|
{RT}

{FAILS}## What ran on the chip

| Hart | Program | Pins |
|---|---|---|
| 0 | the search of the sealed test, `spi_device_pel_auto2.pe`, unchanged | P0 to P3, to the host |
| 1 | a UART sender (`firmware/uart.pe`), 500 kbit/s | P4 |
| 2 | an I2C controller (`firmware/i2c_master.pe`) | P5 (SCL), P6 (SDA) |
| 3 | an I2C target at address 0x42 (`firmware/i2c_target.pe`, its delay input tied to 0) | P5, P6 |

Harts 2 and 3 talk to each other on the same two open-drain lines; the chip joins them as a wired AND. The host and its program are those of the sealed test: {fmt(hidden[0])} hidden trials, {fmt(hidden[1])} unreadable. In one session the search ran alone with the sealed image (64 open settings), then the chip ran four short capture runs, then all four harts together through the whole sealed test.

## What this does not show

- P4 to P7 do not go to any pin of the board. They were seen only by the chip's own capture memory (512 changes and the time between them), so no device of another maker received the UART or the I2C. The I2C target is hart 3 of the same chip; nobody received the UART.
- The capture records the pad model of the FPGA after the chip's input synchronizer, so the lines pass once through the FPGA wrapper.
- Only the edges inside each UART frame and each I2C transaction are compared. When a transaction starts depends on the host's software, so the time between protocols is not compared.
- The I2C target is not the file of `firmware/` byte for byte: its four `gpi r3` were changed to `ldi r3, 0`, because on this board that input is the host's MOSI.
- The I2C write of each capture run was given while the controller (hart 2) was paused, so the captures do not show a controller that waits for late host bytes. That happens in the refill rounds during the hidden trials, where only the values of the replies are checked.
- The UART bytes of the refill rounds are received by nobody. That the UART was right during the run rests on the captures at its start and its end.
- In simulation hart 3 sent DShot600; on the board it is the I2C target, so that the controller has a partner. The simulation result is not used here.
- One board, one host, one room temperature. An FPGA emulation of the v4 RTL, not the chip.

## How it was done

- The rules, the prediction and the files were fixed in the [registration](registration/{PRE}) (in Korean) before the run; its time stamp: {hd(stamp)}. The bit was loaded at {t0} and the judge spoke at {t1} (KST), on {DAY[:4]}-{DAY[4:6]}-{DAY[6:]}. Run once{', after a first attempt (`first_attempt/`)' if 'first' in opt else ''}.
- The prediction is a simulation of the same RTL with the same sequence of host commands ([tools/sim/test_beside_board.py](tools/sim/test_beside_board.py), [tools/prediction_beside_board.json](tools/prediction_beside_board.json), [tools/prediction_summary.txt](tools/prediction_summary.txt)).
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, md5 `{m[:8]}`.
- The judge run again on this copy prints {'the same lines' if SAME_J else '**other lines**'} as in the run; `judge_ka.py` run again prints {'the same lines' if SAME_K else '**other lines**'} ([`rerun/`](rerun/same.txt)).
- A second count, which shares no code with the judge ([tools/count2_beside.py](tools/count2_beside.py)), reads the captures clock by clock and the host's raw text with its own patterns. It says `COUNT2 {c2v}`, and it agrees with the judge on {NRULED - len(NDIFF)} of the {NRULED} rule lines it rules on ([`recount/compare.txt`](recount/compare.txt)); it does not rule on R0, the image check. Run again here it prints {'the same lines as' if SAME_C else '**other lines than**'} in the run.
- `registration_check.txt`: {ok} of {len(tab)} files of the registration table are the ones that ran.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its time stamp proof |
| `run/` | the run: the host's raw text (`run_main/` with all four harts, `run_solo/` alone), the board's logs (`03_logs/`), the chip's captures (`04_capture_data/`), both judges, the second count |
| `development/` | the development runs before the registration; not used for any claim |
| `rerun/`, `recount/` | the judges run again on this copy; the second count and its comparison with the judge, rule by rule |
| `tools/` | the registered files, the sealed test's tools as they ran, the simulation and the desk test |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: {CUT}`KA_DIR=tools python3 tools/judge_search_beside.py --pred tools/prediction_beside_board.json --images tools/images_beside.json --together run/04_capture_data/beside_together.jsonl {' '.join('--cap ' + x for x in CAPS)} --ka-solo run/run_solo/vcp.txt.gz --ka-joint run/run_main/vcp.txt.gz --ka-judge run/run_main/judge.txt` and `python3 tools/count2_beside.py tools/prediction_beside_board.json run/04_capture_data/beside_together.jsonl run/run_solo/vcp.txt.gz run/run_main/vcp.txt.gz run/run_main/judge.txt {' '.join(CAPS)}`. The bit is not copied (`bitstream.sha256`).
""")
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
res = f"BESIDE_JUDGE {verdict}, COUNT2 {c2v}" + ("" if not BAD else f" (failed: {', '.join(BAD)})") + ("" if not NDIFF else f" (the two counts differ on {', '.join(NDIFF)})")
proves = ("While hart 0 of the submitted RTL (an FPGA emulation) searched for the read moment of an STM32G474 host through the sealed test, harts 1 to 3 ran a UART sender, an I2C controller and an I2C target; "
          + (f"the search's ends matched its run alone within one clock in {r2[0] if r2 else '?'} of 64 open settings, every captured UART and I2C edge came at the predicted clock: {res}" if SHOWN else f"not shown on the board: {res}"))
rec = {"run": NAME, "claims": ["C2", "C7"], "proves": proves, "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"},
       "artifact": {"kind": "FPGA board run", "bit": m}, "result": {"summary": res, "ka_judge": ka_line},
       "reproduce": "tools/run_beside.sh with the registered files; tools/judge_search_beside.py and tools/count2_beside.py on run/", "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))

# one row of the table in evidence/README.md, right after the row of the simulation
line = (f"| `{NAME}` | C2, C7 | The search of the sealed test on hart 0 while harts 1 to 3 run a UART sender, an I2C controller and an I2C target, on the FPGA board against the STM32G474 host; "
        f"the chip's capture of P4 to P7 compared edge by edge with the simulation, the search's ends with its run alone in the same session; rules registered before the run | bit `c16c4d8b`, `src/` `8c316b21` | "
        + (f"{res}: {r2[0] if r2 else '?'} of 64 open settings with both ends within one clock of the run alone (largest difference {r2[2] if r2 else '?'} and {r2[3] if r2 else '?'} clocks); every captured UART and I2C edge at the predicted clock; {ka_line.split(' ', 2)[2] if ka_line.count(' ') > 1 else ka_line}"
           + (f"; {fmt(r6[0])} refill rounds, every I2C reply right" if r6 else "") if SHOWN else f"{res}") + " |")
R = open(f"{repo}/evidence/README.md", encoding="utf8").read().split("\n")
R = [x for x in R if not x.startswith(f"| `{NAME}` |")]
at = [i for i, x in enumerate(R) if x.startswith("| `search_beside_three_20261226` |")]
R.insert(at[0] + 1 if at else max(i for i, x in enumerate(R) if x.startswith("| `board_")) + 1, line)
open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(R))
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > LIMIT]
print("EVIDENCE_DONE", NAME, "files", len(fl), "redacted", len(red), "cut", len(split), "verdict", verdict, "count2", c2v, "shown", "yes" if SHOWN else "no", "failed", ",".join(BAD) or "none",
      "rerun_same", "yes" if SAME_J and SAME_K else "NO", "count2_same", "yes" if SAME_C else "NO", "compare", f"{NRULED - len(NDIFF)}/{NRULED}", "registration", f"{ok}/{len(tab)}", "stamped", "yes" if STAMPED else "NO", "over 1 MB:", big or "none")

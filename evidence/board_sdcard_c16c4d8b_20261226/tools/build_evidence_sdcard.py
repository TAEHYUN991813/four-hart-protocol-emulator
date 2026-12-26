#!/usr/bin/env python3
# SD 카드 보드 시험(고치지 않은 Zephyr SPI-SD 드라이버가 호스트, 칩이 카드)의 실행 폴더·개발 폴더·등록 문서로 저장소의 증거 폴더, receipt, evidence/README.md 의 표 한 줄을 만드는 도구(build_evidence_lottery.py 의 꼴, 개인 정보를 가리고 판정기와 둘째 세기를 사본에서 다시 돌림, Zephyr 소스는 넣지 않음)
"""usage: build_evidence_sdcard.py <repository> <run folder> <development folders, joined by commas> [<runner stdout>] [first=<run folder of a first attempt that a tool ended>] [kit=<folder with PREREG_sdcard.md and its .ots; default the director's board/>]

The run folder is the one run_sdcard.sh makes (40_BOARD_EVIDENCE_20261119/sdcard_<bit md5>_<YYYYmmdd_HHMM>): RESULT_lines.txt, judge.txt,
recount.txt, chip_guard.log, 03_logs/, 04_capture_data/, 05_scripts/ (board/... and host/images/max_*/zephyr.bin, paths as in the
registration's table), run_main/ (<row>.txt, <row>.raw, <row>_board.txt, <row>.out). Development folders are sdcard_dev_<md5>_<time>.
The verdict may be FAIL: the folder is made all the same, and summary.md names every row that did not pass, with the judge's line.
The source of Zephyr is not copied (zephyr.md: version, commit, license). A zephyr.bin over 1 MB is not copied either, only its SHA-256.
Last line: EVIDENCE_DONE <name> ..."""
import datetime, gzip, hashlib, json, os, re, shutil, subprocess, sys, tempfile

a = [x for x in sys.argv[1:] if "=" not in x]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x)
if len(a) < 3:
    sys.exit(__doc__)
repo, run, devs = os.path.abspath(a[0]), a[1].rstrip("/"), [x.rstrip("/") for x in a[2].split(",") if x]
J = "<work>/"; G = J + "GATE/v3v4_20261222/"
SD = G + "sdcard_host_search_director_20261226"
KIT = opt.get("kit", SD + "/board").rstrip("/"); H = os.path.dirname(os.path.abspath(__file__)); PRE = "PREREG_sdcard.md"
m_ = re.search(r"sdcard_([0-9a-f]{8})_(\d{8})_\d{4}$", os.path.basename(run))
if not m_:
    sys.exit("the run folder is not named sdcard_<bit md5>_<YYYYmmdd_HHMM>: " + run)
DAY = m_.group(2); NAME = "board_sdcard_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"
if os.path.exists(EV):
    shutil.rmtree(EV)
ZV, ZC, ZL = "v4.5.1", "4e66dbffab0d56bca34990519c5d1cdcc98dcf36", "Apache-2.0"
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read()
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"),
        (re.compile(rb"<bench PC>"), b"<bench PC>"), (re.compile(rb"<work>"), b"<work>"), (re.compile(rb"<home>\b"), b"<home>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>")]
LIMIT = 1_000_000
orig, red, held = [], [], []


def put(src, dst, gz=False):
    """copy src to EV/dst: personal strings replaced (not in registration/), gzip when asked or when the file is over 1 MB"""
    b = rd(src); c, n = b, 0
    if not dst.startswith("registration/"):
        for p, r in SUBS: c, k = p.subn(r, c); n += k
    os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True); orig.append(f"{sha(b)}  ./{dst}")
    if n: red.append(f"{dst}\t{sha(b)}\t{n}\t{sha(c)}")
    if gz or len(c) > LIMIT:
        dst += ".gz"; c = gzip.compress(c, 9, mtime=0)
    open(f"{EV}/{dst}", "wb").write(c)


def folder(base, dst, full=True):
    for f in ("RESULT_lines.txt", "judge.txt", "recount.txt", "chip_guard.log"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    for sub in ("03_logs", "run_main") + (("04_capture_data",) if full else ()):
        for f in sorted(os.listdir(f"{base}/{sub}")) if os.path.isdir(f"{base}/{sub}") else ():
            q = f"{base}/{sub}/{f}"
            if not os.path.isfile(q):
                continue
            if f == "g474_flash_before.bin":
                orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
            if f.endswith(".ila"):
                orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (Vivado ILA file: not copied)"); continue
            # the run's own logs stay plain up to 1 MB, so that the judge and the second count read them as they are
            put(q, f"{dst}/{sub}/{f}", gz=(sub == "04_capture_data" or not full) and os.path.getsize(q) > 400_000)


for f in (PRE, PRE + ".ots"):
    if os.path.exists(f"{KIT}/{f}"): put(f"{KIT}/{f}", "registration/" + f)
STAMPED = os.path.exists(f"{KIT}/{PRE}.ots")
folder(run, "run")
if "first" in opt: folder(opt["first"].rstrip("/"), "first_attempt")
for d in devs: folder(d, "development/" + re.sub(r"^.*sdcard_dev_[0-9a-f]{8}_", "", os.path.basename(d)), full=False)
DIAG = opt.get("diag", "").rstrip("/")
if DIAG: folder(DIAG, "development/diag_" + re.sub(r"^.*_dev_[0-9a-f]{8}_", "", os.path.basename(DIAG)), full=False)
# a development run whose program of the microcontroller differs from the registered one: that program goes with it, to show what was fixed
for d in devs + ([DIAG] if DIAG else []):
    q = f"{d}/05_scripts/board/g474/main_truth.c"
    if os.path.exists(q) and os.path.exists(f"{run}/05_scripts/board/g474/main_truth.c") and rd(q) != rd(f"{run}/05_scripts/board/g474/main_truth.c"):
        put(q, ("development/diag_" + re.sub(r"^.*_dev_[0-9a-f]{8}_", "", os.path.basename(d)) if d == DIAG else "development/" + re.sub(r"^.*sdcard_dev_[0-9a-f]{8}_", "", os.path.basename(d))) + "/main_truth.c")
if len(a) > 3: put(a[3], "run/runner_stdout.txt")
S5 = run + "/05_scripts"
for d, _, fs in sorted(os.walk(S5)):
    for f in sorted(fs):
        q = f"{d}/{f}"; rel = os.path.relpath(q, S5)
        if f == "zephyr.bin" and os.path.getsize(q) > LIMIT:
            held.append((rel, sha(rd(q)), os.path.getsize(q))); orig.append(f"{held[-1][1]}  ./tools/{rel}   (Zephyr image over 1 MB: not copied, zephyr.md says how to build it)"); continue
        put(q, "tools/" + rel)
for f in ("host/sdslot.overlay", "host/sdslot.conf", "host/build.sh", "host/images/SHA256SUMS", "board/register_sdcard.py", "board/test_judge.py", "board/dry_run.sh"):
    if os.path.exists(f"{SD}/{f}") and not os.path.exists(f"{EV}/tools/{f}"): put(f"{SD}/{f}", "tools/" + f)
put(H + "/build_evidence_sdcard.py", "tools/build_evidence_sdcard.py")
bit = rd(J + "02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b") and m.startswith(m_.group(1))
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")

# Zephyr: what ran and where it comes from; its source is not here
ZB = sorted(os.path.relpath(os.path.join(d, f), S5) for d, _, fs in os.walk(S5) for f in fs if f == "zephyr.bin")
open(EV + "/zephyr.md", "w", encoding="utf8").write(f"""# The host: Zephyr, unchanged

The microcontroller ran Zephyr {ZV} (`https://github.com/zephyrproject-rtos/zephyr`, commit `{ZC}`, license {ZL}): its SD driver over SPI (`drivers/sdhc/sdhc_spi.c`), its FAT file system and its file system shell, not one line changed. The source of Zephyr is not copied here.

Ours are two files that choose the pins and the clock: `tools/host/sdslot.overlay` and `tools/host/sdslot.conf`. `tools/host/build.sh` builds the images again from the shell sample `zephyr/samples/subsys/shell/fs` for the board `nucleo_g474re`; `tools/host/images/SHA256SUMS` has the sums of our build.

| Image | SHA-256 | In this folder |
|---|---|---|
{chr(10).join(f"| `{r}` | `{sha(rd(S5 + '/' + r))}` | {'no, over 1 MB: build it with `tools/host/build.sh`' if any(h[0] == r for h in held) else '`tools/' + r + '`'} |" for r in ZB)}
""")

# the judge and the second count once more, on this copy (a .gz unpacked in a temporary folder)
plan = f"{EV}/tools/board/plan_main.tsv"
if not os.path.exists(plan):   # a development folder in the place of the run (a trial of this tool): its own plan
    pl = sorted(x for x in os.listdir(f"{EV}/tools/board") if re.match(r"plan_\w+\.tsv$", x)); assert pl, "no board/plan_*.tsv in 05_scripts"; plan = f"{EV}/tools/board/{pl[-1]}"
TMP = tempfile.mkdtemp(prefix="sdcard_ev_", dir=os.environ.get("TMPDIR"))
RM = EV + "/run/run_main"
if any(f.endswith(".gz") for f in os.listdir(RM)):
    for f in os.listdir(RM):
        open(f"{TMP}/{f[:-3] if f.endswith('.gz') else f}", "wb").write(gzip.decompress(rd(f"{RM}/{f}")) if f.endswith(".gz") else rd(f"{RM}/{f}"))
    RM = TMP
os.makedirs(EV + "/rerun"); os.makedirs(EV + "/recount")
r = subprocess.run([sys.executable, "-B", f"{EV}/tools/board/judge_sdcard.py", plan, RM], capture_output=True, text=True); JOUT = r.stdout
open(EV + "/rerun/judge.txt", "w").write(JOUT)
SAME = os.path.exists(f"{run}/judge.txt") and JOUT == open(f"{run}/judge.txt").read()
open(EV + "/rerun/same.txt", "w").write(("yes: the judge run again on this copy prints the same lines as run/judge.txt\n" if SAME else "NO: the judge run again on this copy prints other lines than run/judge.txt\n"))
c = subprocess.run(["perl", f"{EV}/tools/board/recount_sdcard.pl", plan, RM], capture_output=True, text=True); COUT = c.stdout + c.stderr
open(EV + "/recount/recount.txt", "w").write(COUT)
SAME_C = os.path.exists(f"{run}/recount.txt") and COUT == open(f"{run}/recount.txt").read()
open(EV + "/recount/same.txt", "w").write(("yes: recount_sdcard.pl run again on this copy prints the same lines as run/recount.txt\n" if SAME_C else "NO: recount_sdcard.pl run again on this copy prints other lines than run/recount.txt\n"))
shutil.rmtree(TMP)
JC = [x for x in JOUT.split("\n") if x.startswith("COUNT ")]; CC = [x for x in COUT.split("\n") if x.startswith("COUNT ")]
cmp_rows = []
for i in range(max(len(JC), len(CC))):
    x, y = (JC[i] if i < len(JC) else "none"), (CC[i] if i < len(CC) else "none")
    cmp_rows.append(f"{'same' if x == y else 'DIFFERENT'}\t{x}\t{y}")
NSAME = sum(1 for x in cmp_rows if x.startswith("same\t"))
open(EV + "/recount/compare.txt", "w").write("# the COUNT lines of judge_sdcard.py and of recount_sdcard.pl, one by one: same, the judge's line, the second count's line\n" + "\n".join(cmp_rows)
                                            + f"\n# {NSAME} of {len(cmp_rows)} COUNT lines the same\n")
TROUBLE = (re.search(r"^RECOUNT_END trouble (\d+)", COUT, re.M) or re.search("()", "")).group(1) or "none"
VERDICT = (re.search(r"^SDCARD_JUDGE (\w+)", JOUT, re.M) or re.search("()", "")).group(1) or "none"
RES = open(f"{run}/RESULT_lines.txt", encoding="utf8", errors="replace").read() if os.path.exists(f"{run}/RESULT_lines.txt") else ""
RTL = (re.search(r"^RTL_REV (0x[0-9a-f]+)", RES, re.M) or re.search("()", "")).group(1) or "none"
DONE = (re.search(r"^SDCARD_DONE \S+ (.*)$", RES, re.M) or re.search("()", "")).group(1) or "none"
RESTORE = (re.search(r"^G474_RESTORE (\w+)", RES, re.M) or re.search("()", "")).group(1) or "none"
ALL = VERDICT == "PASS" and TROUBLE == "0" and NSAME == len(cmp_rows) and len(cmp_rows) > 0 and RTL == "0x10"

# registration table against the files that ran (05_scripts before the replacements, and the bit)
tab = re.findall(r"^([0-9a-f]{64})  (\S+)$", open(f"{KIT}/{PRE}", encoding="utf8").read(), re.M) if os.path.exists(f"{KIT}/{PRE}") else []
out, ok = [], 0
for h, n in tab:
    q = f"{S5}/{n}"
    got = sha(bit) if n.endswith(".bit") else sha(rd(q)) if os.path.exists(q) else ""
    good = got == h; ok += good; out.append(f"{'OK ' if good else 'BAD'} {h}  {n}" + ("" if n.endswith(".bit") or os.path.exists(q) else "   (not in the run's 05_scripts)"))
open(EV + "/registration_check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran; stamped {'yes' if STAMPED else 'NO'}\n" + "\n".join(out) + f"\nstamped {'yes' if STAMPED else 'NO'}\n")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# the text: every number below comes from the judge's lines (rerun/judge.txt)
ROWT = {x.split()[1]: x.split(" ", 4)[4] if len(x.split(" ", 4)) > 4 else "" for x in JOUT.split("\n") if x.startswith("ROW ")}
TABLE = {x.split()[1]: x.split()[3].rstrip(":") for x in JOUT.split("\n") if x.startswith("ROW ")}
ROLE = {x.split()[1]: x.split()[2].strip("[]") for x in JOUT.split("\n") if x.startswith("ROW ")}
BAD = [k for k, v in TABLE.items() if v != "PASS"]
CNT = {}
for x in JC:
    w = x.split(); CNT.setdefault(w[1], {}).setdefault(w[2], []).append(w[3:])
card = lambda k: dict(zip(CNT[k]["card"][0][::2], CNT[k]["card"][0][1::2])) if k in CNT and "card" in CNT[k] else {}
MHZ = lambda k: {"664": "0.664", "1328": "1.328", "2656": "2.656"}.get(k.rsplit("_", 1)[-1], "?")
FIND = [k for k in TABLE if ROLE[k] == "find"]
names = lambda xs: ", ".join(xs[:-1]) + " and " + xs[-1] if len(xs) > 1 else (xs[0] if xs else "")


def find_row(k):
    cd = card(k); tr = re.search(r"truth (-?\d+)\.\.(-?\d+)", ROWT[k])
    if not cd or not tr:
        return f"| {MHZ(k)} | `{k}` | the record is not complete | | | | | | {TABLE[k]} |"
    lo, hi, t0, t1 = int(cd["first"]), int(cd["last"]), int(tr.group(1)), int(tr.group(2))
    crc = CNT[k]["crc"][0][0]; by = CNT[k]["bytes"][0]
    after = int(cd["tried"]) - int(cd["blocks"]); again = int(cd["wrong"]) - int(cd["again"])
    return (f"| {MHZ(k)} | `{k}` | {lo} to {hi} | {t0} to {t1} | {max(abs(lo - t0), abs(hi - t1))} | {cd['bit']} | {cd['blocks']} ({cd['again']} read again) | {after:,} ({again} read again) | {crc} | {int(by[0]):,} ({by[2]} wrong) | {TABLE[k]} |")


DIFFS = []
for k in FIND:
    cd = card(k); tr = re.search(r"truth (-?\d+)\.\.(-?\d+)", ROWT[k])
    if cd and tr: DIFFS.append(max(abs(int(cd["first"]) - int(tr.group(1))), abs(int(cd["last"]) - int(tr.group(2)))))
CTL = {"works": "an ordinary card (its answers change after the clock falls, no search)", "fails": "the same ordinary card at the fast clock", "refused": "control: every moved block 16 clocks (320 ns) later than the program believes",
       "once": "control: no search; one block goes out once with a wrong check sum", "truth": "our own host program sends back what it read (the range found in another way)"}
stamp = datetime.datetime.fromtimestamp(os.stat(f"{KIT}/{PRE}.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d") if STAMPED else "**not stamped**"
tm = lambda p: datetime.datetime.fromtimestamp(os.stat(f"{run}/{p}").st_mtime).strftime("%H:%M") if os.path.exists(f"{run}/{p}") else "?"
T0, T1 = tm("03_logs/load.txt"), tm("judge.txt")
pre = open(f"{KIT}/{PRE}", encoding="utf8").read() if os.path.exists(f"{KIT}/{PRE}") else ""
question = (pre.split("## The question")[1].split("##")[0].strip() if "## The question" in pre else "")
notshown = (pre.split("## What this run does not show")[1].split("##")[0].strip() if "## What this run does not show" in pre else "")
if ALL:
    head = (f"Yes, on this bench. Zephyr's own SD driver read the files from the chip, in an FPGA, with no error of a command and no wrong byte; from the driver's repeats alone the card found from when to when the host reads a bit, "
            f"at {names([MHZ(k) for k in FIND])} MHz, each end within {max(DIFFS) if DIFFS else '?'} clock{'' if DIFFS and max(DIFFS) == 1 else 's'} ({20 * max(DIFFS) if DIFFS else '?'} ns) of the range that our own host program found.")
else:
    why = ", ".join(f"`{k}`" for k in BAD) if BAD else ""
    head = ("Not shown. " + (f"Rows that did not pass: {why}." if BAD else "")
            + ("" if TROUBLE == "0" else f" The second count reports trouble ({TROUBLE}).") + ("" if NSAME == len(cmp_rows) else f" {len(cmp_rows) - NSAME} COUNT lines of the judge and the second count differ.")
            + ("" if RTL == "0x10" else f" The circuit reported RTL_REV {RTL}, not 0x10.")).strip()
FAILS = "" if not BAD else "## Rows that did not pass\n\n" + "".join(f"- `{k}` ({ROLE[k]}): **{TABLE[k]}**. The judge's line: `{ROWT[k][:700]}`\n" for k in BAD) + "\nOne row that misses is a FAIL of the whole run (registration, \"What decides\").\n\n"
LIM = """## Two limits

- The driver writes `<err> sdhc_spi: Bad data CRC` on the console for each repeat. No command fails and no byte is wrong, but a reader of the log of errors sees the search.
- The searching card can be mounted at 2.656 MHz because its ordinary answers come after the rising edge there, by the bit length that it measures, not because of the search: the search moves only the 512 data bytes of blocks of `DATA.BIN`.

## Before us

Tuning, on the host's side, the moment at which a host reads a card is known (TI's application report SPRACT9; a thread of the Parallax forums). We did not find an example of a device that finds it.

""" if ALL else ""
# the development runs: the judge's verdict of each row, as it was printed then; what made a row stop, from the runner's lines and the diagnosis
def devrow(d):
    short = re.sub(r"^.*sdcard_dev_[0-9a-f]{8}_", "", os.path.basename(d)); jt = open(f"{d}/judge.txt", encoding="utf8", errors="replace").read() if os.path.exists(f"{d}/judge.txt") else ""
    rows = re.findall(r"^ROW (\S+) \[\w+\] (PASS|FAIL):(.*)$", jt, re.M)
    rs = open(f"{d}/RESULT_lines.txt", encoding="utf8", errors="replace").read() if os.path.exists(f"{d}/RESULT_lines.txt") else ""
    to = [r for r in re.findall(r"^ROW_RUN (\S+) rc 124 ", rs, re.M)]
    fx = os.path.exists(f"{EV}/development/{short}/main_truth.c")
    why = lambda w: re.split(r";|\*\*", w.split("**")[1])[0].strip()[:90]
    seen = "; ".join(f"`{k}` {v}" + (f" ({why(w)})" if v == "FAIL" and "**" in w else "") for k, v, w in rows) or "no judge's lines"
    # the registered judge on the same logs (it may have learned something since, for example an echo after two prompts)
    pl = [f"{d}/05_scripts/board/{x}" for x in sorted(os.listdir(f"{d}/05_scripts/board")) if re.match(r"plan_dev\d*\.tsv$", x)] if os.path.isdir(f"{d}/05_scripts/board") else []
    now = "-"
    if pl and os.path.isdir(f"{d}/run_main"):
        jn = subprocess.run([sys.executable, "-B", f"{EV}/tools/board/judge_sdcard.py", pl[0], f"{d}/run_main"], capture_output=True, text=True).stdout
        now = "; ".join(f"`{k}` {v}" + (f" ({why(w)})" if v == "FAIL" and "**" in w else "") for k, v, w in re.findall(r"^ROW (\S+) \[\w+\] (PASS|FAIL):(.*)$", jn, re.M)) or "-"
    what = []
    if to: what.append(f"{names([f'`{k}`' for k in to])} ended at their time limit: our program on the microcontroller stopped" + ("; it is fixed (the program of that run is `development/" + short + "/main_truth.c`)" if fx else ""))
    fl = re.search(r"files right, (\d+) bytes compared, (\d+) differ", jt)
    if fl: what.append(f"Zephyr mounted the card, listed it and read the files; {int(fl.group(1)):,} bytes compared, {fl.group(2)} different")
    return f"| `development/{short}` | {seen} | {now} | {'. '.join(what) or '-'} |"


DIAGLINE = ""
if DIAG and os.path.exists(f"{DIAG}/RESULT_lines.txt"):
    dl = open(f"{DIAG}/RESULT_lines.txt", encoding="utf8", errors="replace").read()
    af = re.findall(r"^([A-Z]) after REGS (.*)$", dl, re.M); vv = [dict(re.findall(r"(\w+)=([0-9A-F]{8})", x)) for _, x in af]
    mt = open(f"{DIAG}/05_scripts/board/g474/main_truth.c", encoding="utf8", errors="replace").read() if os.path.exists(f"{DIAG}/05_scripts/board/g474/main_truth.c") else ""
    w1, w2 = (re.search(r"DMAMUX_CCR\(1\) = (\d+)u", mt) or re.search("()", "")).group(1), (re.search(r"DMAMUX_CCR\(2\) = (\d+)u", mt) or re.search("()", "")).group(1)
    if vv and all("DMAMUX_C0" in v for v in vv):
        DIAGLINE = (f"\n\nThe diagnosis (`development/diag_{re.sub(r'^.*_dev_[0-9a-f]{8}_', '', os.path.basename(DIAG))}`, the chip's bit not loaded) ran our program {len(vv)} times ({', '.join(k for k, _ in af)}) and read its registers with the debugger. "
                    f"The program switches on the clock of the DMAMUX and then writes {w1} (SPI1_RX) to its channel 0 and {w2} (SPI1_TX) to its channel 1. Each time channel 0 read {', '.join(sorted(set(v['DMAMUX_C0'] for v in vv)))} and channel 1 read {', '.join(sorted(set(v.get('DMAMUX_C1', '?') for v in vv)))}, "
                    f"and the receiving DMA channel was left with CNDTR1 = {', '.join(sorted(set(v.get('CNDTR1', '?') for v in vv)))}: the first write after the clock was switched on was lost, and the program waited for ever. "
                    "The registered program writes until the value reads back.")


DEVT = "" if not devs and not DIAG else ("## Development runs\n\nBefore the registration; not used for any claim. The verdicts are the judge's of that time.\n\n| Folder | The judge of that time | The registered judge on the same logs | What happened |\n|---|---|---|---|\n"
                                       + "\n".join(devrow(d) for d in devs) + DIAGLINE + "\n\n")
ZT = "the images are in the folder tools/host/images" if not held else "an image over 1 MB is not copied; `zephyr.md` has its SHA-256 and how to build it"
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}

**The question.** {question}

**The answer.** {head}

**Result: `SDCARD_JUDGE {VERDICT}`**: {sum(v == 'PASS' for v in TABLE.values())} of {len(TABLE)} rows passed. The second count says `RECOUNT_END trouble {TROUBLE}`, and {NSAME} of {len(cmp_rows)} of its COUNT lines are the judge's. The circuit reported `RTL_REV {RTL}`. The runner's last line: `SDCARD_DONE ... {DONE}`. The chip is the submitted design in an FPGA, not silicon.

## How the host shows what it read

The host is an STM32G474 with Zephyr {ZV}: its SD driver, its FAT file system and its file system shell, not one line changed ([zephyr.md](zephyr.md)). No program of ours runs on it in the rows of a card. The driver checks the check sum (CRC16) of every block it reads; when it is wrong, it says "Bad data CRC", stops the read and asks for the same block again. So the next command tells the card whether the block was read right. A CAN controller that misses the acknowledge bit sends its frame again in the same way.

## The search, against the range found in another way

Offsets are chip clocks of 20 ns from the falling clock edge; negative is before it. The range "found in another way" comes from the rows `truth`, where our own host program sends back what it read.

| SPI clock, MHz | Row | Range found by the card | Range of the truth row | Largest difference, clocks | Bit length, clocks | Blocks of the search | Blocks after the search | Lines "Bad data CRC" | Bytes printed by `fs read` | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
{chr(10).join(find_row(k) for k in FIND)}

## The other rows

| Row | What it is | The judge's count | Verdict |
|---|---|---|---|
{chr(10).join(f"| `{k}` | {CTL.get(ROLE[k], ROLE[k])} | {ROWT[k].split('; card:')[0][:220]} | {TABLE[k]} |" for k in TABLE if ROLE[k] != 'find')}

{FAILS}{LIM}{DEVT}## What this run does not show

{notshown}

The chip is the submitted design in an FPGA, not silicon.

## How it was done

- The rows, the rules and the files were fixed in the [registration](registration/{PRE}) before the run. Its time stamp: {stamp}. The bit was loaded at {T0} and the judge spoke at {T1} (KST). The table of files: {ok} of {len(tab)} are the ones that ran ([registration_check.txt](registration_check.txt)).{' A first attempt that a tool ended is in `first_attempt/`.' if 'first' in opt else ''}
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, md5 `{m[:8]}` ([bitstream.sha256](bitstream.sha256)); the G474's original program was written back at the end: `G474_RESTORE {RESTORE}`.
- The judge run again on this copy prints {'the same lines' if SAME else '**other lines**'} as in the run ([`rerun/`](rerun/judge.txt)). The second count (`recount_sdcard.pl`, Perl, no shared code; it counts in the bytes as they came from the port) run again prints {'the same lines' if SAME_C else '**other lines**'} ([`recount/`](recount/recount.txt), [compare.txt](recount/compare.txt)).
- Zephyr's source is not in this folder; {ZT}.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof, byte for byte |
| `run/` | the run: the shell's lines with times (`run_main/<row>.txt`), the bytes as they came from the port (`.raw`), the chip's record (`_board.txt`), the board's logs (`03_logs/`), the judge and the second count |
| `development/` | development runs before the registration; not used for any claim |
| `rerun/`, `recount/` | the judge and the second count run again on this copy, and their COUNT lines compared |
| `tools/` | the registered files as they ran (folders board and host/images), our two files of the host build, and the script behind this folder |
| `scan_kept.txt` | files whose only matches of the privacy scan are random bytes of `DATA.BIN` in the text column of `fs read`; kept byte for byte |
| `zephyr.md` | the host's software: version, commit, license; not copied |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/board/judge_sdcard.py tools/board/plan_main.tsv run/run_main` and `perl tools/board/recount_sdcard.pl tools/board/plan_main.tsv run/run_main`. The bit is not copied (`bitstream.sha256`).
""")
# the privacy scan (scan_fast.sh) also matches random bytes of DATA.BIN where `fs read` prints them as text: a file goes to scan_kept.txt only if
# every match lies in the text column of a dump line whose 16 characters are exactly its 16 hex bytes; any other match stays a hit (the shell prints 0x20 to 0x7F as they are, others as '.')
GEN = rb"(^|[^0-9.])(10\.[0-9]{1,3}|192\.168|172\.(1[6-9]|2[0-9]|3[01]))\.[0-9]{1,3}\.[0-9]{1,3}([^0-9.]|$)|[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+"
PP = G + "merge_precheck_logs/privacy_patterns.txt"
PAT = re.compile(b"|".join([GEN] + ([l.strip().encode() for l in open(PP, encoding="utf8") if l.strip() and not l.lstrip().startswith("#")] if os.path.exists(PP) else [])), re.I | re.M)
DUMP = re.compile(rb"([0-9A-F]{8})  ((?:[0-9A-F]{2} ){16}) ([\x20-\x7f]{16})")


def mask(m):
    hx = bytes(int(x, 16) for x in m.group(2).split())
    return m.group(0)[:-16] + b"." * 16 if bytes(c if 32 <= c <= 127 else 46 for c in hx) == m.group(3) else m.group(0)


kept = []
for d, _, fs in os.walk(EV):
    for f in fs:
        q = os.path.join(d, f); rel = os.path.relpath(q, EV)
        if not rel.startswith(("run/", "development/", "first_attempt/")) or not re.search(r"\.(txt|raw)(\.gz)?$", f):
            continue
        b = gzip.decompress(rd(q)) if f.endswith(".gz") else rd(q)
        if PAT.search(b) and not PAT.search(DUMP.sub(mask, b)):
            kept.append(rel)
open(EV + "/scan_kept.txt", "w").write("# files of this folder whose only matches of the privacy scan are bytes of DATA.BIN in the text column of a dump line of `fs read`\n"
                                       "# (each such line: 16 characters that are exactly its 16 hex bytes). They are kept byte for byte, because the judge and the second count read them.\n"
                                       "# For the scan: bash scan_fast.sh <this folder> <this folder>/scan_kept.txt\n" + "".join(x + "\n" for x in sorted(kept)))
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
summ = f"SDCARD_JUDGE {VERDICT}" + (f" (not passed: {', '.join(BAD)})" if BAD else "") + f"; RECOUNT_END trouble {TROUBLE}; COUNT lines the same {NSAME} of {len(cmp_rows)}; RTL_REV {RTL}"
rec = {"run": NAME, "claims": ["C7"],
       "proves": "The chip (the submitted RTL as an FPGA emulation) plays an SD card in SPI mode to an STM32G474 that runs Zephyr's SD driver, FAT and file system shell unchanged, and finds from when to when the host reads a bit only from the blocks that the driver asks for again: " + summ,
       "date": f"{DAY[:4]}-{DAY[4:6]}-{DAY[6:]}", "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": m}, "result": {"summary": summ},
       "reproduce": "tools/board/run_sdcard.sh with the registered files; python3 tools/board/judge_sdcard.py tools/board/plan_main.tsv run/run_main; perl tools/board/recount_sdcard.pl tools/board/plan_main.tsv run/run_main",
       "outside": [f"zephyr {ZV} {ZC[:8]} (https://github.com/zephyrproject-rtos/zephyr), {ZL}, not copied"], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))

# one row of the table in evidence/README.md, after the CAN run (else after the last board_ row)
line = (f"| `{NAME}` | C7 | The submitted RTL (v4) as an FPGA emulation plays an SD card in SPI mode to an STM32G474 that runs Zephyr {ZV}'s SD driver, FAT and file system shell unchanged; "
        "from the blocks that the driver asks for again it finds from when to when the host reads a bit, and compares that range with the one our own host program finds; rows, rules and files registered before the run | "
        f"bit `{m[:8]}`, `src/` `8c316b21` | {summ} |")
R = open(f"{repo}/evidence/README.md", encoding="utf8").read().split("\n")
R = [x for x in R if not x.startswith(f"| `{NAME}` |")]
at = [i for i, x in enumerate(R) if x.startswith("| `board_can_sp_")]
R.insert(at[-1] + 1 if at else max(i for i, x in enumerate(R) if x.startswith("| `board_")) + 1, line)
open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(R))
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > LIMIT]
print("EVIDENCE_DONE", NAME, "files", len(fl), "redacted", len(red), "verdict", VERDICT, "shown", "yes" if ALL else "no", "failed", ",".join(BAD) or "none", "recount_trouble", TROUBLE,
      "counts_same", f"{NSAME}/{len(cmp_rows)}", "rtl_rev", RTL, "rerun_same", "yes" if SAME else "NO", "recount_same", "yes" if SAME_C else "NO",
      "registration", f"{ok}/{len(tab)}", "stamped", "yes" if STAMPED else "NO", "zephyr.bin", "held " + str(len(held)) if held else f"copied {len(ZB)}", "scan_kept", len(kept), "over 1 MB:", big or "none")

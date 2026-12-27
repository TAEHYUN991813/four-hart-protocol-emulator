#!/usr/bin/env python3
# SD 카드 고친 판 보드 시험(쉼을 넣은 호스트에서 첫 등록 프로그램과 고친 프로그램 비교)의 실행 폴더·개발 폴더·등록 문서로 저장소의 증거 폴더, receipt, evidence/README.md 의 표 한 줄을 만드는 도구(build_evidence_sdcard.py 의 꼴, 개인 정보를 가리고 판정기와 둘째 세기를 사본에서 다시 돌림, Zephyr 소스는 넣지 않음)
"""usage: build_evidence_sdcard2.py <repository> <run folder> [devs=<development folders, joined by commas>] [<runner stdout>] [first=<run folder of a first attempt that a tool ended>] [kit=<folder with PREREG_sdcard.md and its .ots; default the director's board_next/>]

The run folder is the one board_next/run_sdcard.sh makes (40_BOARD_EVIDENCE_20261119/sdcard_<bit md5>_<YYYYmmdd_HHMM>): RESULT_lines.txt,
judge.txt, recount.txt, chip_guard.log, 03_logs/, 04_capture_data/ (s1_idle.csv, pause/<row>.csv.xz), 05_scripts/ (board_next/...,
host/images/max_*/zephyr.bin, board_next/host_nodma/images/*/zephyr.bin: paths as in the registration's table), run_main/.
The registered plan is the one plan_compare*.tsv (not _dev) in 05_scripts/board_next. The verdict may be FAIL: the folder is made all the
same. The evidence is named board_sdcard_fix_c16c4d8b_<day of the run folder>, so that it never meets the first one (board_sdcard_c16c4d8b_20261226).
Last line: EVIDENCE_DONE <name> ..."""
import datetime, gzip, hashlib, json, lzma, os, re, shutil, subprocess, sys, tempfile

a = [x for x in sys.argv[1:] if "=" not in x]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x)
if len(a) < 2:
    sys.exit(__doc__)
repo, run = os.path.abspath(a[0]), a[1].rstrip("/")
devs = [x.rstrip("/") for x in opt.get("devs", "").split(",") if x]
J = "<work>/"; G = J + "GATE/v3v4_20261222/"
SD = G + "sdcard_host_search_director_20261226"; KD = "board_next"
KIT = opt.get("kit", SD + "/" + KD).rstrip("/"); H = os.path.dirname(os.path.abspath(__file__)); PRE = "PREREG_sdcard.md"
m_ = re.search(r"sdcard_([0-9a-f]{8})_(\d{8})_\d{4}$", os.path.basename(run))
if not m_:
    sys.exit("the run folder is not named sdcard_<bit md5>_<YYYYmmdd_HHMM>: " + run)
DAY = m_.group(2); NAME = "board_sdcard_fix_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"
FIRST_EV = "board_sdcard_c16c4d8b_20261226"
if os.path.exists(EV):
    shutil.rmtree(EV)
ZV, ZC, ZL = "v4.5.1", "4e66dbffab0d56bca34990519c5d1cdcc98dcf36", "Apache-2.0"
NEW_PE, REG_PE = "2cd61cbf", "a76af977"
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read()
S5 = run + "/05_scripts"
for f, want in ((f"{S5}/{KD}/fw/sd_card0.pe", NEW_PE), (f"{S5}/{KD}/fw/sd_card0_reg.pe", REG_PE)):
    assert os.path.exists(f) and sha(rd(f)).startswith(want), f"{f} is not {want}"
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"),
        (re.compile(rb"<bench PC>"), b"<bench PC>"), (re.compile(rb"<work>"), b"<work>"), (re.compile(rb"<home>\b"), b"<home>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>")]
LIMIT = 1_000_000
orig, red, held = [], [], []


def put(src, dst, gz=False):
    """copy src to EV/dst: personal strings replaced (not in registration/ and not in packed captures), gzip when asked or when the file is over 1 MB"""
    b = rd(src); c, n = b, 0
    if not dst.startswith("registration/") and not dst.endswith(".xz"):
        for p, r in SUBS: c, k = p.subn(r, c); n += k
    os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True); orig.append(f"{sha(b)}  ./{dst}")
    if n: red.append(f"{dst}\t{sha(b)}\t{n}\t{sha(c)}")
    if gz or len(c) > LIMIT:
        dst += ".gz"; c = gzip.compress(c, 9, mtime=0)
    open(f"{EV}/{dst}", "wb").write(c)


def folder(base, dst, full=True):
    for f in ("RESULT_lines.txt", "judge.txt", "recount.txt", "chip_guard.log"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    for sub in ("03_logs", "run_main", "04_capture_data", "04_capture_data/pause"):
        for f in sorted(os.listdir(f"{base}/{sub}")) if os.path.isdir(f"{base}/{sub}") else ():
            q = f"{base}/{sub}/{f}"
            if not os.path.isfile(q) or (sub == "04_capture_data" and not full):
                continue
            if f == "g474_flash_before.bin":
                orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
            if f.endswith(".ila"):
                orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (Vivado ILA file: not copied)"); continue
            # the run's own logs stay plain up to 1 MB, so that the judge and the second count read them as they are; captures stay packed (.xz) as the runner left them
            put(q, f"{dst}/{sub}/{f}", gz=not f.endswith(".xz") and (sub.startswith("04_capture_data") or not full) and os.path.getsize(q) > 400_000)


short = lambda d: re.sub(r"^.*sdcard_dev_[0-9a-f]{8}_", "", os.path.basename(d))
for f in (PRE, PRE + ".ots"):
    if os.path.exists(f"{KIT}/{f}"): put(f"{KIT}/{f}", "registration/" + f)
STAMPED = os.path.exists(f"{KIT}/{PRE}.ots")
folder(run, "run")
if "first" in opt: folder(opt["first"].rstrip("/"), "first_attempt")
for d in devs: folder(d, "development/" + short(d), full=False)
if len(a) > 2: put(a[2], "run/runner_stdout.txt")
for d, _, fs in sorted(os.walk(S5)):
    for f in sorted(fs):
        q = f"{d}/{f}"; rel = os.path.relpath(q, S5)
        if f == "zephyr.bin" and os.path.getsize(q) > LIMIT:
            held.append((rel, sha(rd(q)), os.path.getsize(q))); orig.append(f"{held[-1][1]}  ./tools/{rel}   (Zephyr image over 1 MB: not copied, zephyr.md says how to build it)"); continue
        put(q, "tools/" + rel)
for f in ("host/sdslot.overlay", "host/sdslot.conf", "host/build.sh", "host/images/SHA256SUMS", f"{KD}/host_nodma/images/SHA256SUMS", f"{KD}/host_nodma/count_pause.py",
          f"{KD}/test_judge.py", f"{KD}/dry_run.sh"):
    if os.path.exists(f"{SD}/{f}") and not os.path.exists(f"{EV}/tools/{f}"): put(f"{SD}/{f}", "tools/" + f)
put(H + "/build_evidence_sdcard2.py", "tools/build_evidence_sdcard2.py")
bit = rd(J + "02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b") and m.startswith(m_.group(1))
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")

# Zephyr: what ran and where it comes from; its source is not here
ZB = sorted(os.path.relpath(os.path.join(d, f), S5) for d, _, fs in os.walk(S5) for f in fs if f == "zephyr.bin")
open(EV + "/zephyr.md", "w", encoding="utf8").write(f"""# The host: Zephyr

The microcontroller ran Zephyr {ZV} (`https://github.com/zephyrproject-rtos/zephyr`, commit `{ZC}`, license {ZL}): its SD driver over SPI (`drivers/sdhc/sdhc_spi.c`), its FAT file system and its file system shell. No source file of Zephyr was changed, and the source is not copied here.

| Images | What is ours |
|---|---|
| `tools/host/images/max_*` (rows `dma_*`) | the images of the first registration: `tools/host/sdslot.overlay` and `tools/host/sdslot.conf` choose the pins and the clock |
| `tools/{KD}/host_nodma/images/nodma_*` | the same, and `tools/{KD}/host_nodma/nodma.conf`: one more line, the DMA of the SPI driver off |
| `tools/{KD}/host_nodma/images/paced_*` | the image of the row `dma_2656_*`, and `tools/{KD}/host_nodma/paced.overlay`: in the devicetree the transmit channel is asked by timer 6 (DMA request 8) instead of by SPI1 (11); the shell commands `devmem` of the plan set timer 6. This host is not called an unchanged Zephyr: its DMA request number and the timer are ours |

`tools/host/build.sh` and `tools/{KD}/host_nodma/build.sh` build the images again from the shell sample `zephyr/samples/subsys/shell/fs` for the board `nucleo_g474re`; the two `SHA256SUMS` have the sums of our build.

| Image | SHA-256 | In this folder |
|---|---|---|
{chr(10).join(f"| `{r}` | `{sha(rd(S5 + '/' + r))}` | {'no, over 1 MB: build it again' if any(h[0] == r for h in held) else '`tools/' + r + '`'} |" for r in ZB)}
""")


def unpack(base, tmp):
    """run_main (a .gz unpacked) and the captures (.csv.xz unpacked) of a copied run in a temporary folder; returns (run_main, captures)"""
    rm, sh = f"{base}/run_main", f"{base}/04_capture_data/pause"
    os.makedirs(f"{tmp}/run_main"); os.makedirs(f"{tmp}/pause")
    for f in os.listdir(rm) if os.path.isdir(rm) else ():
        open(f"{tmp}/run_main/{f[:-3] if f.endswith('.gz') else f}", "wb").write(gzip.decompress(rd(f"{rm}/{f}")) if f.endswith(".gz") else rd(f"{rm}/{f}"))
    for f in os.listdir(sh) if os.path.isdir(sh) else ():
        if f.endswith(".csv.xz"): open(f"{tmp}/pause/{f[:-3]}", "wb").write(lzma.decompress(rd(f"{sh}/{f}")))
        elif f.endswith(".csv.gz"): open(f"{tmp}/pause/{f[:-3]}", "wb").write(gzip.decompress(rd(f"{sh}/{f}")))
        elif f.endswith(".csv"): open(f"{tmp}/pause/{f}", "wb").write(rd(f"{sh}/{f}"))
    return f"{tmp}/run_main", f"{tmp}/pause"


# the judge and the second count once more, on this copy
KB = f"{EV}/tools/{KD}"
pl = sorted(x for x in os.listdir(KB) if re.match(r"plan_compare(_fast)?\.tsv$", x))
# a development folder in the place of the run (a trial of this tool): its own plan
if not pl:
    pl = sorted(x for x in os.listdir(KB) if re.match(r"plan_\w+\.tsv$", x))
assert len(pl) == 1, f"not one registered plan in 05_scripts/{KD}: {pl}"
PLAN = pl[0]; plan = f"{KB}/{PLAN}"
TMP = tempfile.mkdtemp(prefix="sdcard2_ev_", dir=os.environ.get("TMPDIR"))
RM, SH = unpack(EV + "/run", TMP + "/run")
os.makedirs(EV + "/rerun"); os.makedirs(EV + "/recount")
JOUT = subprocess.run([sys.executable, "-B", f"{KB}/judge_sdcard.py", plan, RM, SH], capture_output=True, text=True).stdout
open(EV + "/rerun/judge.txt", "w").write(JOUT)
SAME = os.path.exists(f"{run}/judge.txt") and JOUT == open(f"{run}/judge.txt").read()
open(EV + "/rerun/same.txt", "w").write(("yes: the judge run again on this copy prints the same lines as run/judge.txt\n" if SAME else "NO: the judge run again on this copy prints other lines than run/judge.txt\n"))
c = subprocess.run(["perl", f"{KB}/recount_sdcard.pl", plan, RM, SH], capture_output=True, text=True); COUT = c.stdout + c.stderr
open(EV + "/recount/recount.txt", "w").write(COUT)
SAME_C = os.path.exists(f"{run}/recount.txt") and COUT == open(f"{run}/recount.txt").read()
open(EV + "/recount/same.txt", "w").write(("yes: recount_sdcard.pl run again on this copy prints the same lines as run/recount.txt\n" if SAME_C else "NO: recount_sdcard.pl run again on this copy prints other lines than run/recount.txt\n"))
JC = [x for x in JOUT.split("\n") if x.startswith("COUNT ")]; CC = [x for x in COUT.split("\n") if x.startswith("COUNT ")]
cmp_rows = []
for i in range(max(len(JC), len(CC))):
    x, y = (JC[i] if i < len(JC) else "none"), (CC[i] if i < len(CC) else "none")
    cmp_rows.append(f"{'same' if x == y else 'DIFFERENT'}\t{x}\t{y}")
NSAME = sum(1 for x in cmp_rows if x.startswith("same\t"))
open(EV + "/recount/compare.txt", "w").write("# the COUNT lines of judge_sdcard.py and of recount_sdcard.pl, one by one: same, the judge's line, the second count's line\n" + "\n".join(cmp_rows)
                                            + f"\n# {NSAME} of {len(cmp_rows)} COUNT lines the same\n")
g = lambda pat, text: (re.search(pat, text, re.M) or re.search("()", "")).group(1) or "none"
TROUBLE = g(r"^RECOUNT_END trouble (\d+)", COUT); VERDICT = g(r"^SDCARD_JUDGE (\w+)", JOUT)
RES = open(f"{run}/RESULT_lines.txt", encoding="utf8", errors="replace").read() if os.path.exists(f"{run}/RESULT_lines.txt") else ""
RTL = g(r"^RTL_REV (0x[0-9a-f]+)", RES); DONE = g(r"^SDCARD_DONE \S+ (.*)$", RES); RESTORE = g(r"^G474_RESTORE (\w+)", RES)
ALL = VERDICT == "PASS" and TROUBLE == "0" and NSAME == len(cmp_rows) and len(cmp_rows) > 0 and RTL == "0x10"
FAULT = g(r"^SDCARD_FAULT .* -> (.*)$", JOUT); CURE = g(r"^SDCARD_CURE .* -> (.*)$", JOUT)
SUMLINES = [x for x in JOUT.split("\n") if x.startswith(("SDCARD_PAUSE", "SDCARD_FAULT", "SDCARD_CURE"))]
SEEN = FAULT.startswith("SEEN")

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
MHZ = lambda k: {"664": "0.664", "1328": "1.328", "2656": "2.656"}.get(k.split("_")[1], "?") if k.count("_") else "?"
names = lambda xs: ", ".join(xs[:-1]) + " and " + xs[-1] if len(xs) > 1 else (xs[0] if xs else "")
PROG = lambda k: "registered (`sd_card0_reg.pe`, a76af977)" if "_reg" in k else "corrected (`sd_card0.pe`, 2cd61cbf)"
prog = lambda k: "registered" if "_reg" in k else "corrected"
passed = lambda k: int(CNT[k]["bytes"][0][4]) if k in CNT and "bytes" in CNT[k] else None
crc = lambda k: CNT[k]["crc"][0][0] if k in CNT and "crc" in CNT[k] else "?"
pause_of = lambda k: re.sub(r", set [\d.]+ ns, .*$", "", re.sub(r"^pause ", "", (re.search(r"(?:^|; )(pause [^;]*|no pause in [^;]*)", ROWT[k]) or re.search("()", "")).group(1) or "-"))


def rng(k):
    cd = card(k)
    if not cd:
        return "the record is not complete"
    return f"{cd['first']} to {cd['last']}" if cd["state"] == "middle" else cd["state"].replace("_", " ")


def dma_row(k):
    cd = card(k); tr = re.search(r"truth (-?\d+)\.\.(-?\d+)", ROWT[k])
    if not cd or not tr:
        return f"| {MHZ(k)} | `{k}` | {prog(k)} | {rng(k)} | | | | | {TABLE[k]} |"
    lo, hi, t0, t1 = int(cd["first"]), int(cd["last"]), int(tr.group(1)), int(tr.group(2))
    return f"| {MHZ(k)} | `{k}` | {prog(k)} | {lo} to {hi} | {t0} to {t1} | {max(abs(lo - t0), abs(hi - t1))} | {int(cd['tried']) - int(cd['blocks']):,} | {crc(k)} | {TABLE[k]} |"


DMA = [k for k in TABLE if k.startswith("dma_") or k.endswith("_t512_reg_1")]
NOD = [k for k in TABLE if k.startswith("nodma_")]
PACED = [k for k in TABLE if k.startswith("paced_") and k not in DMA]
beat = lambda k: (re.search(r"_t(\d+)_", k) or re.search("()", "")).group(1)
setns = lambda k: f"{int(beat(k)) / 0.17 - 8e6 / (85000 / 32):.1f} ns" if beat(k) else "?"
PAUSE = {}
for x in SUMLINES:
    mm = re.match(r"SDCARD_PAUSE beat (\d+) .*measured (-?[\d.]+) to (-?[\d.]+) ns in (\d+) of (\d+) rows", x)
    if mm: PAUSE[int(mm.group(1))] = (float(mm.group(2)), float(mm.group(3)), int(mm.group(4)), int(mm.group(5)))
FN = (re.search(r"^SDCARD_FAULT .*: (\d+) wrong blocks passed on without an error, in (\d+) of (\d+) rows", JOUT, re.M) or re.search("()()()", "")).groups()
CN = (re.search(r"^SDCARD_CURE .*: (\d+) wrong blocks passed on without an error, in (\d+) of (\d+) rows", JOUT, re.M) or re.search("()()()", "")).groups()
PTXT = (names([f"{v[0]:.0f}" if round(v[0]) == round(v[1]) else f"{v[0]:.0f} to {v[1]:.0f}" for _, v in sorted(PAUSE.items())]) + " ns") if PAUSE else ""
if ALL and SEEN:
    head = (f"Yes, on this bench. A host whose bytes came at the beat of a timer, with pauses of {PTXT} measured on the wires, got {FN[0]} wrong blocks without an error in {FN[1]} of {FN[2]} rows from the registered program, "
            f"and {CN[0]} in {CN[2]} rows from the corrected one. With the hosts of the first registration both programs worked as before. "
            "The driver source of this host is Zephyr's; its DMA request number in the devicetree and a timer are ours. The way in which a wrong block gets to the user is part of the driver as well: "
            "if the first CMD12 behind a refused block is not answered and a repeated one is, the driver returns no error (`sdhc_spi.c`, lines 676 to 685).")
elif ALL:
    head = (f"The run passed, and the fault of the registered program was not reproduced on the board: with a host whose bytes came at the beat of a timer{', with pauses of ' + PTXT + ' measured on the wires' if PTXT else ''}, "
            f"the registered program passed {FN[0]} wrong blocks on in {FN[2]} rows and the corrected one {CN[0]} in {CN[2]} rows. The fault was found in simulation and could not be reproduced on the board; "
            "these rows show no difference between the two programs. With the hosts of the first registration both programs worked as before.")
else:
    head = ("Not shown. " + (f"Rows that did not pass: {', '.join(f'`{k}`' for k in BAD)}." if BAD else "")
            + ("" if TROUBLE == "0" else f" The second count reports trouble ({TROUBLE}).") + ("" if NSAME == len(cmp_rows) else f" {len(cmp_rows) - NSAME} COUNT lines of the judge and the second count differ.")
            + ("" if RTL == "0x10" else f" The circuit reported RTL_REV {RTL}, not 0x10.")).strip()
FAILS = "" if not BAD else "## Rows that did not pass\n\n" + "".join(f"- `{k}` ({ROLE[k]}): **{TABLE[k]}**. The judge's line: `{ROWT[k][:700]}`\n" for k in BAD) + "\nOne row that misses is a FAIL of the whole run (registration, \"What decides\").\n\n"


def devrow(d):
    s = short(d); jt = open(f"{d}/judge.txt", encoding="utf8", errors="replace").read() if os.path.exists(f"{d}/judge.txt") else ""
    rows = re.findall(r"^ROW (\S+) \[\w+\] (PASS|FAIL):(.*)$", jt, re.M)
    why = lambda w: re.split(r";|\*\*", w.split("**")[1])[0].strip()[:90]
    seen = "; ".join(f"`{k}` {v}" + (f" ({why(w)})" if v == "FAIL" and "**" in w else "") for k, v, w in rows) or "no judge's lines"
    pls = [x for x in sorted(os.listdir(f"{d}/05_scripts/{KD}")) if re.match(r"plan_\w*dev\w*\.tsv$", x)] if os.path.isdir(f"{d}/05_scripts/{KD}") else []
    now = "-"
    if pls and os.path.isdir(f"{d}/run_main"):
        t = tempfile.mkdtemp(prefix="dev_", dir=TMP); r_, s_ = unpack(f"{EV}/development/{s}", t)
        jn = subprocess.run([sys.executable, "-B", f"{KB}/judge_sdcard.py", f"{d}/05_scripts/{KD}/{pls[0]}", r_, s_], capture_output=True, text=True).stdout
        now = "; ".join(f"`{k}` {v}" + (f" ({why(w)})" if v == "FAIL" and "**" in w else "") for k, v, w in re.findall(r"^ROW (\S+) \[\w+\] (PASS|FAIL):(.*)$", jn, re.M)) or "-"
    what = "; ".join(x for x in jt.split("\n") if x.startswith(("SDCARD_PAUSE", "SDCARD_FAULT", "SDCARD_CURE"))) or "-"
    return f"| `development/{s}` | {seen} | {now} | {what} |"


DEVT = "" if not devs else ("## Development runs\n\nBefore the registration; not used for any claim. The verdicts are the judge's of that time.\n\n| Folder | The judge of that time | The registered judge on the same logs | Its last lines then |\n|---|---|---|---|\n"
                            + "\n".join(devrow(d) for d in devs) + "\n\n")
shutil.rmtree(TMP)
stamp = datetime.datetime.fromtimestamp(os.stat(f"{KIT}/{PRE}.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d") if STAMPED else "**not stamped**"
tm = lambda p: datetime.datetime.fromtimestamp(os.stat(f"{run}/{p}").st_mtime).strftime("%H:%M") if os.path.exists(f"{run}/{p}") else "?"
T0, T1 = tm("03_logs/load.txt"), tm("judge.txt")
pre = open(f"{KIT}/{PRE}", encoding="utf8").read() if os.path.exists(f"{KIT}/{PRE}") else ""
part = lambda h: pre.split(h)[1].split("\n## ")[0].strip() if h in pre else ""
question, notshown = part("## The question"), part("## What this run does not show")
ZT = "the images are in the folders tools/host/images and tools/" + KD + "/host_nodma/images" if not held else "an image over 1 MB is not copied; `zephyr.md` has its SHA-256 and how to build it"
CMD = f"python3 tools/{KD}/judge_sdcard.py tools/{KD}/{PLAN} <run_main> <captures>` and `perl tools/{KD}/recount_sdcard.pl tools/{KD}/{PLAN} <run_main> <captures>"
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}

**The question.** {question}

**The answer.** {head}

**Result: `SDCARD_JUDGE {VERDICT}`**: {sum(v == 'PASS' for v in TABLE.values())} of {len(TABLE)} rows passed. The second count says `RECOUNT_END trouble {TROUBLE}`, and {NSAME} of {len(cmp_rows)} of its COUNT lines are the judge's. The circuit reported `RTL_REV {RTL}`. The runner's last line: `SDCARD_DONE ... {DONE}`. The chip is the submitted design in an FPGA, not silicon.

The judge's last lines, not part of PASS or FAIL except `SDCARD_JUDGE`:

```
{chr(10).join(SUMLINES)}
SDCARD_JUDGE {VERDICT}
```

## The two programs and the hosts

The first registration ([`{FIRST_EV}`](../{FIRST_EV}/summary.md)) ran the card program `sd_card0.pe` a76af977, here called registered (`tools/{KD}/fw/sd_card0_reg.pe`). The corrected one is `tools/{KD}/fw/sd_card0.pe`, 2cd61cbf. The hosts are an STM32G474 with Zephyr {ZV}'s SD driver, FAT and shell; what is ours in each image is in [zephyr.md](zephyr.md). In the simulation of the card program the corrected one gave the same results as the registered one in tables 2, 3, 5 and 9 and in the three rows `mode1` of table 6; tables 4, 10 and 11 were not run again with it.

Offsets are chip clocks of 20 ns from the falling clock edge; negative is before it. "Wrong, no error": sectors of the 20,480 printed bytes of `DATA.BIN` with a wrong byte, in a command that ended without an error.

## Hosts of the first registration, and the timer with no pause

| SPI clock, MHz | Row | Program | Range found by the card | Range of the truth row | Largest difference, clocks | Blocks after the search | Lines "Bad data CRC" | Verdict |
|---|---|---|---|---|---|---|---|---|
{chr(10).join(dma_row(k) for k in DMA)}

## The host without DMA

| SPI clock, MHz | Row | Pause on the wires | Range found by the card | Lines "Bad data CRC" | Wrong, no error | Verdict |
|---|---|---|---|---|---|---|
{chr(10).join(f"| {MHZ(k)} | `{k}` | {pause_of(k)} | {rng(k)} | {crc(k)} | {passed(k)} | {TABLE[k]} |" for k in NOD)}

## The host whose bytes come at the beat of a timer, 2.656 MHz

Rows of the registered program have the role `fault`: they are not judged by the rules of the others and fail only if a log or the record is not complete.

| Row | Pause set | Program | Pause on the wires | Range found by the card | Lines "Bad data CRC" | Wrong, no error | Verdict |
|---|---|---|---|---|---|---|---|
{chr(10).join(f"| `{k}` | {setns(k)} | {prog(k)} | {pause_of(k)} | {rng(k)} | {crc(k)} | {passed(k)} | {TABLE[k]} |" for k in PACED)}

## The truth rows

| Row | The judge's line | Verdict |
|---|---|---|
{chr(10).join(f"| `{k}` | {ROWT[k][:220]} | {TABLE[k]} |" for k in TABLE if ROLE[k] == 'truth')}

{FAILS}{DEVT}## What this run does not show

{notshown}

The card tells its host a limit of 2.5 Mbit/s. A host that ignores it and runs at 3.6 MHz can get a wrong block without an error, with both programs (simulation: in 4 of 5 runs one or two wrong blocks reached the user, the same for the registered and the corrected program).

The chip is the submitted design in an FPGA, not silicon.

## How it was done

- The rows, the rules and the files were fixed in the [registration](registration/{PRE}) before the run. Its time stamp: {stamp}. The bit was loaded at {T0} and the judge spoke at {T1} (KST). The table of files: {ok} of {len(tab)} are the ones that ran ([registration_check.txt](registration_check.txt)).{' A first attempt that a tool ended is in `first_attempt/`.' if 'first' in opt else ''}
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, md5 `{m[:8]}` ([bitstream.sha256](bitstream.sha256)); the G474's original program was written back at the end: `G474_RESTORE {RESTORE}`.
- The judge run again on this copy prints {'the same lines' if SAME else '**other lines**'} as in the run ([`rerun/`](rerun/judge.txt)). The second count (`recount_sdcard.pl`, Perl, no shared code; it counts in the bytes as they came from the port) run again prints {'the same lines' if SAME_C else '**other lines**'} ([`recount/`](recount/recount.txt), [compare.txt](recount/compare.txt)).
- The captures of the pins are `run/04_capture_data/pause/<row>.csv.xz`, packed by the runner after the judge read them; unpack them into one folder to count again.
- Zephyr's source is not in this folder; {ZT}.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof, byte for byte |
| `run/` | the run: the shell's lines with times (`run_main/<row>.txt`), the bytes as they came from the port (`.raw`), the chip's record (`_board.txt`), the captures (`04_capture_data/pause/`), the board's logs (`03_logs/`), the judge and the second count |
| `development/` | development runs before the registration; not used for any claim |
| `rerun/`, `recount/` | the judge and the second count run again on this copy, and their COUNT lines compared |
| `tools/` | the registered files as they ran (folders {KD} and host/images), our files of the host builds, and the script behind this folder |
| `scan_kept.txt` | files whose only matches of the privacy scan are random bytes of `DATA.BIN` in the text column of `fs read`; kept byte for byte |
| `zephyr.md` | the host's software: version, commit, license, what is ours; not copied |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder, after unpacking the captures: `{CMD}`. The bit is not copied (`bitstream.sha256`).
""")
# the privacy scan (scan_fast.sh) also matches random bytes of DATA.BIN where `fs read` prints them as text: a file goes to scan_kept.txt only if
# every match lies in the text column of a dump line whose 16 characters are exactly its 16 hex bytes; any other match stays a hit
GEN = rb"(^|[^0-9.])(10\.[0-9]{1,3}|192\.168|172\.(1[6-9]|2[0-9]|3[01]))\.[0-9]{1,3}\.[0-9]{1,3}([^0-9.]|$)|[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+"
PP = G + "merge_precheck_logs/privacy_patterns.txt"
PAT = re.compile(b"|".join([GEN] + ([l.strip().encode() for l in open(PP, encoding="utf8") if l.strip() and not l.lstrip().startswith("#")] if os.path.exists(PP) else [])), re.I | re.M)
DUMP = re.compile(rb"([0-9A-F]{8})  ((?:[0-9A-F]{2} ){16}) ([\x20-\x7f]{16})")


def mask(mm):
    hx = bytes(int(x, 16) for x in mm.group(2).split())
    return mm.group(0)[:-16] + b"." * 16 if bytes(c if 32 <= c <= 127 else 46 for c in hx) == mm.group(3) else mm.group(0)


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
summ = (f"SDCARD_JUDGE {VERDICT}" + (f" (not passed: {', '.join(BAD)})" if BAD else "") + f"; SDCARD_FAULT {FAULT}; SDCARD_CURE {CURE}; RECOUNT_END trouble {TROUBLE}; "
        f"COUNT lines the same {NSAME} of {len(cmp_rows)}; RTL_REV {RTL}")
rec = {"run": NAME, "claims": ["C7"],
       "proves": "The chip (the submitted RTL as an FPGA emulation) plays an SD card in SPI mode to an STM32G474 with Zephyr's SD driver; a host whose bytes come at the beat of a timer (our DMA request number and timer) "
                 "is given the registered card program and a corrected one, and the wrong blocks that reach the user without an error are counted: " + summ,
       "date": f"{DAY[:4]}-{DAY[4:6]}-{DAY[6:]}", "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": m}, "result": {"summary": summ},
       "reproduce": f"tools/{KD}/run_sdcard.sh with the registered files; python3 tools/{KD}/judge_sdcard.py tools/{KD}/{PLAN} <run_main> <captures>; perl tools/{KD}/recount_sdcard.pl tools/{KD}/{PLAN} <run_main> <captures>",
       "outside": [f"zephyr {ZV} {ZC[:8]} (https://github.com/zephyrproject-rtos/zephyr), {ZL}, not copied"], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))

# one row of the table in evidence/README.md, after the first SD card run (else after the last board_ row)
line = (f"| `{NAME}` | C7 | The submitted RTL (v4) as an FPGA emulation plays an SD card in SPI mode to an STM32G474 with Zephyr {ZV}'s SD driver, FAT and shell; with a host whose bytes come at the beat of a timer "
        "(our DMA request number and timer) the registered card program and a corrected one are compared by the wrong blocks that reach the user without an error; rows, rules and files registered before the run | "
        f"bit `{m[:8]}`, `src/` `8c316b21` | {summ} |")
R = open(f"{repo}/evidence/README.md", encoding="utf8").read().split("\n")
R = [x for x in R if not x.startswith(f"| `{NAME}` |")]
at = [i for i, x in enumerate(R) if x.startswith(f"| `{FIRST_EV}` |")]
R.insert(at[-1] + 1 if at else max(i for i, x in enumerate(R) if x.startswith("| `board_")) + 1, line)
open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(R))
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > LIMIT]
print("EVIDENCE_DONE", NAME, "files", len(fl), "redacted", len(red), "verdict", VERDICT, "shown", "yes" if ALL else "no", "fault", "seen" if SEEN else "not_seen" if FAULT != "none" else "none",
      "cure", CURE.split(",")[0].replace(" ", "_"), "failed", ",".join(BAD) or "none", "recount_trouble", TROUBLE,
      "counts_same", f"{NSAME}/{len(cmp_rows)}", "rtl_rev", RTL, "rerun_same", "yes" if SAME else "NO", "recount_same", "yes" if SAME_C else "NO",
      "registration", f"{ok}/{len(tab)}", "stamped", "yes" if STAMPED else "NO", "zephyr.bin", "held " + str(len(held)) if held else f"copied {len(ZB)}", "scan_kept", len(kept), "over 1 MB:", big or "none")

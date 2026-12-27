#!/usr/bin/env python3
# SD 카드 셋째 판 보드 시험(쉼이 끼는 DMA 없는 호스트, 물러서는 셋째 카드 프로그램)의 실행 폴더·개발 폴더·등록 문서로 저장소의 증거 폴더, receipt, evidence/README.md 의 표 한 줄을 만드는 도구(build_evidence_sdcard2.py 를 고친 것, 수와 판정은 실행의 judge.txt 에서 읽고 모르는 줄은 그대로 인용)
"""usage: build_evidence_sdcard3.py <repository> <run folder> [devs=<development folders, joined by commas>] [<runner stdout>] [first=<run folder of a first attempt that a tool ended>] [kit=<folder with PREREG_sdcard.md and its .ots; default the director's board_third/>]

The run folder is the one board_third/run_sdcard.sh makes (40_BOARD_EVIDENCE_20261119/sdcard_<bit md5>_<YYYYmmdd_HHMM>, or sdcard_dev_... for a trial
of this tool): RESULT_lines.txt, judge.txt, recount.txt, chip_guard.log, 03_logs/, 04_capture_data/ (pause/<row>.csv.xz, <row>_long.csv.xz),
05_scripts/ (board_third/..., host/images/max_*/zephyr.bin: paths as in the registration's table), run_main/.
Every verdict and number of the text is read from the run's own judge.txt; a line of it that this tool does not know is quoted as it is.
The judge and the second count are run again on the copy and compared, as before. The registered plan is plan_third.tsv in 05_scripts/board_third.
The verdict may be FAIL: the folder is made all the same. If the registration has no .ots yet, the text says "registration not yet stamped".
The evidence is named board_sdcard_third_c16c4d8b_<day of the run folder>; it never meets board_sdcard_c16c4d8b_20261226 or
board_sdcard_fix_c16c4d8b_20261227, and neither of those folders, their receipts or their rows is touched.
Last line: EVIDENCE_DONE <name> ..."""
import datetime, gzip, hashlib, json, lzma, os, re, shutil, subprocess, sys, tempfile

a = [x for x in sys.argv[1:] if "=" not in x]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x)
if len(a) < 2:
    sys.exit(__doc__)
repo, run = os.path.abspath(a[0]), a[1].rstrip("/")
devs = [x.rstrip("/") for x in opt.get("devs", "").split(",") if x]
J = "<work>/"; G = J + "GATE/v3v4_20261222/"
SD = G + "sdcard_host_search_director_20261226"; KD = "board_third"
KIT = opt.get("kit", SD + "/" + KD).rstrip("/"); H = os.path.dirname(os.path.abspath(__file__)); PRE = "PREREG_sdcard.md"
m_ = re.search(r"sdcard_(dev_)?([0-9a-f]{8})_(\d{8})_\d{4}$", os.path.basename(run))
if not m_:
    sys.exit("the run folder is not named sdcard_<bit md5>_<YYYYmmdd_HHMM>: " + run)
IS_DEV = bool(m_.group(1))
DAY = m_.group(3); NAME = "board_sdcard_third_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"
FIRST_EV, FIX_EV = "board_sdcard_c16c4d8b_20261226", "board_sdcard_fix_c16c4d8b_20261227"
assert NAME not in (FIRST_EV, FIX_EV)
if os.path.exists(EV):
    shutil.rmtree(EV)
ZV, ZC, ZL = "v4.5.1", "4e66dbffab0d56bca34990519c5d1cdcc98dcf36", "Apache-2.0"
NEW_PE, PREV_PE = "76b05e87", "2cd61cbf"
MOST, SECTORS = 65, 253
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read()
S5 = run + "/05_scripts"
for f, want in ((f"{S5}/{KD}/fw/sd_card0.pe", NEW_PE), (f"{S5}/{KD}/fw/sd_card0_prev.pe", PREV_PE)):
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
put(H + "/build_evidence_sdcard3.py", "tools/build_evidence_sdcard3.py")
bit = rd(J + "02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b") and m.startswith(m_.group(2))
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")

# Zephyr: what ran and where it comes from; its source is not here
ZB = sorted(os.path.relpath(os.path.join(d, f), S5) for d, _, fs in os.walk(S5) for f in fs if f == "zephyr.bin")
open(EV + "/zephyr.md", "w", encoding="utf8").write(f"""# The host: Zephyr

The microcontroller ran Zephyr {ZV} (`https://github.com/zephyrproject-rtos/zephyr`, commit `{ZC}`, license {ZL}): its SD driver over SPI (`drivers/sdhc/sdhc_spi.c`), its FAT file system and its file system shell. No source file of Zephyr was changed, and the source is not copied here.

| Images | What is ours |
|---|---|
| `tools/host/images/max_*` (rows `dma_*`) | the images of the first registration: `tools/host/sdslot.overlay` and `tools/host/sdslot.conf` choose the pins and the clock |
| `tools/{KD}/host_nodma/images/nodma_*` | the same, and `tools/{KD}/host_nodma/nodma.conf` (the DMA of the SPI driver off) and `tools/{KD}/host_nodma/log.conf` (a larger log buffer) |
| `tools/{KD}/host_nodma/images/paced_*` | the image of the row `dma_2656_*`, and `tools/{KD}/host_nodma/paced.overlay`: in the devicetree the transmit channel is asked by timer 6 (DMA request 8) instead of by SPI1 (11); the shell commands `devmem` of the plan set timer 6. This host is not called an unchanged Zephyr: its DMA request number and the timer are ours |

`tools/host/build.sh` and `tools/{KD}/host_nodma/build.sh` build the images again from the shell sample `zephyr/samples/subsys/shell/fs` for the board `nucleo_g474re`.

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
pl = [x for x in ("plan_third.tsv",) if os.path.exists(f"{KB}/{x}")]
# a development folder in the place of the run (a trial of this tool): its own plan
if not pl:
    pl = sorted(x for x in os.listdir(KB) if re.match(r"plan_\w+\.tsv$", x))
assert len(pl) == 1, f"not one registered plan in 05_scripts/{KD}: {pl}"
PLAN = pl[0]; plan = f"{KB}/{PLAN}"
TMP = tempfile.mkdtemp(prefix="sdcard3_ev_", dir=os.environ.get("TMPDIR"))
RM, SH = unpack(EV + "/run", TMP + "/run")
os.makedirs(EV + "/rerun"); os.makedirs(EV + "/recount")
JOUT = subprocess.run([sys.executable, "-B", f"{KB}/judge_sdcard.py", plan, RM, SH], capture_output=True, text=True).stdout
open(EV + "/rerun/judge.txt", "w").write(JOUT)
RJ = open(f"{run}/judge.txt", encoding="utf8", errors="replace").read() if os.path.exists(f"{run}/judge.txt") else ""
SAME = bool(RJ) and JOUT == RJ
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
open(EV + "/recount/compare.txt", "w").write("# the COUNT lines of judge_sdcard.py and of recount_sdcard.pl, both run again on this copy, one by one: same, the judge's line, the second count's line\n" + "\n".join(cmp_rows)
                                            + f"\n# {NSAME} of {len(cmp_rows)} COUNT lines the same\n")
g = lambda pat, text: (re.search(pat, text, re.M) or re.search("()", "")).group(1) or "none"
TROUBLE = g(r"^RECOUNT_END trouble (\d+)", COUT)
RES = open(f"{run}/RESULT_lines.txt", encoding="utf8", errors="replace").read() if os.path.exists(f"{run}/RESULT_lines.txt") else ""
RTL = g(r"^RTL_REV (0x[0-9a-f]+)", RES); DONE = g(r"^SDCARD_DONE \S+ (.*)$", RES); RESTORE = g(r"^G474_RESTORE (\w+)", RES)

# the run's own judge.txt: every verdict and number of the text comes from here; a line that is not known is kept to be quoted
ROWS, CNT, LAST, UNKNOWN = {}, {}, [], []
for x in RJ.split("\n"):
    if not x.strip():
        continue
    mr = re.match(r"^ROW (\S+) \[([^\]]*)\] (PASS|FAIL):? ?(.*)$", x)
    if mr:
        ROWS[mr.group(1)] = (mr.group(2), mr.group(3), mr.group(4)); continue
    w = x.split()
    if w[0] == "COUNT" and len(w) >= 3:
        CNT.setdefault(w[1], {}).setdefault(w[2], []).append(w[3:]); continue
    if w[0].startswith("SDCARD_"):
        LAST.append(x); continue
    UNKNOWN.append(x)
VJ = [x for x in LAST if re.match(r"^SDCARD_JUDGE \w+$", x)]
VERDICT = VJ[-1].split()[1] if VJ else "none"
TABLE = {k: v[1] for k, v in ROWS.items()}; ROLE = {k: v[0] for k, v in ROWS.items()}; ROWT = {k: v[2] for k, v in ROWS.items()}
BAD = [k for k, v in TABLE.items() if v != "PASS"]
ALL = VERDICT == "PASS" and TROUBLE == "0" and NSAME == len(cmp_rows) and len(cmp_rows) > 0 and RTL == "0x10" and not BAD


def after(tokens, key):
    """the token behind key in a COUNT line, or None"""
    return tokens[tokens.index(key) + 1] if key in tokens and tokens.index(key) + 1 < len(tokens) else None


def card(k):
    t = CNT.get(k, {}).get("card", [[]])[0]
    return dict(zip(t[::2], t[1::2]))


def num(s):
    return int(s) if s is not None and re.fullmatch(r"-?\d+", s) else None


def crc(k):
    t = CNT.get(k, {}).get("crc", [[]])[0]
    return t[0] if t else "?"


def wrong_sectors(k):
    t = CNT.get(k, {}).get("bytes", [[]])[0]
    return num(after(t, "sectors"))


def behind_card(k):
    cd = card(k); w, ag = num(cd.get("wrong")), num(cd.get("again"))
    return w - ag if w is not None and ag is not None else None


def log_refused(k):
    t = CNT.get(k, {}).get("refused", [[]])[0]
    return (num(t[0]) if t else None), num(after(t, "ms"))


# SDCARD_REFUSED: the judge's words for the rows nodma_*; the older judge has no number of the card, then it comes from the line COUNT <row> card (wrong - again)
REF = {}
for x in LAST:
    mm = re.match(r"^SDCARD_REFUSED (\S+?): (\d+) of (\d+) blocks", x)
    if not mm:
        continue
    k = mm.group(1); b = re.search(r"(\d+) behind the search by the card", x); ms = re.search(r"(\d+) ms\b", x); st = re.search(r"card at the end: (\S+)", x)
    REF[k] = {"log": int(mm.group(2)), "of": int(mm.group(3)), "card": int(b.group(1)) if b else behind_card(k), "card_from": "SDCARD_REFUSED" if b else "COUNT card",
              "ms": int(ms.group(1)) if ms else log_refused(k)[1], "state": st.group(1) if st else card(k).get("state", "?"), "line": x}

# the REFUSED check: for each row nodma_*_new the card's own count against the limit of the registration, and the judge's verdict beside it
RCHK = []
for k in sorted(REF):
    v = REF[k]; lim = k.startswith("nodma_") and not k.endswith("_prev")
    over = v["card"] is not None and v["card"] > MOST
    if lim:
        agree = (TABLE.get(k) == "FAIL") if over else True
        RCHK.append(f"{'OK ' if agree else 'BAD'} {k}: {v['card']} of {v['of']} refused behind the search by the card ({v['card_from']}), {v['log']} by the log, limit {MOST}; the judge says {TABLE.get(k, 'no row')}")
    else:
        RCHK.append(f"--- {k}: {v['card']} of {v['of']} refused behind the search by the card ({v['card_from']}), {v['log']} by the log; looked at only, no limit")
for k in sorted(TABLE):
    if k.startswith("nodma_") and not k.endswith("_prev") and k not in REF:
        RCHK.append(f"BAD {k}: no line SDCARD_REFUSED for this row")
RBAD = sum(x.startswith("BAD") for x in RCHK)
open(EV + "/refused_check.txt", "w").write(f"# the blocks refused in the last command (fs read_test) of the rows nodma_*, read in run/judge.txt; at most {MOST} of {SECTORS} in the rows nodma_*_new (registration, \"What decides\", rule 2)\n"
                                           + "\n".join(RCHK) + f"\n# {RBAD} BAD\n")

# registration table against the files that ran (05_scripts before the replacements, and the bit)
tab = re.findall(r"^([0-9a-f]{64})  (\S+)$", open(f"{KIT}/{PRE}", encoding="utf8").read(), re.M) if os.path.exists(f"{KIT}/{PRE}") else []
out, ok = [], 0
for h, n in tab:
    q = f"{S5}/{n}"
    got = sha(bit) if n.endswith(".bit") else sha(rd(q)) if os.path.exists(q) else ""
    good = got == h; ok += good; out.append(f"{'OK ' if good else 'BAD'} {h}  {n}" + ("" if n.endswith(".bit") or os.path.exists(q) else "   (not in the run's 05_scripts)"))
STAMP_WORD = "yes" if STAMPED else "NO, registration not yet stamped"
open(EV + "/registration_check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran; stamped {STAMP_WORD}\n" + "\n".join(out) + f"\nstamped {STAMP_WORD}\n")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# the text: every number below comes from run/judge.txt
MHZ = lambda k: {"664": "0.664", "1328": "1.328", "2656": "2.656"}.get(k.split("_")[1], "?") if k.count("_") else "?"
prog = lambda k: "our test program" if k.startswith("truth") else f"version before ({PREV_PE})" if "_prev" in k else f"third ({NEW_PE})"
sec = lambda ms: f"{ms / 1000:.1f} s" if ms else "?"


def rng(k):
    cd = card(k)
    if not cd or "state" not in cd:
        return "the record is not complete"
    return f"{cd.get('first')} to {cd.get('last')}" if cd["state"] in ("middle", "fell_back") else cd["state"].replace("_", " ")


def row(k):
    cd = card(k); r = REF.get(k); lr, lms = log_refused(k)
    ws = wrong_sectors(k); bc = r["card"] if r else behind_card(k) if lr is not None else None
    return (f"| `{k}` | {ROLE[k]} | {prog(k)} | {cd.get('state', '?').replace('_', ' ')} | {rng(k)} | {cd.get('again', '?')} | {'-' if bc is None else bc} | {crc(k)} | "
            f"{'?' if ws is None else ws} | {sec(r['ms'] if r else lms) if (r or lms) else '-'} | {TABLE[k]} |")


PREV = sorted(k for k in TABLE if k.startswith("nodma_") and k.endswith("_prev"))
PAIR = [(p, p[:-5] + "_new") for p in PREV if p[:-5] + "_new" in TABLE]
PACED = sorted(k for k in TABLE if k.startswith("paced_"))
PACED_OK = [k for k in PACED if TABLE[k] == "PASS"]
COMPARE = []
for p, n in PAIR:
    rp, rn = REF.get(p), REF.get(n)
    if rp and rn and rp["card"] is not None and rn["card"] is not None:
        COMPARE.append((p, n, rp, rn))
OFTEN = [x for x in COMPARE if x[2]["card"] > MOST]
FIXL = f"[record](../{FIX_EV}/summary.md#rows-that-did-not-pass)"
if ALL and OFTEN:
    p, n, rp, rn = OFTEN[0]; wp, wn = wrong_sectors(p), wrong_sectors(n)
    head = (f"Yes, at {MHZ(p)} MHz on this bench. A host without DMA that is held up now and then got {rp['card']} of {rp['of']} blocks refused in `fs read_test` from the version before ({PREV_PE}) "
            f"and {rn['card']} from the third version, which falls back, both by the card's own count; the file came in {sec(rp['ms'])} before and in {sec(rn['ms'])} now, "
            f"and {'no wrong byte reached the user in either' if wp == 0 and wn == 0 else f'sectors with a wrong byte passed on: {wp} and {wn}'}. "
            f"With the hosts with DMA the card worked as before. The run of 2026-12-27 10:52, in which the version before failed, stands ({FIXL}).")
elif ALL:
    head = ("The run passed. " + (f"The version before was refused only {COMPARE[0][2]['card']} of {COMPARE[0][2]['of']} blocks this time, so the failure of the last run did not come again, "
            f"and the row `{COMPARE[0][1]}` shows no difference between the two versions. " if COMPARE else "There is no pair of rows of the two versions to compare. ")
            + f"The run of 2026-12-27 10:52, in which the version before failed, stands ({FIXL}).")
else:
    head = ("Not shown. " + (f"Rows that did not pass: {', '.join(f'`{k}`' for k in BAD)}." if BAD else "")
            + ("" if VERDICT == "PASS" else f" The judge says {VERDICT}.") + ("" if TROUBLE == "0" else f" The second count reports trouble ({TROUBLE}).")
            + ("" if NSAME == len(cmp_rows) else f" {len(cmp_rows) - NSAME} COUNT lines of the judge and the second count differ.")
            + ("" if RTL == "0x10" else f" The circuit reported RTL_REV {RTL}, not 0x10.")
            + f" The run of 2026-12-27 10:52, in which the version before failed, stands as well ({FIXL}).").strip()
FAILS = "" if not BAD else "## Rows that did not pass\n\n" + "".join(f"- `{k}` ({ROLE[k]}): **{TABLE[k]}**. The judge's line: `{ROWT[k][:700]}`\n" for k in BAD) + "\nOne row that misses is a FAIL of the whole run (registration, \"What decides\").\n\n"
UNK = "" if not UNKNOWN else "## Lines of the judge that this tool does not read\n\nQuoted as they stand in `run/judge.txt`:\n\n```\n" + "\n".join(UNKNOWN) + "\n```\n\n"


def devrow(d):
    s = short(d); jt = open(f"{d}/judge.txt", encoding="utf8", errors="replace").read() if os.path.exists(f"{d}/judge.txt") else ""
    rows = re.findall(r"^ROW (\S+) \[[^\]]*\] (PASS|FAIL):(.*)$", jt, re.M)
    why = lambda w: re.split(r";|\*\*", w.split("**")[1])[0].strip()[:90]
    seen = "; ".join(f"`{k}` {v}" + (f" ({why(w)})" if v == "FAIL" and "**" in w else "") for k, v, w in rows) or "no judge's lines"
    pls = [x for x in sorted(os.listdir(f"{d}/05_scripts/{KD}")) if re.match(r"plan_\w*dev\w*\.tsv$", x)] if os.path.isdir(f"{d}/05_scripts/{KD}") else []
    now = "-"
    if pls and os.path.isdir(f"{d}/run_main"):
        t = tempfile.mkdtemp(prefix="dev_", dir=TMP); r_, s_ = unpack(f"{EV}/development/{s}", t)
        jn = subprocess.run([sys.executable, "-B", f"{KB}/judge_sdcard.py", f"{d}/05_scripts/{KD}/{pls[0]}", r_, s_], capture_output=True, text=True).stdout
        now = "; ".join(f"`{k}` {v}" + (f" ({why(w)})" if v == "FAIL" and "**" in w else "") for k, v, w in re.findall(r"^ROW (\S+) \[[^\]]*\] (PASS|FAIL):(.*)$", jn, re.M)) or "-"
    what = "; ".join(x for x in jt.split("\n") if x.startswith(("SDCARD_REFUSED", "SDCARD_CAUSE"))) or "-"
    return f"| `development/{s}` | {seen} | {now} | {what} |"


DEVT = "" if not devs else ("## Development runs\n\nBefore the registration; not used for any claim. The verdicts are the judge's of that time.\n\n| Folder | The judge of that time | The registered judge on the same logs | Its lines SDCARD_REFUSED and SDCARD_CAUSE then |\n|---|---|---|---|\n"
                            + "\n".join(devrow(d) for d in devs) + "\n\n")
shutil.rmtree(TMP)
stamp = datetime.datetime.fromtimestamp(os.stat(f"{KIT}/{PRE}.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d") if STAMPED else "**registration not yet stamped**"
tm = lambda p: datetime.datetime.fromtimestamp(os.stat(f"{run}/{p}").st_mtime).strftime("%H:%M") if os.path.exists(f"{run}/{p}") else "?"
T0, T1 = tm("03_logs/load.txt"), tm("judge.txt")
pre = open(f"{KIT}/{PRE}", encoding="utf8").read() if os.path.exists(f"{KIT}/{PRE}") else ""
part = lambda h: pre.split(h)[1].split("\n## ")[0].strip() if h in pre else ""
question = (re.search(r"^# Registration: (.*)$", pre, re.M) or re.search("(.*)", "")).group(1).strip()
notshown = part("## What this run does not show")
ZT = "the images are in the folders tools/host/images and tools/" + KD + "/host_nodma/images" if not held else "an image over 1 MB is not copied; `zephyr.md` has its SHA-256 and how to build it"
CMD = f"python3 tools/{KD}/judge_sdcard.py tools/{KD}/{PLAN} <run_main> <captures>` and `perl tools/{KD}/recount_sdcard.pl tools/{KD}/{PLAN} <run_main> <captures>"
CARDROWS = [k for k in TABLE if not k.startswith("truth")]
DEVNOTE = ("\n> **A trial of the tool.** This folder was made from a development run in the place of the registered run; it is not a result.\n" if IS_DEV else "")
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}
{DEVNOTE}
**The question.** {(question[:1].upper() + question[1:]) if question else 'see the registration'}

**The answer.** {head}

**Result: `SDCARD_JUDGE {VERDICT}`**: {sum(v == 'PASS' for v in TABLE.values())} of {len(TABLE)} rows passed. The second count says `RECOUNT_END trouble {TROUBLE}`, and {NSAME} of {len(cmp_rows)} of its COUNT lines are the judge's. The circuit reported `RTL_REV {RTL}`. The runner's last line: `SDCARD_DONE ... {DONE}`. The chip is the submitted design in an FPGA, not silicon.

The judge's last lines, as they stand in `run/judge.txt`; `SDCARD_CAUSE` and `SDCARD_REFUSED` of the version before are observed only, no part of PASS or FAIL:

```
{chr(10).join(LAST)}
```

## The runs before

- The first registration ([`{FIRST_EV}`](../{FIRST_EV}/summary.md)) ran the card program a76af977 with hosts that use DMA.
- The second ([`{FIX_EV}`](../{FIX_EV}/summary.md)) ran a corrected program, {PREV_PE}, and failed: with a host without DMA the card's search held, but in `fs read_test` the host refused most blocks, and lines of the log were lost ([rows that did not pass](../{FIX_EV}/summary.md#rows-that-did-not-pass)). That result stands and is not replaced by this run.
- This run: the third version `tools/{KD}/fw/sd_card0.pe`, {NEW_PE}, which falls back to the ordinary way of answering when three of the last eight launched blocks were refused; the version before is `tools/{KD}/fw/sd_card0_prev.pe`, {PREV_PE}. The hosts are an STM32G474 with Zephyr {ZV}'s SD driver, FAT and shell; what is ours in each image is in [zephyr.md](zephyr.md).

## The rows of a card

Offsets are chip clocks of 20 ns from the falling clock edge. "Refused in the search": blocks the host asked for again while the card searched (the card's `again`). "Refused behind the search": in the last command, by the card's own count. "Wrong sectors passed on": sectors of the 20,480 printed bytes of `DATA.BIN` with a wrong byte, in a command that ended without an error.

| Row | Role | Program | Card at the end | Range found by the card | Refused in the search | Refused behind the search | Lines "Bad data CRC" | Wrong sectors passed on | Last command | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
{chr(10).join(row(k) for k in CARDROWS)}

The blocks refused in the last command of the rows `nodma_*`, against the limit of {MOST} of {SECTORS}: [refused_check.txt](refused_check.txt) ({RBAD} BAD).

## The truth rows

| Row | The judge's line | Verdict |
|---|---|---|
{chr(10).join(f"| `{k}` | {ROWT[k][:220]} | {TABLE[k]} |" for k in TABLE if k.startswith('truth'))}

{FAILS}{UNK}{DEVT}## What this run does not show

{notshown}

The chip is the submitted design in an FPGA, not silicon.

## How it was done

- The rows, the rules and the files were fixed in the [registration](registration/{PRE}) before the run. Its time stamp: {stamp}. The bit was loaded at {T0} and the judge spoke at {T1} (KST). The table of files: {ok} of {len(tab)} are the ones that ran ([registration_check.txt](registration_check.txt)).{' A first attempt that a tool ended is in `first_attempt/`.' if 'first' in opt else ''}
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, md5 `{m[:8]}` ([bitstream.sha256](bitstream.sha256)); the G474's original program was written back at the end: `G474_RESTORE {RESTORE}`.
- The judge run again on this copy prints {'the same lines' if SAME else '**other lines**'} as in the run ([`rerun/`](rerun/judge.txt)). The second count (`recount_sdcard.pl`, Perl, no shared code; it counts in the bytes as they came from the port) run again prints {'the same lines' if SAME_C else '**other lines**'} ([`recount/`](recount/recount.txt), [compare.txt](recount/compare.txt)).
- The captures of the pins are `run/04_capture_data/pause/<row>.csv.xz` and `<row>_long.csv.xz`, packed by the runner after the judge read them; unpack them into one folder to count again.
- Zephyr's source is not in this folder; {ZT}.

## Files

| File | What |
|---|---|
| `registration/` | the registration{' and its proof' if STAMPED else ' (registration not yet stamped)'}, byte for byte |
| `run/` | the run: the shell's lines with times (`run_main/<row>.txt`), the bytes as they came from the port (`.raw`), the chip's record (`_board.txt`), the captures (`04_capture_data/pause/`), the board's logs (`03_logs/`), the judge and the second count |
| `development/` | development runs before the registration; not used for any claim |
| `rerun/`, `recount/` | the judge and the second count run again on this copy, and their COUNT lines compared |
| `refused_check.txt` | the refused blocks of the rows `nodma_*` against the limit of the registration |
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
refs = "; ".join(f"SDCARD_REFUSED {k} {v['card']} of {v['of']} by the card" for k, v in sorted(REF.items()))
summ = (f"SDCARD_JUDGE {VERDICT}" + (f" (not passed: {', '.join(BAD)})" if BAD else "") + (f"; {refs}" if refs else "") + f"; RECOUNT_END trouble {TROUBLE}; "
        f"COUNT lines the same {NSAME} of {len(cmp_rows)}; RTL_REV {RTL}" + ("" if STAMPED else "; registration not yet stamped") + ("; development run in the place of the registered run (trial)" if IS_DEV else ""))
result = {"summary": summ, "verdict": VERDICT, "shown": ALL, "failed": BAD, "recount_trouble": TROUBLE, "counts_same": [NSAME, len(cmp_rows)], "rtl_rev": RTL,
          "rerun_same": SAME, "recount_same": SAME_C, "stamped": STAMPED, "development": IS_DEV, "refused_check_bad": RBAD,
          "refused": {k: {x: v[x] for x in ("log", "of", "card", "ms", "state")} for k, v in REF.items()},
          "pairs": [[p, n] for p, n, _, _ in COMPARE], "often_limit": MOST,
          "paced": {"rows": len(PACED), "passed": len(PACED_OK), "wrong_sectors": [wrong_sectors(k) for k in PACED]},
          "programs": {"third": NEW_PE, "prev": PREV_PE}, "earlier": [FIRST_EV, FIX_EV]}
rec = {"run": NAME, "claims": ["C7"],
       "proves": "The chip (the submitted RTL as an FPGA emulation) plays an SD card in SPI mode to an STM32G474 with Zephyr's SD driver; a host without DMA that is held up now and then "
                 f"is given the card program of the failed run ({PREV_PE}) and a third version ({NEW_PE}) that falls back, and the blocks that the host refuses are counted: " + summ,
       "date": f"{DAY[:4]}-{DAY[4:6]}-{DAY[6:]}", "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": m}, "result": result,
       "reproduce": f"tools/{KD}/run_sdcard.sh with the registered files; python3 tools/{KD}/judge_sdcard.py tools/{KD}/{PLAN} <run_main> <captures>; perl tools/{KD}/recount_sdcard.pl tools/{KD}/{PLAN} <run_main> <captures>",
       "outside": [f"zephyr {ZV} {ZC[:8]} (https://github.com/zephyrproject-rtos/zephyr), {ZL}, not copied"], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))

# one row of the table in evidence/README.md, after the row of the failed second run (else after the first SD card run, else after the last board_ row); no other row is touched
line = (f"| `{NAME}` | C7 | The submitted RTL (v4) as an FPGA emulation plays an SD card in SPI mode to an STM32G474 with Zephyr {ZV}'s SD driver, FAT and shell; with a host without DMA that is held up now and then, "
        f"the card program of the failed run `{FIX_EV}` and a third version that falls back are compared by the blocks that the host refuses; rows, rules and files registered before the run"
        f"{'' if STAMPED else ' (registration not yet stamped)'} | bit `{m[:8]}`, `src/` `8c316b21` | {summ} |")
R = open(f"{repo}/evidence/README.md", encoding="utf8").read().split("\n")
R = [x for x in R if not x.startswith(f"| `{NAME}` |")]
at = [i for i, x in enumerate(R) if x.startswith(f"| `{FIX_EV}` |")] or [i for i, x in enumerate(R) if x.startswith(f"| `{FIRST_EV}` |")]
R.insert(at[-1] + 1 if at else max(i for i, x in enumerate(R) if x.startswith("| `board_")) + 1, line)
open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(R))
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > LIMIT]
print("EVIDENCE_DONE", NAME, "files", len(fl), "redacted", len(red), "verdict", VERDICT, "shown", "yes" if ALL else "no",
      "refused", ",".join(f"{k}={v['card']}" for k, v in sorted(REF.items())) or "none", "refused_check_bad", RBAD, "failed", ",".join(BAD) or "none", "recount_trouble", TROUBLE,
      "counts_same", f"{NSAME}/{len(cmp_rows)}", "rtl_rev", RTL, "rerun_same", "yes" if SAME else "NO", "recount_same", "yes" if SAME_C else "NO",
      "registration", f"{ok}/{len(tab)}", "stamped", "yes" if STAMPED else "NO(registration not yet stamped)", "unknown_lines", len(UNKNOWN), "development", "yes" if IS_DEV else "no",
      "zephyr.bin", "held " + str(len(held)) if held else f"copied {len(ZB)}", "scan_kept", len(kept), "over 1 MB:", big or "none")

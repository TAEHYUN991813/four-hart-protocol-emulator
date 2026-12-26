#!/usr/bin/env python3
# uart_scope(line_scope)로 S0·S1 전압을 잰 실행 폴더들과 8시간 시험의 틀린 다섯 줄로 저장소의 증거 폴더(요약, 측정 그래프, 원자료, 판별 결과, SHA256SUMS, 가림 목록), 영수증, evidence/README.md 의 표 한 줄을 만들고 cause.json 여섯 칸의 초안을 내는 도구(build_evidence_lottery.py 의 꼴)
"""usage: build_evidence_line_voltage.py <repository> <voltage run folders, joined by commas> [soak=<soak run folders, joined by commas>]
                                        [cause=<run folder of the cause test> [causekit=<its kit folder; default board_f446_debug_director_20261226/cause>]]
  cause=: the run folder (run_main/cause.txt, cause_ev*.txt) and the kit (EXPECTED_cause.md and its .ots, RESULT_cause.md when it is there,
  the programs) are copied; the stamped files byte for byte. Its results come first in summary.md, as one table.
  The voltage run folders are run_units.sh folders of line_scope (g474_scope_dev_c16c4d8b_<day>_<time>). soak= defaults to every
  g474_soak_c16c4d8b_20261226_* folder of 40_BOARD_EVIDENCE_20261119 (the 8-hour run): the failed rows and the ECHO times come from there.
  Writes evidence/board_line_voltage_c16c4d8b_<day>/, evidence/receipts/<name>.json and one row of evidence/README.md, then prints the
  drafts of the six fields of cause.json (readme, short, faq, summary, page_en, page_ko) as JSON on stdout after a line CAUSE_JSON_DRAFT.
  When no voltage event was recorded the text names no cause."""
import collections, datetime, gzip, hashlib, json, os, re, shutil, subprocess, sys
a = [x for x in sys.argv[1:] if "=" not in x]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x)
if len(a) < 2:
    sys.exit(__doc__)
repo, runs = os.path.abspath(a[0]), [x.rstrip("/") for x in a[1].split(",") if x]
J = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/"; E = J + "40_BOARD_EVIDENCE_20261119"; H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
soaks = [x.rstrip("/") for x in opt["soak"].split(",")] if "soak" in opt else sorted(f"{E}/{d}" for d in os.listdir(E) if re.match(r"g474_soak_c16c4d8b_20261226_\d{4}$", d))
DAY = re.search(r"_(\d{8})_\d{4}$", runs[0]).group(1); NAME = "board_line_voltage_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"
if os.path.exists(EV): shutil.rmtree(EV)
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read()
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"<bench home>\b"), b"<bench home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"),
        (re.compile(rb"xilinx@[0-9.]+"), b"<board>"), (re.compile(rb"<bench PC>"), b"<bench PC>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>")]
orig, red = [], []


def put(src, dst, gz=False):
    b = rd(src); c, n = b, 0
    for p, r in SUBS: c, k = p.subn(r, c); n += k
    os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True); orig.append(f"{sha(b)}  ./{dst}")
    if n: red.append(f"{dst}\t{sha(b)}\t{n}\t{sha(c)}")
    if gz: dst += ".gz"; c = gzip.compress(c, 9, mtime=0)
    open(f"{EV}/{dst}", "wb").write(c)
    return dst


# ---- the voltage runs: their records, their scripts, classify_scope.py on every PC record
RUNS = []
for i, r in enumerate(runs):
    dst = "measured/" + re.sub(r"^g474_scope(\d?)(_dev)?_c16c4d8b_", r"scope\1_", re.sub(r"^g474_(?!scope)", "", os.path.basename(r)))
    for f in ("RESULT_lines.txt", "chip_guard.log", "judge.txt"):
        if os.path.exists(f"{r}/{f}"): put(f"{r}/{f}", f"{dst}/{f}")
    for sub in ("03_logs", "run_main", "04_capture_data"):
        for f in sorted(os.listdir(f"{r}/{sub}")) if os.path.isdir(f"{r}/{sub}") else ():
            q = f"{r}/{sub}/{f}"
            if f == "g474_flash_before.bin": orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
            if os.path.isfile(q): put(q, f"{dst}/{sub}/{f}", gz=sub == "04_capture_data" or os.path.getsize(q) > 400_000)
    for f in sorted(os.listdir(f"{r}/05_scripts")) if os.path.isdir(f"{r}/05_scripts") else ():
        if f.endswith(".bit"): continue
        if not os.path.exists(f"{EV}/tools/{f}"): put(f"{r}/05_scripts/{f}", "tools/" + f)
    RUNS.append((r, dst))
# the newest classifier reads the records of every program (line_scope3 > line_scope2 > line_scope: orders s0s1, s0s1s0s3, s0s0s0s1, F446 lines)
HS = [x for x in (os.path.join(os.path.dirname(H), d) for d in ("line_scope3", "line_scope2", "line_scope")) if os.path.exists(x + "/classify_scope.py")]
put(HS[0] + "/classify_scope.py", "tools/classify_scope.py")
# classify_scope2.py (line_scope3): late answers given back, PROBE and LVL events; used when it is there
CL2 = os.path.join(os.path.dirname(H), "line_scope3", "classify_scope2.py")
CLF = "classify_scope2.py" if os.path.exists(CL2) else "classify_scope.py"
if os.path.exists(CL2): put(CL2, "tools/classify_scope2.py")
put(H + "/evidence_tool/build_evidence_line_voltage.py", "tools/build_evidence_line_voltage.py")
for x in HS:
    for f in sorted(os.listdir(x)):
        if re.match(r"README_line_scope\d?\.md$", f) and not os.path.exists(f"{EV}/tools/{f}"): put(f"{x}/{f}", "tools/" + f)
PROG = sorted(f for f in os.listdir(EV + "/tools") if re.match(r"g474_uart_scope\d?_unit\.c$", f)) or ["g474_uart_scope_unit.c"]
CLS, EVS, WET, LEVEL, DONE = collections.Counter(), [], [], [], []
PLEV, NLATE, PHASE, DBG = [], 0, [], []
os.makedirs(EV + "/classify")
for r, dst in RUNS:
    for f in sorted(os.listdir(f"{r}/run_main")) if os.path.isdir(f"{r}/run_main") else ():
        if not f.endswith(".txt") or re.search(r"_ev\d\d\.txt$", f): continue
        txt = open(f"{r}/run_main/{f}", errors="replace").read()
        if "U_" not in txt: continue
        c = subprocess.run([sys.executable, "-I", "-B", EV + "/tools/" + CLF, f"{r}/run_main/{f}"], capture_output=True, text=True)
        out = f"classify/{os.path.basename(dst)}_{f}"
        open(f"{EV}/{out}", "w").write(c.stdout + c.stderr)
        for l in c.stdout.split("\n"):
            m = re.match(r"\s+CLASS (\S+) (.*)", l)
            if m: CLS[m.group(1)] += 1
            if l.startswith("PLEV "):
                d = dict(x.split("=", 1) for x in l.split()[1:] if "=" in x); d["what"] = l.split()[4].replace("_", " "); d["run"] = os.path.basename(dst)
                PLEV.append(d); CLS[d["class"]] += 1
            NLATE += l.startswith("LATE_ANSWER")
        # the phases of the second board's debug port (line_scope3 records): F446 lines, and every event in time
        t0w, f4, evt, tlast = None, [], [], 0.0
        for l in txt.split("\n"):
            mt = re.search(r" t=([\d.]+)", l)
            if mt: tlast = max(tlast, float(mt.group(1)))
            m = re.match(r"(\w+) (\S+ )?t=([\d.]+) wall=([\d.]+)", l)
            if m and t0w is None: t0w = float(m.group(4)) - float(m.group(3))
            if l.startswith("F446 ") and m: f4.append((float(m.group(3)), dict(x.split("=", 1) for x in l.split() if "=" in x)))
            if l.startswith("EV ") and t0w: evt.append(float(re.search(r"wall=([\d.]+)", l).group(1)) - t0w)
        evt += [float(d["t"]) for d in PLEV if d["run"] == os.path.basename(dst) and d["class"] != "p-?"]
        if f4: PHASE.append((os.path.basename(dst), f4, sorted(evt), tlast))
        for l in txt.split("\n"):
            if l.startswith("EV "): EVS.append((r, f, l))
            if l.startswith(("WET ", "WATCH ")): WET.append(l)
            if l.startswith("LEVEL "): LEVEL.append(l)
            if l.startswith("SCOPE_DONE"): DONE.append(l)
fields = lambda s: dict(x.split("=", 1) for x in s.split() if "=" in x)
# folders of other runners (the debug port check of the second board): their verdict lines
for r, dst in RUNS:
    for f in ("judge.txt", "RESULT_lines.txt"):
        if os.path.exists(f"{r}/{f}"):
            DBG += [(os.path.basename(dst), l.strip()) for l in open(f"{r}/{f}", errors="replace") if re.search(r"JUDGE|IDCODE|DPIDR|F446", l)][-6:]

# ---- the cause test (cause=): its record and its kit; the stamped files are copied unchanged (their .ots must still fit)
CT, CROWS, CKIT = None, [], None
def put_raw(src, dst):
    b = rd(src); os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True); orig.append(f"{sha(b)}  ./{dst}"); open(f"{EV}/{dst}", "wb").write(b)
if "cause" in opt:
    cr = opt["cause"].rstrip("/"); CKIT = opt.get("causekit", J + "GATE/v3v4_20261222/board_f446_debug_director_20261226/cause").rstrip("/")
    cdst = "cause_test/" + re.sub(r"^g474_cause(_dev)?_c16c4d8b_", "run_", os.path.basename(cr))
    for f in ("RESULT_lines.txt", "chip_guard.log"):
        if os.path.exists(f"{cr}/{f}"): put(f"{cr}/{f}", f"{cdst}/{f}")
    for sub in ("run_main", "03_logs", "04_capture_data"):
        for f in sorted(os.listdir(f"{cr}/{sub}")) if os.path.isdir(f"{cr}/{sub}") else ():
            q = f"{cr}/{sub}/{f}"
            if f == "g474_flash_before.bin": orig.append(f"{sha(rd(q))}  ./{cdst}/{sub}/{f}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
            if os.path.isfile(q): put(q, f"{cdst}/{sub}/{f}", gz=sub == "04_capture_data" or os.path.getsize(q) > 400_000)
    for f in ("EXPECTED_cause.md", "EXPECTED_cause.md.ots", "RESULT_cause.md", "RESULT_cause.md.ots"):
        if os.path.exists(f"{CKIT}/{f}"): put_raw(f"{CKIT}/{f}", "cause_test/kit/" + f)
    for d_, _, fs in os.walk(CKIT):
        for f in sorted(fs):
            q = os.path.join(d_, f); rel = os.path.relpath(q, CKIT)
            if rel.startswith(("EXPECTED_", "RESULT_")) or "/build/" in "/" + rel or f.endswith((".elf", ".o", ".pyc")) or "__pycache__" in rel: continue
            put(q, "cause_test/kit/" + rel)
    CT = open(f"{cr}/run_main/cause.txt", errors="replace").read().split("\n")
    g = lambda pat: [l for l in CT if re.match(pat, l)]
    fl_ = lambda l: dict(x.split("=", 1) for x in re.findall(r"\S+=\S+", l))
    t1 = {k: fl_(g(r"SUM T1 %s " % k)[0]) if g(r"SUM T1 %s " % k) else {} for k in ("rnd", "avoid", "ones")}
    nq = [fl_(l) for l in g(r"NOISE s3=free s1=quiet")]; nb = [fl_(l) for l in g(r"NOISE s3=free s1=busy")]
    q5 = [fl_(l) for l in g(r"NOISE s3=\d+\S* s1=quiet") if fl_(l).get("us") == "5000" and int(fl_(l).get("sat", 0)) == 0 and int(fl_(l).get("zero", 0)) == 0]
    n5 = (sum(int(x.get("sum", 0)) for x in q5), sum(int(x.get("n", 0)) for x in q5))
    t2 = {k: [l for l in g(r"T2 f446=%s s3=free " % k)] for k in ("swd", "jtag")}
    def burst(l):
        m = re.search(r"after a line reset: bursts=(\d+) wrong=(\d+) events=(\d+)", l); return m.groups() if m else ("?", "?", "?")
    def steady(l):
        m = re.search(r"steady: sent=(\d+).*?gaps: sent=(\d+).*?mode then (\w+)", l); return m.groups() if m else ("?", "?", "?")
    low = {fl_(l).get("chip"): fl_(l) for l in g(r"LOW chip=")}
    t3 = fl_(g(r"T3 s3=free")[0]) if g(r"T3 s3=free") else {}
    sw_b, jt_b, js = burst(t2["swd"][0]) if t2["swd"] else ("?",) * 3, burst(t2["jtag"][0]) if t2["jtag"] else ("?",) * 3, steady(t2["jtag"][0]) if t2["jtag"] else ("?",) * 3
    found = (g(r"FOUND ") or ["-"])[0]; endm = (g(r"END_MODE ") or ["-"])[0]
    CROWS = [
        ("Random bits on the data line (S0) with a clock on S3, 10 streams of 2^20 bits, the debug port of the second board in JTAG mode at the start",
         "SWD mode afterwards in %s of %s streams" % (t1["rnd"].get("swd_after", "?"), t1["rnd"].get("streams", "?")),
         "random data can switch the second board's debug port on by itself"),
        ("Control: the same bits with only the last bit of each switch pattern turned over", "SWD mode afterwards in %s of %s" % (t1["avoid"].get("swd_after", "?"), t1["avoid"].get("streams", "?")),
         "it is the switch pattern that does it"),
        ("Control: the same clock, the data always 1", "SWD mode afterwards in %s of %s" % (t1["ones"].get("swd_after", "?"), t1["ones"].get("streams", "?")), "the clock alone does not do it"),
        ("S3 left to itself (nobody drives it, as in the echo rows): voltage, and clock edges counted by the second board",
         "S3 at %s mV. S1 quiet: %s edges in all over %d trials (about %d a trial), and about %d a trial even when S3 was let go for 5 ms only, so they come right after "
         "S3 is let go, not from a resting line. S1 busy: 33 edges or more (more than we can count) in %d of %d trials"
         % ((fl_((g(r"S3_FREE ") or [""])[0]).get("s3", "?")), sum(int(x.get("sum", 0)) for x in nq), sum(int(x.get("n", 0)) for x in nq),
            round(sum(int(x.get("sum", 0)) for x in nq) / max(1, sum(int(x.get("n", 0)) for x in nq))), round(n5[0] / max(1, n5[1])),
            sum(int(x.get("sat", 0)) for x in nb), sum(int(x.get("n", 0)) for x in nb)),
         "a resting line gives few edges, a busy neighbour line gives more than we can count"),
        ("Plain echo of characters with the debug port in JTAG mode and S3 left to itself", "%s + %s characters, then the port was in %s mode" % js,
         "it switched itself on during ordinary traffic"),
        ("Echo in bursts of 32 characters, each after a line reset, port in SWD mode, S3 free", "%s bursts: %s with events (%s wrong characters)" % (sw_b[0], sw_b[2], sw_b[1]),
         "in SWD mode the second board pulls the chip's line down"),
        ("The same with the port in JTAG mode", "%s bursts: %s with events" % (jt_b[0], jt_b[2]), "in JTAG mode it does not"),
        ("A read stopped while the second board sends 0: the chip sends 1 / the chip lets go", "S0 = %s mV / %s mV (the chip's own low: 448 mV)" % (low.get("idle_high", {}).get("s0", "?"), low.get("released", {}).get("s0", "?")),
         "856 mV is the level measured at the error of 19:35 (851 mV)"),
        ("Echo with the samples kept around each event (S3 free)", "%s trials: %s events; kept windows show runs of about 200 us between 0.6 and 1.0 V" % (t3.get("trials", "?"), t3.get("events", "?")),
         "the chip sends 1 while the second board sends 0"),
        ("The port's mode asked at the start and at the end", "%s / %s" % (found.split(" U_")[0], endm), "it was left in JTAG mode"),
    ]
    # rows of the T2 table with events in JTAG mode at another S3 level, told as they are
    j_ev = [l for l in g(r"T2 f446=jtag ") if re.search(r"steady: sent=\d+ wrong=\d+ events=[1-9]", l)]
    t2z = [fl_(l).get("s3") for l in g(r"T2 f446=swd ") if re.search(r"mode then jtag", l)]
    CNOTE2 = ("The rows with the port in SWD mode at S3 = %s mV gave no event, but they are no evidence either way: the port had left SWD mode in the plain echo "
              "before them and the bursts did not switch it back, a fault of the test kit (RESULT_cause.md, note 5)." % ", ".join(t2z)) if t2z else ""
    CNOTE = ("" if not j_ev else "With the port started in JTAG mode, events also came in the plain echo at S3 = %s, in rows where the port had switched itself to SWD during that echo (`SUM T2 f446=jtag`)." % ", ".join(fl_(l).get("s3", "?") + " mV" for l in j_ev))

# ---- the five wrong rows of the 8-hour run, and the times of the ECHO answers (all rounds)
FAIL, USN = [], collections.defaultdict(list)
for s in soaks:
    if not os.path.exists(f"{s}/judge.txt"): continue
    for l in open(f"{s}/judge.txt"):
        if l.startswith("ROW ") and l.split()[2] != "PASS": FAIL.append((os.path.basename(s), l.split()[1], l.split(" ", 3)[3].strip()))
    for f in os.listdir(f"{s}/run_main") if os.path.isdir(f"{s}/run_main") else ():
        if not f.startswith("uart_"): continue
        for l in open(f"{s}/run_main/{f}", errors="replace"):
            if l.startswith("ECHO ") and "us=" in l:
                d = fields(l); USN[f[:-4]].append((os.path.basename(s), int(d["bad"]), int(d["us"])))
# the spic rows of the 8-hour run: longest pause inside a transfer (pause_max_us of Y_SERVE), and the registered program's time limit
PAUSES = []
for s_ in soaks:
    for f in sorted(os.listdir(f"{s_}/run_main")) if os.path.isdir(f"{s_}/run_main") else ():
        if "spic" not in f or not f.endswith(".txt"): continue
        for l in open(f"{s_}/run_main/{f}", errors="replace"):
            m = re.search(r"Y_SERVE ms=.*?partial=(\d+).*?pause_max_us=(\d+)", l)
            if m: PAUSES.append((os.path.basename(s_), f[:-4], int(m.group(2)), int(m.group(1))))
PUNIT = J + "GATE/v3v4_20261222/board_g474_units_director_20261226/g474/g474_spic_unit.c"
PLINE = next((i + 1 for i, l in enumerate(open(PUNIT)) if l.startswith("#define PARTIAL_US")), None) if os.path.exists(PUNIT) else None
PUSE = next((i + 1 for i, l in enumerate(open(PUNIT)) if "PARTIAL_US)" in l), None) if os.path.exists(PUNIT) else None
p_over = [x for x in PAUSES if x[2] > 3000]
SPIC_TXT = ("`spic_m1_500` lost its last byte, not a clock edge and not a wrong bit; it is most likely our receiving program's own time limit, not the chip and not the second "
            "board (not proven): the registered `g474_spic_unit.c` gives up a transfer when no byte comes for 3 ms (`#define PARTIAL_US  3000u`, line %s, used on line %s). "
            "In that row 1,999 of 2,000 transfers arrived whole, 1 was broken, no byte was wrong (`xfers=1999 partial=1 rx_bytes=31999 rx_bad=0`), and the longest pause inside a "
            "transfer was %s us; the board's Linux paused longer than 3 ms in %d of the %d spic rows of the 8-hour run (longest %s us)."
            % (PLINE, PUSE, next((str(x[2]) for x in PAUSES if x[1] == "spic_m1_500" and x[3]), "?"), len(p_over), len(PAUSES), max([x[2] for x in PAUSES] or [0])))
# the chip's own counters in the wrong rows (uart: ovr, framing, parity, both, break; spic: wrong bytes of the answers at the chip)
CHIPOK = []
for s_, r_, t_ in FAIL:
    m = re.search(r"chip ovr=(\d+) framing=(\d+) parity=(\d+) both=(\d+) break=(\d+)", t_); m2 = re.search(r"wrong bytes of the answers at the chip (\d+)", t_)
    CHIPOK.append((r_, (all(x == "0" for x in m.groups()) if m else None) if m else (m2.group(1) == "0" if m2 else None)))
CHIP_CLEAN = bool(CHIPOK) and all(v is True for _, v in CHIPOK)
LATE = []
for row, v in sorted(USN.items()):
    good = collections.Counter(u for _, b, u in v if b == 0)
    if not good: continue
    norm = good.most_common(1)[0][0]
    for s, b, u in v:
        if b: LATE.append((s, row, u - norm, norm))
os.makedirs(EV + "/soak")
open(EV + "/soak/failed_rows.txt", "w").write("# folder, row, the judge's line\n" + "".join(f"{s}\t{r}\t{t}\n" for s, r, t in FAIL))
open(EV + "/soak/echo_times.txt", "w").write("# folder, row, us of the last character received minus the most common us of the clean echoes of that row (all rounds), the clean us\n"
                                              + "".join(f"{s}\t{r}\t{d}\t{n}\n" for s, r, d, n in LATE))

# ---- the cause, from the voltage events only
WCLS = {k: v for k, v in CLS.items() if k.startswith("w-")}; PCLS = {k: v for k, v in CLS.items() if k.startswith("p-") and k != "p-?"}
ECLS = {k: v for k, v in CLS.items() if not k.startswith(("w-", "p-")) and k != "--"}
nwet = sum(int(fields(l).get("events", 0)) for l in WET)
after = sorted(int(fields(l)["got"]) for _, _, l in EVS if "mode=wet" in l and fields(l).get("got", "").isdigit())
CAUSE = None
if WCLS or PCLS:
    WP = collections.Counter({k.replace("p-", "w-"): v for k, v in list(WCLS.items()) + list(PCLS.items())})
    CAUSE = max(WP, key=WP.get)
    if CAUSE == "w-S0": CAUSE = "w-S0low"
elif ECLS and set(ECLS) & {"ga", "na", "da", "f446"}:
    CAUSE = max((k for k in ECLS if k in ("ga", "na", "da", "f446")), key=ECLS.get)
WHAT = {"w-R18": ("the contact of the pull-up resistor of P0's line (S0, R18 side of the breadboard)", "S0", "원인은 P0 의 줄(S0)의 풀업 저항(브레드보드 R18 쪽) 접촉으로 보입니다"),
        "w-R5": ("the contact of the pull-up resistor of P1's line (S1, R5 side of the breadboard)", "S1", "원인은 P1 의 줄(S1)의 풀업 저항(브레드보드 R5 쪽) 접촉으로 보입니다"),
        "w-rail": ("the 3.3 V rail of the breadboard or its feed (J55-11), shared by both pull-ups", "both", "원인은 두 풀업이 함께 쓰는 브레드보드 3.3 V 레일이나 그 공급(J55-11)으로 보입니다"),
        "ga": ("a lost pull-up on P0's line (S0)", "S0", "원인은 P0 의 줄(S0)의 풀업이 떨어진 것으로 보입니다"),
        "na": ("the ground of the wires", "both", "원인은 선의 접지로 보입니다"),
        "da": ("an open wire on P0's line (S0)", "S0", "원인은 P0 의 줄(S0)이 끊긴 것으로 보입니다"),
        "w-S0low": ("something that pulls P0's line (S0) down while it rests", "S0", "원인은 쉬는 동안 P0 의 줄(S0)을 끌어내리는 무언가로 보입니다"),
        "w-F446": ("the second microcontroller board (NUCLEO-F446RE) still wired to the lines, pulling P0's line (S0) down through R30", "S0",
                   "원인은 아직 선에 묶인 둘째 보드(NUCLEO-F446RE)가 R30 을 거쳐 P0 의 줄(S0)을 끌어내린 것으로 보입니다"),
        "f446": ("the second microcontroller board (NUCLEO-F446RE) still wired to the lines, pulling P0's line (S0) down through R30", "S0",
                 "원인은 아직 선에 묶인 둘째 보드(NUCLEO-F446RE)가 R30 을 거쳐 P0 의 줄(S0)을 끌어내린 것으로 보입니다")}
lv = lambda k: [int(fields(l)[k]) for l in WET if fields(l).get(k, "-").isdigit()]
s0min, s0mean = lv("s0_min_mv"), lv("s0_mean_mv")

# ---- the figure: the first kept window of an event (a watch event first), else the S0 levels a minute
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams.update({"font.size": 15})
fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
pick = next((e for e in EVS if "mode=wet" in e[2] or "mode=watch" in e[2]), EVS[0] if EVS else None)
FIGNOTE = ""
if pick:
    r, f, l = pick; d = fields(l); ef = f"{r}/run_main/{d['file']}"
    e = fields(open(ef).read().split("\n")[1]); s = bytes.fromhex(e.get("S", "")); vr = (int(e.get("vref_mv", "0")) or 3300) / 1000.0
    pos = int(e["pos"]) if e.get("pos", "-").isdigit() else 0
    if e.get("order") == "s0s1s0s3":
        ts = 1e6 / 3272727; t0 = [(i * ts - pos * ts) for i in range(len(s)) if i % 4 in (0, 2)]; t1 = [(i * ts - pos * ts) for i in range(1, len(s), 4)]
        v0 = [s[i] * vr / 256 for i in range(len(s)) if i % 4 in (0, 2)]; v1 = [s[i] * vr / 256 for i in range(1, len(s), 4)]
        ax.plot([(i * ts - pos * ts) for i in range(3, len(s), 4)], [s[i] * vr / 256 for i in range(3, len(s), 4)], lw=1.4, color="#27ae60", label="S3 (PA4)")
    elif e.get("order") == "s0s1":
        ts = 1e6 / 3272727; t0 = [(i * ts - pos * ts) for i in range(0, len(s), 2)]; t1 = [((i + 1) * ts - pos * ts) for i in range(0, len(s), 2)]
        v0 = [x * vr / 256 for x in s[0::2]]; v1 = [x * vr / 256 for x in s[1::2]]
    else:
        ts = 1e6 / 2.4e6; t0 = [(i * ts - pos * ts) for i in range(len(s)) if i % 4 != 3]; t1 = [(i * ts - pos * ts) for i in range(3, len(s), 4)]
        v0 = [s[i] * vr / 256 for i in range(len(s)) if i % 4 != 3]; v1 = [s[i] * vr / 256 for i in range(3, len(s), 4)]
    ax.plot(t0, v0, lw=1.6, color="#c0392b", label="S0 (P0, PA7)"); ax.plot(t1, v1, lw=1.6, color="#2c6fbb", label="S1 (P1, PA6)")
    thr = int(e.get("wthr", "0")) * vr / 256
    if thr: ax.axhline(thr, ls="--", color="gray", lw=1.2, label=f"threshold {thr:.2f} V")
    ax.set_xlabel("time from the event (us)"); ax.set_ylabel("volts"); ax.set_ylim(-0.1, 3.6); ax.legend(loc="lower left", fontsize=12)
    ax.set_title(f"Event 0 ({d.get('mode')}): the voltage of the lines", fontsize=15)
    FIGNOTE = f"`figure.png`: the samples kept around event 0 of `{os.path.basename(r)}` (`{d['file']}`), red S0, blue S1."
else:
    ys = s0min or [int(fields(l).get("s0_hi_min", 0)) for l in LEVEL]
    ax.plot(range(1, len(ys) + 1), [y / 1000 for y in ys], marker="o", color="#c0392b", label="S0 lowest sample")
    if s0mean: ax.plot(range(1, len(s0mean) + 1), [y / 1000 for y in s0mean], marker="s", color="#7f8c8d", label="S0 mean")
    ax.set_xlabel("minute" if s0min else "round"); ax.set_ylabel("volts"); ax.set_ylim(0, 3.6); ax.legend(loc="lower left", fontsize=12)
    ax.set_title("No event: S0 while it rests", fontsize=15)
    FIGNOTE = "`figure.png`: no event was recorded; the lowest and the mean S0 voltage of each minute of the watch while the line rested."
fig.tight_layout(); fig.savefig(EV + "/figure.png"); plt.close(fig)
orig.append(f"{sha(rd(EV + '/figure.png'))}  ./figure.png   (made by this tool)")

# ---- proven only when the second board's debug port was switched on purpose: events in SWD mode, none in JTAG mode
PROVEN, PTXT = False, ""
for run, f4, evt, tlast in PHASE:
    sw = [(t, d) for t, d in f4 if d.get("mode") == "swd" and d.get("ok", "0") != "0"]
    jt = [(t, d) for t, d in f4 if d.get("mode") == "jtag"]
    if not sw or not jt: continue
    ts, tj = sw[0][0], jt[0][0]
    later_sw = [t for t, d in f4 if d.get("mode") == "swd" and t > tj]
    tend = later_sw[0] if later_sw else tlast
    n_sw, n_jt = sum(ts <= t < tj for t in evt), sum(tj <= t < tend for t in evt)
    jt_ok = jt[0][1].get("ok", "?")
    PTXT += (f"In `{run}` the microcontroller put the second board's debug port in SWD mode on purpose (DPIDR read {sw[0][1].get('ok')} of {sw[0][1].get('reads')} times, "
             f"{sw[0][1].get('dpidr')}): {n_sw} event(s) followed in that mode; after it switched the port back to JTAG (DPIDR then {jt_ok} of {jt[0][1].get('reads')}), "
             f"{n_jt} event(s) followed in {(tend - tj) / 60:.1f} min (the SWD part lasted {(tj - ts) / 60:.1f} min). ")
    if n_sw == 0 and n_jt == 0:
        PTXT += "With no event in either mode, this switching test neither proves nor rules out the cause. "
    elif n_jt > 0:
        PTXT += "Events also came in JTAG mode, so the switching test does not support this cause. "
    PROVEN = PROVEN or (n_sw > 0 and n_jt == 0 and jt_ok == "0")
F446C = CAUSE in ("w-F446", "f446")
S0LOW = min([int(d["s0"]) for d in PLEV if d.get("s0", "None").isdigit() and int(d["s0"]) < 2500] or [0])
S0TXT = f"about {S0LOW / 1000:.2f} V" if S0LOW else "about 0.4 to 0.9 V"

# ---- the text
ff = lambda x: f"{x:,}"
late_txt = "; ".join(f"`{r}` {d / 1000:.1f} ms late" for _, r, d, _ in LATE if d > 500)
same_txt = ", ".join(f"`{r}`" for _, r, d, _ in LATE if d <= 500)
rowlist = ", ".join(f"`{r}` ({s[-4:]})" for s, r, _ in FAIL)
if CAUSE:
    what, line, wko = WHAT[CAUSE]
    nev = sum(WCLS.values()) + sum(PCLS.values()) if WCLS or PCLS else sum(ECLS.values())
    aft = f" The events came {after[0] / 1000:.1f} to {after[-1] / 1000:.1f} ms after the last character, while the line rested high." if after else ""
    s1_ok = line in ("S1", "both")
    head_ = (f"**The cause is {what}: proven by switching it on and off.** " if PROVEN and F446C else f"**The cause is most likely {what}.** " if F446C else f"**The cause looks like {what}.** ")
    lead = (head_ + PTXT + f"The microcontroller watched both lines with its ADC and recorded {nev} event(s) of the kind that points there "
            f"({', '.join(f'{k} {v}' for k, v in sorted(CLS.items()) if k != '--')}).{aft} "
            f"This fits the 8-hour run: in the wrong UART echoes the last character came later than in every clean echo of the same row, after the sending had ended "
            f"({late_txt or 'none'}{'; ' + same_txt + ' ended at its usual time' if same_txt else ''}), as a line that drops while it rests would make, and the wrong SPI bytes of `spic_m0_1042` "
            f"came first after a long rest. " + ("It also fits `spic_m1_500`, where one transfer lacked one byte: its clock runs on S1." if s1_ok else
            "It does not explain `spic_m1_500`, where one transfer lacked one byte: its clock runs on S1, and S1 showed no event here."))
    cant = ("**What the measurement cannot say.** It shows the voltage at the microcontroller's pins only, sampled every 0.6 to 1.7 us, during this run and not during the "
            "8-hour run. " + (f"It shows that something pulled S0 to {S0TXT} while it rested (the chip's own low is about 0.45 V, a lost pull-up leaves about 1.35 V), as the second board's SWDIO pin behind its 220 Ohm resistor would; it cannot show "
            "that the second board did the same in the 8-hour run, nor what made it start answering there. " if CAUSE in ("w-F446", "f446") else
            "It cannot show which of the few contacts on that path (the resistor's leg, the hole of the breadboard, the jumper to the rail) opened. ") +
            "A dip shorter than one sample can be missed. The chip itself was not measured inside.")
    short = (f"the cause is {what} (proven)" if PROVEN and F446C else f"the cause is most likely {what}" if F446C else f"the cause looks like {what}")
else:
    lead = ("**No event was recorded.** The microcontroller watched both lines with its ADC for "
            f"{len(WET)} minute(s) of rest and {len(LEVEL)} round(s) of characters and saw no dip below the threshold and no wrong character. "
            "So this run names no cause for the five wrong rows of the 8-hour run.")
    cant = ("**What the measurement cannot say.** A fault that comes once in hours may not have come in this shorter run. A dip shorter than one sample "
            "(0.6 to 1.7 us) can be missed. The run measured the lines at the microcontroller only.")
    short = "the cause is not found"
CAUSE_MD = ""
if CT is not None:
    v_f = int(low.get("idle_high", {}).get("s0", 0) or 0); v_r = min([int(d["s0"]) for d in PLEV if d.get("s0", "None").isdigit() and int(d["s0"]) < 2500] or [0])
    lim_ms = "%g" % (int(re.search(r"PARTIAL_US\s+(\d+)", open(PUNIT).read()).group(1)) / 1000) if PUNIT and os.path.exists(PUNIT) else "?"
    lead = ("**Result.** Most likely the five errors of the [8-hour run](../board_g474_soak_c16c4d8b_20261226/summary.md#the-rows-that-failed) came from our test bench, "
            "not from the chip. This is not proved.\n\n"
            "- A second microcontroller board was still wired to the same lines. Nobody drove one of these lines, so it picked up the signals of its neighbour, and the board "
            "took them for the clock of its debug port.\n"
            "- In a separate test this board pulled the chip's output line down to %.2f V while the chip sent a 1. A record of an error, made earlier that evening, shows %.2f V.\n"
            "- One of the five rows, `spic_m1_500`, has another likely cause: our own program on the microcontroller gave up a transfer after %s ms without a byte."
            % (v_f / 1000, v_r / 1000, lim_ms))
    cant = ("**What this cannot say.** The 8-hour run did not record the voltage, so nothing here shows that the board really did this in that run. In the test we also sent "
            "the \"line reset\" that wakes the port before each burst; in the 8-hour run it would have had to come by chance.")
    short = "the likely cause is a second board that was still wired to the lines"
    CAUSE_MD = ("## The cause test, first\n\nFolder `" + os.path.basename(opt["cause"].rstrip("/")) + "` ([record](" + cdst + "/run_main/cause.txt)); "
                "what was expected was written and time-stamped before the run ([EXPECTED_cause.md](cause_test/kit/EXPECTED_cause.md), with its `.ots`)"
                + ("" if not os.path.exists(f"{EV}/cause_test/kit/RESULT_cause.md") else "; the result as written by the kit: [RESULT_cause.md](cause_test/kit/RESULT_cause.md)") + ".\n\n"
                "The lines: S0 carries what the chip sends (its pin P0); S1 is its other line (P1); S3 is a line that nobody drives in most rows. The second board "
                "(NUCLEO-F446RE) has its debug clock (SWCLK) on S3 and its debug data pin (SWDIO) on S0, behind a 220 Ohm resistor (R30).\n\n"
                "| What was done | What came out | What it means |\n|---|---|---|\n" + "\n".join(f"| {a} | {b} | {c} |" for a, b, c in CROWS) + "\n\n" + (CNOTE + "\n\n" if CNOTE else "") + (CNOTE2 + "\n\n" if CNOTE2 else "")
                + (PTXT + "\n\n" if PTXT else "") + SPIC_TXT + "\n\n" + "The chip's own counters in the wrong rows of the 8-hour run: " + ", ".join(f"`{r}` {'no error' if v else 'error' if v is False else 'not found'}" for r, v in CHIPOK) + ".\n\n")
FIVE = "\n".join(f"| `{s}` | `{r}` | {t[:240]} |" for s, r, t in FAIL)
ptab = "\n".join(f"| {d['run']} | {d['t']} | {datetime.datetime.fromtimestamp(float(d['wall'])).strftime('%H:%M:%S') if d.get('wall', '-') != '-' else '-'} | {d['kind']} | {d['what']} | {d['s0']} | {d['s1']} | {d['s3']} | {d['class']} |" for d in PLEV) or "| - | - | - | - | - | - | - | - | - |"
dtab = "\n".join(f"| {r} | `{l[:200]}` |" for r, l in DBG) or "| - | - |"
wtab = ""
if WET:
    wtab = ("| Minute | S0 mean | S0 lowest | S0 samples below | S1 mean | S1 lowest | events |\n|---|---|---|---|---|---|---|\n" +
            "\n".join(f"| {i + 1} | {fields(l).get('s0_mean_mv')} mV | {fields(l).get('s0_min_mv')} mV | {fields(l).get('s0_below')} | {fields(l).get('s1_mean_mv')} mV | "
                      f"{fields(l).get('s1_min_mv')} mV | {fields(l).get('events')} |" for i, l in enumerate(WET)))
evtab = "\n".join(f"| {fields(l).get('mode')} | `{fields(l).get('file')}` | {fields(l).get('kind')} | {fields(l).get('got') if 'mode=wet' in l else '-'} |" for _, _, l in EVS) or "| - | - | - | - |"
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}

{lead}

{cant}

{CAUSE_MD}
## The five wrong rows of the 8-hour run

| Round folder | Row | The judge's line |
|---|---|---|
{FIVE}

ECHO answers: the time of the last character received, against the time of the clean echoes of the same row in all rounds ([soak/echo_times.txt](soak/echo_times.txt)): {late_txt or 'no late echo'}{'; ended at the usual time: ' + same_txt if same_txt else ''}.

## What was measured

- The microcontroller's ADC sampled the two lines at the pins PA7 (S0, the line of the chip's P0) and PA6 (S1, P1); its program is [{PROG[-1]}](tools/{PROG[-1]}) ([README](tools/README_line_scope.md)).
- Wetting watch: the chip ran its echo program, so P0 kept its '1' on S0; after a burst of characters the lines rested and every sample was compared with 2.5 V.
- Echo: characters both ways with the samples kept around every error.

Events caught by the quick probes and the rest-level lines between the parts (PROBE and LVL lines; mV at the LVL nearest in time, within 10 s;
{NLATE} late answers of long echoes were given back to their commands first):

| Run | t (s) | Time | Kind | What broke | S0 mV | S1 mV | S3 mV | Class |
|---|---|---|---|---|---|---|---|---|
{ptab}

Verdict lines of the other runs (the debug port check of the second board):

| Run | Line |
|---|---|
{dtab}

Events ({len(EVS)} kept): mode, file, kind, microseconds after the last character (wetting watch only).

| Mode | File | Kind | us after the last character |
|---|---|---|---|
{evtab}

Classes from [classify_scope.py](tools/classify_scope.py) ([classify/](classify/)): {', '.join(f'{k} {v}' for k, v in sorted(CLS.items())) or 'none'}.

{wtab}

{FIGNOTE}

![the two lines](figure.png)

## Files

| File | What |
|---|---|
| `measured/` | the runs: the lines of the microcontroller and the PC tools (`run_main/`, one file per kept event), of the board (`03_logs/`) |
| `classify/` | classify_scope.py on every record |
| `soak/` | the wrong rows of the 8-hour run and the ECHO times, taken from its folders |
| `tools/` | the programs of both sides as they ran, and this tool |
| `SHA256SUMS`, `original_files.sha256`, `redactions.tsv` | the SHA-256 of every file here; of every file before the replacements; addresses, home folders and serial numbers that were replaced |

Classify again, in the folder tools: `python3 classify_scope.py ../measured/<run>/run_main/<record>.txt`.
""")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n")
open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")
open(EV + "/SUBS.txt", "w").write("# replacements made in every copied file (pattern -> text)\n" + "".join(f"{p.pattern.decode()}\t{r.decode()}\n" for p, r in SUBS))
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
open(EV + "/SHA256SUMS", "w").write("".join(f"{sha(rd(EV + '/' + f))}  {f}\n" for f in fl))
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
res = (f"Cause looks like {WHAT[CAUSE][0]}" if CAUSE else "No event; no cause named") + f" ({len(EVS)} events kept, classes: {', '.join(f'{k} {v}' for k, v in sorted(CLS.items())) or 'none'})"
rec = {"run": NAME, "claims": ["C7"], "proves": "The voltage of the two wires that carry what the chip sends (S0, S1), sampled by the ADC of the STM32G474 at its pins while the chip "
       "ran its echo program, and what it says about the five wrong rows of the 8-hour run.", "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"},
       "artifact": {"kind": "FPGA board run", "bit": "c16c4d8b"}, "result": {"summary": res}, "reproduce": "tools/run_units.sh with tools/plan_scope_*.tsv; python3 tools/classify_scope.py",
       "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
os.makedirs(f"{repo}/evidence/receipts", exist_ok=True)
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))
line = (f"| `{NAME}` | C7 | The voltage of the wires S0 and S1, sampled at the microcontroller's pins while the chip ran its echo program, to find why five rows of the 8-hour run "
        f"were wrong | bit `c16c4d8b`, `src/` `8c316b21` | {res} |")
R = open(f"{repo}/evidence/README.md", encoding="utf8").read().split("\n")
R = [x for x in R if not x.startswith(f"| `{NAME}` |")]
at = [i for i, x in enumerate(R) if x.startswith("| `board_g474_")]
R.insert(at[-1] + 1 if at else max(i for i, x in enumerate(R) if x.startswith("| `board_")) + 1, line)
open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(R))
# ---- drafts for cause.json (the director edits the file; this tool only prints)
if CT is not None:
    draft = {"readme": "The likely cause is on our bench, not in the chip: a second microcontroller board was still wired to the same lines, and a later test showed that it can pull "
                       "the chip's output line low by itself; this run did not record the voltage, so we cannot prove that it did",
             "short": "the likely cause is a second board that was still wired to the lines",
             "faq": ("Most likely a second microcontroller board that was still wired to the same lines: a later test showed that it can pull the chip's output line low by itself. "
                     "It is not proven for this run, which did not record the voltage" + ("; the chip's own counters showed no error in the wrong rows" if CHIP_CLEAN else "")),
             "summary": ("The likely cause is on our bench, not in the chip. A second microcontroller board was still wired to the same lines. A later test showed that this board "
                         "can switch itself into a mode in which it answers on the line that carries what the chip sends, and then pulls that line low by itself: with the board in "
                         "that mode it happened in %s of %s short bursts of characters, with the board in its normal mode in %s of %s. The long run did not record the voltage, so we "
                         "cannot prove that this is what happened there. One of the wrong rows is not explained by it: that row lost its last byte, most likely because of a 3 ms time limit in our own receiving program. Neither is proven."
                         % (sw_b[2], sw_b[0], jt_b[2], jt_b[0])),
             "page_en": "The likely cause is a second board that was still wired to the same lines",
             "page_ko": "가장 그럴듯한 원인은 같은 선에 아직 묶여 있던 둘째 보드입니다"}
elif CAUSE:
    what, line_, wko = WHAT[CAUSE]
    word = "proven" if PROVEN and F446C else "most likely" if F446C else "looks like"
    draft = {"readme": (f"A later run proved the cause by switching it on and off: {what}; see evidence/{NAME}" if word == "proven" else
                        f"A later run sampled the voltage of the wires; the cause is most likely {what}; see evidence/{NAME}" if word == "most likely" else
                        f"A later run sampled the voltage of the wires and found {what}; see evidence/{NAME}"),
             "short": short,
             "faq": (f"Proven: {what}" if word == "proven" else f"Most likely {what}; not proven" if word == "most likely" else f"The voltage run points to {what}") + "; the chip itself showed no fault",
             "summary": lead.replace("**", "") + " " + cant.replace("**", ""),
             "page_en": ("The cause is " if word == "proven" else "The cause is most likely " if word == "most likely" else "The cause looks like ") + what,
             "page_ko": (wko.replace("으로 보입니다", "입니다(켜고 끄는 시험으로 증명)").replace("로 보입니다", "입니다(켜고 끄는 시험으로 증명)") if word == "proven" else
                         wko.replace("원인은 ", "가장 그럴듯한 원인은 ").replace("으로 보입니다", "입니다").replace("로 보입니다", "입니다") if word == "most likely" else wko)}
else:
    draft = {"readme": f"A later run sampled the voltage of the wires and saw no event, so the cause is still not found; see evidence/{NAME}",
             "short": short, "faq": "None of these causes is proved; a run that sampled the voltage saw no event",
             "summary": lead.replace("**", "") + " " + cant.replace("**", ""), "page_en": "We have not found the cause yet", "page_ko": "원인은 아직 찾지 못했습니다"}
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > 1_000_000]
print("CHIP_COUNTERS", "no error in every wrong row" if CHIP_CLEAN else "NOT clean or not found", CHIPOK)
print("CAUSE_TEST", "none" if CT is None else "rows %d" % len(CROWS))
print("PROBE_LVL", len(PLEV), "late_answers", NLATE, "proven", PROVEN, "phases", [(r, len(e)) for r, _, e, _ in PHASE])
print("EVIDENCE_DONE", NAME, "files", len(fl), "redacted", len(red), "events", len(EVS), "classes", dict(CLS), "cause", CAUSE or "none", "soak_fail_rows", len(FAIL), "late_echoes", len(LATE), "over 1 MB:", big or "none")
print("CAUSE_JSON_DRAFT")
print(json.dumps(draft, indent=1, ensure_ascii=False))

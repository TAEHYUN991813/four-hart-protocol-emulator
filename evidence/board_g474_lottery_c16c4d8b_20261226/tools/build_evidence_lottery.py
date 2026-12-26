#!/usr/bin/env python3
# 추첨 프로토콜 다섯(M-Bus, SeaTalk 1, DS1302, HDQ, PlayStation 패드)과 PS/2 를 칩이 G474 와 실제 선으로 주고받은 시험의 실행 폴더·개발 폴더·등록 문서로 저장소의 증거 폴더, receipt, evidence/README.md 의 표 한 줄을 만드는 도구(build_evidence_swo_i2s.py 의 꼴, 보드 주소·홈 폴더·일련번호를 가리고 공개 코드는 넣지 않음)
"""usage: build_evidence_lottery.py <repository> <run folder> <development folders, joined by commas> [<runner stdout>] [first=<run folder of a first attempt that a tool ended>] [kit=<folder with PREREG_lottery_g474.md, count2_*.py, SOURCES.md; default the director's>]
The verdict may be FAIL or INCOMPLETE: the folder is made all the same, and summary.md names every row that did not pass and the
protocols that therefore do not count as shown. Public code (third_party) is not copied: third_party.md says where to get it."""
import datetime, gzip, hashlib, json, os, re, shutil, subprocess, sys

# 다시 판정할 때 읽는 사본: 증거의 run/ 을 임시 폴더로 복사하며 1 MB 를 넘어 압축한 기록(.gz, 원래 이름이 .gz 가 아닌 것)을 풀어 둠
def run_for_judge(ev):
    import tempfile
    t = tempfile.mkdtemp(prefix="ev_run_", dir=os.environ.get("TMPDIR")) + "/run"
    shutil.copytree(ev + "/run", t)
    for d, _, fs in os.walk(t):
        for f in fs:
            if f.endswith(".gz") and f[:-3] in GZIPPED:
                p = os.path.join(d, f)
                open(p[:-3], "wb").write(gzip.decompress(open(p, "rb").read())); os.remove(p)
    return t


GZIPPED = set()
a = [x for x in sys.argv[1:] if "=" not in x]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x)
if len(a) < 3:
    sys.exit(__doc__)
repo, run, devs = os.path.abspath(a[0]), a[1].rstrip("/"), [x.rstrip("/") for x in a[2].split(",") if x]
J = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/"; UN = opt.get("kit", J + "GATE/v3v4_20261222/board_g474_lottery_director_20261226").rstrip("/"); H = os.path.dirname(os.path.abspath(__file__))
PRE = "PREREG_lottery_g474.md"
DAY = re.search(r"_(\d{8})_\d{4}$", run).group(1); NAME = "board_g474_lottery_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"
if os.path.exists(EV): shutil.rmtree(EV)
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read()
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"), (re.compile(rb"<bench PC>"), b"<bench PC>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>")]
# public code and a binary that contains it: not copied, only their SHA-256 (third_party.md says where they come from)
NOCOPY = {"hdq.py": "hdq.py of hdq_python, public code, run unchanged on the PC", "mbus_tool": "the PC tool built from pc/mbus_tool.c and libmbus (public code inside); pc/build_mbus_tool.sh builds it again"}
orig, red, held = [], [], []


def put(src, dst, gz=False):
    b = rd(src); c, n = b, 0
    if not dst.startswith("registration/"):
        for p, r in SUBS: c, k = p.subn(r, c); n += k
    os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True); orig.append(f"{sha(b)}  ./{dst}")
    if n: red.append(f"{dst}\t{sha(b)}\t{n}\t{sha(c)}")
    if gz and not dst.endswith(".gz"): GZIPPED.add(os.path.basename(dst))
    if gz: dst += ".gz"; c = gzip.compress(c, 9, mtime=0)
    open(f"{EV}/{dst}", "wb").write(c)


def folder(base, dst, full=True):
    for f in ("RESULT_lines.txt", "judge.txt", "chip_guard.log"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    for sub in ("03_logs", "run_main") + (("04_capture_data",) if full else ()):
        for f in sorted(os.listdir(f"{base}/{sub}")) if os.path.isdir(f"{base}/{sub}") else ():
            q = f"{base}/{sub}/{f}"
            if f == "g474_flash_before.bin": orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
            if os.path.isfile(q): put(q, f"{dst}/{sub}/{f}", gz=sub == "04_capture_data" or os.path.getsize(q) > 1_000_000)


for f in (PRE, PRE + ".ots"): put(f"{UN}/{f}", "registration/" + f)
folder(run, "run")
if "first" in opt: folder(opt["first"].rstrip("/"), "first_attempt")
for d in devs: folder(d, "development/" + re.sub(r"g474_lottery_dev_c16c4d8b_", "", os.path.basename(d)), full=False)
if len(a) > 3: put(a[3], "run/runner_stdout.txt")
for f in sorted(os.listdir(run + "/05_scripts")):
    if f in NOCOPY: held.append((f, sha(rd(f"{run}/05_scripts/{f}")), NOCOPY[f])); orig.append(f"{held[-1][1]}  ./tools/{f}   ({NOCOPY[f]}: not copied)"); continue
    put(f"{run}/05_scripts/{f}", "tools/" + f)
for f in ("count2_ps2.py", "count2_mbus.py", "count2_stk.py", "count2_ds1302.py", "count2_hdq.py", "count2_psx.py", "make_plan_main.py", "make_prereg.py", "dev_all.tsv",
          "make_images_ps2.py", "make_images_mbus.py", "make_images_stk.py", "make_images_ds1302.py", "make_images_hdq.py", "make_images_psx.py",
          "g474/g474_flash.ld", "g474/startup_flash.c", "g474/build.sh", "g474/shim/Arduino.h", "pc/build_mbus_tool.sh",
          "s3_lock.cfg", "g474/g474_uart_scope3_unit.c", "g474/build/g474_uart_scope3_unit_flash.bin"):
    if os.path.exists(f"{UN}/{f}") and not os.path.exists(f"{EV}/tools/{os.path.basename(f)}"): put(f"{UN}/{f}", "tools/" + os.path.basename(f))
put(H + "/recount_lottery.py", "tools/recount_lottery.py"); put(H + "/build_evidence_lottery.py", "tools/build_evidence_lottery.py")
bit = rd(J + "02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b")
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")

# the public code: where it comes from (SOURCES.md of the kit), checked against the copies in the kit
SRC = []
for l in open(UN + "/SOURCES.md", encoding="utf8"):
    c = [x.strip() for x in l.strip().strip("|").split("|")]
    if len(c) == 6 and re.match(r"github\.com/", c[1]) and re.match(r"[0-9a-f]{40}", c[2]):
        lic = re.match(r"[A-Za-z0-9.-]+", c[4]).group(0)
        fs = re.findall(r"`([^`]+)` ([0-9a-f]{64})", c[3])
        if "`" in c[5][:4] or not fs:
            continue
        SRC.append({"name": c[0], "repo": c[1], "commit": c[2][:40], "date": (re.search(r"\((\d{4}-\d\d-\d\d)\)", c[2]) or re.search("()", "")).group(1), "license": lic, "files": fs})
USED = {"libmbus": "on the PC: makes every M-Bus request and parses every answer (linked into `mbus_tool` with our `pc/mbus_tool.c`)",
        "arduino-ds1302": "on the G474: the DS1302 driver, compiled unchanged into `g474_ds1302_unit_flash.bin`; our `ds1302_glue.cpp` gives it four pin functions",
        "hdq_python": "on the PC: `hdq.py`, run unchanged; our `pc/hdq_pc.py` gives it the G474 as its serial port"}
SRC = [s for s in SRC if s["name"] in USED]
TP, TPN = [], {}
for s in SRC:
    chk = []
    for f, h in s["files"]:
        q = f"{UN}/third_party/{s['name']}/{f}"
        chk.append(f"`{f}` `{h}`" + ("" if not os.path.exists(q) else " (the kit's copy: same)" if sha(rd(q)) == h else " (the kit's copy: **DIFFERENT**)"))
    TPN[s["name"]] = s
    TP.append(f"| {s['name']} | `https://{s['repo']}` | `{s['commit']}` ({s['date']}) | {s['license']} | {'<br>'.join(chk)} | {USED[s['name']]} |")
note = ""
q = UN + "/third_party/arduino-ds1302/DS1302.h"
if os.path.exists(q):
    hd = []
    for l in open(q, encoding="utf8", errors="replace"):
        if not l.startswith("//"): break
        hd.append(l.rstrip("\n"))
    note = "\n\nThe binary `g474_ds1302_unit_flash.bin` in the tools folder contains arduino-ds1302. Its notice, from the head of `DS1302.h`:\n\n```\n" + "\n".join(hd) + "\n```\n"
open(EV + "/third_party.md", "w", encoding="utf8").write(f"""# Public code used in this run

Not copied here. Get it with `git clone https://<repository>.git third_party/<name> && git -C third_party/<name> checkout <commit>`; the SHA-256 of each file that the run used is in the table.

| Name | Repository | Commit (date of the commit) | License | Files used, SHA-256 | Where it ran |
|---|---|---|---|---|---|
{chr(10).join(TP)}

Files of the run that are not copied, with their SHA-256 as they ran:

{chr(10).join(f"- `{f}` `{h}`: {w}" for f, h, w in held)}
{note}""")

# the judge and the second count once more, on this copy
plan = f"{EV}/tools/plan_main.tsv"; assert os.path.exists(plan), "no plan_main.tsv in 05_scripts"
os.makedirs(EV + "/rerun"); os.makedirs(EV + "/recount")
RUNJ = run_for_judge(EV)
r = subprocess.run([sys.executable, "-B", EV + "/tools/judge_units.py", plan, RUNJ], capture_output=True, text=True)
SAME = r.stdout == open(run + "/judge.txt").read()
open(EV + "/rerun/judge.txt", "w").write(r.stdout)
open(EV + "/rerun/same.txt", "w").write(("yes: the judge run again on this copy prints the same lines as run/judge.txt\n" if SAME else "NO: the judge run again on this copy prints other lines than run/judge.txt\n"))
c = subprocess.run([sys.executable, "-I", "-B", EV + "/tools/recount_lottery.py", plan, RUNJ, "--json", EV + "/recount/recount.json"], capture_output=True, text=True)
open(EV + "/recount/recount_out.txt", "w").write(c.stdout + c.stderr); F = json.load(open(EV + "/recount/recount.json"))
verdict = re.search(r"UNITS_JUDGE (\w+)", r.stdout).group(1)
ROWT = {x.split()[1]: x.split(" ", 3)[3] if len(x.split(" ", 3)) > 3 else "" for x in r.stdout.split("\n") if x.startswith("ROW ")}
table = {x.split()[1]: x.split()[2] for x in r.stdout.split("\n") if x.startswith("ROW ")}
RC = {x["row"]: x["verdict"] for x in F["rows"]}
NR = [k for k in table if RC.get(k) == "NOT_RULED"]
DIFF = [k for k in table if k not in NR and RC.get(k) != table[k]]
NRULED = len(table) - len(NR)
open(EV + "/recount/compare.txt", "w").write("# row, the judge, the second count (data only: recount_lottery.py), same\n" + "".join(
    f"{k}\t{table[k]}\t{RC.get(k, 'none')}\t{'not ruled' if k in NR else 'same' if k not in DIFF else 'DIFFERENT'}\n" for k in table)
    + f"# {NRULED - len(DIFF)} of {NRULED} rows the same; {len(NR)} rows not ruled by the second count\n")
BAD = [k for k, v in table.items() if v != "PASS"]

# registration table against the files that ran (files that run_units.sh did not copy are checked in the kit)
tab = re.findall(r"^\| ([^|`]+) \| `([0-9a-f]{64})` \|$", open(f"{UN}/{PRE}", encoding="utf8").read(), re.M); out, ok = [], 0
for n, h in tab:
    n = n.strip(); q = f"{run}/05_scripts/{os.path.basename(n)}"; k = f"{UN}/{n}"
    got = sha(bit) if n.endswith(".bit") else sha(rd(q)) if os.path.exists(q) else sha(rd(k)) if os.path.exists(k) else ""
    where = "" if n.endswith(".bit") or os.path.exists(q) else "   (not in the run's copy; checked in the kit)"
    good = got == h; ok += good; out.append(f"{'OK ' if good else 'BAD'} {h}  {n}{where}")
open(EV + "/registration_check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran\n" + "\n".join(out) + "\n")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# the text: every number below comes from the judge's lines (ROWT) or the second count (F)
stamp = datetime.datetime.fromtimestamp(os.stat(f"{UN}/{PRE}.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d")
t = [datetime.datetime.fromtimestamp(os.stat(f"{run}/{f}").st_mtime).strftime("%H:%M") for f in ("03_logs/load.txt", "judge.txt")]
num = lambda pat, s: [int(x) for x in re.search(pat, s).groups()] if re.search(pat, s) else None
PROTO = ["mbus", "stk", "ds1302", "hdq", "psx"]
PN = {"ps2": "PS/2", "mbus": "M-Bus", "stk": "SeaTalk 1", "ds1302": "DS1302", "hdq": "HDQ", "psx": "PlayStation pad"}
proto = lambda k: k.split("_")[1] if k.startswith("ctl_") else k.split("_")[0]
ROWS = {p: [k for k in table if proto(k) == p] for p in PN}
OKP = {p: bool(ROWS[p]) and all(table[k] == "PASS" for k in ROWS[p]) for p in PN}
sm = lambda p, pat, i=0, ctl=False: sum((num(pat, ROWT[k]) or [0] * (i + 1))[i] for k in ROWS[p] if k.startswith("ctl_") == ctl)
sh = lambda s: f"`{TPN[s]['commit'][:8]}`, {TPN[s]['license']}" if s in TPN else "see third_party.md"


def measured(p):
    """what was counted in the measured rows of a protocol, from the judge's lines only"""
    main = [k for k in ROWS[p] if not k.startswith("ctl_")]
    if not main or any(not ROWT[k] or ROWT[k].startswith(("no ", "no complete")) for k in main):
        return "the records are not complete (see the judge's lines)"
    if p == "mbus":
        aw = [dict((x, int(v)) for x, v in re.findall(r"(\w+)=(\d+)", (re.search(r"as wanted (.*?) \|", ROWT[k]) or re.search("()", "")).group(1))) for k in main]
        rounds = sum((num(r"^(\d+) rounds", ROWT[k]) or [0])[0] for k in main)
        req, good = sum(rounds_k * len(d) for rounds_k, d in zip([(num(r"^(\d+) rounds", ROWT[k]) or [0])[0] for k in main], aw)), sum(sum(d.values()) for d in aw)
        rsp = sum(sum(v for x, v in d.items() if x.startswith("ud2_") and x != "ud2_other") for d in aw)
        return f"{good:,} of {req:,} requests made by libmbus answered as the rules want, in {rounds:,} rounds; {rsp:,} answers with the meter's data, each parsed by libmbus"
    if p == "stk":
        s = [num(r"datagrams (\d+), right (\d+)", ROWT[k]) for k in main if "_send_" in k]; l = [num(r"sent (\d+) datagrams.*?reported \d+, right (\d+)", ROWT[k]) for k in main if "_listen_" in k]
        s, l = [x for x in s if x], [x for x in l if x]
        return f"chip to G474: {sum(x[1] for x in s):,} of {sum(x[0] for x in s):,} datagrams right; G474 to chip: {sum(x[1] for x in l):,} of {sum(x[0] for x in l):,} reported right by the chip"
    if p == "ds1302":
        g = [num(r"(\d+) rounds, time right (\d+) wrong \d+, RAM right (\d+)", ROWT[k]) for k in main]; g = [x for x in g if x]
        return f"{sum(x[0] for x in g):,} rounds of driver calls: the time right {sum(x[1] for x in g):,} times, the RAM right {sum(x[2] for x in g):,} times; the clock checked in {len(g)} rows"
    if p == "hdq":
        g = [num(r"hdq\.py runs ended (\d+) of (\d+).*?register pairs as the seed (\d+) of (\d+)", ROWT[k]) for k in main]; g = [x for x in g if x]
        return f"{sum(x[2] for x in g):,} of {sum(x[3] for x in g):,} register pairs printed by hdq.py as the seed has them; {sum(x[0] for x in g)} of {sum(x[1] for x in g)} runs of hdq.py ended without an error"
    if p == "psx":
        g = [num(r"accesses (\d+) \(pad (\d+), card (\d+)\), pad answers right (\d+), wrong (\d+), card accesses silent (\d+)", ROWT[k]) for k in main]; g = [x for x in g if x]
        return f"{sum(x[3] for x in g):,} of {sum(x[1] for x in g):,} pad accesses answered right, {sum(x[4] for x in g):,} wrong; {sum(x[5] for x in g):,} of {sum(x[2] for x in g):,} memory-card accesses left unanswered, as a pad must"
    if p == "ps2":
        rx = [num(r"frames (\d+), right (\d+)", ROWT[k]) for k in main if k.startswith("ps2_rx")]; tx = [num(r"commands (\d+), acknowledged (\d+), answered right (\d+)", ROWT[k]) for k in main if k.startswith("ps2_tx")]
        ih = [num(r"frames inhibited at edge \d+: (\d+), stopped and sent again right (\d+)", ROWT[k]) for k in main if k.startswith("ps2_inh")]
        rx, tx, ih = [x for x in rx if x], [x for x in tx if x], [x for x in ih if x]
        return (f"keyboard to G474: {sum(x[1] for x in rx):,} of {sum(x[0] for x in rx):,} scan-code frames right; G474 to keyboard: {sum(x[1] for x in tx):,} of {sum(x[0] for x in tx):,} commands acknowledged, "
                f"{sum(x[2] for x in tx):,} answered right; {sum(x[1] for x in ih):,} of {sum(x[0] for x in ih):,} frames stopped by the G474 and sent again right")


THEIRS = {"mbus": f"**libmbus**, public code, unchanged ({sh('libmbus')}), makes every request and parses every answer; the **USART1** unit checks parity, framing and noise in hardware",
          "stk": "the **USART1** unit of the microcontroller in its single-wire mode with 9-bit characters: the command bit, framing and noise are its own",
          "ds1302": f"**arduino-ds1302**, public code, unchanged ({sh('arduino-ds1302')}), compiled for the microcontroller; we gave it only its four pin functions",
          "hdq": f"**hdq.py** of hdq_python, public code, unchanged ({sh('hdq_python')}), run on the PC; the **USART1** unit in its single-wire mode is its serial port",
          "psx": "the **SPI1** unit of the microcontroller as the console: its shift register sends and reads every byte (clock idle high, data on the second edge, LSB first, 281 kHz)",
          "ps2": "the **TIM3** timer unit captures each falling edge of the clock, and the **DMA** reads or writes the data line at that moment; the program that checks the frames is ours"}
CHIP = {"mbus": "a meter (M-Bus slave), `mbus.pe` unchanged", "stk": "a talker and a listener on one wire, `seatalk1.pe` unchanged", "ds1302": "the clock chip, `ds1302.pe` with its pin numbers changed",
        "hdq": "a battery gauge (HDQ device), `hdq_device.pe` unchanged", "psx": "the pad, `psx_pad.pe` with its pin numbers changed", "ps2": "a keyboard (PS/2 device), `ps2_device.pe` unchanged"}
DRAW = {"mbus": "second draw", "stk": "first draw", "ds1302": "second draw", "hdq": "second draw", "psx": "first draw"}
CT = {"ctl_ps2_par": "a chip program that sends even parity", "ctl_ps2_noack": "a chip program that never acknowledges a command", "ctl_mbus_lfield": "a chip program whose answers have an L field one short",
      "ctl_mbus_rxpar": "a chip program that does not check the parity of what it receives", "ctl_mbus_rate": "the G474 at half the chip's bit rate", "ctl_stk_cmdbit": "a chip program that sets the command bit on every character",
      "ctl_stk_msb": "a chip program that takes the received bits MSB first", "ctl_stk_rate": "the G474 at twice the chip's bit rate", "ctl_ds1302_wp": "a chip program that does not obey write protect",
      "ctl_hdq_bug_one": "a chip program that sends a 1 as 75 us low", "ctl_hdq_rate": "the G474 at 38,400 instead of 57,600 bit/s", "ctl_psx_msb": "a chip program that sends its answer bits MSB first"}
vd = lambda p: "**all rows passed**" if OKP[p] else "**not shown**: " + ", ".join(f"`{k}` {table[k]}" for k in ROWS[p] if table[k] != "PASS")
npl = sum(OKP[p] for p in PROTO)
LT = "\n".join(f"| {PN[p]} | {DRAW[p]} | {CHIP[p]} | {THEIRS[p]} | {measured(p)} | {sum(table[k] == 'PASS' for k in ROWS[p])} of {len(ROWS[p])} | {vd(p)} |" for p in PROTO)
FAILS = "" if not BAD else "## Rows that did not pass\n\n" + "".join(f"- `{k}` ({PN[proto(k)]}): **{table[k]}**. The judge's line: `{ROWT[k][:600]}`\n" for k in BAD) + "\nA wrong count stays a failure (registration, \"The run\"); a protocol counts as shown only if all of its rows pass.\n\n"
notes = open(f"{UN}/{PRE}", encoding="utf8").read().split("## What was measured before")[1].split("## What it cannot show")[0].strip()
npass = sum(v == "PASS" for v in table.values()); ctl = [k for k in table if k.startswith("ctl_")]
head = (f"All five passed: the chip spoke M-Bus, SeaTalk 1, DS1302, HDQ and the PlayStation pad over wires with a microcontroller, and on its side the work was done by hardware units or public code that we did not write." if npl == 5 else
        f"None of the five passed." if npl == 0 else
        f"{npl} of the five passed ({', '.join(PN[p] for p in PROTO if OKP[p])}); {', '.join(PN[p] for p in PROTO if not OKP[p])} did not.")
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}

**The question.** A public lottery picked protocols from our list after the circuit was fixed, and they were written as firmware only. Until now they had run in simulation, against models that we wrote. Here five of them talked over real wires with an STM32G474 microcontroller. On the microcontroller's side, the part that checks the protocol is not ours: a hardware unit of the microcontroller, or other people's public code, unchanged.

**The answer.** {head} PS/2 is counted apart: it was not drawn, it is one of the nine protocols that the competition names{', and it passed' if OKP['ps2'] else ', and it did **not** pass'}.

**Result: `UNITS_JUDGE {verdict}`**: {npass} of the {len(table)} rows passed ({len(table) - len(ctl)} measured rows, {len(ctl)} controls). The chip is the submitted design in an FPGA, not silicon.

## The five from the lottery

| Protocol | Drawn in | The chip was | What is not ours on the other side | What was counted | Rows passed | Verdict |
|---|---|---|---|---|---|---|
{LT}

## PS/2, one of the nine that the competition names

| The chip was | What is not ours on the other side | What was counted | Rows passed | Verdict |
|---|---|---|---|---|
| {CHIP['ps2']} | {THEIRS['ps2']} | {measured('ps2')} | {sum(table[k] == 'PASS' for k in ROWS['ps2'])} of {len(ROWS['ps2'])} | {vd('ps2')} |

## The controls

Something is wrong on purpose: a planted error in the chip's program, or the two sides set differently. The control passes if the error shows.

| Protocol | Wrong on purpose | The judge's count | |
|---|---|---|---|
{chr(10).join(f"| {PN[proto(k)]} | {CT.get(k, k)} | {ROWT[k].split(' | ')[0][:160]} | {'noticed' if table[k] == 'PASS' else table[k]} |" for k in ctl)}

{FAILS}## What was not tested

- No meter, boat instrument, clock chip, battery, console or keyboard of a maker took part. The other side was one microcontroller, joined by wires on a breadboard, at 3.3 V; M-Bus, SeaTalk 1 and PS/2 use other levels on their real cables.
- The program on the microcontroller is ours: it starts the units, feeds the public code and counts. The judgment of the protocol is the units' and the public code's.
- PS/2: only the chip as keyboard. The chip as host (`ps2_host.pe`) did not run. The rows where the G474 stops a frame have no second count.
- PlayStation pad: the acknowledge line (/ACK) is not connected, because the board has four wires; the console here does not wait for it.
- SeaTalk 1: one talker at a time. A collision of two talkers was not made on the wire; it is tested only in simulation.
- M-Bus, DS1302 and HDQ: the chip played the device only.
- An FPGA is not the chip.

## How it was done

- The rows, their amounts and the rules were fixed in the [registration](registration/{PRE}) before the run. Its time stamp was made at {stamp}; the bit was loaded at {t[0]} and the judge spoke at {t[1]} (KST). Run once{', after a first attempt that a tool ended (`first_attempt/`)' if 'first' in opt else ''}.
- The seeds come from a hash ([tools/make_plan_main.py](tools/make_plan_main.py)), so nobody picked them.
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. The chip's programs are `firmware/mbus.pe`, `firmware/seatalk1.pe`, `firmware/hdq_device.pe` and `firmware/ps2_device.pe` unchanged, and `firmware/ds1302.pe` and `firmware/psx_pad.pe` with their pin numbers changed ([ds1302_g474.pe](tools/ds1302_g474.pe), [psx_pad_g474.pe](tools/psx_pad_g474.pe)); a control with a planted error runs a copy with one changed line (the other `.pe` files in the tools folder).
- The judge run again on this copy prints {'the same lines' if SAME else '**other lines**'} as in the run ([`rerun/`](rerun/judge.txt)).
- A second set of scripts, which share no code with the judge, counts the data again and rules on the data only. It says the same as the judge for {NRULED - len(DIFF)} of the {NRULED} rows it rules on{'' if not DIFF else ' (different: ' + ', '.join(DIFF) + ')'}; it does not rule on {len(NR)} rows ({', '.join(NR) or 'none'}), because their error or their count is not in the data it reads ([`recount/compare.txt`](recount/compare.txt)).
- The public code is not in this folder: [third_party.md](third_party.md) says where to get it, at which commit, and the SHA-256 of each file used.

## What was measured before

{notes}

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: {ok} of {len(tab)} files of its table are the ones that ran |
| `run/` | the run: the lines of the G474 and the PC tools (`run_main/`), of the board (`03_logs/`), the judge |
| `development/` | what was measured before the registration; not used for any claim |
| `rerun/`, `recount/` | the registered judge run again on this copy; the second count and its comparison with the judge |
| `tools/` | the registered files of our own, the programs of both sides and the scripts behind this folder |
| `third_party.md` | the public code: where it comes from, not copied |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/judge_units.py tools/plan_main.tsv run` and `python3 tools/recount_lottery.py tools/plan_main.tsv run`. The bit is not copied (`bitstream.sha256`).
""")
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs); tail = r.stdout.strip().split("\n")[-1]
shown = [PN[p] for p in PROTO if OKP[p]]; notshown = [PN[p] for p in PROTO if not OKP[p]]
rec = {"run": NAME, "claims": ["C3", "C7"], "proves": f"Programs of the chip (the submitted RTL as an FPGA emulation) for five protocols that a public lottery picked, and for PS/2, over wires against an STM32G474 whose hardware units or unchanged public code (libmbus, arduino-ds1302, hdq.py) check the protocol: {tail}; shown: {', '.join(shown) or 'none'} of the five" + (f"; not shown: {', '.join(notshown)}" if notshown else "") + f"; PS/2 {'shown' if OKP['ps2'] else 'not shown'}" + (f"; rows not passed: {', '.join(BAD)}" if BAD else ""),
       "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": m}, "result": {"summary": tail},
       "reproduce": "tools/run_units.sh with the registered files; python3 tools/recount_lottery.py", "outside": [f"{s['name']} {s['commit'][:8]} (https://{s['repo']})" for s in SRC], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))

# one row of the table in evidence/README.md, after the last row of the board runs against the STM32G474
res = f"UNITS_JUDGE {verdict}{'' if not BAD else ' (not passed: ' + ', '.join(BAD) + ')'}. From the lottery, shown: {', '.join(shown) or 'none'}" + (f"; not shown: {', '.join(notshown)}" if notshown else "") + f". PS/2: {'shown' if OKP['ps2'] else 'not shown'}. {sum(table[k] == 'PASS' for k in ctl)} of {len(ctl)} controls noticed"
line = f"| `{NAME}` | C3, C7 | Five protocols that a public lottery picked (M-Bus, SeaTalk 1, DS1302, HDQ, PlayStation pad) and PS/2, over wires against an STM32G474: its USART, SPI, timer and DMA units or public code run unchanged (libmbus, arduino-ds1302, hdq.py) check the protocol; rows, amounts and rules registered before the run | bit `c16c4d8b`, `src/` `8c316b21` | {res} |"
R = open(f"{repo}/evidence/README.md", encoding="utf8").read().split("\n")
R = [x for x in R if not x.startswith(f"| `{NAME}` |")]
at = [i for i, x in enumerate(R) if x.startswith("| `board_g474_")]
R.insert(at[-1] + 1 if at else max(i for i, x in enumerate(R) if x.startswith("| `board_")) + 1, line)
open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(R))
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > 1_000_000]
print("EVIDENCE_DONE", NAME, "files", len(fl), "redacted", len(red), "verdict", verdict, "lottery_shown", f"{npl}/5", "ps2", "shown" if OKP["ps2"] else "not shown", "rerun_same", "yes" if SAME else "NO",
      "recount_same", f"{NRULED - len(DIFF)}/{NRULED} (not ruled {len(NR)})", "registration", f"{ok}/{len(tab)}", "over 1 MB:", big or "none")

#!/usr/bin/env python3
# G474 의 SWO(ITM/TPIU)·I2S(SAI1) 를 칩이 받는 시험의 실행 폴더, 개발 측정 폴더, 등록 문서로 저장소의 증거 폴더와 receipt, evidence/README.md 의 표 한 줄을 만드는 도구(build_evidence_units.py 를 고친 것, 보드 주소·홈 폴더·일련번호를 가림)
"""usage: build_evidence_swo_i2s.py <repository> <run folder> <development folders, joined by commas> [<runner stdout>] [first=<run folder of a first attempt that a tool ended>] [firstdev=<the first development run, where the chip received nothing>] [diag=<folder with the G474 diagnosis of it; default first_dev_diag beside this tool>] [kit=<folder with PREREG_swo_i2s.md, count2_*.py, make_*.py; default the director's>]
The verdict may be FAIL or INCOMPLETE: the folder is made all the same and summary.md names the rows that did not pass."""
import datetime, gzip, hashlib, json, os, re, shutil, subprocess, sys
a = [x for x in sys.argv[1:] if "=" not in x]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x)
repo, run, devs = os.path.abspath(a[0]), a[1].rstrip("/"), [x.rstrip("/") for x in a[2].split(",") if x]
J = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/"; UN = opt.get("kit", J + "GATE/v3v4_20261222/board_g474_swo_i2s_director_20261226").rstrip("/"); H = os.path.dirname(os.path.abspath(__file__))
DAY = re.search(r"_(\d{8})_\d{4}$", run).group(1); NAME = "board_g474_swo_i2s_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"
if os.path.exists(EV): shutil.rmtree(EV)
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read()
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"), (re.compile(rb"<bench PC>"), b"<bench PC>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>"),
        (re.compile(rb"((?i:serial)(?:\s*number)?[\s:=#'\"]{0,4})[0-9A-Fa-f]{12,}"), rb"\1<ST-LINK serial>")]
orig, red = [], []


def put(src, dst, gz=False):
    b = rd(src); c, n = b, 0
    if not dst.startswith("registration/"):
        for p, r in SUBS: c, k = p.subn(r, c); n += k
    os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True); orig.append(f"{sha(b)}  ./{dst}")
    if n: red.append(f"{dst}\t{sha(b)}\t{n}\t{sha(c)}")
    if gz: dst += ".gz"; c = gzip.compress(c, 9, mtime=0)
    open(f"{EV}/{dst}", "wb").write(c)


def folder(base, dst, full=True):
    for f in ("RESULT_lines.txt", "judge.txt", "chip_guard.log"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    for sub in ("03_logs", "run_main") + (("04_capture_data",) if full else ()):
        for f in sorted(os.listdir(f"{base}/{sub}")) if os.path.isdir(f"{base}/{sub}") else ():
            q = f"{base}/{sub}/{f}"
            if f == "g474_flash_before.bin": orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
            if os.path.isfile(q) and (full or f.startswith("board_") or sub == "run_main"): put(q, f"{dst}/{sub}/{f}", gz=sub == "04_capture_data" or os.path.getsize(q) > 1_000_000)


for f in ("PREREG_swo_i2s.md", "PREREG_swo_i2s.md.ots"): put(f"{UN}/{f}", "registration/" + f)
folder(run, "run")
if "first" in opt: folder(opt["first"].rstrip("/"), "first_attempt")
FD = opt.get("firstdev", "").rstrip("/"); DG = opt.get("diag", H + "/first_dev_diag").rstrip("/")
if FD:
    folder(FD, "first_development", full=False)
    for f in ("20z_g474diag.txt", "g474_diag_unit.c"): put(f"{DG}/{f}", "first_development/diag/" + f)
for d in devs: folder(d, "development/" + re.sub(r"g474_swo_i2s_dev_c16c4d8b_", "", os.path.basename(d)), full=False)
if len(a) > 3: put(a[3], "run/runner_stdout.txt")
for f in sorted(os.listdir(run + "/05_scripts")): put(f"{run}/05_scripts/{f}", "tools/" + f)
for f in ("count2_swo.py", "count2_i2s.py", "make_plan_main.py", "make_prereg.py", "make_images_swo.py", "make_images_i2s.py", "dev_all.tsv", "g474/g474_flash.ld", "g474/startup_flash.c", "g474/build.sh"):
    if os.path.exists(f"{UN}/{f}"): put(f"{UN}/{f}", "tools/" + os.path.basename(f))
put(H + "/recount_swo_i2s.py", "tools/recount_swo_i2s.py"); put(H + "/build_evidence_swo_i2s.py", "tools/build_evidence_swo_i2s.py")
bit = rd(J + "02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b")
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")

# the judge and the second count once more, on this copy
plan = [f for f in os.listdir(EV + "/tools") if f.startswith("plan_")]; assert len(plan) == 1, plan
plan = f"{EV}/tools/{plan[0]}"; os.makedirs(EV + "/rerun"); os.makedirs(EV + "/recount")
r = subprocess.run([sys.executable, "-B", EV + "/tools/judge_units.py", plan, EV + "/run"], capture_output=True, text=True)
SAME = r.stdout == open(run + "/judge.txt").read()
open(EV + "/rerun/judge.txt", "w").write(r.stdout)
open(EV + "/rerun/same.txt", "w").write(("yes: the judge run again on this copy prints the same lines as run/judge.txt\n" if SAME else "NO: the judge run again on this copy prints other lines than run/judge.txt\n"))
c = subprocess.run([sys.executable, "-I", "-B", EV + "/tools/recount_swo_i2s.py", plan, EV + "/run", "--json", EV + "/recount/recount.json"], capture_output=True, text=True)
open(EV + "/recount/recount_out.txt", "w").write(c.stdout + c.stderr); F = json.load(open(EV + "/recount/recount.json")); verdict = re.search(r"UNITS_JUDGE (\w+)", r.stdout).group(1)
ROWT = {x.split()[1]: x.split(" ", 3)[3] if len(x.split(" ", 3)) > 3 else "" for x in r.stdout.split("\n") if x.startswith("ROW ")}
table = {x.split()[1]: x.split()[2] for x in r.stdout.split("\n") if x.startswith("ROW ")}
RC = {x["row"]: x["verdict"] for x in F["rows"]}
DIFF = [k for k in table if RC.get(k) != table[k]]
open(EV + "/recount/compare.txt", "w").write("# row, the judge, the second count (chip data only: recount_swo_i2s.py), same\n" + "".join(f"{k}\t{table[k]}\t{RC.get(k, 'none')}\t{'same' if k not in DIFF else 'DIFFERENT'}\n" for k in table)
                                          + f"# {len(table) - len(DIFF)} of {len(table)} rows the same\n")
BAD = [k for k, v in table.items() if v != "PASS"]

# registration table against the files that ran
tab = re.findall(r"^\| ([^|`]+) \| `([0-9a-f]{64})` \|$", open(UN + "/PREREG_swo_i2s.md", encoding="utf8").read(), re.M); out, ok = [], 0
for n, h in tab:
    n = n.strip(); q = f"{run}/05_scripts/{os.path.basename(n)}"
    good = (sha(bit) if n.endswith(".bit") else sha(rd(q)) if os.path.exists(q) else "") == h; ok += good; out.append(f"{'OK ' if good else 'BAD'} {h}  {n}")
open(EV + "/registration_check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran\n" + "\n".join(out) + "\n")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# the SWD connection of the trace-port rows (SWD_HOLD lines of run_units.sh), and the first development run
RL = open(run + "/RESULT_lines.txt", errors="replace").read() if os.path.exists(run + "/RESULT_lines.txt") else ""
HOK = re.findall(r"^SWD_HOLD (\S+) OK", RL, re.M); HEND = re.findall(r"^SWD_HOLD (\S+) still open at the end", RL, re.M)
HOLD = "" if not HOK else (f"- During the rows of the trace port the ST-LINK of the microcontroller's board kept an SWD connection open, because pin PB3 carries the trace only while the debug port is in that mode (RM0440, section 47.3); "
                           f"the connection read one identification register and nothing else. It was open at the start of {len(HOK)} rows and still open at the end of {len(HEND)} (the `SWD_HOLD` lines of [run/RESULT_lines.txt](run/RESULT_lines.txt)).\n")
FIRST = ""
if FD:
    fl1 = open(FD + "/RESULT_lines.txt", errors="replace").read(); dg = open(DG + "/20z_g474diag.txt").read(); dc = open(DG + "/g474_diag_unit.c").read()
    sw = [int(x) for x in re.findall(r"^BOARD \S+ SWO_LIST started=\d+ ended=\d+ ok=(\d+)", fl1, re.M)]; fr = [int(x) for x in re.findall(r"^BOARD \S+ \S+ I2S_BOARD_COUNTS .*? frames=(\d+)", fl1, re.M)]
    e = {(st, md): int(n) for st, md, n in re.findall(r"^(free|held|after) \| dswo (\d) \d+ \|.*? pb3_edges=(\d+)", dg, re.M)}
    sa = re.search(r"^free \| dsai [\d ]+\|.*? sr2=0x([0-9A-F]{8}) .*? n=(\d+) pb3_edges=(\d+) pb3_high=\d+ pa9_edges=(\d+) pa9_high=(\d+)", dg, re.M)
    w_swo = int(re.search(r"look\(&p, (\d+), 0, 0\)", dc).group(1)) // 1000; w_sai = int(re.search(r"look\(&p, (\d+), &words", dc).group(1)) // 1000
    def edges(st):
        v = [(e[(st, m)], c) for m, c in (("0", "NRZ"), ("1", "Manchester")) if (st, m) in e]
        return f"{v[0][0]:,}" if len(v) == 2 and v[0][0] == v[1][0] else " and ".join(f"{n:,} ({c})" for n, c in v)
    full = (int(sa.group(1), 16) >> 16) & 7 == 5; d8 = re.search(r"_(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)$", FD).groups()
    pb10 = any("pin_af(GPIOB, 10, 14)" in open(f"{run}/05_scripts/{f}", errors="replace").read() for f in os.listdir(run + "/05_scripts") if f.startswith("g474_i2s"))
    FIRST = (f"## The first development run\n\nIn the first development run ({d8[0]}-{d8[1]}-{d8[2]}, {d8[3]}:{d8[4]} KST) the chip received nothing: {sum(sw):,} trace packets in its {len(sw)} trace-port rows and {sum(fr):,} audio frames in its {len(fr)} audio rows "
             f"([first_development/RESULT_lines.txt](first_development/RESULT_lines.txt)). Both causes were on the side of the microcontroller. It showed them itself, by counting the changes of its own pins in its input registers "
             f"([first_development/diag/20z_g474diag.txt](first_development/diag/20z_g474diag.txt), from the program [g474_diag_unit.c](first_development/diag/g474_diag_unit.c)). "
             f"The trace port: pin PB3 carries the trace only while the debug port is in its SWD mode (RM0440, section 47.3), and after the programming tool had finished no SWD connection was open. "
             f"In {w_swo} ms the pin changed {edges('free')} times with no connection, {edges('held')} times while a connection was open, and {edges('after')} times after it was closed again. "
             f"The audio port: the first of the two audio blocks of SAI1, which gives the word select and the data, does not run unless its own bit clock has a pin. Its word select stayed high in {int(sa.group(5)):,} of {int(sa.group(2)):,} reads in {w_sai} ms ({int(sa.group(4))} changes)"
             f"{' and its buffer stayed full' if full else ''}, while the bit clock of the second block, which has a pin, changed {int(sa.group(3)):,} times. "
             f"For the run, the runner keeps an SWD connection open during the trace-port rows, and the bit clock of the first block has a pin with no wire{' (PB10, in [tools/g474_i2s_unit.c](tools/g474_i2s_unit.c))' if pb10 and os.path.exists(run + '/05_scripts/g474_i2s_unit.c') else ''}. The chip's programs and the bit were not changed.\n\n")

# the text: every number below comes from the judge's lines (ROWT) or the second count (F)
stamp = datetime.datetime.fromtimestamp(os.stat(UN + "/PREREG_swo_i2s.md.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d")
t = [datetime.datetime.fromtimestamp(os.stat(f"{run}/{f}").st_mtime).strftime("%H:%M") for f in ("03_logs/load.txt", "judge.txt")]
num = lambda pat, s, d=None: (lambda g: g.groups() if g else d)(re.search(pat, s))
rows = [k for k in table if not k.startswith("ctl_")]; ctl = [k for k in table if k.startswith("ctl_")]
SR = [k for k in rows if k.startswith("swo_")]; IR = [k for k in rows if k.startswith("i2s_")]
NOTE = {"ts": "timestamps on, packets of 1 and 2 bytes", "m2": "the G474 about 2 % slower", "p2": "the G474 about 2 % faster"}
FMT = {0: ("500 kHz", "16-bit slots", "15,625"), 1: ("1 MHz", "32-bit slots", "15,625"), 2: ("1 MHz", "16-bit slots", "31,250"), 3: ("2 MHz", "32-bit slots", "31,250"), 4: ("4 MHz", "32-bit slots", "62,500")}


def swo_line(k):
    s = ROWT[k]; w = num(r"G474 wrote (\d+) of (\d+)", s, ("?", "?")); q = num(r"right (\d+), wrong (\d+), missing (\d+)", s, ("?", "?", "?"))
    u = num(r"G474 unit ([+-][\d.]+) %", s, ("?",))[0]; p = k.split("_")
    return f"| `{k}` | {'NRZ (UART)' if p[1] == 'nrz' else 'Manchester'} | {p[2][:-1]} kbit/s{', ' + NOTE[p[3]] if len(p) > 3 and p[3] in NOTE else ''} | {u} % | {int(w[0]):,} | {int(q[0]):,} | {int(q[1]):,} | {int(q[2]):,} | {table[k]} |" if w[0] != "?" else f"| `{k}` | | | | | | | | {table[k]} |"


def i2s_line(k):
    s = ROWT[k]; g = num(r"G474 fmt (\d+) fspol \d+: (\d+) frames in (\d+) ms", s); b = num(r"board: snapshots used (\d+).*?frames (\d+), wrong (\d+)", s)
    if not (g and b): return f"| `{k}` | | | | | | {table[k]} |"
    f = FMT.get(int(g[0]), ("?", "?", "?"))
    return f"| `{k}` | {g[0]}: bit clock {f[0]}, {f[1]}, {f[2]} frames/s | {int(g[1]):,} in {int(g[2]):,} ms | {int(b[0]):,} | {int(b[1]):,} | {int(b[2]):,} | {table[k]} |"


CT = {"ctl_swo_rate": "the G474 sends NRZ at 500 kbit/s, the chip expects 250 kbit/s", "ctl_swo_bug_nrz": "a chip program that takes a 4-byte packet as 3 bytes (NRZ, 250 kbit/s)",
      "ctl_swo_bug_man": "the same planted error, Manchester at 250 kbit/s", "ctl_swo_mode": "the G474 sends Manchester code, the chip expects NRZ",
      "ctl_i2s_speed_f4": "the G474 at a 4 MHz bit clock, faster than the receiver's limit (a clock period of 400 ns or longer, docs/i2s.md)",
      "ctl_i2s_bug_f0": "a chip program whose left word keeps only 7 bits of its low byte", "ctl_i2s_fspol_f0": "the G474 marks the left word with word select high instead of low"}


def ctl_seen(k):
    s = ROWT[k]
    if "swo_" in k:
        q = num(r"started (\d+) ended (\d+), right (\d+), wrong (\d+), missing (\d+)", s)
        return f"window started {q[0]}, ended {q[1]}; packets right {q[2]}, wrong {q[3]}, missing {q[4]}" if q else s[:120]
    b = num(r"frames (\d+), wrong (\d+)", s)
    return f"{int(b[0]):,} frames checked, {int(b[1]):,} wrong" if b else s[:120]


FAILS = "" if not BAD else "## Rows that did not pass\n\n" + "".join(f"- `{k}`: **{table[k]}**. The judge's line: `{ROWT[k][:600]}`\n" for k in BAD) + "\nA wrong count stays a failure (registration, \"The run\").\n\n"
notes = open(UN + "/PREREG_swo_i2s.md", encoding="utf8").read().split("## What was measured before")[1].split("## What it cannot show")[0].strip()
npass = sum(v == "PASS" for v in table.values())
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}

Can the chip receive what the hardware of another maker sends? Here the senders are two hardware units of an STM32G474 microcontroller, and the chip only receives:

- **SWO (trace output).** The ITM and TPIU trace units of the G474 put the ITM protocol on pin PB3, as NRZ (UART) or Manchester code. A debugger normally reads this line; here the chip's program reads it on its pin P3.
- **I2S (audio).** The SAI1 audio unit of the G474 is the I2S controller: it makes the bit clock, the word select and the data. The chip's program is the I2S target receiver.

A program on the G474 switches the units on and gives them numbers made from a seed. The board computer reads what the chip received from the chip's data memory and compares it with the same numbers.

**Result: `UNITS_JUDGE {verdict}`**: {npass} of the {len(table)} rows passed ({len(rows)} settings, {len(ctl)} controls).

## SWO: the G474 sends, the chip receives

| Row | Line code | Rate | G474 bit time against the chip's | Packets the G474 wrote | Right in the chip | Wrong | Missing | Verdict |
|---|---|---|---:|---:|---:|---:|---:|---|
{chr(10).join(swo_line(k) for k in SR)}

## I2S: the G474 sends, the chip receives

| Row | Format | Frames the G474 sent | Reads of the chip's buffer by the board | Frames checked | Wrong | Verdict |
|---|---|---:|---:|---:|---:|---|
{chr(10).join(i2s_line(k) for k in IR)}

## The controls

Something is wrong on purpose: a planted error in the chip's program, or the two sides set differently. The control passes if the error shows in what the chip received.

| Wrong on purpose | What the chip received | |
|---|---|---|
{chr(10).join(f"| {CT.get(k, k)} | {ctl_seen(k)} | {'noticed' if table[k] == 'PASS' else table[k]} |" for k in ctl)}

{FAILS}## How it was done

- The rows, their amounts and the rules were fixed in the [registration](registration/PREREG_swo_i2s.md) before the run. Its time stamp was made at {stamp}; the bit was loaded at {t[0]} and the judge spoke at {t[1]} (KST). Run once{', after a first attempt that a tool ended (`first_attempt/`)' if 'first' in opt else ''}.
- The seeds come from a hash ([tools/make_plan_main.py](tools/make_plan_main.py)), so nobody picked them.
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz. The chip's programs are `swo.pe` and `i2s.pe` of `firmware/`, with their pin numbers changed ([tools/swo_p3.pe](tools/swo_p3.pe), [tools/i2s_rx_g474.pe](tools/i2s_rx_g474.pe)). The G474 and the FPGA board are joined by wires on a breadboard.
{HOLD}- The judge run again on this copy prints {'the same lines' if SAME else '**other lines**'} as in the run ([`rerun/`](rerun/judge.txt)).
- A second script, which shares no code with the judge, counts again from what the chip sent to the board (every SWO byte, every tenth I2S buffer read) and rules on the chip's data only. It says the same as the judge for {len(table) - len(DIFF)} of the {len(table)} rows{'' if not DIFF else ' (different: ' + ', '.join(DIFF) + ')'} ([`recount/compare.txt`](recount/compare.txt)).

## What was measured before

{notes}

{FIRST}## What it does not show

- No silicon: an FPGA is not the chip. One microcontroller, one set of wires.
- The chip only received. Its own SWO and I2S transmitters were not part of this run.
- SWO in Manchester code at 500 kbit/s and SWO in NRZ at 1 Mbit/s were not among the rows.
- The program on the G474 is ours: it tells the units what to send. The form of the packets, the line code and the clocks come from the units.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: {ok} of {len(tab)} files of its table are the ones that ran |
| `run/` | the run: the lines of the G474 as the computer read them (`run_main/`), of the board (`03_logs/`), the judge |
| `development/` | what was measured before the registration; not used for any claim |
{'| `first_development/` | the first development run, in which the chip received nothing, and the diagnosis on the G474 (`diag/`); not used for any claim |' + chr(10) if FD else ''}| `rerun/`, `recount/` | the registered judge run again on this copy; the second count and its comparison with the judge |
| `tools/` | the registered files, the programs of both sides and the scripts behind this folder |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/judge_units.py tools/{os.path.basename(plan)} run` and `python3 tools/recount_swo_i2s.py tools/{os.path.basename(plan)} run`. The bit is not copied (`bitstream.sha256`).
""")
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs); tail = r.stdout.strip().split("\n")[-1]
rec = {"run": NAME, "claims": ["C2", "C7"], "proves": f"Programs of the chip (the submitted RTL as an FPGA emulation) receive what hardware units of an STM32G474 send: SWO from its ITM and TPIU on PB3, and I2S from its SAI1 as controller: {tail}" + (f"; rows not passed: {', '.join(BAD)}" if BAD else ""),
       "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": m}, "result": {"summary": tail},
       "reproduce": "tools/run_units.sh with the registered files; python3 tools/recount_swo_i2s.py", "outside": [], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))

# one row of the table in evidence/README.md, after the row of the morning's run (or in place of an older row of this name)
cnt = lambda ks, pat: sum(int(num(pat, ROWT[k], ("0",))[0]) for k in ks)
P = [cnt(SR, r"G474 wrote (\d+)"), cnt(SR, r"right (\d+)"), cnt(IR, r"board: snapshots used \d+.*?frames (\d+)"), cnt(IR, r"frames \d+, wrong (\d+)")]
res = f"UNITS_JUDGE {verdict}{'' if not BAD else ' (not passed: ' + ', '.join(BAD) + ')'}. SWO: {len(SR)} setting{'s' * (len(SR) != 1)}, {P[0]:,} packets written, {P[1]:,} right in the chip; I2S: {len(IR)} setting{'s' * (len(IR) != 1)}, {P[2]:,} frames checked, {P[3]:,} wrong; {sum(table[k] == 'PASS' for k in ctl)} of {len(ctl)} controls noticed"
line = f"| `{NAME}` | C2, C7 | The chip as receiver of two hardware units of an STM32G474: SWO from its ITM and TPIU trace units on PB3 (NRZ and Manchester), and I2S from its SAI1 audio unit as controller; rows, amounts and rules registered before the run | bit `c16c4d8b`, `src/` `8c316b21` | {res} |"
R = open(f"{repo}/evidence/README.md", encoding="utf8").read().split("\n")
R = [x for x in R if not x.startswith(f"| `{NAME}` |")]
at = [i for i, x in enumerate(R) if x.startswith("| `board_g474_units_c16c4d8b_")]
R.insert(at[-1] + 1 if at else max(i for i, x in enumerate(R) if x.startswith("| `board_")) + 1, line)
open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(R))
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > 1_000_000]
print("EVIDENCE_DONE", NAME, "files", len(fl), "redacted", len(red), "verdict", verdict, "rerun_same", "yes" if SAME else "NO", "recount_same", f"{len(table) - len(DIFF)}/{len(table)}", "registration", f"{ok}/{len(tab)}", "over 1 MB:", big or "none")

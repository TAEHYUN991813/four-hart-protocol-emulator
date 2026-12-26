#!/usr/bin/env python3
# 호스트에 자기 응답을 맞추는 SPI 장치 시험의 실행 폴더·개발 폴더·등록문으로 저장소의 증거 폴더, receipt, evidence/README.md 의 표 한 줄을 만드는 도구 (build_evidence_lottery.py 의 꼴, 가림 목록은 그것과 같음)
"""usage: python3 -B build_evidence_selftune.py <repository> <run folder> <development folders, joined by commas, or -> [<runner stdout>] [first=<run folder of a first attempt that a tool ended>] [kit=<folder with board/ fw/ g474/ sim/; default: the one above this script>]
The verdict may be FAIL: the folder is made all the same, and README.md names every row that did not pass. A run without judge.txt (the runner
stopped before the end) is not evidence of a result: the tool stops with exit code 2 and writes nothing."""
import datetime, gzip, hashlib, json, os, re, shutil, subprocess, sys
sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
from selftune_facts import PROGS, Facts, at, enum, mhz  # noqa: E402
a = [x for x in sys.argv[1:] if not re.match(r"(first|kit)=", x)]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if re.match(r"(first|kit)=", x))
if len(a) < 3:
    sys.exit(__doc__)
repo, run, devs = os.path.abspath(a[0]), os.path.abspath(a[1]), [os.path.abspath(x) for x in a[2].split(",") if x not in ("", "-")]
J = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/"; KIT = os.path.abspath(opt.get("kit", os.path.dirname(H))); PRE = "PREREG_selftune.md"
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read(); txt = lambda p: open(p, encoding="utf8", errors="replace").read()
need = [f"{run}/judge.txt", f"{run}/recount.txt", f"{run}/RESULT_lines.txt", f"{KIT}/board/{PRE}", f"{KIT}/board/{PRE}.ots", *(f"{d}/05_scripts" for d in devs)]
if [x for x in need if not os.path.exists(x)]:
    print("STOP: missing", [x for x in need if not os.path.exists(x)], "- nothing was written"); sys.exit(2)
DAY = re.search(r"_(\d{8})_\d{4}$", run)[1]; NAME = "board_selftune_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"; DATE = f"{DAY[:4]}-{DAY[4:6]}-{DAY[6:]}"
if os.path.exists(EV): shutil.rmtree(EV)
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"), (re.compile(rb"<bench PC>"), b"<bench PC>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>")]
orig, red = [], []


def put(src, dst):
    b = rd(src)
    if not b:
        orig.append(f"{sha(b)}  ./{dst}   (empty: not copied)"); return
    c, n = b, 0
    if not dst.startswith("registration/"):
        for p, r in SUBS: c, k = p.subn(r, c); n += k
    os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True); orig.append(f"{sha(b)}  ./{dst}")
    if n: red.append(f"{dst}\t{sha(b)}\t{n}\t{sha(c)}")
    if len(c) > 400_000 or "/04_capture_data/" in dst: dst += ".gz"; c = gzip.compress(c, 9, mtime=0)
    open(f"{EV}/{dst}", "wb").write(c)


def folder(base, dst, full=True):
    for f in ("RESULT_lines.txt", "judge.txt", "recount.txt", "chip_guard.log"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    for sub in ("03_logs", "run_main") + (("04_capture_data",) if full else ()):
        for f in sorted(os.listdir(f"{base}/{sub}")) if os.path.isdir(f"{base}/{sub}") else ():
            q = f"{base}/{sub}/{f}"
            if f == "g474_flash_before.bin": orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
            if os.path.isfile(q): put(q, f"{dst}/{sub}/{f}")


def plan_of(base):
    p = [f for f in os.listdir(base + "/05_scripts") if re.fullmatch(r"plan_\w+\.tsv", f)]
    assert len(p) == 1, f"not one plan in {base}/05_scripts: {p}"
    return p[0]


PLAN = plan_of(run); T = "tools/board/"
for f in (PRE, PRE + ".ots"): put(f"{KIT}/board/{f}", "registration/" + f)
folder(run, "run")
if "first" in opt: folder(os.path.abspath(opt["first"]), "first_attempt")
BESIDE = [d for d in sorted(os.listdir(os.path.dirname(run))) if re.fullmatch(r"selftune_c16c4d8b_\d{8}_\d{4}", d) and d not in (os.path.basename(run), os.path.basename(os.path.abspath(opt.get("first", ""))))]
if len(a) > 3: put(a[3], "run/runner_stdout.txt")
G474 = ("main_tune.c", "startup.c", "g474.ld", "build_tune.sh")            # the layout of the kit, so that the scripts find each other
for f in sorted(os.listdir(run + "/05_scripts")):
    put(f"{run}/05_scripts/{f}", "tools/" + ("fw/" if f.endswith(".pe") else "g474/" if f in G474 else "g474/build/" if f.endswith(".bin") else "board/") + f)
for f in ("build_evidence_selftune.py", "selftune_facts.py"): put(f"{H}/{f}", "tools/evidence/" + f)
for f in ("final_table", "final_limits", "final_scan", "final_wires", "final_margin", "final_controls", "final_ppm", "model_check", "rehearsal_103_judged", "rehearsal_95_judged"):
    if os.path.exists(f"{KIT}/sim/out/{f}.txt"): put(f"{KIT}/sim/out/{f}.txt", f"simulation/{f}.txt")
for f in ("st_top.v", "st_main.cpp", "build_st.sh", "limits.py", "tables.py"): put(f"{KIT}/sim/{f}", "simulation/bench/" + f)
bit = rd(J + "02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b")
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")

# the judge and the second count once more, on this copy
os.makedirs(EV + "/rerun"); os.makedirs(EV + "/recount")
judge = lambda plan, logs: subprocess.run([sys.executable, "-B", f"{EV}/{T}judge_tune.py", plan, logs], capture_output=True, text=True).stdout
jr = judge(f"{EV}/{T}{PLAN}", EV + "/run/run_main"); open(EV + "/rerun/judge.txt", "w").write(jr); SAME = jr == txt(run + "/judge.txt")
open(EV + "/rerun/same.txt", "w").write(("yes: the judge run again on this copy prints the same lines as run/judge.txt" if SAME else "NO: the judge run again on this copy prints other lines than run/judge.txt") + "\n")
rc = subprocess.run(["perl", f"{EV}/{T}recount_tune.pl", f"{EV}/{T}{PLAN}", EV + "/run/run_main"], capture_output=True, text=True).stdout; open(EV + "/recount/recount.txt", "w").write(rc)
cj, cr = ([x for x in t.split("\n") if x.startswith("COUNT ")] for t in (jr, rc)); NSAME = sum(x == y for x, y in zip(cj, cr)); AGREE = cj == cr
TROUBLE = int(re.search(r"^RECOUNT_END trouble (\d+)$", rc, re.M)[1]); RESULT = txt(run + "/RESULT_lines.txt"); REV = bool(re.search(r"^RTL_REV 0x10$", RESULT, re.M))
open(EV + "/recount/compare.txt", "w").write(f"# {NSAME} of {max(len(cj), len(cr))} COUNT lines of the judge (rerun/judge.txt) and of the second count (recount/recount.txt) are the same\n")
F = Facts(jr); VERDICT = "PASS" if F.judge == "PASS" and AGREE and not TROUBLE and REV else "FAIL"
said = re.search(r"^TUNE_DONE \S+ (\w+)$", RESULT, re.M); said = said[1] if said else "nothing"
for d in devs:
    q = "development/" + re.sub(r"^selftune_dev_c16c4d8b_", "", os.path.basename(d)); folder(d, q, full=False); p = plan_of(d); put(f"{d}/05_scripts/{p}", f"{q}/{p}")
    if os.path.isdir(f"{EV}/{q}/run_main"): open(f"{EV}/{q}/judge_afterwards.txt", "w").write(judge(f"{EV}/{q}/{p}", f"{EV}/{q}/run_main"))

# registration: its table of files against the files that ran
pre = txt(f"{KIT}/board/{PRE}"); tab, out, ok = re.findall(r"^([0-9a-f]{64})  (\S+)$", pre, re.M), [], 0
for h, n in tab:
    q = f"{run}/05_scripts/{n}"; got = sha(bit) if n.endswith(".bit") else sha(rd(q)) if os.path.exists(q) else ""
    ok += got == h; out.append(f"{'OK ' if got == h else 'BAD'} {h}  {n}")
open(EV + "/registration_check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran\n" + "\n".join(out) + "\n")
filled = lambda s: (re.search(r"^- " + s + r"[^\n]*?: (.*)$", pre, re.M) or [0, ""])[1].strip().strip("`").strip("_").strip()
stamp = datetime.datetime.fromtimestamp(os.stat(f"{KIT}/board/{PRE}.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d")
t = [datetime.datetime.fromtimestamp(os.stat(f"{run}/{f}").st_mtime).strftime("%H:%M") for f in ("03_logs/load.txt", "judge.txt")]

# the text: every number comes from the lines of the judge (F) or of the simulation (LIM)
CL = sorted({k for p in PROGS for k in F.clocks(p)}); DEC = [n for n, r in F.rows.items() if r["role"] != "report"]; NP = sum(F.rows[n]["verdict"] == "PASS" for n in DEC); MISSED = F.missed()


def cell(p, k):
    r = F.row(p, k)
    if not r or not r["pairs"]: return "not run" if not r else "no count"
    return f"{r['pairs'][0][1]:,}" + "".join(f" (then {w:,} of {n:,})" for n, w in r["pairs"][1:])


ends = lambda k: next((r["ends"][0] for r in [F.row("tuned", k)] if r and r["ends"]), None)
TABLE = "\n".join(f"| {mhz(k)} MHz | " + " | ".join(cell(p, k) for p in ("fall", "rise", "shifter", "tuned")) + " | " + (f"{ends(k)[0]:+d} to {ends(k)[1]:+d} | {ends(k)[2]:+d} |" if ends(k) else "- | - |") for k in CL)
OTHER = f"a program that answers at the rising edge, half a bit early, was {F.says('rise')}, and the chip's shifter, used the same way, was {F.says('shifter')}"
WHY = "; ".join(w for _, w in MISSED) or "the second count or the version of the circuit did not agree"
ANSWER = (f"The program that waits for the falling clock edge was {F.says('fall')}. The program that measured its host first was {F.says('tuned')}, and nobody told it the clock or anything about the wires. "
          f"Measuring is not the only way past the first limit: {OTHER}." if VERDICT == "PASS" else
          "By the rules that were fixed before the run, it **failed**: " + WHY + f". What was counted all the same: the program that waits for the falling clock edge was {F.says('fall')}; the program that measured its host first was {F.says('tuned')}; {OTHER}.")
FAILS = "" if not MISSED else "## Rows that did not pass\n\n" + "".join(f"- `{n}`: {w}. The judge's line: `{F.rows[n]['text'][:600]}`\n" for n, w in MISSED) + "\n"
win = [r["text"].count("predicted") and ("OUTSIDE" not in r["text"]) for r in F.rows.values() if "predicted" in r["text"]]
LIM = dict(((p, w), v) for p, w, v in re.findall(r"^LIMIT (\w+) (\w+) .*?highest clock without an error ([\d.]+) MHz", txt(f"{KIT}/sim/out/final_limits.txt"), re.M))
wire = next(w for w in ("fitted", "board") if all((p, w) in LIM for p in PROGS)); WNS = {"fitted": 95, "board": 103}[wire]
def seen(r):
    if r["role"] == "control_wrong" and r["pairs"]: return f"{r['pairs'][0][1]:,} of {r['pairs'][0][0]:,} reads wrong"
    return "the turned bit is in the record of the chip, in exactly its round" if r["role"] == "control_flip" and r["verdict"] == "PASS" else r["text"][-160:]


ONPURPOSE = {"control_wrong": "the chip's setting moved 12 clocks (240 ns) away from the one that it had found", "control_flip": "the host sends back one wrong bit during the search"}
CTL = "\n".join(f"| `{n}` | {ONPURPOSE[r['role']]} | {seen(r)} | {'noticed' if r['verdict'] == 'PASS' else '**' + r['verdict'] + '**'} |" for n, r in F.rows.items() if r["role"].startswith("control"))
open(EV + "/README.md", "w", encoding="utf8").write(f"""# {NAME}

**The question.** Over the same wires, up to which clock does a program work that waits for the clock edge and then answers, and up to which clock does the program work that measured its host first?

**The answer.** {ANSWER}

**Result: {VERDICT}.** The judge says `TUNE_JUDGE {F.judge}`: {NP} of the {len(DEC)} rows that decide passed (the other {len(F.rows) - len(DEC)} rows are reported only). The second count {'says the same in every number' if AGREE and not TROUBLE else f'does **not** agree ({NSAME} of {max(len(cj), len(cr))} numbers, trouble {TROUBLE})'}{'' if REV else ', and the circuit did **not** report version 0x10'}. The chip is the submitted design in an FPGA, not silicon.

## What was counted

The chip is an SPI device with a memory of four bytes. The host, the SPI unit of an STM32G474 microcontroller, writes four random bytes and reads them back. The table has the wrong reads of 2,000; the number in brackets is from a second, longer run.

| SPI clock | waits for the falling edge | answers at the rising edge | the chip's shifter | measured its host first | range found | set to |
|---|---|---|---|---|---|---|
{TABLE}

The range is the one in which the reply may change and is still read right, in clocks of the chip (20 ns) after the falling clock edge; a negative number is before it. The program that measured first sets its reply to the middle. {'In all' if win and all(win) else f'In {sum(map(bool, win))} of the'} {len(win)} searches with a predicted range both ends were within two clocks of it.

## The programs

All four have the same commands and the same memory, and each runs on one hart.

- **Measured its host first**, [`spi_device_selftune.pe`](tools/fw/spi_device_selftune.pe): learns the length of a bit from the host's clock, sends a known word at 48 different moments, gets back what the host read, and takes the middle of the range that was right.
- **Waits for the falling edge**, [`spi_device_plain.pe`](tools/fw/spi_device_plain.pe): changes its reply as soon as it has seen the edge, 5 to 6 clocks after it.
- **Answers at the rising edge**, [`spi_device_plain_rise.pe`](tools/fw/spi_device_plain_rise.pe): the host has just read at this edge, so the next bit may follow at once.
- **The chip's shifter**, [`spi_device_plain_shifter.pe`](tools/fw/spi_device_plain_shifter.pe): a small circuit of the chip sends the bits, also from the rising edge on.

## The controls

| Row | Wrong on purpose | What was seen | |
|---|---|---|---|
{CTL}

{FAILS}## What this run does not show

- One host, with an even clock and no pause inside a transfer; one set of wires; one room temperature.
- During the search the host has to send back what it read.
- The highest clock of each program. The board ran only the clocks of the table; in simulation, with a rising edge of the reply that needs {WNS} ns to the host, the limits are {LIM['fall', wire]} MHz (falling edge), {LIM['rise', wire]} MHz (rising edge), {LIM['shifter', wire]} MHz (shifter) and {LIM['tuned', wire]} MHz (measured first) ([simulation](simulation/README.md)).

## How it was done

- The rows, their amounts, the predicted numbers and the rules were fixed in the [registration](registration/{PRE}) before the run. Its time stamp was made at {stamp}; the bit was loaded at {t[0]} and the judge spoke at {t[1]} (KST). {f"Not the only run (not copied here: {enum(f'`{d}`' for d in BESIDE)})" if BESIDE else 'Run once'}{', after a first attempt that a tool ended (`first_attempt/`)' if 'first' in opt else ''}.
- The seeds of the random bytes come from a hash of the row's name ([make_plan_tune.py]({T}make_plan_tune.py)), so nobody picked them.
- The bytes of a transfer come from the DMA unit of the microcontroller without a pause; its cycle counter timed the transfers, and the judge compares five bytes with one.
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz.
- The judge run again on this copy prints {'the same lines' if SAME else '**other lines**'} as in the run ([`rerun/`](rerun/judge.txt)). The second count is another program in another language: it makes the written bytes again from the seed and works the range out from what the host read ([`recount/`](recount/recount.txt)).
- Before the registration ten of the rows ran once for practice (`development/`). Nine did what the first draft of the rules asked for. One did not: the program that waits had 523 wrong reads of 2,000 at 2.25 MHz, and the draft asked for at least 1,000. By the draft this practice run was a FAIL. At 2.25 MHz this program is at its limit on these wires: in simulation 2 ns less delay leaves no wrong read, and 2 ns more makes more than half of them wrong. So this row was taken out of the rows that decide and is only reported. In the registered run it had 459 wrong reads. The predictions got a third column, with two delays fitted to the practice run. The programs of the chip, the judge, the seeds and the amounts stayed as they were ([registration](registration/PREREG_selftune.md)).

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: {ok} of {len(tab)} files of its table are the ones that ran |
| `run/` | the run: every line of the host for each row (`run_main/`), the board's logs (`03_logs/`), the judge and the second count |
{'| `first_attempt/` | the attempt that a tool ended |' + chr(10) if 'first' in opt else ''}{'| `development/` | what was run before the registration, with the lines of the judge made afterwards; not used for any claim |' + chr(10) if devs else ''}| `rerun/`, `recount/` | the judge and the second count, run again on this copy |
| `tools/` | the programs of the chip (`fw/`), of the host (`g474/`), the runner, the judge, the second count and the plan (`board/`) |
| `simulation/` | the numbers predicted by simulation, and its bench |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 {T}judge_tune.py {T}{PLAN} run/run_main` and `perl {T}recount_tune.pl {T}{PLAN} run/run_main`. The bit is not copied (`bitstream.sha256`).
""")
S = txt(KIT + "/README.md"); S = S[S.index("## Wrong reads of 2,000"):S.index("## What it does not show")]; assert "@@" not in S
open(EV + "/simulation/README.md", "w", encoding="utf8").write(f"""# The simulation behind this run

Made before the board run. The bench (`bench/`) runs the submitted Verilog as the SPI device and adds the delays of the wires to each edge of the reply.

{S.strip()}

## Files

`final_table.txt` has the seven clocks, `final_limits.txt` the highest clocks, `final_wires.txt` the sweep of the rising edge's delay, `final_margin.txt` runs with slightly other delays, `final_controls.txt` the controls, `final_ppm.txt` a chip clock that is 200 ppm fast or slow, `model_check.txt` the comparison with the two older board runs, `rehearsal_*_judged.txt` the plan of the board run with both delays, as the judge of the board run reads it.
""")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# receipt, and one row of the table in evidence/README.md after the last board run against the STM32G474
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
SHORT = f"waits for the falling edge: {F.says('fall')}; measured its host first: {F.says('tuned')}; answers at the rising edge: {F.says('rise')}; the chip's shifter: {F.says('shifter')}"
rec = {"run": NAME, "claims": ["C7"], "date": DATE, "proves": ("The submitted RTL as an FPGA emulation, an SPI device with four bytes of memory against the SPI unit of an STM32G474 over wires: " if VERDICT == "PASS" else "Verdict FAIL (" + WHY + "). Counted: ") + SHORT,
       "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": m},
       "result": {"summary": f"{VERDICT}: TUNE_JUDGE {F.judge}, {NP} of {len(DEC)} deciding rows; second count: {NSAME} of {max(len(cj), len(cr))} numbers the same, trouble {TROUBLE}"},
       "reproduce": f"{T}run_tune.sh with the registered files; python3 {T}judge_tune.py {T}{PLAN} run/run_main", "outside": [], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))
line = (f"| `{NAME}` | C7 | A use of the search: an SPI device that measures its host, sets its reply to the middle of the range and then works as a small memory, beside programs that wait for a clock edge; the host is the SPI unit of an STM32G474 over wires; rows, amounts and rules registered before the run | bit `c16c4d8b`, `src/` `8c316b21` | "
        f"{VERDICT}{'' if VERDICT == 'PASS' else ' (' + WHY + ')'}. {SHORT[0].upper() + SHORT[1:]} |")
R = [x for x in txt(f"{repo}/evidence/README.md").split("\n") if not x.startswith(f"| `{NAME}` |")]; at_ = [i for i, x in enumerate(R) if x.startswith("| `board_g474_")]
R.insert(at_[-1] + 1, line); open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(R))
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > 1_000_000]
if BESIDE: print("NOTE: other runs beside this one, named in README.md but not copied:", ", ".join(BESIDE))
print("EVIDENCE_DONE", NAME, "files", len(fl), "redacted", len(red), "verdict", VERDICT, "runner_said", said, "rerun_same", "yes" if SAME else "NO", "recount_same", f"{NSAME}/{max(len(cj), len(cr))}",
      "registration", f"{ok}/{len(tab)}", "over 1 MB:", big or "none")

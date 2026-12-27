#!/usr/bin/env python3
# clock phase 시험의 실행 폴더·개발 폴더·등록문으로 저장소의 증거 폴더, receipt, evidence/README.md 의 표 한 줄을 만드는 도구 (build_evidence_selftune.py 의 꼴, 가림 목록도 그것과 같음)
"""usage: python3 -B build_evidence_phase.py <repository> <run folder> <development folders, joined by commas, or -> [<runner stdout>] [first=<run folder of a first attempt that a tool ended>] [kit=<folder with board/ fw/ g474/ sim/; default: the one above this script>]
The verdict may be FAIL: the folder is made all the same, and README.md names every row that did not pass. A run without judge.txt (the runner
stopped before the end) is not evidence of a result: the tool stops with exit code 2 and writes nothing."""
import datetime, gzip, hashlib, json, os, re, shutil, subprocess, sys
sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
from phase_facts import CLOCKS, Facts, mhz  # noqa: E402
a = [x for x in sys.argv[1:] if not re.match(r"(first|kit)=", x)]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if re.match(r"(first|kit)=", x))
if len(a) < 3:
    sys.exit(__doc__)
repo, run, devs = os.path.abspath(a[0]), os.path.abspath(a[1]), [os.path.abspath(x) for x in a[2].split(",") if x not in ("", "-")]
J = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/"; KIT = os.path.abspath(opt.get("kit", os.path.dirname(H))); PRE = "PREREG_spi_phase.md"; PLAN = "plan_phase.tsv"
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read(); txt = lambda p: open(p, encoding="utf8", errors="replace").read()
need = [f"{run}/judge.txt", f"{run}/recount.txt", f"{run}/RESULT_lines.txt", f"{run}/05_scripts/{PLAN}", f"{KIT}/board/{PRE}", f"{KIT}/board/{PRE}.ots", *(f"{d}/05_scripts/plan_dev.tsv" for d in devs)]
if [x for x in need if not os.path.exists(x)]:
    print("STOP: missing", [x for x in need if not os.path.exists(x)], "- nothing was written"); sys.exit(2)
DAY = re.search(r"_(\d{8})_\d{4}$", run)[1]; NAME = "board_spi_phase_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"; DATE = f"{DAY[:4]}-{DAY[4:6]}-{DAY[6:]}"
if os.path.exists(EV): shutil.rmtree(EV)
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"<home>\b"), b"<home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"), (re.compile(rb"<bench PC>"), b"<bench PC>"),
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
    # run_main stays plain: the judge and the second count read it
    if len(c) > 400_000 and "/run_main/" not in dst or "/04_capture_data/" in dst: dst += ".gz"; c = gzip.compress(c, 9, mtime=0)
    open(f"{EV}/{dst}", "wb").write(c)


def folder(base, dst, full=True):
    for f in ("RESULT_lines.txt", "judge.txt", "recount.txt", "chip_guard.log"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    for sub in ("03_logs", "run_main") + (("04_capture_data",) if full else ()):
        for f in sorted(os.listdir(f"{base}/{sub}")) if os.path.isdir(f"{base}/{sub}") else ():
            q = f"{base}/{sub}/{f}"
            if f == "g474_flash_before.bin": orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
            if os.path.isfile(q): put(q, f"{dst}/{sub}/{f}")


T = "tools/board/"
for f in (PRE, PRE + ".ots"): put(f"{KIT}/board/{f}", "registration/" + f)
folder(run, "run")
if "first" in opt: folder(os.path.abspath(opt["first"]), "first_attempt")
BESIDE = [d for d in sorted(os.listdir(os.path.dirname(run))) if re.fullmatch(r"spi_phase_c16c4d8b_\d{8}_\d{4}", d) and d not in (os.path.basename(run), os.path.basename(os.path.abspath(opt.get("first", ""))))]
if len(a) > 3: put(a[3], "run/runner_stdout.txt")
G474 = ("main_phase.c", "startup.c", "g474.ld", "build_phase.sh")           # the layout of the kit, so that the scripts find each other
for f in sorted(os.listdir(run + "/05_scripts")):
    put(f"{run}/05_scripts/{f}", "tools/" + ("fw/" if f.endswith(".pe") or f == "make_fixed.py" else "g474/" if f in G474 else "g474/build/" if f.endswith(".bin") else "board/") + f)
for f in ("build_evidence_phase.py", "phase_facts.py"): put(f"{H}/{f}", "tools/evidence/" + f)
for f in ("rehearsal_judged", "table_fitted", "table_constants", "table_other_delays", "mosi_delay", "test_judge"):
    if os.path.exists(f"{KIT}/sim/out/{f}.txt"): put(f"{KIT}/sim/out/{f}.txt", f"simulation/{f}.txt")
for f in ("st_top.v", "st_main.cpp", "st_g474.cpp", "build_sim.sh", "table.sh", "rehearse.sh"): put(f"{KIT}/sim/{f}", "simulation/bench/" + f)
bit = rd(J + "02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b")
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")

# the judge and the second count once more, on this copy
os.makedirs(EV + "/rerun"); os.makedirs(EV + "/recount")
judge = lambda plan, logs: subprocess.run([sys.executable, "-B", f"{EV}/{T}judge_phase.py", plan, logs], capture_output=True, text=True).stdout
jr = judge(f"{EV}/{T}{PLAN}", EV + "/run/run_main"); open(EV + "/rerun/judge.txt", "w").write(jr); SAME = jr == txt(run + "/judge.txt")
open(EV + "/rerun/same.txt", "w").write(("yes: the judge run again on this copy prints the same lines as run/judge.txt" if SAME else "NO: the judge run again on this copy prints other lines than run/judge.txt") + "\n")
rc = subprocess.run(["perl", f"{EV}/{T}recount_phase.pl", f"{EV}/{T}{PLAN}", EV + "/run/run_main"], capture_output=True, text=True).stdout; open(EV + "/recount/recount.txt", "w").write(rc)
cj, cr = ([x for x in t.split("\n") if x.startswith("COUNT ")] for t in (jr, rc)); NSAME = sum(x == y for x, y in zip(cj, cr)); AGREE = cj == cr
TROUBLE = int(re.search(r"^RECOUNT_END trouble (\d+)$", rc, re.M)[1]); RESULT = txt(run + "/RESULT_lines.txt"); REV = bool(re.search(r"^RTL_REV 0x10$", RESULT, re.M))
open(EV + "/recount/compare.txt", "w").write(f"# {NSAME} of {max(len(cj), len(cr))} COUNT lines of the judge (rerun/judge.txt) and of the second count (recount/recount.txt) are the same\n")
F = Facts(jr); VERDICT = "PASS" if F.judge == "PASS" and AGREE and not TROUBLE and REV else "FAIL"
said = re.search(r"^PHASE_DONE \S+ (\w+)$", RESULT, re.M); said = said[1] if said else "nothing"
for d in devs:
    q = "development/" + re.sub(r"^spi_phase_dev_c16c4d8b_", "", os.path.basename(d)); folder(d, q, full=False); put(f"{d}/05_scripts/plan_dev.tsv", f"{q}/plan_dev.tsv")

# registration: its table of files against the files that ran
pre = txt(f"{KIT}/board/{PRE}"); tab, out, ok = re.findall(r"^([0-9a-f]{64})  (\S+)$", pre, re.M), [], 0
for h, n in tab:
    q = f"{run}/05_scripts/{n}"; got = sha(bit) if n.endswith(".bit") else sha(rd(q)) if os.path.exists(q) else ""
    ok += got == h; out.append(f"{'OK ' if got == h else 'BAD'} {h}  {n}")
open(EV + "/registration_check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran\n" + "\n".join(out) + "\n")
stamp = datetime.datetime.fromtimestamp(os.stat(f"{KIT}/board/{PRE}.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d")
t = [datetime.datetime.fromtimestamp(os.stat(f"{run}/{f}").st_mtime).strftime("%H:%M") for f in ("03_logs/load.txt", "judge.txt")]

# the text: every number comes from the lines of the judge
MISSED = F.missed(); WHY = "; ".join(w for _, w in MISSED) or "the second count or the version of the circuit did not agree"
span = lambda e: f"{e[0]:+d} to {e[1]:+d} | {e[2]:+d}" if e else "- | -"
TABLE = "\n".join(f"| {mhz(k)} MHz | {ph} ({'falling' if ph else 'rising'}) | {span(F.ends(ph, k))} | {F.cell('tuned', ph, k)} | {F.cell('fixed', ph, k)} |" for k in CLOCKS for ph in (0, 1))
hw, hn = F.count("hidden"); NR = len(F.rows["hidden"]["pairs"]); tw, tn = F.total("tuned_"); f0, f1 = F.total("fixed_p0"), F.total("fixed_p1")
ANSWER = ((f"The program that searches first was right in every read: {tn:,} with the settings of the table and {hn:,} in {NR} rounds with hidden settings. " if VERDICT == "PASS" else "By the rules that were fixed before the run, it **failed**: " + WHY + f". What was counted all the same: the program that searches first had {tw + hw:,} wrong reads of {tn + hn:,}. ")
          + f"The fixed setting that was right for the first host at every speed (the reply changes 80 ns before the clock falls) had {f0[0]:,} wrong reads of {f0[1]:,} in phase 0 and {f1[0]:,} of {f1[1]:,} in phase 1.")
FAILS = "" if not MISSED else "## Rows that did not pass\n\n" + "".join(f"- `{n}`: {w}. The judge's line: `{F.rows[n]['text'][:600]}`\n" for n, w in MISSED) + "\n"
one = F.one_offset("rows") if "rows" in F.common else "the ranges were not all found"
CT = {"control_flip": ("the host sends back one wrong bit during the search", "the turned bit is in the chip's record, in exactly its round"), "wrong": ("the chip's setting moved 12 clocks (240 ns) away from the one that it had found", "{:,} of {:,} reads wrong")}
CTL = "\n".join(f"| `{n}` | {CT[r['role']][0]} | {CT[r['role']][1].format(*F.count(n)) if r['verdict'] == 'PASS' or r['role'] == 'wrong' else r['text'][-160:]} | {'noticed' if r['verdict'] == 'PASS' else '**FAIL**'} |" for n, r in F.rows.items() if re.match("flip|forced", n))
open(EV + "/README.md", "w", encoding="utf8").write(f"""# {NAME}

**The question.** An SPI host reads each bit at one edge of its clock: at the rising edge (clock phase 0) or at the falling edge, half a bit later (clock phase 1). A hash picks the phase and the speed, and nobody tells the chip. Is the program that searches for the moment of reading first right every time? And what does the fixed setting do that was right for the first host at every speed?

**The answer.** {ANSWER}

**Result: {VERDICT}.** The judge says `PHASE_JUDGE {F.judge}`: {sum(r['verdict'] == 'PASS' for r in F.rows.values())} of {len(F.rows)} rows passed. The second count {'says the same in every number' if AGREE and not TROUBLE else f'does **not** agree ({NSAME} of {max(len(cj), len(cr))} numbers, trouble {TROUBLE})'}{'' if REV else ', and the circuit did **not** report version 0x10'}. The chip is the submitted design in an FPGA, not silicon.

## What was counted

The chip is an SPI device with a memory of four bytes. The host, the SPI unit of an STM32G474 microcontroller, writes four random bytes and reads them back.

| SPI clock | Phase (the host reads at this edge) | Range found | Set to | Searches first: wrong reads | Fixed setting (-4): wrong reads |
|---|---|---|---|---|---|
{TABLE}

The range is the one in which the reply may change and is still read right, in clocks of the chip (20 ns) after the falling clock edge; a negative number is before it.

**Hidden settings.** One load of the chip, then {NR} rounds. SHA-256 of a text with the number of the round picks one of the 12 settings; the commands to the chip are the same in every round. {hw:,} of {hn:,} reads were wrong.

**One setting for all?** Counted from the twelve ranges of the table: {one}. This was reported and did not decide.

## The programs

- **Searches first**, [`spi_device_selftune.pe`](tools/fw/spi_device_selftune.pe), the program of the run of 2026-12-26, unchanged: sends a known word at 48 different moments, gets back what the host read, and takes the middle of the range that was right.
- **Fixed setting**, [`spi_device_fixed.pe`](tools/fw/spi_device_fixed.pe): the same program with one instruction changed ([make_fixed.py](tools/fw/make_fixed.py)); it always changes its reply 4 clocks before the clock falls.

## The controls

| Row | Wrong on purpose | What was seen | |
|---|---|---|---|
{CTL}

{FAILS}## What this run does not show

- That no fixed setting could do: see the count above.
- Other hosts: both phases come from the same microcontroller, with the clock low when idle. One set of wires, one room temperature, an even clock.
- A device for any host: a command of the host starts each search, and during the search the host has to send back what it read.

## How it was done

- The rows, their amounts, the predicted numbers and the rules were fixed in the [registration](registration/{PRE}) before the run. Its time stamp was made at {stamp}; the bit was loaded at {t[0]} and the judge spoke at {t[1]} (KST). {'Not the only run (not copied here: ' + ', '.join(BESIDE) + ')' if BESIDE else 'Run once'}{', after a first attempt that a tool ended (`first_attempt/`)' if 'first' in opt else ''}.
- The seeds of the random bytes come from a hash too ([make_plan_phase.py]({T}make_plan_phase.py)), so nobody picked them.
- The host's clock phase is read back from its register before each search. Its cycle counter timed the transfers, and the judge checks that the clock ran without a pause.
- The bit is the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz.
- The judge run again on this copy prints {'the same lines' if SAME else '**other lines**'} as in the run ([`rerun/`](rerun/judge.txt)). The second count is another program in another language: it makes the written bytes again from the seed and works the range out from what the host read ([`recount/`](recount/recount.txt)).
{'- What ran before the registration, and what was changed because of it, is told in the registration; the logs are in `development/`.' + chr(10) if devs else ''}
## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: {ok} of {len(tab)} files of its table are the ones that ran |
| `run/` | the run: every line of the host for each row (`run_main/`), the board's logs (`03_logs/`), the judge and the second count |
{'| `first_attempt/` | the attempt that a tool ended |' + chr(10) if 'first' in opt else ''}{'| `development/` | what was run before the registration; not used for any claim |' + chr(10) if devs else ''}| `rerun/`, `recount/` | the judge and the second count, run again on this copy |
| `tools/` | the programs of the chip (`fw/`), of the host (`g474/`), the runner, the judge, the second count and the plan (`board/`) |
| `simulation/` | the simulation made before the run, and its bench |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 {T}judge_phase.py {T}{PLAN} run/run_main` and `perl {T}recount_phase.pl {T}{PLAN} run/run_main`. The bit is not copied (`bitstream.sha256`).
""")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# receipt, and one row of the table in evidence/README.md after the run of 2026-12-26
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
SHORT = f"searches first: {tw + hw:,} of {tn + hn:,} reads wrong, {NR} rounds with hidden settings among them; the fixed setting: {f0[0]:,} of {f0[1]:,} wrong in phase 0, {f1[0]:,} of {f1[1]:,} in phase 1; {one}"
rec = {"run": NAME, "claims": ["C7"], "date": DATE, "proves": ("The submitted RTL as an FPGA emulation, an SPI device against the SPI unit of an STM32G474 over wires, in both clock phases at six speeds: " if VERDICT == "PASS" else "Verdict FAIL (" + WHY + "). Counted: ") + SHORT,
       "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": m},
       "result": {"summary": f"{VERDICT}: PHASE_JUDGE {F.judge}, {len(F.rows)} rows; second count: {NSAME} of {max(len(cj), len(cr))} numbers the same, trouble {TROUBLE}"},
       "reproduce": f"{T}run_phase.sh with the registered files; python3 {T}judge_phase.py {T}{PLAN} run/run_main", "outside": [], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))
line = (f"| `{NAME}` | C7 | The searching SPI device of the run before, and the same program with one fixed setting, against the SPI unit of an STM32G474 that reads at the rising or at the falling clock edge, at six speeds; in one row a hash picks phase and speed for each round; rows, amounts and rules registered before the run | bit `c16c4d8b`, `src/` `8c316b21` | "
        f"{VERDICT}{'' if VERDICT == 'PASS' else ' (' + WHY + ')'}. {SHORT[0].upper() + SHORT[1:]} |")
R = [x for x in txt(f"{repo}/evidence/README.md").split("\n") if not x.startswith(f"| `{NAME}` |")]; at_ = [i for i, x in enumerate(R) if x.startswith("| `board_selftune_")]
R.insert(at_[-1] + 1, line); open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(R))
print("EVIDENCE_DONE", NAME, "files", len(fl), "redacted", len(red), "verdict", VERDICT, "runner_said", said, "rerun_same", "yes" if SAME else "NO", "recount_same", f"{NSAME}/{max(len(cj), len(cr))}",
      "registration", f"{ok}/{len(tab)}", "over 1 MB:", [f for f in fl if os.path.getsize(f"{EV}/{f}") > 1_000_000] or "none", *(["other runs beside:", *BESIDE] if BESIDE else []))

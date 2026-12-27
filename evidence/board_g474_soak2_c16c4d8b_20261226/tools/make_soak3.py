#!/usr/bin/env python3
# 접촉을 고친 뒤의 확인용 8시간 반복 시험(세 번째) 폴더를 만드는 도구: make_soak2.py 의 사본에, 바퀴마다 끝에 기록만 하는 짧은 전압 줄(line_scope 의 uart_scope, wet 1분 + echo 1분)을 실행 목록에만 더하고 판정 목록은 그대로 둠
"""usage: make_soak3.py "<seed text>" <folder of the first 8-hour run> <spic_diag folder> <text file: what was found and fixed, one paragraph a line> <line_scope folder>
Writes into its own folder: the tools of the first run, the spicd program as make_soak2.py does, the uart_scope program of line_scope,
plans/round_NN.tsv (the judged list, the same rows as the first run) and plans_run/round_NN.tsv (the same rows and, last, the voltage row
volt_scope, recorded only), run_soak.sh (runs plans_run, judges plans), PREREG_soak.md.
After it: PRECHECK (bash run_soak.sh), ots stamp PREREG_soak.md, then SOAK_GO=1 bash run_soak.sh, once."""
import glob, hashlib, os, re, shutil, subprocess, sys
J = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102"
S2 = os.path.dirname(os.path.abspath(__file__))
# the voltage row at the end of every round (record only: it is not in plans/, so the registered judges never see it)
VOLT = "volt_scope\tuart_scope\tuart_scope_board.py\timages_uart.json\tuart\t170\t0=001908000100000000:170\tuart_scope_pc2.py\twet 1 144 8N1 300 1000 echo 1 10 144 8N1"
BIT = J + "/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"
ROUNDS = 14
seed, SK, DG, found, LS = sys.argv[1], sys.argv[2].rstrip("/"), sys.argv[3].rstrip("/"), [l.strip() for l in open(sys.argv[4], encoding="utf8") if l.strip()], sys.argv[5].rstrip("/")
# the paragraphs keep slots {{NAME}} until the numbers of the checks 11 and 12 are in (README_soak3.md); a registration must have none
left = sorted(set(re.findall(r"\{\{[A-Z0-9_]+\}\}", " ".join(found))))
if left and not os.environ.get("SOAK3_DRAFT"):
    sys.exit("REFUSED: slots not filled in %s: %s (SOAK3_DRAFT=1 makes a draft for PRECHECK only)" % (sys.argv[4], " ".join(left)))
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
if os.path.exists(S2 + "/PREREG_soak.md.ots") or os.path.exists(S2 + "/SOAK_lines.txt"):
    sys.exit("REFUSED: the registration is stamped or the run has started")
if os.path.exists(SK + "/JUDGE_soak.txt"):
    first = open(SK + "/JUDGE_soak.txt", encoding="utf8").read().strip().split("\n")[-1]
    assert first.startswith("SOAK_JUDGE FAIL "), first
else:
    first = "SOAK_JUDGE not written yet"
    print("NOTE: %s/JUDGE_soak.txt does not exist yet; the registration names it as not written (run make_soak3.py again after the first run is judged)" % SK)
for d in ("g474", "board", "pc", "chip"):
    shutil.rmtree(f"{S2}/{d}", ignore_errors=True); shutil.copytree(f"{SK}/{d}", f"{S2}/{d}", ignore=shutil.ignore_patterns("__pycache__", "*.elf"))
for f in glob.glob(SK + "/images_*.json") + [SK + "/judge_units.py", SK + "/judge_soak.py", SK + "/make_plan_units.py"]:
    shutil.copy2(f, S2)
# the program that keeps what was wrong: G474 program "spicd", PC script spic_diag_pc.py
shutil.copy2(DG + "/g474/build/g474_spic_diag_unit_flash.bin", S2 + "/g474/build/g474_spicd_unit_flash.bin")
shutil.copy2(DG + "/g474/g474_spic_diag_unit.c", S2 + "/g474/"); shutil.copy2(DG + "/pc/spic_diag_pc.py", S2 + "/pc/")
if os.path.exists(DG + "/classify_spic.py"): shutil.copy2(DG + "/classify_spic.py", S2)
# the time limit that gave up a transfer when the last byte came more than 3 ms after the one before it: 12 ms (transfers start 20 ms after the end of the one before)
GCC = "/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin/arm-none-eabi-"
def build_spicd(out):
    fl = "-mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra -Werror -T g474_flash.ld -Wl,--gc-sections -Wl,--build-id=none".split()
    subprocess.run([GCC + "gcc", *fl, "-o", "build/spicd.elf", "startup_flash.c", "g474_spic_diag_unit.c", "-lgcc"], cwd=S2 + "/g474", check=True)
    subprocess.run([GCC + "objcopy", "-O", "binary", "build/spicd.elf", out], cwd=S2 + "/g474", check=True); os.remove(S2 + "/g474/build/spicd.elf")
SPICD = S2 + "/g474/build/g474_spicd_unit_flash.bin"
build_spicd("build/spicd_same.bin"); assert sha(S2 + "/g474/build/spicd_same.bin") == sha(SPICD), "the unchanged source does not give the image that ran before"
os.remove(S2 + "/g474/build/spicd_same.bin")
c = open(S2 + "/g474/g474_spic_diag_unit.c", encoding="utf8").read(); a = "#define PARTIAL_US  3000u"
assert c.count(a) == 1; open(S2 + "/g474/g474_spic_diag_unit.c", "w", encoding="utf8").write(c.replace(a, "#define PARTIAL_US  12000u")); build_spicd("build/g474_spicd_unit_flash.bin")
# the voltage row: G474 program "uart_scope" of line_scope, its board and PC scripts and its classifier
shutil.copy2(LS + "/g474/build/g474_uart_scope_unit_flash.bin", S2 + "/g474/build/"); shutil.copy2(LS + "/g474/g474_uart_scope_unit.c", S2 + "/g474/")
LS3 = os.path.join(os.path.dirname(LS), "line_scope3")
shutil.copy2(LS3 + "/g474/build/g474_uart_scope3_unit_flash.bin", S2 + "/g474/build/"); shutil.copy2(LS3 + "/g474/g474_uart_scope3_unit.c", S2 + "/g474/")
shutil.copy2(LS + "/board/uart_scope_board.py", S2 + "/board/"); shutil.copy2(LS + "/pc/uart_scope_pc2.py", S2 + "/pc/"); shutil.copy2(LS + "/classify_scope.py", S2)
s = open(SK + "/run_units.sh", encoding="utf8").read()
for a, b in (("20261119/g474_soak${DEV:+_dev}_", "20261119/g474_soak3${DEV:+_dev}_"), ('"spic": (b"ystat\\n", "Y_")', '"spic": (b"ystat\\n", "Y_"), "spicd": (b"ystat\\n", "Y_"), "uart_scope": (b"ustat\\n", "U_")'),
             ("python3 -B $KR/judge_units.py $PLAN $O", "{ grep -v '^volt_' $PLAN > $O/plan_judged.tsv; python3 -B $KR/judge_units.py $O/plan_judged.tsv $O; }")):
    assert s.count(a) == 1, (a, s.count(a)); s = s.replace(a, b)
sys.path.insert(0, S2); import bench_patch; s = bench_patch.patch(s)
open(S2 + "/run_units.sh", "w", encoding="utf8").write(s); os.chmod(S2 + "/run_units.sh", 0o755)
s = open(SK + "/run_soak.sh", encoding="utf8").read().split("\n")
assert s[1].startswith("# "); s[1] = "# 등록된 시험 목록을 새 시드로 8시간 되풀이하는 세 번째 시험의 실행기(첫 번째의 사본): 라운드마다 실행 목록(plans_run, 판정 목록 + 기록만 하는 전압 줄)으로 run_units.sh 를 한 번 부르고 결과를 한 줄 남김; 판정은 plans/ 로"
s = "\n".join(s)
for a, b in (("for p in $SK/plans/round_*.tsv; do PLAN=$p PRECHECK_ONLY=1", "for p in $SK/plans_run/round_*.tsv; do PLAN=$p PRECHECK_ONLY=1"),
             ("for p in $SK/plans/round_*.tsv; do\n", "for p in $SK/plans_run/round_*.tsv; do\n")):
    assert s.count(a) == 1, (a, s.count(a)); s = s.replace(a, b)
open(S2 + "/run_soak.sh", "w", encoding="utf8").write(s); os.chmod(S2 + "/run_soak.sh", 0o755)
KINDS = "uart can i2c smbt spi pbspi spic lin card dmx modbus".split()
main = open(sorted(glob.glob(SK + "/plans/round_*.tsv"))[0], encoding="utf8").read()
os.makedirs(S2 + "/plans", exist_ok=True); os.makedirs(S2 + "/plans_run", exist_ok=True); os.makedirs(S2 + "/out", exist_ok=True)
for f in glob.glob(S2 + "/plans/*") + glob.glob(S2 + "/plans_run/*"): os.remove(f)
names = lambda t: [l.split("\t")[0] for l in t.split("\n") if l and l[0] != "#"]
changed = 0
for n in range(1, ROUNDS + 1):
    t = ""
    for k in KINDS:
        o = subprocess.run([sys.executable, "-B", S2 + "/make_plan_units.py", k, "main", "%s round %d" % (seed, n)], capture_output=True, text=True, check=True).stdout
        t += o if not t else o[o.index("\n") + 1:]
    assert names(t) == names(main), "the rows are not those of the first run"
    rows = []
    for l in t.rstrip("\n").split("\n"):
        c = l.split("\t")
        if len(c) == 9 and c[1] == "spic":
            assert c[7] == "spic_pc.py", l; c[1], c[7] = "spicd", "spic_diag_pc.py"; changed += 1
        rows.append("\t".join(c))
    open("%s/plans/round_%02d.tsv" % (S2, n), "w", encoding="utf8").write("\n".join(rows) + "\n")
    open("%s/plans_run/round_%02d.tsv" % (S2, n), "w", encoding="utf8").write("\n".join(rows + [VOLT]) + "\n")
r = names(main); per = changed // ROUNDS
DEVROWS = ["uart_1000000_8N1", "can_500", "i2c_417", "smbt_400", "spi_m0_1125", "spic_m0_1042", "lin_19200", "card_a", "dmx_tx", "modbus_115200"]
run1 = open(S2 + "/plans_run/round_01.tsv", encoding="utf8").read().split("\n")
dev = [l for n in DEVROWS for l in run1 if l.split("\t")[0] == n] + [VOLT]
assert len(dev) == len(DEVROWS) + 1, "a development row is not in round_01"
open(S2 + "/plan_dev_bench.tsv", "w", encoding="utf8").write("# part, G474 program, board script, images file, key, seconds, board arguments, PC script, PC arguments\n"
    "# development check of the soak3 bench (F446 back in JTAG before the first row and after the SPI rows, S3 held low and locked): one row of each unit and the voltage row\n" + "\n".join(dev) + "\n")
lim = sum(int(l.split("\t")[5]) for l in dev)
print("DEV_PLAN plan_dev_bench.tsv %d rows, %d s of row limits" % (len(dev), lim))
doc = open(S2 + "/judge_soak.py", encoding="utf8").read().split('"""')[1]; rules = doc[doc.index("Rules") + 6:doc.index("A line a round")].rstrip()
files = sorted(glob.glob(S2 + "/plans/*.tsv")) + sorted(glob.glob(S2 + "/plans_run/*.tsv")) + [S2 + "/run_soak.sh", S2 + "/judge_soak.py", S2 + "/run_units.sh", BIT] + sorted(sum((glob.glob(S2 + "/" + g) for g in (
    "g474/build/*_flash.bin", "g474/*.c", "g474/common.h", "board/*.py", "pc/*.py", "chip/*.pe", "images_*.json", "judge_units.py", "classify_spic.py", "classify_scope.py", "s3_lock.cfg")), []))
same = [f for f in files if f.startswith(S2) and "/plans/" not in f and "/plans_run/" not in f and os.path.exists(SK + f[len(S2):]) and sha(f) == sha(SK + f[len(S2):])]
per_round = [int(m.group(2)) - int(m.group(1)) for m in re.finditer(r"from_s (\d+) to_s (\d+)", open(SK + "/SOAK_lines.txt").read())]
starts = [int(m.group(1)) for m in re.finditer(r"from_s (\d+) to_s", open(SK + "/SOAK_lines.txt").read())]
gap = (starts[-1] - starts[0]) / (len(starts) - 1) - sum(per_round[:-1]) / (len(per_round) - 1)
volt_s = 170 + 30
period1, period3 = sum(per_round) / len(per_round) + gap, sum(per_round) / len(per_round) + gap + volt_s
fit = lambda p: int(28800 // p) + 1
now = subprocess.run(["date", "+%Y-%m-%d %H:%M"], capture_output=True, text=True).stdout.strip()
t = """# Registration: eight hours with an outside device, again, after the test bench was corrected

Written %s (KST), before the run. A time stamp (`PREREG_soak.md.ots`) proves that this text and the files of the table at the end existed before it.

## The question

The [first run of this kind](../../board_g474_soak_c16c4d8b_20261226/summary.md) failed: `%s`. Later tests pointed to two causes, both in our test bench and not in the chip (below). They are likely, not proved.

This run repeats the same list for eight hours with new data, to see whether the errors stay away once both causes are removed. At the end of every round one more row measures the voltage of the two wires for about two minutes, so that a round that goes wrong again leaves the voltage of that round behind. That row is recorded only: it is not part of the judged list.

## What was found

%s

## What is different from the first run

- In the %d rows of each round in which the chip is the SPI controller, the program of the microcontroller is a copy that also writes down each wrong transfer and measures the data line at 2.4 million samples a second (`g474/g474_spic_diag_unit.c`). It counts in the same way as before, but waits longer for a late byte (below). The measurement loads the data line a little: by our calculation from the data sheet it pulls the line down by at most 0.55 V for at most 68 ns.
- After the last row of each round, the row `volt_scope` (the list `plans_run/`): the microcontroller program `g474/g474_uart_scope_unit.c` watches the two wires for one minute while they rest after bursts of characters and for one minute of characters both ways, and keeps the samples around every dip or error. **It is recorded only**: the judges read the list `plans/`, which holds the same rows as the first run and not this one, so it changes no verdict; `judge_units.py`, which has no rule for it and would call it MISSING, never sees it: `run_units.sh` judges each round with its list less the `volt_` rows (`plan_judged.tsv` in the round's folder), and `judge_soak.py` judges with `plans/`. The row takes about %d s a round, so a round lasts about %.0f minutes instead of %.0f. In the eight hours about %d rounds start; in the first run it was %d.
- The seeds are new.
- Everything else is byte for byte what it was, %d files, among them the judge, its rules, the programs of the chip and the bit of the FPGA.

## The bench, changed

The chip, its programs, the list and the judges are those of the first run. What changed is on the other side of the wires:

- The second microcontroller board (NUCLEO-F446RE) stays wired to the same lines. Twice a round, before the first row and right after the SPI rows, the microcontroller is written with `g474/g474_uart_scope3_unit.c` and sends the sequence that puts the debug port of the second board back in JTAG mode (`f446 jtag 10 7`); the port must then leave ten reads of its identity unanswered. The line `F446_SLEEP ... OK` is kept in each round's `RESULT_lines.txt`; if it is not OK, the round stops and counts as a round that did not finish.
- For every program of the microcontroller that does not use the line S3 (all but SPI, which uses it as chip select, and the smart card, which uses it as reset), the debugger makes the pin PA4 of the microcontroller (on S3) an output at low, right after the program is written. It then locks the settings of this pin until the next reset (`s3_lock.cfg`), because the programs release every shared pin when they set themselves up. The pin is read back at the start and again after the last row of the program. The lines `S3_LOW ... START OK` and `S3_LOW ... END OK` are kept; if either is not OK, the round stops.
- In the program for the rows in which the chip is the SPI controller (`g474/g474_spic_diag_unit.c`), one number changed: it now gives up a transfer after 12 ms without a byte, not after 3 ms. A byte that is really missing is still counted, because the transfers are 20 ms apart.
- The voltage row at the end of each round is the one described above.

**How the corrected bench was checked.** Three short lists ran on it before this text was written; none of their numbers is used for a claim. The first (20:26) and the second (20:58) stopped by themselves, because S3 was not held at low: first the debugger's tool could not write the register, then the program of the microcontroller released the pin. That is why the settings of the pin are now written in another way and locked. The third list (21:22) had one row of each of ten programs, and the voltage row. All ten rows were right, the second board was asleep both times, the pin was low and locked at the start and at the end of every program that does not use S3, and the voltage row saw no dip.

## The run

`SOAK_GO=1 bash run_soak.sh`, once. A round is the whole list, %d settings and %d controls. Each round has its own seeds, which come from a hash of a fixed text and the number of the round. After eight hours no round starts; the one that runs then is finished.

If a tool fails in a round (the cable, the debugger, the board's network), that round is named and counts for nothing, and the next one starts. After two such rounds in a row the run ends. A run that ended in this way is started again once, and both are kept and told. A wrong count is not a tool failure.

**Both eight-hour runs are told, whatever this one shows.** A pass here does not take back the failure of the first one.

## The rules

```
%s
```

A wrong transfer is put into one of these classes by `classify_spic.py`, from what the microcontroller kept: all bits low or high, only the first byte wrong, shifted by one bit, the data of another transfer, or something else. The voltage of the data line in that transfer is told beside it. The classes do not change the verdict.

## What it cannot show

- An FPGA is not the chip, and the microcontroller and the wires are one example each.
- Every row loads its program anew, so no single program runs for eight hours without a pause.
- A pass will not prove that the two causes were the right ones. In the first run two of ten rounds had errors. If they came by chance at that rate and nothing had been corrected, ten clean rounds would still happen about once in nine runs (0.8 to the power of 10).

## The files

| File | SHA-256 |
|---|---|
%s
""" % (now, first, "\n".join("- " + f for f in found), per, volt_s, period3 / 60, period1 / 60, fit(period3), fit(period1), len(same), sum(not x.startswith("ctl_") for x in r), sum(x.startswith("ctl_") for x in r), rules,
       "\n".join("| %s | `%s` |" % (os.path.relpath(f, S2) if f.startswith(S2) else os.path.basename(f), sha(f)) for f in files))
open(S2 + "/PREREG_soak.md", "w", encoding="utf8").write(t)
print("ROUND_TIME first run %.0f s a round (with the gap), with the voltage row %.0f s: rounds that start within 8 h %d -> %d" % (period1, period3, fit(period1), fit(period3)))
print("SOAK3_WRITTEN %d rounds of %d rows, %d files, %d the same as before, spic rows a round %d, %d words, sha256 %s" % (ROUNDS, len(r), len(files), len(same), per, len(t.split()), sha(S2 + "/PREREG_soak.md")[:16]))

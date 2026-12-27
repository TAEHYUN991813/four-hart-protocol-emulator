# clock phase 보드 시험의 목록 plan_phase.tsv 를 만드는 스크립트: 줄마다 칩 이미지, 역할, 시간 한도, G474 명령, 시뮬레이션이 예측한 범위 (난수 씨와 숨긴 순서는 모두 해시)
"""usage: python3 -B make_plan_phase.py [<out file> [<long> [<rounds> [<row>,...]]]]      writes plan_phase.tsv beside this file
<long>: pairs of the long runs (200000 for the board; a rehearsal in simulation takes fewer; 0: none). <rounds>: rounds of the row "hidden" (60).
Columns (tab): row, image key, role, seconds, commands with ';' between them, predicted first..last right offset (chip clocks, simulation) or -
A command "speed N BR phase" sets the host: clock 2 N MHz / 2^(BR+1), phase 0 (reads at the rising clock edge) or 1 (at the falling edge).
The row "hidden": round r uses the setting number SHA-256("spi phase hidden <r>") mod 12; settings 0 to 11 are the six clocks in the order of
CLOCKS, each in phase 0 and then in phase 1. The judge and the second count work this out again."""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "plan_phase.tsv")
LONG = int(sys.argv[2]) if len(sys.argv) > 2 else 200000
ROUNDS = int(sys.argv[3]) if len(sys.argv) > 3 else 60
ONLY = sys.argv[4].split(",") if len(sys.argv) > 4 else []
CLOCKS = {1125: "speed 72 6", 2250: "speed 72 5", 3000: "speed 48 4", 4500: "speed 72 4", 5000: "speed 40 3", 5500: "speed 44 3"}
FLIP = 21                                                   # the earlier kit turned round 13; in phase 1 that round lies outside the range, where the host reads wrong anyway
# first and last right offset in the simulation (reply edges: falling 32 ns, rising 92 ns; the host reads 12 ns before its edge)
RANGE = {(1125, 0): "-23..16", (2250, 0): "-12..5", (3000, 0): "-10..3", (4500, 0): "-7..-1", (5000, 0): "-7..-1", (5500, 0): "-6..-2",
         (1125, 1): "-1..38", (2250, 1): "-1..16", (3000, 1): "-2..11", (4500, 1): "-1..5", (5000, 1): "-3..3", (5500, 1): "-1..2"}


def number(text):
    return int(hashlib.sha256(text.encode()).hexdigest(), 16)


def seed(row, k):
    return number(f"spi phase {row} {k}") >> 224 or 1        # the first 32 bits: nobody picks a seed


def row(name, key, role, khz, phase, search="search", long=False):
    c = [f"{CLOCKS[khz]} {phase}", search, f"pairs 2000 {seed(name, 0)}"] + ([f"pairs {LONG} {seed(name, 1)}"] if long and LONG else []) + ["record"]
    return [name, key, role, "180", ";".join(c), RANGE[khz, phase] if search == "search" else "-"]


rows = []
for khz in CLOCKS:
    for ph in (0, 1):
        rows.append(row(f"tuned_p{ph}_{khz}", "tuned", "right", khz, ph, long=khz in (1125, 3000, 4500)))
    for ph in (0, 1):
        rows.append(row(f"fixed_p{ph}_{khz}", "fixed", "wrong" if ph else "right", khz, ph))
rows.append(row(f"flip{FLIP}_p1_2250", "tuned", "control_flip", 2250, 1, f"search {FLIP}"))
rows.append(row("forced12_p1_2250", "forced12", "wrong", 2250, 1))
c = []
for r in range(ROUNDS):
    s = number(f"spi phase hidden {r}") % 12
    c += [f"{list(CLOCKS.values())[s // 2]} {s % 2}", "search", f"pairs 200 {seed('hidden', r)}"]
rows.append(["hidden", "tuned", "hidden", "240", ";".join(c), "-"])
rows = [r for r in rows if not ONLY or r[0] in ONLY]
with open(OUT, "w") as f:
    f.write("# row\timage\trole\tseconds\tcommands\tpredicted first..last\n")
    for r in rows:
        f.write("\t".join(r) + "\n")
print(len(rows), "rows, long runs of", LONG, "pairs,", ROUNDS, "hidden rounds ->", OUT)

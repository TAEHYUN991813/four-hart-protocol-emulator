# 자기 조정 보드 시험의 목록 plan_tune.tsv 를 만드는 스크립트: 줄마다 칩 이미지, 역할, 시간 한도, G474 명령, 시뮬레이션이 예측한 창 (난수 씨는 줄 이름의 해시)
"""usage: python3 -B make_plan_tune.py [<long> [<out file> [<pairs> [<row>,...]]]]      writes plan_tune.tsv beside this file
<long>: pairs of the long runs (200000 for the board; a rehearsal in simulation takes fewer). For a short plan: another file, another number
of pairs in place of 2000, only some rows.
Columns (tab): row, image key, role, seconds, commands with ';' between them, predicted lo..hi (clocks, simulation) or -"""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LONG = int(sys.argv[1]) if len(sys.argv) > 1 else 200000
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "plan_tune.tsv")
PAIRS = int(sys.argv[3]) if len(sys.argv) > 3 else 2000
ONLY = sys.argv[4].split(",") if len(sys.argv) > 4 else []
SPEED = {1125: "speed 72 6", 2250: "speed 72 5", 3000: "speed 48 4", 4500: "speed 72 4", 5000: "speed 40 3", 5500: "speed 44 3"}
# the ends that the simulation gives with the delays fitted to the development run (read 12 ns before the rising edge, rising reply edge 92 ns)
WINDOW = {1125: "-23..16", 2250: "-12..5", 3000: "-10..2", 4500: "-7..-1", 5000: "-8..-2", 5500: "-6..-2"}


def seed(row, k):
    return int(hashlib.sha256(f"selftune {row} {k}".encode()).hexdigest()[:8], 16) or 1      # nobody picks a seed


def row(name, key, role, khz, search=None, long=False):
    c = [SPEED[khz]] + ([search] if search else []) + [f"pairs {PAIRS} {seed(name, 0)}"] + ([f"pairs {LONG} {seed(name, 1)}"] if long else [])
    return [name, key, role, "180", ";".join(c + (["record"] if search else [])), WINDOW[khz] if key == "tuned" and search == "search" else "-"]


rows = []
for k in (1125, 2250, 3000):
    rows.append(row(f"tuned_{k}", "tuned", "decide_right", k, "search", True))
    rows.append(row(f"fall_{k}", "fall", {1125: "decide_right", 2250: "report", 3000: "decide_wrong"}[k], k, long=k == 1125))     # 2.25 MHz is at the limit of this program on our wires
for k in (2250, 3000):
    rows.append(row(f"forced12_{k}", "forced12", "control_wrong", k, "search"))
    rows.append(row(f"flip13_{k}", "tuned", "control_flip", k, "search 13"))
for k in (1125, 2250, 3000, 4500):
    rows.append(row(f"rise_{k}", "rise", "report", k))
for k in (3000, 4500, 5000):
    rows.append(row(f"shifter_{k}", "shifter", "report", k))
rows.append(row("fall_4500", "fall", "report", 4500))
for k in (4500, 5000, 5500):
    rows.append(row(f"tuned_{k}", "tuned", "report", k, "search"))
c = []
for i, k in enumerate((1125, 3000, 2250)):               # one load of the chip, three clocks one after the other, a new search by command each time
    c += [SPEED[k], "search", f"pairs {PAIRS} {seed('retune', i)}"]
rows.append(["retune", "tuned", "report", "180", ";".join(c), "-"])
rows = [r for r in rows if not ONLY or r[0] in ONLY]
with open(OUT, "w") as f:
    f.write("# row\timage\trole\tseconds\tcommands\tpredicted lo..hi\n")
    for r in rows:
        f.write("\t".join(r) + "\n")
print(len(rows), "rows, long runs of", LONG, "pairs, the others of", PAIRS, "->", OUT)

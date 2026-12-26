# SD 카드 보드 시험의 목록 plan_main.tsv 와 plan_dev.tsv 를 만드는 스크립트: 줄마다 G474 이미지, 칩 이미지, 역할, 시간 한도, 단계, 견줄 truth 줄 (난수 씨는 줄 이름의 해시)
"""usage: python3 -B make_plan_sdcard.py          writes plan_main.tsv and plan_dev.tsv beside this file
Columns (tab): row, image of the microcontroller, image of the chip, role, seconds, steps with ';' between them, row with the true range or -
Images of the microcontroller: truth = our program (g474/main_truth.c), 700000 1400000 2700000 = host/images/max_<n>/zephyr.bin.
The rows stand in the order of the images, so that each image is written once; our own program comes first, because the checks of the pins
and of the idle reply line need a microcontroller that drives nothing."""
import hashlib
import os

HERE = os.path.dirname(os.path.abspath(__file__))
BR = {"664": 6, "1328": 5, "2656": 4}                       # 85 MHz / 2^(BR+1), g474/main_truth.c
HOST = {"664": "700000", "1328": "1400000", "2656": "2700000"}
SHOW = ["reset", "fs mount fat /SD:", "fs ls /SD:", "fs cat /SD:/HELLO.TXT"]
TEST, ALL = "fs read_test /SD:/DATA.BIN 1", "fs read /SD:/DATA.BIN"


def seed(row):
    return int(hashlib.sha256(("sdcard " + row).encode()).hexdigest()[:8], 16) or 1        # nobody picks a seed


def truth(k):
    n = "truth_" + k
    return [n, "truth", "truth", "truth", "60", ";".join(["speed %d" % BR[k], "search", "search", "pairs 500 %d" % seed(n), "record"]), "-"]


def card(kind, k, role, steps, limit=600):
    return ["%s_%s" % (kind, k), HOST[k], {"find": "search"}.get(kind, kind), role, str(limit), ";".join(steps), "truth_" + k if kind in ("find", "forced") else "-"]


def write(name, rows):
    with open(os.path.join(HERE, name), "w") as f:
        f.write("# row\thost image\tchip image\trole\tseconds\tsteps\trow with the true range\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    print(name, len(rows), "rows, images", " ".join(sorted({r[1] for r in rows}, key=[r[1] for r in rows].index)))


find = lambda k: card("find", k, "find", SHOW + ["until:8:" + TEST, ALL])
plain = lambda k: card("plain", k, "works", SHOW + [TEST, ALL])
late = card("plain", "2656", "fails", SHOW + [TEST])
forced = card("forced", "1328", "refused", SHOW + [TEST, TEST, "fs read /SD:/DATA.BIN 16384"])
once = card("once", "1328", "once", SHOW + [ALL, TEST])
write("plan_main.tsv", [truth("664"), truth("1328"), truth("2656"), find("664"), plain("664"), find("1328"), plain("1328"), forced, once, find("2656"), late])
write("plan_dev.tsv", [truth("1328"), truth("2656"), find("1328"), once, late])
write("plan_dev2.tsv", [truth("1328"), truth("2656"), find("1328"), once, find("2656"), late])      # after the first contact: the fastest search too

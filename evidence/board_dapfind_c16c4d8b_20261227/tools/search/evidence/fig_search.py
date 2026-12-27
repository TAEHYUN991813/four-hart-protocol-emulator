#!/usr/bin/env python3
# 칩이 응답의 떨어지는 때를 한 걸음씩 옮겨 탐침이 읽는 두 순간을 찾는 그림(draw.io 원본과 PNG, 영문과 한글)을 만드는 스크립트
"""usage: python3 -B fig_search.py          writes fig/swd_search_<en|ko>.drawio and .png
Needs docfig.py, the drawing helper of the repository (heldout/invented/example/); DOCFIG_DIR names another folder that has it."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("DOCFIG_OUT", HERE + "/fig")
sys.path.insert(0, os.environ.get("DOCFIG_DIR", HERE + "/../../../../../heldout/invented/example"))
from docfig import build  # noqa: E402

READ1, READ2, X0, X1 = 390, 650, 220, 790          # the two moments at which the probe reads; the clock rises right behind them


def search(f, t):
    rows = [(168, 320, "again"), (210, 355, "again"), (252, 404, "early"), (320, 715, "again"), (362, 680, "again"), (404, 636, "late"), (472, 520, "right")]
    f.lab(10, 80, 200, 48, t["clock"])
    f.level(86, 36, [(X0, 270, 1), (270, 400, 0), (400, 530, 1), (530, 660, 0), (660, X1, 1)])
    f.blk(10, 164, 195, 126, t["first"], "yellow", 16)
    f.blk(10, 316, 195, 126, t["second"], "yellow", 16)
    f.blk(10, 464, 195, 50, t["then"], "yellow", 16)
    for y, x, end in rows:
        f.level(y, 34, [(X0, x, 1), (x, X1, 0)])
        f.blk(805, y, 185, 34, t[end], "red" if end == "again" else "green", 16)
    f.vline(READ1, 52, 514, t["read1"], w=230)
    f.vline(READ2, 52, 514, t["read2"], w=230)
    f.lab(805, 80, 185, 48, t["host"])
    f.lab(150, 524, 700, 32, t["red"])


sys.exit(build("swd_search", search, {
    "en": dict(clock="Clock from the probe\n(SWCLK)", host="What OpenOCD\ndoes then", read1="first reading: must be 1", read2="second reading: must be 0",
               first="Data from the chip\n(SWDIO): falls too early,\n20 ns later each try", second="Then it falls too late,\n20 ns earlier each try", then="From now on:\nin the middle",
               again="asks again", early="goes on: early end", late="goes on: late end", right="reads all right",
               red="Red: when ARM's code in the probe reads, measured by the probe's own timers"),
    "ko": dict(clock="탐침이 주는 클록\n(SWCLK)", host="그때 OpenOCD 의\n반응", read1="첫 번째 읽기: 1 이어야 함", read2="두 번째 읽기: 0 이어야 함",
               first="칩이 보내는 데이터\n(SWDIO): 너무 일찍\n떨어짐, 20 ns 씩 늦춤", second="다음은 너무 늦게\n떨어짐, 20 ns 씩 앞당김", then="그 뒤로는\n한가운데에서 바꿈",
               again="다시 물음", early="넘어감: 이른 끝", late="넘어감: 늦은 끝", right="모두 맞게 읽음",
               red="빨간 선: 탐침 속 ARM 코드가 읽는 때, 탐침의 타이머로 잰 값")}))

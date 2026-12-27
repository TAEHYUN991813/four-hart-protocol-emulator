#!/usr/bin/env python3
# 칩이 TDO 를 바꾸는 때를 한 걸음씩 앞당겨 OpenOCD 가 받아 주는 창의 두 끝을 찾는 그림(draw.io 원본과 PNG, 영문과 한글)을 만드는 스크립트
"""usage: python3 -B fig_jsearch.py          writes fig/jtag_search_<en|ko>.drawio and .png
Needs docfig.py, the drawing helper of the repository (heldout/invented/example/); DOCFIG_DIR names another folder that has it."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("DOCFIG_OUT", HERE + "/fig")
sys.path.insert(0, os.environ.get("DOCFIG_DIR", HERE + "/../../../../../heldout/invented/example"))
from docfig import build  # noqa: E402

READ1, READ2, X0, X1 = 380, 660, 220, 790          # the two moments at which the probe reads; the clock rises right behind them


def search(f, t):
    rows = [(168, 735, "no"), (210, 640, "late"), (252, 530, "yes"), (294, 398, "early"), (336, 340, "no"), (404, 520, "right")]
    f.lab(10, 80, 200, 48, t["clock"])
    f.level(86, 36, [(X0, 250, 1), (250, 390, 0), (390, 530, 1), (530, 670, 0), (670, X1, 1)])
    f.blk(10, 168, 195, 202, t["walk"], "yellow", 16)
    f.blk(10, 396, 195, 50, t["then"], "yellow", 16)
    for y, x, end in rows:
        f.level(y, 34, [(X0, x, 1), (x, X1, 0)])
        f.blk(805, y, 185, 34, t[end], "red" if end == "no" else "green", 16)
    f.vline(READ1, 52, 446, t["read1"], w=240)
    f.vline(READ2, 52, 446, t["read2"], w=240)
    f.lab(805, 80, 185, 48, t["host"])
    f.lab(120, 456, 760, 32, t["red"])


sys.exit(build("jtag_search", search, {
    "en": dict(clock="Clock from the probe\n(TCK)", host="What OpenOCD\ndoes then", read1="reading: must be 1", read2="next reading: must be 0",
               walk="Data from the chip\n(TDO): changes too late\nat first, 40 ns earlier\nat each new start\nof OpenOCD", then="From now on:\nin the middle",
               no="one more reset", late="goes on: late end", yes="goes on", early="goes on: early end", right="works",
               red="Red: when the probe reads. The chip does not know it. It only sees whether the extra reset comes."),
    "ko": dict(clock="탐침이 주는 클록\n(TCK)", host="그때 OpenOCD 의\n반응", read1="읽기: 1 이어야 함", read2="다음 읽기: 0 이어야 함",
               walk="칩이 보내는 데이터\n(TDO): 처음에는 너무\n늦게 바뀌고, OpenOCD 를\n다시 시작할 때마다\n40 ns 씩 앞당김", then="그 뒤로는\n한가운데에서 바꿈",
               no="리셋을 한 번 더 보냄", late="넘어감: 늦은 끝", yes="넘어감", early="넘어감: 이른 끝", right="잘 동작함",
               red="빨간 선: 탐침이 읽는 때. 칩은 이때를 모르고, 리셋이 한 번 더 오는지만 봄")}))

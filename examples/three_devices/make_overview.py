#!/usr/bin/env python3
# 칩 하나가 I2C 장치 셋이 되고 그중 둘만 바뀌는 과정을 세 장면으로 보이는 그림을 draw.io 로 그리는 스크립트
"""Draw overview and overview_narrow (.drawio and .png) of this folder: before, during and after the change.

    python3 examples/three_devices/make_overview.py      (needs drawio, xvfb-run and Pillow)

The time of the change and the temperature come from the simulated case `show`; the script stops
if a temperature read before, during or after the change was not answered with that temperature.
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
os.environ["DOCFIG_OUT"] = HERE
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HERE, "..", "..", "heldout", "invented", "example"))
import docfig  # noqa: E402

info = json.load(open(os.path.join(RES, "show.json")))
STOP, RUN = info["core_1_stops_us"], info["core_1_runs_us"]
reads = [r for r in csv.DictReader(open(os.path.join(RES, "show.tsv")), delimiter="\t") if r["transfer"] == "temperature"]
for a, b in ((0, STOP), (STOP, RUN), (RUN, 1e9)):
    part = [r for r in reads if a <= float(r["start_us"]) < b]
    assert part and all(r["result"] == "right" and r["read"] == "17 80" for r in part), part
HOT = f"{int('1780', 16) / 256:.1f} °C"
P, GAP = 232, 32                       # width of a scene, space between two scenes


def draw(f, t):
    names = ("Before", f"The change: {(RUN - STOP) / 1000:.1f} ms", "After")
    for k, name in enumerate(names):
        x = k * (P + GAP)
        f.blk(x, 0, 30, 30, str(k + 1), "yellow", 17)
        f.lab(x + 38, 0, P - 38, 30, name, 18, align="left")
        f.group(x, 42, P, 210, "The chip" if k == 0 else "The same chip", "gray", 17)
        f.blk(x + 12, 76, P - 24, 62, "Thermometer", "green", 18)
        if k == 0:
            f.blk(x + 12, 150, 100, 90, "Port\nexpander", "blue", 17)
            f.blk(x + 120, 150, 100, 90, "Memory\n(EEPROM)", "blue", 17)
        elif k == 1:
            f.blk(x + 12, 150, P - 24, 90, "a new program\nis loaded", "white", 17, dashed=True)
        else:
            f.blk(x + 12, 150, P - 24, 90, "Power supply", "orange", 18)
        if k < 2: f.arrow(x + P + 2, 195, x + P + GAP - 2, 195)
        f.arrow(x + 40, 330, x + 40, 254)
        f.lab(x + 50, 258, 130, 30, "temperature?", 16, align="left")
        f.arrow(x + 196, 254, x + 196, 330)
        f.lab(x + 90, 294, 98, 30, HOT, 17, color="#1B7F3B", align="right")
    f.blk(0, 332, 3 * P + 2 * GAP, 40, "The computer on the I2C bus gets the temperature every time", "white", 18)


def draw_narrow(f, t):                 # the same three scenes under one another, for a phone
    names = ("Before", f"The change: {(RUN - STOP) / 1000:.1f} ms", "After")
    for k, name in enumerate(names):
        y = k * 236
        f.blk(0, y, 28, 28, str(k + 1), "yellow", 17)
        f.lab(36, y, 220, 28, name, 18, align="left")
        f.group(0, y + 38, 236, 160, "The chip" if k == 0 else "The same chip", "gray", 17)
        f.blk(10, y + 72, 216, 44, "Thermometer", "green", 18)
        if k == 0:
            f.blk(10, y + 126, 104, 62, "Port\nexpander", "blue", 17)
            f.blk(122, y + 126, 104, 62, "Memory\n(EEPROM)", "blue", 17)
        elif k == 1:
            f.blk(10, y + 126, 216, 62, "a new program\nis loaded", "white", 17, dashed=True)
        else:
            f.blk(10, y + 126, 216, 62, "Power supply", "orange", 18)
        if k < 2: f.arrow(118, y + 200, 118, y + 234)
        f.lab(246, y + 44, 130, 28, "temperature?", 16)
        f.arrow(376, y + 82, 240, y + 82)
        f.arrow(240, y + 106, 376, y + 106)
        f.lab(246, y + 114, 130, 28, HOT, 17, color="#1B7F3B")


rc = docfig.build("overview", draw, {"en": {}}) or docfig.build("overview_narrow", draw_narrow, {"en": {}})
for name in ("overview", "overview_narrow"):
    for ext in (".drawio", ".png"): os.replace(os.path.join(HERE, name + "_en" + ext), os.path.join(HERE, name + ext))
sys.exit(rc)

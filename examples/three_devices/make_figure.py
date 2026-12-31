#!/usr/bin/env python3
# show 경우의 기록(전송마다 한 줄, 온도 읽기 한 번의 실제 파형)에서 README 의 그림을 draw.io 로 그리는 스크립트
"""Draw change.drawio and change.png of this folder from the simulated case `show`.

    python3 examples/three_devices/make_figure.py      (needs drawio, xvfb-run and Pillow)

Every bar of the upper part is one transfer of the I2C host at its own time and length, from
results/show.tsv. The two lines of the lower part are the wires during one of the temperature
reads, from results/show.wires.tsv. The drawing helper is the one of heldout/invented/example/.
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

rows = list(csv.DictReader(open(os.path.join(RES, "show.tsv")), delimiter="\t"))
wires = list(csv.DictReader(open(os.path.join(RES, "show.wires.tsv")), delimiter="\t"))
info = json.load(open(os.path.join(RES, "show.json")))
STOP, RUN = info["core_1_stops_us"], info["core_1_runs_us"]
LANES = [("temperature", "Thermometer 0x48"), ("expander", "Port expander 0x20"), ("EEPROM", "EEPROM 0x50"), ("power supply", "Power supply 0x40")]
W = 760                                # narrow, so that the words stay large on a small screen
X0, X1, T0, T1 = 196, W, STOP - 1640, RUN + 1900
BLUE, GREEN, BLACK = "#1F4E9E", "#1B7F3B", "#000000"


def x(us): return round(X0 + (us - T0) * (X1 - X0) / (T1 - T0), 1)


def draw(f, t):
    top, step = 100, 44
    f.blk(x(STOP), top - 8, x(RUN) - x(STOP), 4 * step + 8, "", "yellow")
    f.lab(0, 42, 186, 44, "one chip,\none I2C bus", 17)
    f.lab(X0, 42, x(STOP) - X0 - 4, 44, "before", 18)
    f.lab(x(STOP) - 10, 42, x(RUN) - x(STOP) + 20, 44, f"core 1 changes:\n{(RUN - STOP) / 1000:.1f} ms", 18)
    f.lab(x(RUN) + 4, 42, X1 - x(RUN) - 4, 44, "after", 18)
    f.blk(100, 8, 24, 18, "", "green")
    f.lab(130, 0, 290, 34, "the device gives the right answer", 17, align="left")
    f.blk(448, 8, 8, 18, "", "white")
    f.lab(462, 0, 298, 34, "nobody answers at this address", 17, align="left")
    zoom = None
    for k, (kind, name) in enumerate(LANES):
        y = top + k * step
        f.blk(0, y, 186, 36, name, "blue" if k == 0 else "white", 17)
        for r in rows:
            a, b = float(r["start_us"]), float(r["end_us"])
            if r["transfer"] != kind or a < T0 or b > T1: continue
            assert r["result"] in ("right", "no answer"), r
            f.blk(x(a), y + 4, round(x(b) - x(a), 1), 28, "", "green" if r["result"] == "right" else "white")
            if kind == "temperature" and abs(a * 1000 - 2000 - float(wires[0]["time_ns"])) < 20: zoom = (a, b, y + 32, r["read"])
    # one read, on the wires
    a, b, y0, read = zoom
    left = 76
    w0, w1 = float(wires[0]["time_ns"]), float(wires[-1]["time_ns"])
    wx = lambda ns: round(left + (ns - w0) * (W - left) / (w1 - w0), 1)
    y1 = top + 4 * step + 22
    f.poly([(x(a), y0), (x(a), y1), (left, y1), (left, y1 + 10)], BLACK, 1.5, True)
    f.poly([(x(b), y0), (x(b), y1), (W, y1), (W, y1 + 10)], BLACK, 1.5, True)
    f.lab(left, y1 + 6, W - left, 30, f"one of these reads, on the wires: {read} is {int(read.replace(' ', ''), 16) / 256:.1f} °C", 18)
    level = {n: [(float(r["time_ns"]), int(r["level"])) for r in wires if r["wire"] == n] for n in ("SCL", "SDA", "chip pulls SDA")}
    ys, yb, yd = y1 + 46, y1 + 90, y1 + 130
    for n, yy in (("SCL", ys), ("SDA", yd)):
        f.blk(0, yy - 2, 62, 34, n, "white", 17)
        ev = level[n] + [(w1, level[n][-1][1])]
        for (ta, va), (tb, vb) in zip(ev, ev[1:]):
            line = lambda v: yy + 2 if v else yy + 28
            chip = n == "SDA" and not va and next(v for t, v in reversed(level["chip pulls SDA"]) if t <= ta + 1)
            f.poly([(wx(ta), line(va)), (wx(tb), line(va))], GREEN if chip else BLUE, 3)
            if vb != va: f.poly([(wx(tb), yy + 2), (wx(tb), yy + 28)], BLUE, 2)
    clock = [t for (t, v), (_, p) in zip(level["SCL"][1:], level["SCL"]) if v and not p]
    del clock[18]                                                     # the rise before the repeated START
    for n, (text, who, ack) in enumerate((("0x48, write", "blue", "green"), ("register 0", "blue", "green"), ("0x48, read", "blue", "green"),
                                          ("0x" + read.split()[0], "green", "blue"), ("0x" + read.split()[1], "green", "blue"))):
        c = clock[9 * n:9 * n + 9]                                    # a value lasts from one fall of SCL to the next
        f.hexa(wx(c[0] - 2400), wx(c[8] - 2400), yb, 32, text, who, 17)
        f.hexa(wx(c[8] - 2400), wx(c[8] + 1600), yb, 32, "", ack, 16)
    f.blk(196, yd + 48, 24, 18, "", "blue")
    f.lab(226, yd + 40, 200, 34, "sent by the I2C host", 17, align="left")
    f.blk(470, yd + 48, 24, 18, "", "green")
    f.lab(500, yd + 40, 200, 34, "sent by the chip", 17, align="left")


rc = docfig.build("change", draw, {"en": {}})
for ext in (".drawio", ".png"): os.replace(os.path.join(HERE, "change_en" + ext), os.path.join(HERE, "change" + ext))
sys.exit(rc)

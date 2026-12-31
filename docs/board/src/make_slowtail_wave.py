#!/usr/bin/env python3
# Slowtail(inv_w2) 통신의 손대지 않은 Vivado 화면 아래에, 규격의 규칙으로 읽은 필드 두 줄을 붙여 docs/board 의 그림을 만드는 도구
# SPDX-License-Identifier: Apache-2.0
"""Build ../vivado_v4_slowtail.png from the screen vivado_v4/slowtail.png.

Usage: python3 make_slowtail_wave.py <evidence folder>/picture     (needs Pillow and the font DejaVu Sans)

Of the screen only the names and the waveform are kept; nothing in them is changed. Added: the two titles, and below the
signals the fields of the two frames, read by w2_frames.py from the same recording. vivado_v4/slowtail.json says where the
samples stand on the screen."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, sys.argv[1])
import w2_frames as W
from PIL import Image, ImageDraw, ImageFont
font = lambda n: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", n)
g = json.load(open(HERE + "/vivado_v4/slowtail.json")); src = Image.open(HERE + "/vivado_v4/slowtail.png").convert("RGB")
assert g["fitted"] > 2 and g["worst"] < 4, ("the picture does not fit the recording", g)
RED, GRAY, TOP, Y0, Y1, NAME = (210, 0, 0), "#9A9A9A", 62, 482, 610, 218      # kept of the screen: the two rows of signals, with their names
left, right = round(g["wave0"]) + 14, round(g["wave1"]) + 3
names, wave = src.crop((18, Y0, NAME, Y1)), src.crop((left, Y0, right, Y1)); n0 = names.width
im = Image.new("RGB", (n0 + wave.width, TOP + (Y1 - Y0) + 76), "white"); d = ImageDraw.Draw(im)
im.paste(names, (0, TOP)); im.paste(wave, (n0, TOP)); d.rectangle((0, TOP + Y1 - Y0, im.width, im.height), fill="black")
x = lambda sample: n0 + g["x0"] + sample * g["dx"] - left
y, h, wrote, narrow = TOP + Y1 - Y0 + 8, 56, 0, 0
for number, (wire, title, color) in enumerate((("P2N", "The microcontroller asks: Jane", "#FFFFFF"), ("N2P", "The chip answers: Street", "#FFD400")), 1):
    first = None
    for _, cells in W.frames(W.level(sys.argv[1] + "/w2_exchange.csv.gz", *W.WIRES[wire])):
        for a, b, kind, t in W.fields(cells):
            t = {"01": "kind", "81": "kind", "3.0 s": "time"}.get(t, t)      # the names of the fields say more here than their values
            xa, xb = max(x(a), n0 + 1), min(x(b), im.width - 3)
            if xb < n0 + 2 or xa > im.width - 5: continue
            first = xa if first is None else first; letter = len(t) == 1 and t.isalpha(); c = color if letter else GRAY
            s = min(7, (xb - xa) / 3); d.polygon([(xa, y + h / 2), (xa + s, y), (xb - s, y), (xb, y + h / 2), (xb - s, y + h), (xa + s, y + h)], fill="#101010", outline=c, width=3 if letter else 1)
            size = next((k for k in ((34, 30, 26) if letter else (21, 19, 17, 15, 13, 12, 11)) if d.textlength(t, font=font(k)) < xb - xa - (6 if k > 12 else 2)), 0)
            if size: d.text(((xa + xb) / 2, y + h / 2), t, font=font(size), fill=c, anchor="mm"); wrote += 1
            else: narrow += 1
    x0 = max(first, n0) if number > 1 else 0
    d.rectangle((x0, 8, x0 + 40, 48), outline=RED, width=3); d.text((x0 + 20, 28), str(number), font=font(27), fill=RED, anchor="mm")
    d.text((x0 + 54, 28), title, font=font(30), fill="black", anchor="lm")
im.save(HERE + "/../vivado_v4_slowtail.png", optimize=True)
print("vivado_v4_slowtail.png", im.size, "%d fields written, %d too narrow" % (wrote, narrow))

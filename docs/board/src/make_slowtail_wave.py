#!/usr/bin/env python3
# Slowtail(inv_w2) 통신의 손대지 않은 Vivado 화면 아래에, 규격의 규칙으로 읽은 필드 두 줄을 붙여 docs/board 의 그림을 만드는 도구
# SPDX-License-Identifier: Apache-2.0
"""Build ../vivado_v4_slowtail.png from the screen vivado_v4/slowtail.png.

Usage: python3 make_slowtail_wave.py <evidence folder>/picture     (needs Pillow and the font DejaVu Sans)

The screen is cut to its waveform window. Nothing in it is changed. The two rows below the signals are added: the fields of
the frames, read by w2_frames.py from the same recording. vivado_v4/slowtail.json says where the samples stand on the screen."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, sys.argv[1])
import w2_frames as W
from PIL import Image, ImageDraw, ImageFont
font = lambda n: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", n)
g = json.load(open(HERE + "/vivado_v4/slowtail.json")); im = Image.open(HERE + "/vivado_v4/slowtail.png").convert("RGB"); d = ImageDraw.Draw(im)
assert g["fitted"] > 2 and g["worst"] < 4, ("the picture does not fit the recording", g)
x = lambda sample: g["x0"] + sample * g["dx"]
y, h, n, left = g["line"] + 6, 32, 0, 0
for wire, name, color in (("P2N", "asked", "#C8C8C8"), ("N2P", "answered", "#FFD400")):
    d.text((g["wave0"] - 12, y + h / 2), name, font=font(23), fill=color, anchor="rm")
    for _, cells in W.frames(W.level(sys.argv[1] + "/w2_exchange.csv.gz", *W.WIRES[wire])):
        for a, b, kind, t in W.fields(cells):
            xa, xb = max(x(a), g["wave0"] + 1), min(x(b), g["wave1"] - 2)
            if xb < g["wave0"] + 2 or xa > g["wave1"] - 4: continue
            s = min(7, (xb - xa) / 3); d.polygon([(xa, y + h / 2), (xa + s, y), (xb - s, y), (xb, y + h / 2), (xb - s, y + h), (xa + s, y + h)], fill="#101010", outline=color, width=2)
            size = next((k for k in (25, 23, 21, 19, 17) if d.textlength(t, font=font(k)) < xb - xa - 6), 0)
            if size: d.text(((xa + xb) / 2, y + h / 2), t, font=font(size), fill=color, anchor="mm"); n += 1
            else: left += 1
    y += h + 4
w, H = g["size"]; bottom = next((k for k in range(int(y), H) if im.getpixel((40, k))[2] > 180 and im.getpixel((40, k))[0] < 120), H - 8) + 6      # the blue frame
im.crop((8, 238, w - 14, min(H, bottom))).save(HERE + "/../vivado_v4_slowtail.png", optimize=True)
print("vivado_v4_slowtail.png", "%d fields written, %d too narrow" % (n, left))

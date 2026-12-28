#!/usr/bin/env python3
# 이더넷 녹화의 손대지 않은 Vivado 파형 창 아래에, 녹화에서 풀어 읽은 프레임(ping, TCP)을 그 자리에 붙여 docs/board 의 그림을 만드는 도구
# SPDX-License-Identifier: Apache-2.0
"""Build ../vivado_v4_ping.png and ../vivado_v4_tcp.png from the waveform windows vivado_v4/eth_ping.png and eth_tcp.png.

Usage: python3 make_eth_wave.py <evidence folder of the run>     (needs Pillow and the font DejaVu Sans)

Nothing in the windows is changed. The two rows below the signals are added: the frames on each line, as
tools/ila_eth.py of that folder reads them from the recording (Manchester code, check sum right in each).
vivado_v4/eth_ping.json and eth_tcp.json say where the samples stand in the picture; the frames' first and last edges were fitted."""
import json, os, sys
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); font = lambda n: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", n)
SHORT = {"TCP SYN": "SYN", "TCP SYN,ACK": "SYN, ACK", "TCP ACK": "ACK"}


def main(name, folder):
    sys.path.insert(0, folder + "/tools"); from ila_eth import bits, frames
    g = json.load(open(f"{HERE}/vivado_v4/eth_{name}.json")); im = Image.open(f"{HERE}/vivado_v4/eth_{name}.png").convert("RGB"); d = ImageDraw.Draw(im)
    assert g["fitted"] >= 4 and g["worst"] < 3, ("the picture does not fit the recording", g)
    x = lambda t: g["x0"] + t * g["dx"]; y, h, said = g["line"] + 6, 32, []
    for who, bit, color in (("from PC", 7, "#C8C8C8"), ("from chip", 1, "#FFD400")):
        d.text((28, y + h / 2), who, font=font(23), fill=color, anchor="lm")
        for f in frames(bits(f"{folder}/screens/{name}.csv.xz", bit)):
            xa, xb = x(f["start"]), x(f["end"])
            if xb < g["wave0"] + 2 or xa > g["wave1"] - 4: continue
            assert f["fcs"]; t = SHORT.get(f["kind"], f["kind"]); s = 7; said.append((t, f["bytes"])); xa, xb = max(xa, g["wave0"] + 1), min(xb, g["wave1"] - 2)
            d.polygon([(xa, y + h / 2), (xa + s, y), (xb - s, y), (xb, y + h / 2), (xb - s, y + h), (xa + s, y + h)], fill="#101010", outline=color, width=2)
            size = next((k for k in (23, 21, 19, 17) if d.textlength(t, font=font(k)) < xb - xa - 10), 0)
            if size: d.text(((xa + xb) / 2, y + h / 2), t, font=font(size), fill=color, anchor="mm")
            elif xb + 6 + d.textlength(t, font=font(21)) < g["wave1"]: d.text((xb + 6, y + h / 2), t, font=font(21), fill=color, anchor="lm")
            else: d.text((xa - 6, y + h / 2), t, font=font(21), fill=color, anchor="rm")
        y += h + 4
    im.save(f"{HERE}/../vivado_v4_{name}.png", optimize=True); print(f"vivado_v4_{name}.png", im.size, *said)


if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    for q in ("ping", "tcp"): main(q, os.path.abspath(sys.argv[1]))

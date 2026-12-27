#!/usr/bin/env python3
# SWD·JTAG 녹화의 손대지 않은 Vivado 파형 창 아래에, 디버거의 요청과 칩의 답을 sigrok 이 읽은 자리에 붙여 docs/board 의 그림을 만드는 도구
# SPDX-License-Identifier: Apache-2.0
"""Build ../vivado_v4_swd.png and ../vivado_v4_jtag.png from the waveform windows vivado_v4/swd.png and vivado_v4/jtag.png.

Usage: python3 make_dap_wave.py <folder of swd.vcd and jtag.vcd>     (needs Pillow, sigrok-cli and the font DejaVu Sans)

Nothing in the windows is changed. A text that is too wide for its field stands beside it. The two rows below the signals are added, at the samples that sigrok names: what the
debugger does, and what the chip answers. SWD: sigrok calls the request IDCODE; its eight bits, the lowest first, are A5, read
here at the rising edges of SWCLK. JTAG: the clocks that sigrok calls TEST-LOGIC-RESET, and the 32 bits of TDO.
vivado_v4/swd.json and jtag.json say where the samples stand in the picture; they were fitted to the edges."""
import json, os, re, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
font = lambda n: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", n)


def levels(vcd):
    """[(time, SWCLK, SWDIO)] at every change"""
    ids, t, now, out = {}, 0, {}, []
    for l in open(vcd):
        l = l.strip()
        if l.startswith("$var"):
            ids[l.split()[3]] = l.split()[4]
        elif l.startswith("#"):
            t = int(l[1:])
        elif l and l[0] in "01" and l[1:] in ids:
            before = dict(now); now[ids[l[1:]]] = int(l[0]); out.append((t, before, dict(now)))
    return out


def byte(vcd, a, b):
    """the bits of SWDIO just before the rising edges of SWCLK from a to b, the lowest first"""
    bits = [was["SWDIO"] for t, was, now in levels(vcd) if a <= t <= b and was.get("SWCLK") == 0 and now["SWCLK"] == 1]
    return len(bits), sum(v << k for k, v in enumerate(bits))


def sigrok(vcd, dec, ann):
    txt = subprocess.run(["sigrok-cli", "-i", vcd, "-I", "vcd", "-P", dec, "-A", ann, "--protocol-decoder-samplenum"], capture_output=True, text=True).stdout
    return [(int(a), int(b), t) for a, b, t in re.findall(r"^(\d+)-(\d+) [\w-]+: (.*)$", txt, re.M)]


def swd(vcd):
    got = sigrok(vcd, "swd:swclk=SWCLK:swdio=SWDIO", "swd")
    k = next(i for i, q in enumerate(got) if q[2] == "IDCODE"); ask, ack, data = got[k:k + 3]
    n, v = byte(vcd, ask[0], ask[1]); assert n == 8 and ack[2] == "OK", (n, v, ack)
    return [(ask, "%02X" % v)], [(ack, "OK"), (data, data[2][2:].upper())]


def jtag(vcd):
    dec = "jtag:tdi=TDI:tdo=TDO:tck=TCK:tms=TMS"; r = [q for q in sigrok(vcd, dec, "jtag=test-logic-reset")]; b = sigrok(vcd, dec, "jtag=bitstring-tdo")
    assert len(b) == 1 and "32 bits" in b[0][2], b
    return [((r[0][0], r[-1][1], ""), "reset")], [(b[0], re.search(r"0x([0-9a-f]+)", b[0][2]).group(1).upper())]


def main(name, vcd):
    g = json.load(open(f"{HERE}/vivado_v4/{name}.json")); im = Image.open(f"{HERE}/vivado_v4/{name}.png").convert("RGB"); d = ImageDraw.Draw(im)
    assert g["fitted"] > 2 and g["worst"] < 4, ("the picture does not fit the recording", g)
    x = lambda t: g["x0"] + t / 2 * g["dx"]          # the VCD counts 10 ns, a sample is 20 ns
    asks, answers = {"swd": swd, "jtag": jtag}[name](vcd); y, h, said = g["line"] + 6, 32, []
    for who, cells, color in (("debugger", asks, "#C8C8C8"), ("chip", answers, "#FFD400")):
        d.text((28, y + h / 2), who, font=font(23), fill=color, anchor="lm")
        for (a, b, _), t in cells:
            xa, xb = max(x(a) - 6, g["wave0"] + 1), min(x(b) + 6, g["wave1"] - 2); s = 7; said.append(t)
            d.polygon([(xa, y + h / 2), (xa + s, y), (xb - s, y), (xb, y + h / 2), (xb - s, y + h), (xa + s, y + h)], fill="#101010", outline=color, width=2)
            size = next((k for k in (23, 21, 19) if d.textlength(t, font=font(k)) < xb - xa - 8), 0)
            if size: d.text(((xa + xb) / 2, y + h / 2), t, font=font(size), fill=color, anchor="mm")
            elif xa - 6 - d.textlength(t, font=font(23)) > g["wave0"]: d.text((xa - 6, y + h / 2), t, font=font(23), fill=color, anchor="rm")
            else: d.text((xb + 6, y + h / 2), t, font=font(23), fill=color, anchor="lm")
        y += h + 4
    im.save(f"{HERE}/../vivado_v4_{name}.png", optimize=True); print(f"vivado_v4_{name}.png", im.size, *said)


if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    for q in ("swd", "jtag"): main(q, f"{sys.argv[1]}/{q}.vcd")

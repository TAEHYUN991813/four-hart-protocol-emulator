#!/usr/bin/env python3
# 제출 회로의 Vivado 화면 넷(vivado_v4/)에 이름표와 확대 상자를 붙여 docs/board 의 그림 둘을 만드는 도구
"""Build ../vivado_v4_device.png and ../vivado_v4_launcher.png from the Vivado screens in vivado_v4/.

Usage: python3 make_vivado_v4.py        (needs Pillow and the font Liberation Sans)

The screens are pasted unchanged. Only the white name tags, the red boxes, the titles
and the two time marks are added.
"""
import os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
BLACK, WHITE, RED = (0, 0, 0), (255, 255, 255), (214, 0, 0)


def font(size):
    return ImageFont.truetype(FONT, size)


def screen(name):
    return Image.open(os.path.join(HERE, "vivado_v4", name + ".png")).convert("RGB")


def device():
    im = screen("device").crop((0, 0, 1360, 1022))
    d = ImageDraw.Draw(im)

    def tag(x, y, lines, color=BLACK, line=None):
        widths = [d.textlength(t, font=font(23)) for t in lines]
        w, h = max(widths) + 22, 28 * len(lines) + 12
        if line:                                    # from the tag to the block that it names
            d.line(line, fill=WHITE, width=7)
            d.line(line, fill=color, width=4)
        d.rectangle([x, y, x + w, y + h], fill="white", outline=color, width=3)
        for i, t in enumerate(lines):
            d.text((x + (w - widths[i]) / 2, y + 7 + 28 * i), t, font=font(23), fill=color)

    tag(450, 160, ["Protocol Block", "of core 1"])
    tag(452, 394, ["Launcher"], RED, [(570, 414), (616, 415)])
    tag(478, 540, ["Core 1"])
    tag(1000, 186, ["Protocol Block", "of core 0"])
    tag(733, 500, ["Core 0"])
    tag(1000, 620, ["Memories"], BLACK, [(1065, 622), (1010, 545)])
    tag(1132, 592, ["Vivado's logic", "analyzer"])
    tag(884, 940, ["50 MHz: met, 4.0 ns to spare"])
    return im


def launcher():
    whole, one, two = screen("spi_whole"), screen("spi_1"), screen("spi_2")
    im = Image.new("RGB", (1360, 814), "white")
    im.paste(whole.crop((0, 0, 1360, 514)), (0, 0))
    d = ImageDraw.Draw(im)

    def number(x, y, t):
        d.rectangle([x, y, x + 30, y + 30], fill="white", outline=RED, width=3)
        d.text((x + 15, y + 15), t, font=font(22), fill=RED, anchor="mm")

    def px(sample):                                 # the ruler of the whole screen: 500 at x 348, 2,500 at x 1,210
        return 348 + (sample - 500) * 0.431

    for lo, hi, t in ((1112, 1186, "1"), (2243, 2317, "2")):
        d.rectangle([px(lo), 284, px(hi), 422], outline=RED, width=4)
        number(px((lo + hi) / 2) - 15, 424, t)

    def panel(src, fall, change, x0, t, title, gap):  # fall, change: x of the two edges on the enlarged screen
        width, y0 = 672, 570
        im.paste(src.crop((9, 186, 145, 420)), (x0, y0))
        im.paste(src.crop((fall - 100, 186, fall - 100 + width - 136, 420)), (x0 + 136, y0))
        d.rectangle([x0 - 2, y0 - 2, x0 + width + 1, y0 + 236], outline=RED, width=3)
        number(x0, y0 - 42, t)
        d.text((x0 + 40, y0 - 27), title, font=font(23), fill=BLACK, anchor="lm")
        a, b, y = x0 + 236, x0 + 236 + change - fall, y0 + 166
        d.line([(a, y0 + 143), (a, y0 + 230)], fill="white", width=2)
        d.line([(b, y0 + 143), (b, y0 + 192)], fill="white", width=2)
        d.text((b + 12, y), gap, font=font(24), fill="white", anchor="lm")
        if b - a > 40:
            d.line([(a + 3, y), (b - 3, y)], fill="white", width=3)
            d.polygon([(a + 2, y), (a + 13, y - 6), (a + 13, y + 6)], fill="white")
            d.polygon([(b - 2, y), (b - 13, y - 6), (b - 13, y + 6)], fill="white")

    panel(one, 436, 505, 4, "1", "At first, the program reacts to the clock", "100 ns")
    panel(two, 414, 428, 684, "2", "After 35 clocks, the launcher predicts it", "20 ns")
    return im


if __name__ == "__main__":
    for name, make in (("vivado_v4_device", device), ("vivado_v4_launcher", launcher)):
        make().save(os.path.join(HERE, "..", name + ".png"), optimize=True)
        print(name)

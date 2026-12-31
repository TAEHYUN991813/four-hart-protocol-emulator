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
    """The two enlarged screens side by side: the names, the ruler, the clock and the chip's data; the rows of CS and MOSI are left out."""
    one, two = screen("spi_1"), screen("spi_2")
    im = Image.new("RGB", (1360, 470), "white")
    d = ImageDraw.Draw(im)
    rows, wave, k = ((214, 246), (287, 331), (375, 420)), 330, 1.42      # rows of the screen: header and ruler, SCK, MISO

    def panel(src, fall, change, x0, t, title, gap):  # fall, change: x of the two edges on the enlarged screen
        h = sum(b - a for a, b in rows)
        p, y = Image.new("RGB", (136 + wave, h)), 0
        for a, b in rows:
            p.paste(src.crop((9, a, 145, b)), (0, y))
            p.paste(src.crop((fall - 100, a, fall - 100 + wave, b)), (136, y))
            y += b - a
        p = p.resize((round(p.width * k), round(p.height * k)), Image.Resampling.LANCZOS)
        y0 = 62
        d.rectangle([x0, y0, x0 + p.width + 5, y0 + p.height + 97], fill="black", outline=RED, width=3)
        im.paste(p, (x0 + 3, y0 + 3))
        d.rectangle([x0 + 1, 8, x0 + 41, 48], outline=RED, width=3)
        d.text((x0 + 21, 28), t, font=font(27), fill=RED, anchor="mm")
        d.text((x0 + 54, 28), title, font=font(26), fill=BLACK, anchor="lm")
        a, b = x0 + 3 + round(236 * k), x0 + 3 + round((236 + change - fall) * k)
        top, y = y0 + p.height - 4, y0 + p.height + 26
        d.line([(a, top), (a, y + 14)], fill="white", width=3)
        d.line([(b, top), (b, y + 14)], fill="white", width=3)
        d.text((a, y + 44), gap, font=font(30), fill="white", anchor="lm")
        if b - a > 40:
            d.line([(a + 3, y), (b - 3, y)], fill="white", width=3)
            d.polygon([(a + 2, y), (a + 15, y - 8), (a + 15, y + 8)], fill="white")
            d.polygon([(b - 2, y), (b - 15, y - 8), (b - 15, y + 8)], fill="white")
        else:                                        # too narrow: the two arrows point at it from outside
            for x, s in ((a - 2, -1), (b + 2, 1)):
                d.line([(x + 12 * s, y), (x + 44 * s, y)], fill="white", width=3)
                d.polygon([(x, y), (x + 13 * s, y - 8), (x + 13 * s, y + 8)], fill="white")
        return y0 + p.height + 98

    end = panel(one, 436, 505, 0, "1", "At first the program reacts", "100 ns after the clock")
    panel(two, 414, 428, 692, "2", "After 35 clocks the launcher predicts", "20 ns after the clock")
    return im.crop((0, 0, 1360, end + 4))


if __name__ == "__main__":
    for name, make in (("vivado_v4_device", device), ("vivado_v4_launcher", launcher)):
        make().save(os.path.join(HERE, "..", name + ".png"), optimize=True)
        print(name)

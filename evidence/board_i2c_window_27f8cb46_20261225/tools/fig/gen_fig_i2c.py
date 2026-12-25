# 재계수기가 쓴 표(rows.tsv)에서 "I2C 제어기가 SDA 를 읽는 순간, SCL 속도마다 칩이 찾은 답" 그림을 draw.io 원본과 PNG 로 만드는 생성기 (영문, 한글)
"""usage: gen_fig_i2c.py <rows.tsv> [name]        DOCFIG_OUT = output folder (default: this folder/out)
Left: one SCL period of the controller, 12 of 22 phases low, SDA read 4 phases before SCL falls (measured, not from its manual).
Right: each blue square stands for the 100 answers of the chip at one SCL rate (they differ by 20 ns at most, half a square), the black line is the rule
4/22 of a period + 30 ns."""
import os, sys
H = os.path.dirname(os.path.abspath(__file__)); os.environ.setdefault("DOCFIG_OUT", H + "/out")
sys.path[:0] = [H + "/../../../figs_drawio_1224", os.environ.get("DOCFIG_DIR", "")]
from docfig import build


def fig(rows):
    def draw(f, t):
        # left: SCL and SDA over a little more than one period; one phase is 16 px
        p, x, y = 16, 86, 118; low, high = 12 * p, 10 * p
        f.lab(20, 6, 420, 34, t["l"], 19)
        f.lab(4, y + 8, 60, 28, "SCL", 17); f.level(y, 44, [(x - 14, x, 1), (x, x + low, 0), (x + low, x + low + high, 1), (x + low + high, x + low + high + 40, 0)])
        f.lab(4, y + 96, 60, 28, "SDA", 17); f.hexa(x + 20, x + low + high + 20, y + 88, 44, t["bit"], "white", 16)
        r = x + low + 6 * p; f.vline(r, y - 30, y + 150, t["reads"], w=230)
        f.arrow(r, y + 176, x + low + high, y + 176, both=True); f.poly([(x + low + high, y + 44), (x + low + high, y + 188)], "#000000", 1.5, dashed=True)
        f.lab(r - 90, y + 188, 250, 54, t["how"], 16)
        # right: the chip's answers
        x0, y0, w, h = 590, 60, 380, 340; X = lambda us: round(x0 + us / 10.5 * w, 1); Y = lambda ns: round(y0 + h - ns / 2000 * h, 1)
        f.lab(x0 - 60, 6, w + 90, 34, t["r"], 19); f.poly([(x0, y0), (x0, y0 + h), (x0 + w, y0 + h)], "#000000", 2)
        for per, lo, hi in rows: assert hi - lo <= 20; f.poly([(X(per) - 4, Y((lo + hi) / 2)), (X(per) + 4, Y((lo + hi) / 2))], "#6c8ebf", 8)
        a, b = rows[0][0] - 0.35, rows[-1][0] + 0.35; f.poly([(X(a), Y(a * 4000 / 22 + 30)), (X(b), Y(b * 4000 / 22 + 30))], "#000000", 1.5)
        for v in (2, 4, 6, 8, 10): f.poly([(X(v), y0 + h), (X(v), y0 + h + 7)], "#000000", 1.5); f.lab(X(v) - 20, y0 + h + 8, 40, 24, str(v), 15)
        for v in (500, 1000, 1500, 2000): f.poly([(x0 - 7, Y(v)), (x0, Y(v))], "#000000", 1.5); f.lab(x0 - 62, Y(v) - 12, 52, 24, str(v), 15)
        f.lab(x0, y0 + h + 34, w, 28, t["x"], 17); f.lab(x0 + 12, y0 - 6, 250, 28, t["y"], 17, align="left")
        f.poly([(x0 + 196, y0 + h - 78), (x0 + 220, y0 + h - 88)], "#000000", 1.5); f.lab(x0 + 230, y0 + h - 98, 150, 28, t["line"], 15, align="left")
        f.poly([(x0 + 204, y0 + h - 37), (x0 + 212, y0 + h - 37)], "#6c8ebf", 8); f.lab(x0 + 230, y0 + h - 60, 150, 46, t["bar"], 15, align="left")
    return draw


T = {"en": {"l": "What the chip looks for", "bit": "the bit", "reads": "the controller reads here", "how": "how long before\nthe fall?", "r": "What it found, at 72 speeds",
            "x": "one SCL period (µs)", "y": "time before the fall (ns)", "line": "4/22 of a period", "bar": "100 answers\nof the chip"},
     "ko": {"l": "칩이 찾는 것", "bit": "비트", "reads": "제어기가 여기서 읽음", "how": "SCL 이 내려가기\n얼마 전인가?", "r": "속도 72가지에서 찾은 답",
            "x": "SCL 한 주기 (µs)", "y": "내려가기 전 시간 (ns)", "line": "한 주기의 4/22", "bar": "칩의 답\n100개"}}
if __name__ == "__main__":
    L = [l.rstrip("\n").split("\t") for l in open(sys.argv[1])][1:]
    rows = sorted((float(c[2]) * 0.02, -int(c[7]) * 20, -int(c[6]) * 20) for c in L); print("SCL rates", len(rows))
    sys.exit(build(sys.argv[2] if len(sys.argv) > 2 else "fig_i2c_window", fig(rows), T))

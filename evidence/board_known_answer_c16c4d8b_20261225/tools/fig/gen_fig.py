# 정답을 아는 시험의 원문에서 "호스트가 숨긴 값 대 칩의 답" 그림을 draw.io 원본과 PNG 로 만드는 생성기 (영문, 한글)
"""usage: gen_fig.py <vcp.txt.gz> [name]        DOCFIG_OUT = output folder (default: this folder/out)
Each blue bar runs from the smallest to the largest answer the chip gave for one secret value; the black line is a perfect answer.
The chip's answers are computed from its window ends with the two constants written in the file before the first hidden trial (ka_common.guess).
Trials whose envelope was a decoy are compared with the setting the host really used (USED), so every trial is in the figure."""
import collections, gzip, os, sys
H = os.path.dirname(os.path.abspath(__file__)); os.environ.setdefault("DOCFIG_OUT", H + "/out")
sys.path[:0] = [H + "/..", H + "/../../figs_drawio_1224"]
import ka_common as K
from docfig import build
NS = 1000 / 144.0


def read(path):
    """-> [((T, S) really used, (T, S) computed from the chip's window)] in ticks, hidden trials first choice, open ones when there are none"""
    L = [l.rstrip("\n") for l in gzip.open(path, "rt", errors="replace")]
    c = next((float(m.group(1)), float(m.group(2))) for l in L if (m := K.CONST.match(l)))
    ans, used, opened = {}, {}, {}
    for l in L:
        if m := K.SET.match(l): opened[int(m.group(1))] = (int(m.group(2)), int(m.group(3)))
        elif m := K.CHIP.match(l): ans[int(m.group(1))] = K.chip_answer(m)[:2]
        elif m := K.ENV.match(l): used[int(m.group(1))] = (int(m.group(3)), int(m.group(4)))
    real = used or {k: v for k, v in opened.items()}
    out = []
    for k, u in real.items():
        if k in ans and (used or k > 64): lo, hi = ans[k]; s = (hi - c[1]) / K.RHO; out.append((u, (s - (lo - c[0]) / K.RHO, s)))
    return out


def bars(rows, i):
    d = collections.defaultdict(list)
    for u, g in rows: d[u[i] * NS].append(g[i] * NS)
    return sorted((x, min(v), max(v)) for x, v in d.items())


def fig(rows):
    P = [(bars(rows, 1), 300, 1300, 200), (bars(rows, 0), 850, 1850, 200)]

    def draw(f, t):
        for (b, a0, a1, st), x0, name in zip(P, (76, 570), (t["s1"], t["s2"])):
            y0, w = 60, 400; X = lambda v: round(x0 + (v - a0) / (a1 - a0) * w, 1); Y = lambda v: round(y0 + w - (v - a0) / (a1 - a0) * w, 1)
            f.lab(x0 - 40, 6, w + 80, 34, name, 19)
            f.poly([(x0, y0), (x0, y0 + w), (x0 + w, y0 + w)], "#000000", 2)
            for x, lo, hi in b: f.poly([(X(x), Y(lo - 3)), (X(x), Y(hi + 3))], "#6c8ebf", 3)
            f.poly([(X(a0), Y(a0)), (X(a1), Y(a1))], "#000000", 1.5)
            v = a0 + (100 if a0 % 200 else 50) if a0 == 300 else 1000
            while v <= a1:
                f.poly([(X(v), y0 + w), (X(v), y0 + w + 7)], "#000000", 1.5); f.lab(X(v) - 35, y0 + w + 8, 70, 24, str(v), 15)
                f.poly([(x0 - 7, Y(v)), (x0, Y(v))], "#000000", 1.5); f.lab(x0 - 62, Y(v) - 12, 52, 24, str(v), 15); v += st
            f.lab(x0, y0 + w + 34, w, 28, t["x"], 17); f.lab(x0 + 14, y0 + 4, 230, 28, t["y"], 17, align="left")
            if x0 < 100:   # the legend once: a black line, a blue bar
                f.poly([(x0 + 190, y0 + w - 72), (x0 + 214, y0 + w - 96)], "#000000", 1.5); f.lab(x0 + 224, y0 + w - 100, 172, 30, t["line"], 15, align="left")
                f.poly([(x0 + 202, y0 + w - 48), (x0 + 202, y0 + w - 22)], "#6c8ebf", 5); f.lab(x0 + 224, y0 + w - 58, 172, 46, t["bar"], 15, align="left")
    return draw


T = {"en": {"s1": "Secret 1: when the host reads", "s2": "Secret 2: how long its bit is", "x": "the host's secret (ns)", "y": "the chip's answer (ns)",
            "line": "a perfect answer", "bar": "all answers\nto one secret"},
     "ko": {"s1": "비밀 1: 호스트가 읽는 순간", "s2": "비밀 2: 비트 하나의 길이", "x": "호스트가 숨긴 값 (ns)", "y": "칩의 답 (ns)",
            "line": "정확히 맞은 답", "bar": "숨긴 값 하나에\n대한 모든 답"}}


def how(f, t):
    """how one trial goes: the host seals its secrets first, the chip searches without them, then the seal is opened"""
    x, w, y, h = (0, 252, 504, 756), 190, 0, 84
    for i, c in enumerate(("blue", "yellow", "green", "yellow")): f.blk(x[i], y, w, h, t["b"][i], c, 17)
    for i in range(3): f.arrow(x[i] + w, y + h / 2, x[i + 1], y + h / 2)
    f.blk(x[1], y + 150, w, h, t["false"], "red", 17); f.arrow(x[1] + w / 2, y + 150, x[1] + w / 2, y + h, dashed=True)
    f.arrow(x[1] + w, y + 192, x[3] + w / 2, y + h, via=[(x[3] + w / 2, y + 192)], dashed=True); f.lab(x[2] - 20, y + 150, 300, 36, t["not"], 17)


HOW = {"en": {"b": ["Host\npicks two secrets", "Seal\ncannot change now", "Chip\nsearches, not told", "Open the seal\nmust fit the answer"],
              "false": "1 seal in 16\nholds false values", "not": "must not fit"},
       "ko": {"b": ["호스트\n비밀 값 둘을 고름", "봉인\n이제 바꿀 수 없음", "칩\n모른 채로 찾음", "봉인을 엶\n답과 맞아야 함"],
              "false": "16번에 1번은\n거짓 값을 봉인", "not": "맞지 않아야 함"}}
if __name__ == "__main__":
    if sys.argv[1] == "how": sys.exit(build("fig_known_answer_how", how, HOW))
    rows = read(sys.argv[1]); print("trials", len(rows), "settings", len({u for u, g in rows}))
    sys.exit(build(sys.argv[2] if len(sys.argv) > 2 else "fig_known_answer", fig(rows), T))

# 찾기 응답 한 번 동안의 P0~P7 실제 파형(시뮬레이션 edge 기록)을 네 묶음으로 그려 draw.io 영문판과 한글판을 만드는 스크립트
# usage: DOCFIG_OUT=<dir> gen_fig.py <edges .txt.gz of a together run> [round]
import gzip
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/figs_drawio_1224")
from docfig import build  # noqa: E402

path = sys.argv[1]
rnd = int(sys.argv[2]) if len(sys.argv) > 2 else 40
op = gzip.open if path.endswith(".gz") else open
E = [tuple(int(x) for x in l.split()) for l in op(path, "rt")]
cs = [e for e in E if e[0] == 3]
falls = [e[1] for e in cs if e[2] == 0]
rises = [e[1] for e in cs if e[2] == 1]
f0 = falls[1 + 2 * rnd]                       # fall 0 is the restart read; round k reads at fall 1 + 2k
r0 = min(r for r in rises if r > f0)
T0, T1 = f0 - 2_000_000, r0 + 1_000_000       # ps
X0, X1 = 250, 990


def xs(t):
    return round(X0 + (t - T0) * (X1 - X0) / (T1 - T0), 1)


def segs(pin):
    lv = 1
    for p, t, v in E:
        if p == pin and t <= T0:
            lv = v
    out, x = [], X0
    for p, t, v in E:
        if p == pin and T0 < t < T1 and v != lv:
            out.append((x, xs(t), lv))
            x, lv = xs(t), v
    out.append((x, X1, lv))
    return out


def counts(pins):
    return sum(1 for p, t, v in E if p in pins and T0 < t < T1)


print(f"round {rnd}: window {T0 / 1e6:.1f} .. {T1 / 1e6:.1f} us after the run command, "
      f"edges P0-P3 {counts({0, 1, 2, 3})}, P4 {counts({4})}, P5-P6 {counts({5, 6})}, P7 {counts({7})}")
US = (T1 - T0) / 1e6


def fig(f, t):
    f.lab(20, 0, 960, 34, t["title"], 20)
    y = 50
    groups = [("g0", "green", [(3, "p3"), (2, "p2"), (0, "p0"), (1, "p1")]),
              ("g1", "blue", [(4, "p4")]),
              ("g2", "blue", [(5, "p5"), (6, "p6")]),
              ("g3", "blue", [(7, "p7")])]
    for g, col, rows in groups:
        h = 36 + 44 * len(rows)
        f.group(10, y, 980, h, t[g], col)
        for k, (pin, key) in enumerate(rows):
            yy = y + 34 + 44 * k
            f.lab(16, yy, 228, 36, t[key], 16, align="left")
            f.level(yy + 2, 32, segs(pin))
        y += h + 14
    f.poly([(X0, y + 6), (X1, y + 6)], width=2)
    f.lab(X0, y + 10, 160, 26, "0 us", 16, align="left")
    f.lab(X1 - 160, y + 10, 160, 26, f"{US:.0f} us", 16, align="right")
    f.lab(X0 + 120, y + 10, X1 - X0 - 240, 26, t["axis"], 16)
    f.lab(20, y + 44, 960, 54, t["foot"], 17)


TX = {
    "en": {"title": "One hart searches for the read moment; three harts keep working",
           "g0": "Hart 0: search (SPI device)", "g1": "Hart 1: UART", "g2": "Hart 2: I2C controller", "g3": "Hart 3: DShot600",
           "p3": "P3 select (host)", "p2": "P2 clock (host)", "p0": "P0 data in (host)", "p1": "P1 reply (chip)",
           "p4": "P4 transmit", "p5": "P5 clock", "p6": "P6 data", "p7": "P7 motor signal",
           "axis": "one reply of the search, simulated",
           "foot": "Every edge on P4 to P7 comes at the same clock as without the search,\nand every reply edge on P1 as when hart 0 runs alone."},
    "ko": {"title": "하트 하나가 읽는 순간을 찾고, 나머지 세 하트는 하던 일을 계속합니다",
           "g0": "하트 0: 찾기 (SPI 장치)", "g1": "하트 1: UART", "g2": "하트 2: I2C 제어기", "g3": "하트 3: DShot600",
           "p3": "P3 선택 (호스트)", "p2": "P2 클록 (호스트)", "p0": "P0 입력 (호스트)", "p1": "P1 응답 (칩)",
           "p4": "P4 송신", "p5": "P5 클록", "p6": "P6 데이터", "p7": "P7 모터 신호",
           "axis": "찾기의 응답 한 번 (시뮬레이션)",
           "foot": "P4~P7 의 모든 edge 는 찾기가 없을 때와 같은 클록에 오고,\nP1 응답의 모든 edge 는 하트 0 혼자 돌 때와 같은 클록에 옵니다."},
}
sys.exit(build("search_beside_three", fig, TX))

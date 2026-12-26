#!/usr/bin/env python3
# 정답을 숨긴 보드 시험 두 번의 원문에서 README 의 그림(답과 오차 분포)을 다시 그리고 그 숫자를 계산하는 도구
"""Draw docs/fig/src/fig_known_answer.drawio and fig_two_sealed_runs.drawio from the logs of the two known-answer board runs.

    python3 tools/known_answer_fig.py            write the draw.io source and print the numbers
    python3 tools/known_answer_fig.py --check    print the numbers and compare with the file in the repository

Left: the moment of the read that the host really used against the chip's answer (first run).
Right: answer minus that moment, for all trials of both runs, those with a false seal too.
The second picture has the same left part. Its right part takes the answer of both runs from the
last switch, as the chip has to when nobody tells it the length of the bit.

The chip gives the first and the last switch that work, lo and hi, in its clocks of 20 ns from the
fall of the host's clock. With the two constants measured before the hidden trials (the CONST line):
    first run    read = hi - c_hi               (from the last switch)
    second run   read = length + (lo - c_lo)    (from the first switch, the length of the bit known)

The PNG is exported as docs/fig/src/README.md says. Python 3 standard library only.
"""
import collections
import gzip
import html
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT, OUT2 = ROOT + "/docs/fig/src/fig_known_answer.drawio", ROOT + "/docs/fig/src/fig_two_sealed_runs.drawio"
RUNS = ["evidence/board_known_answer_c16c4d8b_20261225", "evidence/board_known_answer_zone_c16c4d8b_20261225"]
TICK, CLOCK, BIN = 1000 / 144, 20.0, 5.0        # ns: the host's timer, the chip's clock, a bar of the histogram
CONST = re.compile(r"^# [0-9.]+ PC CONST c_lo (-?[0-9.]+) c_hi (-?[0-9.]+) ")
CHIP = re.compile(r"^KA (\d+) CHIP ([0-9a-f]{20}) ")
ENV = re.compile(r"^KA (\d+) ENV [0-9a-f]{32} USED (\d+) (\d+)$")
BLUE, GREEN, BLACK = "#6c8ebf", "#82b366", "#000000"


def trials(run):
    """-> [(length, read, read from the first switch, read from the last switch)] in ns, one per hidden trial"""
    ends, used, c_lo, c_hi = {}, {}, None, None
    with gzip.open(f"{ROOT}/{run}/run/run_main/vcp.txt.gz", "rt", errors="replace") as f:
        for line in f:
            if m := CONST.match(line):
                c_lo, c_hi = float(m[1]), float(m[2])
            elif m := CHIP.match(line):
                ends[int(m[1])] = [int.from_bytes(bytes([b]), "big", signed=True) for b in bytes.fromhex(m[2])[7:9]]
            elif m := ENV.match(line):
                used[int(m[1])] = (int(m[2]) * TICK, int(m[3]) * TICK)
    return [(t, s, t + (ends[k][0] - c_lo) * CLOCK, (ends[k][1] - c_hi) * CLOCK) for k, (t, s) in used.items()]


class Page:
    """The few draw.io cells this figure needs: a label, a line, a two-headed arrow."""

    def __init__(self, name="fig_known_answer"):
        self.name, self.cells = name, []

    def add(self, style, value, kind, geometry):
        self.cells.append(f'<mxCell id="c{len(self.cells) + 2}" value="{value}" style="{style}" {kind}="1" parent="1">{geometry}</mxCell>')

    def label(self, x, y, w, h, text, size, align="center"):
        value = "&lt;br&gt;".join(html.escape(html.escape(t)) for t in text.split("\n"))
        self.add(f"text;strokeColor=none;fillColor=none;verticalAlign=middle;whiteSpace=wrap;html=1;fontFamily=Arial;fontSize={size};fontStyle=1;fontColor={BLACK};align={align};",
                 value, "vertex", f'<mxGeometry x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" as="geometry"/>')

    def line(self, points, color=BLACK, width=1.5, arrow=False):
        (a, b), *middle, (c, d) = points
        ends = "startArrow=block;startFill=1;startSize=8;endArrow=block;endFill=1;endSize=8;" if arrow else "endArrow=none;"
        between = "".join(f'<mxPoint x="{x:g}" y="{y:g}"/>' for x, y in middle)
        self.add(f"{ends}html=1;rounded=0;edgeStyle=none;strokeColor={color};strokeWidth={width};", "", "edge",
                 f'<mxGeometry relative="1" as="geometry"><mxPoint x="{a:g}" y="{b:g}" as="sourcePoint"/><mxPoint x="{c:g}" y="{d:g}" as="targetPoint"/>'
                 + (f'<Array as="points">{between}</Array>' if between else "") + "</mxGeometry>")

    def xml(self):
        return (f'<mxfile host="known_answer_fig.py"><diagram name="{self.name}" id="{self.name}"><mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" page="1" '
                'pageWidth="1100" pageHeight="850" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>\n' + "\n".join(self.cells) + "\n</root></mxGraphModel></diagram></mxfile>\n")


def answers(page, rows, x0=76, y0=60, size=400, first=300, last=1300):
    """left: one bar per secret value, from the smallest to the largest answer"""
    def pos(v):
        return round((v - first) / (last - first) * size, 1)
    by = collections.defaultdict(list)
    for _, s, _, late in rows:
        by[s].append(late)
    page.label(x0 - 60, 6, size + 90, 34, "The secret moment of the read, and the answer", 19)
    page.line([(x0, y0), (x0, y0 + size), (x0 + size, y0 + size)], width=2)
    for s, a in sorted(by.items()):
        page.line([(x0 + pos(s), y0 + size - pos(min(a) - 3)), (x0 + pos(s), y0 + size - pos(max(a) + 3))], BLUE, 3)
    page.line([(x0, y0 + size), (x0 + size, y0)])
    for v in range(400, last, 200):
        page.line([(x0 + pos(v), y0 + size), (x0 + pos(v), y0 + size + 7)])
        page.label(x0 + pos(v) - 35, y0 + size + 8, 70, 24, str(v), 15)
        page.line([(x0 - 7, y0 + size - pos(v)), (x0, y0 + size - pos(v))])
        page.label(x0 - 62, y0 + size - pos(v) - 12, 52, 24, str(v), 15)
    page.label(x0, y0 + size + 34, size, 28, "the host's secret (ns)", 17)
    page.label(x0 + 14, y0 + 4, 230, 28, "the chip's answer (ns)", 17, "left")
    page.line([(x0 + 190, y0 + size - 60), (x0 + 214, y0 + size - 84)])
    page.label(x0 + 224, y0 + size - 88, 172, 30, "exactly right", 15, "left")
    page.line([(x0 + 202, y0 + size - 46), (x0 + 202, y0 + size - 20)], BLUE, 5)
    page.label(x0 + 224, y0 + size - 58, 196, 46, "the chip's answers to one\nsecret, lowest to highest", 15, "left")


def errors(page, err, base, name, color, x0=570, size=400, limit=50, height=124, share=True):
    """right: the share of the trials in each 5 ns of error"""
    def pos(v):
        return round(x0 + (v + limit) / (2 * limit) * size, 1)
    bars = collections.Counter(int(e // BIN) for e in err)
    page.label(x0, base - 176, size, 50, name, 16)
    for b, n in sorted(bars.items()):
        x = pos((b + 0.5) * BIN)
        page.line([(x, base), (x, round(base - max(n / max(bars.values()) * height, 1.5), 1))], color, round(850 / limit))
    page.label(x0 - 6, base - 64, 118, 46, "%.1f %% within\n20 ns" % (100 * sum(abs(e) <= 20 for e in err) / len(err)) if share else
               "%.0f ns off\non average" % (sum(map(abs, err)) / len(err)), 15)
    page.line([(x0, base), (x0 + size, base)], width=2)
    page.line([(pos(0), base), (pos(0), base - height - 4)])
    for v in (-2, -1, 0, 1, 2):
        page.line([(pos(v * limit * 0.4), base), (pos(v * limit * 0.4), base + 7)])
    return pos


def main():
    first, second = (trials(run) for run in RUNS)
    err = [late - s for _, s, _, late in first], [early - s for _, s, early, _ in second]
    for name, e in zip(("first run", "second run"), err):
        print("%s: %d trials, |answer - secret| mean %.1f ns, worst %.1f ns, within 20 ns %.1f %%" % (
            name, len(e), sum(map(abs, e)) / len(e), max(map(abs, e)), 100 * sum(abs(x) <= 20 for x in e) / len(e)))
    page = Page()
    answers(page, first)
    page.label(530, 6, 480, 34, "How far off the answers were", 19)
    pos = errors(page, err[0], 236, f"First run: {len(err[0]):,} trials", BLUE)
    errors(page, err[1], 460, f"Second run: {len(err[1]):,} trials close to the rise of\nthe host's clock, length of the bit known", GREEN)
    for v in (-40, -20, 0, 20, 40):
        page.label(pos(v) - 30, 468, 60, 24, f"{v:+d}" if v else "0", 15)
    page.label(570, 494, 400, 28, "answer minus secret (ns)", 17)
    page.line([(pos(24), 186), (pos(44), 186)], width=2.5, arrow=True)
    page.label(pos(34) - 70, 134, 140, 46, "one step\nof the chip", 15)
    two, late2 = Page("fig_two_sealed_runs"), [late - s for _, s, _, late in second]
    print("second run, from the last switch: |answer - secret| mean %.1f ns, worst %.1f ns" % (sum(map(abs, late2)) / len(late2), max(map(abs, late2))))
    answers(two, first)
    two.label(530, 6, 480, 34, "How far off the answers were", 19)
    pos = errors(two, err[0], 236, f"First run: {len(err[0]):,} trials,\nreads away from the rise of the host's clock", BLUE, limit=100, share=False)
    errors(two, late2, 460, f"Second run: {len(late2):,} trials,\nreads close to the rise of the host's clock", GREEN, limit=100, share=False)
    for v in (-80, -40, 0, 40, 80):
        two.label(pos(v) - 30, 468, 60, 24, f"{v:+d}" if v else "0", 15)
    two.label(570, 494, 400, 28, "answer minus secret (ns)", 17)
    pages = [(OUT, page), (OUT2, two)]
    if "--check" in sys.argv[1:]:
        same = all(open(o, encoding="utf8").read() == p.xml() for o, p in pages)
        print("KNOWN_ANSWER_FIG " + ("PASS: both draw.io files in docs/fig/src come from these logs" if same else "FAIL: a file in docs/fig/src is another one"))
        return not same
    for o, p in pages:
        open(o, "w", encoding="utf8").write(p.xml())
        print("wrote " + os.path.relpath(o, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())

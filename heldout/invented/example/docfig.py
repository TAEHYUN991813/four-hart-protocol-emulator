#!/usr/bin/env python3
# 저장소 문서 그림을 draw.io 원본과 PNG 로 만드는 공용 도구: 큰 글자, 검정 테두리, 파스텔 채움, 영문과 한글 두 판, 겹침과 글자 크기 검사
"""사용:
  from docfig import Fig, build
  def pins(f, t):                     # f = Fig, t = 그 언어의 글자 사전
      f.blk(20, 10, 230, 80, t["host"], "blue"); f.arrow(250, 50, 500, 50, "clock")
  build("fig02_pins", pins, {"en": {...}, "ko": {...}})      # out/<이름>_<언어>.drawio, .png 를 만들고 검사 결과를 출력
좌표는 논리 px 이고 폭은 1000 까지, 글자는 15 이상입니다(문서에서 830 px 로 줄어 보임)."""
import html, os, re, subprocess, sys
from PIL import ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.environ.get("DOCFIG_OUT", HERE + "/out")
PAL = {"white": "#ffffff", "blue": "#dae8fc", "red": "#f8cecc", "green": "#d5e8d4", "orange": "#ffe6cc", "yellow": "#fff2cc", "gray": "#f5f5f5", "REDFILL": "#FF0000"}
FONT = {"en": "Arial", "ko": "Noto Sans CJK KR"}
_F = {"en": ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 0), "ko": ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 1)}

class Fig:
    def __init__(self, lang): self.lang, self.c, self.t, self.n, self.box = lang, [], [], 1, [1e9, 1e9, -1e9, -1e9]
    def _id(self): self.n += 1; return f"c{self.n}"
    def _bb(self, *p):
        for x, y in p: b = self.box; b[0], b[1], b[2], b[3] = min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y)
    def _v(self, style, x, y, w, h, text, size, kind):
        self._bb((x, y), (x + w, y + h)); lab = "&lt;br&gt;".join(html.escape(html.escape(l)) for l in text.split("\n"))
        self.c.append(f'<mxCell id="{self._id()}" value="{lab}" style="{style}" vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
        if text: self.t.append((kind, x, y, w, h, text, size))
    def _ts(self, size, color="#000000", align="center"): return f"whiteSpace=wrap;html=1;fontFamily={FONT[self.lang]};fontSize={size};fontStyle=1;fontColor={color};align={align};"
    def blk(self, x, y, w, h, text="", color="white", size=17, dashed=False):
        """블록: 이름 한 줄 + 설명 한 줄까지. 테두리는 늘 검정."""
        self._v(f"rounded=0;fillColor={PAL[color]};strokeColor=#000000;strokeWidth=1.5;verticalAlign=middle;spacing=4;{'dashed=1;' if dashed else ''}" + self._ts(size), x, y, w, h, text, size, "blk")
    def group(self, x, y, w, h, title, color="white", size=17):
        """묶음 상자: 제목은 오른쪽 위. 안의 블록보다 먼저 부름."""
        self._v(f"rounded=0;fillColor={PAL[color]};strokeColor=#000000;strokeWidth=1.5;verticalAlign=top;spacingRight=8;spacingTop=4;" + self._ts(size, align="right"), x, y, w, h, title, size, "group")
    def lab(self, x, y, w, h, text, size=16, color="#000000", align="center"):
        """상자 없는 글자."""
        self._v("text;strokeColor=none;fillColor=none;verticalAlign=middle;" + self._ts(size, color, align), x, y, w, h, text, size, "lab")
    def hexa(self, x0, x1, y, h, text="", color="white", size=16):
        """파형의 값 구간(양 끝 기울기가 고정된 육각형). 이웃 구간은 x1 = 다음 x0."""
        self._v(f"shape=hexagon;perimeter=hexagonPerimeter2;fixedSize=1;size={min(9, (x1 - x0) / 3):g};fillColor={PAL[color]};strokeColor=#000000;strokeWidth=2;" + self._ts(size), x0, y, x1 - x0, h, text, size, "hexa")
    def poly(self, pts, color="#000000", width=2.5, dashed=False):
        self._bb(*pts); (a, b), (c, d) = pts[0], pts[-1]; mid = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in pts[1:-1])
        self.c.append(f'<mxCell id="{self._id()}" value="" style="endArrow=none;html=1;rounded=0;edgeStyle=none;strokeColor={color};strokeWidth={width};{"dashed=1;" if dashed else ""}" edge="1" parent="1"><mxGeometry relative="1" as="geometry"><mxPoint x="{a}" y="{b}" as="sourcePoint"/><mxPoint x="{c}" y="{d}" as="targetPoint"/>' + (f'<Array as="points">{mid}</Array>' if mid else "") + "</mxGeometry></mxCell>")
    def arrow(self, x0, y0, x1, y1, text="", both=False, red=False, dashed=False, via=(), size=16):
        """화살표. 대각선은 금지이므로 꺾을 때 via=[(x, y), ...] 를 줌. red 는 이 그림에서 볼 길 하나에만 씀."""
        pts = [(x0, y0), *via, (x1, y1)]; self._bb(*pts)
        for (a, b), (c, d) in zip(pts, pts[1:]): assert a == c or b == d, f"대각선 화살표: {(a, b)} -> {(c, d)}"
        col = "#FF0000" if red else "#000000"; mid = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in via); lab = html.escape(html.escape(text)).replace("\n", "&lt;br&gt;")
        self.c.append(f'<mxCell id="{self._id()}" value="{lab}" style="edgeStyle=none;rounded=0;html=1;strokeColor={col};strokeWidth={3 if red else 2.5};endArrow=block;endFill=1;endSize=8;startSize=8;{"startArrow=block;startFill=1;" if both else ""}{"dashed=1;" if dashed else ""}labelBackgroundColor=#FFFFFF;fontFamily={FONT[self.lang]};fontSize={size};fontStyle=1;fontColor={col};" edge="1" parent="1"><mxGeometry relative="1" as="geometry"><mxPoint x="{x0}" y="{y0}" as="sourcePoint"/><mxPoint x="{x1}" y="{y1}" as="targetPoint"/>' + (f'<Array as="points">{mid}</Array>' if mid else "") + "</mxGeometry></mxCell>")
        if text and not via: self.t.append(("edge", min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0), text, size))
    # ---- 파형 행 (y 는 행의 위, h 는 높이)
    def level(self, y, h, segs):
        """1 비트 신호: segs = [(x0, x1, 0|1), ...] 이어진 구간."""
        p = []
        for a, b, v in segs: yy = y + 3 if v else y + h - 3; p += [(a, yy), (b, yy)]
        self.poly(p)
    def vline(self, x, y0, y1, text="", red=True, w=260):
        """세로 표시선과 그 위의 글자(빨강은 그 그림에서 볼 시각)."""
        col = "#FF0000" if red else "#000000"; self.poly([(x, y0), (x, y1)], col, 3 if red else 2, not red)
        if text: self.lab(x - w / 2, y0 - 32, w, 30, text, 16, col)
    def xml(self, name):
        return f'<mxfile host="docfig.py"><diagram name="{name}" id="{name}"><mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" page="1" pageWidth="1100" pageHeight="850" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(self.c) + "</root></mxGraphModel></diagram></mxfile>"

def _w(lang, size, s):
    p, i = _F[lang]; return ImageFont.truetype(p, int(size * 4), index=i).getlength(s) / 4
def check(f):
    """그림을 내보내기 전에 보는 것: 폭, 가장 작은 글자, 넘치는 글자, 글자끼리 겹침, 글의 양."""
    bad, W = [], f.box[2] - f.box[0]
    if W > 1000: bad.append(f"폭 {W:.0f} > 1000")
    R = []
    for k, x, y, w, h, s, z in f.t:
        L = s.split("\n"); tw = max(_w(f.lang, z, l) for l in L); th = len(L) * z * (1.45 if f.lang == "ko" else 1.2)
        if z < 15: bad.append(f"글자 {z} < 15: {s!r}")
        if k == "edge":
            if w >= h and tw > w - 30: bad.append(f"화살표보다 긴 글자({tw:.0f} > {w - 30:.0f}): {s!r}")
            R.append((x + w / 2 - tw / 2, y + h / 2 - th / 2, tw, th, s)); continue
        lim = w - (18 if k == "hexa" else 10)
        if k != "group" and tw > lim: bad.append(f"상자보다 넓은 글자({tw:.0f} > {lim:.0f}): {s!r}")
        if k != "group" and th > h: bad.append(f"상자보다 높은 글자({th:.0f} > {h}): {s!r}")
        R.append((x + w - tw - 8 if k == "group" else x + w / 2 - tw / 2, y + 4 if k == "group" else y + h / 2 - th / 2, tw, th, s))
    for i, a in enumerate(R):
        for b in R[i + 1:]:
            if min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]) > 2 and min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]) > 3: bad.append(f"글자 겹침: {a[4]!r} / {b[4]!r}")
    n = sum(len(s.split()) for *_, s, _ in [(t[0], t[5], t[6]) for t in f.t])
    if f.lang == "en" and n > 90: bad.append(f"낱말 {n} > 90 (그림을 나누거나 글을 줄임)")
    return bad, W, f.box[3] - f.box[1], n
def build(name, fn, texts):
    os.makedirs(OUT, exist_ok=True); rc = 0
    for lang, t in texts.items():
        f = Fig(lang); fn(f, t); bad, W, H, n = check(f); d = f"{OUT}/{name}_{lang}.drawio"; open(d, "w", encoding="utf8").write(f.xml(name))
        r = subprocess.run(["xvfb-run", "-a", "drawio", "-x", "-f", "png", "-s", "2", "-b", "12", "-o", d[:-7] + ".png", d], capture_output=True, timeout=120)
        ok = os.path.exists(d[:-7] + ".png") and os.path.getmtime(d[:-7] + ".png") >= os.path.getmtime(d)
        print(f"{'OK  ' if ok and not bad else 'FAIL'} {name}_{lang} {W:.0f}x{H:.0f} 낱말 {n}" + ("" if ok else " PNG 없음") + "".join("\n     " + b for b in bad)); rc |= bool(bad) or not ok
    return rc

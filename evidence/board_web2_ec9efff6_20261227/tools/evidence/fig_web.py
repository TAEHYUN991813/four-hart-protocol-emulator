#!/usr/bin/env python3
# README 그림: 크롬 창(실행 기록의 화면)과 그 아래 브라우저에서 칩까지의 상자 한 줄(우리 것과 아닌 것 표시)을 draw.io 로 만드는 스크립트
"""usage: python3 -B fig_web.py <picture of Chrome's window, 900 x 420> <folder of the results> [<folder of docfig.py>]
Writes web_page_en.drawio, .png and the same in Korean (_ko, for the author only)."""
import base64
import os
import sys

PNG, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
TOOL = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../figs_drawio_1224")
os.environ["DOCFIG_OUT"] = OUT
sys.dont_write_bytecode = True
sys.path.insert(0, TOOL)
from docfig import build  # noqa: E402


def web(f, t):
    with open(PNG, "rb") as g:
        image = base64.b64encode(g.read()).decode()
    f._bb((45, 0), (945, 420))
    f.c.append('<mxCell id="%s" value="" style="shape=image;imageAspect=0;aspect=fixed;imageBorder=#000000;image=data:image/png,%s;" vertex="1" parent="1"><mxGeometry x="45" y="0" width="900" height="420" as="geometry"/></mxCell>' % (f._id(), image))
    x, w, gap = 0, 162, 45
    for i, (name, ours) in enumerate((("browser", 0), ("linux", 0), ("script", 1), ("usb", 0), ("chip", 1))):
        f.blk(x, 455, w, 74, t[name], "green" if ours else "blue")
        f.lab(x, 531, w, 28, t["ours" if ours else "not"], 17)
        if i < 4:
            f.arrow(x + w, 492, x + w + gap, 492, both=True)
        x += w + gap


sys.exit(build("web_page", web, {
    "en": {"browser": "Chrome\nthe browser", "linux": "Linux\nTCP and IP", "script": "Small script\nframes packets", "usb": "USB converter\nto a serial line", "chip": "This chip\nthe web server", "ours": "ours", "not": "not ours"},
    "ko": {"browser": "크롬\n브라우저", "linux": "리눅스\nTCP, IP", "script": "작은 스크립트\n패킷 끝을 표시", "usb": "USB 변환기\n직렬선으로", "chip": "이 칩\n웹 서버", "ours": "우리 것", "not": "우리 것이 아님"}}))

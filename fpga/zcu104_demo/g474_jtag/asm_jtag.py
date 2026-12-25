#!/usr/bin/env python3
# firmware/jtag.pe 를 바꾸지 않고 핀 define(TCK=P0, TMS=P2, TDI=P3, TDO=P1)만 덮어 보드 이미지(images_jtag.json)로 만드는 스크립트
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(T, "tools"))
from peasm import assemble
DEFINES = {"TCK": 0, "TMS": 2, "TDI": 3, "TDO": 1}   # wiring bundle B (J55-5, -8, -2, -7)
words, labels = assemble(open(os.path.join(T, "firmware", "jtag.pe"), encoding="utf8").read(), DEFINES)
json.dump({"jtag": {"words": words, "hart1": 0, "defines": DEFINES}}, open(os.path.join(HERE, "images_jtag.json"), "w"))
print(len(words), "words, defines", DEFINES)

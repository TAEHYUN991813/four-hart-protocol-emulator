#!/usr/bin/env python3
# eeprom93.pe 를 mw_seq.json 의 핀 define 으로 어셈블해 spidev_board.py 가 읽는 형식의 보드 이미지(images_mw.json)로 만드는 스크립트
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(T, "tools"))
from peasm import assemble
d = json.load(open(os.path.join(HERE, "mw_seq.json")))["device"]
words, labels = assemble(open(os.path.join(T, "firmware", d["fw"]), encoding="utf8").read(), d["defines"])
img = {"eeprom93": {"words": words, "hart1": labels.get("hart1", 0), "harts": d["harts"], "frame": d["frame"],
                    "data": d["data"], "defines": d["defines"], "fw": d["fw"]}}
json.dump(img, open(os.path.join(HERE, "images_mw.json"), "w"))
print(len(words), "words, hart1 at", labels.get("hart1"))

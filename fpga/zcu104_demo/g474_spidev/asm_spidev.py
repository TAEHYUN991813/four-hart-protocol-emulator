#!/usr/bin/env python3
# spidev_seq.json 의 장치 펌웨어(firmware/ 그대로, 핀 define 만 바꿈)를 통합 tree 어셈블러로 보드 이미지(images_spidev.json)로 만드는 스크립트
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(T, "tools"))
from peasm import assemble
seq = json.load(open(os.path.join(HERE, "spidev_seq.json")))
img = {}
for name, d in seq["devices"].items():
    words, labels = assemble(open(os.path.join(T, "firmware", d["fw"]), encoding="utf8").read(), d["defines"])
    img[name] = {"words": words, "hart1": labels.get("hart1", 0), "harts": 3 if "hart1" in labels else 1,
                 "frame": d.get("frame", []), "data": d.get("data", {}), "defines": d["defines"], "fw": d["fw"]}
json.dump(img, open(os.path.join(HERE, "images_spidev.json"), "w"))
print({k: (len(v["words"]), v["harts"]) for k, v in img.items()})

#!/usr/bin/env python3
# smbus_host.pe 와 inject_i2c.pe 를 define 없이(P0 SCL, P1 SDA) 어셈블해 보드 이미지(images_i2c.json)로 만드는 스크립트
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(T, "tools"))
from peasm import assemble
img = {}
for n in ("smbus_host", "inject_i2c"):
    words, labels = assemble(open(os.path.join(T, "firmware", n + ".pe"), encoding="utf8").read())
    img[n] = {"words": words}
json.dump(img, open(os.path.join(HERE, "images_i2c.json"), "w"))
print({k: len(v["words"]) for k, v in img.items()})

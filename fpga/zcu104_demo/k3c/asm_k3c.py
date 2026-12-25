#!/usr/bin/env python3
# K3c 칩 펌웨어 세 판(react, reactd, pel8)을 통합 tree 어셈블러로 보드 이미지(images_k3c.json)로 만드는 스크립트
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "tools"))
from peasm import assemble
img = {}
for name in ("react", "reactd", "pel8"):
    words, labels = assemble(open(os.path.join(HERE, "k3c_%s.pe" % name), encoding="utf8").read(), {})
    img[name] = {"words": words, "hart1": labels.get("hart1", 0), "harts": 1}
dst = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "images_k3c.json")
json.dump(img, open(dst, "w"), indent=0)
print({k: len(v["words"]) for k, v in img.items()}, "->", dst)

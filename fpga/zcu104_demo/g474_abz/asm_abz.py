#!/usr/bin/env python3
# firmware/abz.pe 를 바꾸지 않고 통합 tree 어셈블러로 보드 이미지(images_abz.json)로 만드는 스크립트
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(T, "tools"))
from peasm import assemble
words, labels = assemble(open(os.path.join(T, "firmware", "abz.pe"), encoding="utf8").read(), {})
json.dump({"abz": {"words": words, "hart1": labels.get("hart1", 0)}}, open(os.path.join(HERE, "images_abz.json"), "w"))
print(len(words), "words, hart1 at", labels.get("hart1", 0))

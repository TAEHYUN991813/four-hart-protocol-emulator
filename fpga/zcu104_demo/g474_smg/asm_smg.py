#!/usr/bin/env python3
# firmware/spi_master_gen.pe 를 smg_cases.json 의 핀 define 으로 어셈블해 보드 이미지(images_smg.json)로 만드는 스크립트
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(T, "tools"))
from peasm import assemble
C = json.load(open(os.path.join(HERE, "smg_cases.json")))
words, labels = assemble(open(os.path.join(T, "firmware", "spi_master_gen.pe"), encoding="utf8").read(), C["defines"])
json.dump({"spi_master_gen": {"words": words, "defines": C["defines"]}}, open(os.path.join(HERE, "images_smg.json"), "w"))
print(len(words), "words")

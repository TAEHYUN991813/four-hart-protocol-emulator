#!/usr/bin/env python3
# SMBus target 칩 프로그램(smbus_target_g474.pe)을 어셈블하고 주소·세기·레지스터 초기값을 붙여 smbt_board.py 가 읽는 images_smbt.json 으로 적는 스크립트
"""usage: python3 make_images_smbt.py <repository> <out json>
Key smbt: data memory 0x00 ADDR 0x42, 0x01 REP 0 (default 10: 26.2 ms timeout), 0x02-0x0F 0 (counters 0x08-0x0A start at 0),
0xA0-0xCF 0xEE (word registers 0xA0-0xBF, byte registers 0xC0-0xCF)."""
import json, os, sys
repo, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble
HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "chip", "smbus_target_g474.pe"), encoding="utf8") as f:
    w, l = assemble(f.read())
img = {"smbt": {"file": "smbus_target_g474.pe", "core0": {"words": w, "hart1": l.get("hart1", 0), "harts": 1,
                                                          "data": {"0": [0x42] + [0] * 15, "160": [0xEE] * 48}}}}
with open(out, "w") as f:
    json.dump(img, f)
print(len(w), "words")

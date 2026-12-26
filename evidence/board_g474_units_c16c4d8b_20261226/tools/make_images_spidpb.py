#!/usr/bin/env python3
# Protocol Block SPI 장치 칩 프로그램(su_spi_slave_g474.pe)을 어셈블하고 모드·early 를 이미지 상수로 붙여 images_spidpb.json 으로 적는 스크립트
"""usage: python3 make_images_spidpb.py <repository> <out json>   (repository: for tools/peasm.py)
Keys spidpb_m<mode> (early on) and spidpb_m<mode>_std (early off, control): data memory 0x00 CLKC = cpol << 7 | cpha << 6 |
early 0x20 | didle 0x10 (0xF0 = mode 3 early of the earlier board run), 0x03 = 18 bytes per CS frame (command, 16, CRC8)."""
import json, os, sys
repo, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble
HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "chip", "su_spi_slave_g474.pe"), encoding="utf8") as f:
    w, l = assemble(f.read())
img = {}
for m in range(4):
    for early in (1, 0):
        clkc = ((m >> 1) << 7) | ((m & 1) << 6) | (0x20 if early else 0) | 0x10
        img["spidpb_m%d%s" % (m, "" if early else "_std")] = {"file": "su_spi_slave_g474.pe", "mode": m, "early": early,
                                                               "core0": {"words": w, "hart1": l.get("hart1", 0), "harts": 1, "data": {"0": [clkc, 0, 0, 18]}}}
with open(out, "w") as f:
    json.dump(img, f)
print(len(img), "keys,", len(w), "words")

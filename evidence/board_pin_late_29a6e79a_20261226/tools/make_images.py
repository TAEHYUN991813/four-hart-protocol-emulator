#!/usr/bin/env python3
# 세 핀을 구동할 칩 이미지 셋(pin_edges.pe 의 PIN 만 다름)을 만드는 스크립트: make_images.py <저장소> > images_pin.json
import hashlib, json, os, sys
sys.path.insert(0, os.path.join(sys.argv[1], "tools"))
from peasm import assemble
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pin_edges.pe"), encoding="utf8").read()
# preset 0 with PADS bit 17: chip P0 -> J87-2, P2 -> J55-8, P3 -> J87-4 (zcu104_demo_top.v)
json.dump({n: {"PIN": p, "src_sha256": hashlib.sha256(src.encode()).hexdigest(), "words": list(assemble(src, {"PIN": p})[0])}
           for n, p in (("J87_2", 0), ("J55_8", 2), ("J87_4", 3))}, sys.stdout, indent=1)

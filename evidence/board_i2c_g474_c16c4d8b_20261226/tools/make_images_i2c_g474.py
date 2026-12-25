#!/usr/bin/env python3
# chip/i2c_target_g474.pe(판 3: SCL P0, SDA P1)를 어셈블해 보드에 싣는 이미지 둘(본 펌웨어, 발사기를 쓰지 않는 대조군)을 만드는 스크립트. usage: make_images_i2c_g474.py <저장소> <out.json>
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(sys.argv[1], "tools"))
from peasm import assemble
s = open(os.path.join(HERE, "..", "chip", "i2c_target_g474.pe"), encoding="utf8").read(); a, b = "        ldi r5, 4\n", "        ldi r5, 0xFF\n"
assert s.count(a) == 1                 # the control (as board_i2c_window make_images.py): 255 bytes of a read go out without the launcher, not 4
img = {"i2c_auto": {"words": assemble(s, {})[0]}, "i2c_ordinary": {"words": assemble(s.replace(a, b), {})[0]}}
json.dump(img, open(sys.argv[2], "w")); print({k: len(v["words"]) for k, v in img.items()})

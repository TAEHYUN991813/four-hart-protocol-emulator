#!/usr/bin/env python3
# PlayStation 패드 칩 프로그램(저장소 2a8d8f9a 의 psx_pad.pe 에서 핀만 바꾼 사본과 그 결함 사본)을 어셈블해 images_psx.json 으로 적는 스크립트
"""usage: python3 make_images_psx.py <repository> <out json>   (repository of commit 2a8d8f9a; firmware/psx_pad.pe, whose SHA-256 is
checked and which must differ from the copy only in the pin lines)
Keys (core 0, hart 0 only, CTRL 1; data memory set by board/psx_board.py):
  psx          fpga/zcu104_demo/g474_units/chip/psx_pad_g474.pe: /SEL = P2, CLK = P3, CMD = P0, DAT = P1, /ACK = P4; no gpi
  psx_bug_msb  fpga/zcu104_demo/g474_units/chip/psx_pad_g474_bug_msb.pe: answer bits MSB first"""
import hashlib, json, os, sys
repo, out = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
CHIP = os.path.join(HERE, "fpga", "zcu104_demo", "g474_units", "chip")
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble

orig = open(os.path.join(repo, "firmware", "psx_pad.pe"), "rb").read()
if hashlib.sha256(orig).hexdigest() != "055c51a3e44d848b203f9261703d9cc01725a47f6a1394634de2941b84219088":
    sys.exit("firmware/psx_pad.pe is not the file of commit 2a8d8f9a")
a = orig.decode("utf8").split("\n")[1:]
b = open(os.path.join(CHIP, "psx_pad_g474.pe"), encoding="utf8").read().split("\n")[1:]
pins_o = ["        .equ SEL, 0", "        .equ CLK, 1", "        .equ CMD, 2", "        .equ DAT, 3"]
pins_c = ["        .equ SEL, 2", "        .equ CLK, 3", "        .equ CMD, 0", "        .equ DAT, 1"]
if [x for x in a if x not in pins_o] != [x for x in b if x not in pins_c and not x.startswith("; Board pins (G474 kit)")]:
    sys.exit("psx_pad_g474.pe differs from firmware/psx_pad.pe in more than the pin lines")
img = {}
for key, name in (("psx", "psx_pad_g474.pe"), ("psx_bug_msb", "psx_pad_g474_bug_msb.pe")):
    w, lab = assemble(open(os.path.join(CHIP, name), encoding="utf8").read())
    img[key] = {"core0": {"words": w, "hart1": lab.get("hart1", 0), "harts": 1}}
with open(out, "w") as f:
    json.dump(img, f)
print(" ".join("%s:%d" % (k, len(v["core0"]["words"])) for k, v in img.items()))

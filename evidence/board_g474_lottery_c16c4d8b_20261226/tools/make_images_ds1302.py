#!/usr/bin/env python3
# DS1302 칩 프로그램(저장소 2a8d8f9a 의 ds1302.pe 에서 핀만 바꾼 사본과 그 결함 사본)을 어셈블해 images_ds1302.json 으로 적는 스크립트
"""usage: python3 make_images_ds1302.py <repository> <out json>   (repository of commit 2a8d8f9a; tools/peasm.py, and firmware/ds1302.pe
whose SHA-256 is checked and which must differ from the copy only in the pin lines)
Keys (core 0, harts 0 and 1, CTRL 3, start of hart 1 = label hart1, no data memory settings):
  ds1302         fpga/zcu104_demo/g474_units/chip/ds1302_g474.pe: CE = P2 (S2), SCLK = P3 (S3), I/O = P0 (S0); no gpi
  ds1302_bug_wp  fpga/zcu104_demo/g474_units/chip/ds1302_g474_bug_wp.pe: writes taken while write protect is on"""
import hashlib, json, os, sys
repo, out = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
CHIP = os.path.join(HERE, "fpga", "zcu104_demo", "g474_units", "chip")
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble

orig = open(os.path.join(repo, "firmware", "ds1302.pe"), "rb").read()
if hashlib.sha256(orig).hexdigest() != "46ca9868f781b9c3ab7a54c685367d21da46da729d9c4c48df4d24628aa2cb26":
    sys.exit("firmware/ds1302.pe is not the file of commit 2a8d8f9a")
copy = open(os.path.join(CHIP, "ds1302_g474.pe"), encoding="utf8").read()
a, b = orig.decode("utf8").split("\n"), copy.split("\n")
pins = {".equ CE, 2", ".equ SCLK, 3", ".equ IO, 0"}
rest = [x for x in b[1:] if x not in pins and not x.startswith("; Board pins (G474 kit)")]
if rest != [x for x in a[1:] if x not in (".equ CE, 0", ".equ SCLK, 1", ".equ IO, 2")]:
    sys.exit("ds1302_g474.pe differs from firmware/ds1302.pe in more than the pin lines")
img = {}
for key, name in (("ds1302", "ds1302_g474.pe"), ("ds1302_bug_wp", "ds1302_g474_bug_wp.pe")):
    w, lab = assemble(open(os.path.join(CHIP, name), encoding="utf8").read())
    img[key] = {"core0": {"words": w, "hart1": lab["hart1"], "harts": 3}}
with open(out, "w") as f:
    json.dump(img, f)
print(" ".join("%s:%d hart1 %d" % (k, len(v["core0"]["words"]), v["core0"]["hart1"]) for k, v in img.items()))

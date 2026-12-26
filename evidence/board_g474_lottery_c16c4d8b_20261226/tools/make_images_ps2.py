#!/usr/bin/env python3
# PS/2 키보드 칩 프로그램(저장소 2a8d8f9a 의 ps2_device.pe 그대로와 결함 사본 둘)을 어셈블해 images_ps2.json 으로 적는 스크립트
"""usage: python3 make_images_ps2.py <repository> <out json>   (repository of commit 2a8d8f9a; the SHA-256 of ps2_device.pe is checked)
Keys (core 0, hart 0 only, CTRL 1, no data memory settings):
  ps2            firmware/ps2_device.pe unchanged: CLK = P0 (S0), DAT = P1 (S1), both open drain; no gpi
  ps2_bug_par    fpga/zcu104_demo/g474_units/chip/ps2_device_bug_par.pe: even parity on the bytes it sends
  ps2_bug_noack  fpga/zcu104_demo/g474_units/chip/ps2_device_bug_noack.pe: no acknowledge after a byte from the host"""
import hashlib, json, os, sys
repo, out = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
CHIP = os.path.join(HERE, "fpga", "zcu104_demo", "g474_units", "chip")
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble

img = {}
for key, path, sha in (("ps2", os.path.join(repo, "firmware", "ps2_device.pe"), "ddfb2ca40ace92642457ac43655ead7c1fae7fdde17d05bff3245bbb6581562e"),
                       ("ps2_bug_par", os.path.join(CHIP, "ps2_device_bug_par.pe"), None),
                       ("ps2_bug_noack", os.path.join(CHIP, "ps2_device_bug_noack.pe"), None)):
    raw = open(path, "rb").read()
    if sha and hashlib.sha256(raw).hexdigest() != sha:
        sys.exit("%s is not the file of commit 2a8d8f9a" % path)
    w, lab = assemble(raw.decode("utf8"))
    img[key] = {"core0": {"words": w, "hart1": lab.get("hart1", 0), "harts": 1}}
with open(out, "w") as f:
    json.dump(img, f)
print(" ".join("%s:%d" % (k, len(v["core0"]["words"])) for k, v in img.items()))

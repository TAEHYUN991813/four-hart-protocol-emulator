#!/usr/bin/env python3
# HDQ device 칩 프로그램(저장소 2a8d8f9a 의 hdq_device.pe 그대로와 결함 사본)을 어셈블해 images_hdq.json 으로 적는 스크립트(레지스터는 보드 스크립트가 시드에서 만듦)
"""usage: python3 make_images_hdq.py <repository> <out json>   (repository of commit 2a8d8f9a; the SHA-256 of hdq_device.pe is checked)
Keys (core 0, hart 0 only, CTRL 1):
  hdq          firmware/hdq_device.pe unchanged: HDQ = P0 (S0), open drain; no gpi
  hdq_bug_one  fpga/zcu104_demo/g474_units/chip/hdq_device_bug_one.pe: a 1 of the answer is 75 us low"""
import hashlib, json, os, sys
repo, out = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
CHIP = os.path.join(HERE, "fpga", "zcu104_demo", "g474_units", "chip")
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble

img = {}
for key, path, sha in (("hdq", os.path.join(repo, "firmware", "hdq_device.pe"), "440a984a1b62045a40cf3d4afa08170bca73940a5a232b38b7596fa628b5c153"),
                       ("hdq_bug_one", os.path.join(CHIP, "hdq_device_bug_one.pe"), None)):
    raw = open(path, "rb").read()
    if sha and hashlib.sha256(raw).hexdigest() != sha:
        sys.exit("%s is not the file of commit 2a8d8f9a" % path)
    w, lab = assemble(raw.decode("utf8"))
    img[key] = {"core0": {"words": w, "hart1": lab.get("hart1", 0), "harts": 1}}
with open(out, "w") as f:
    json.dump(img, f)
print(" ".join("%s:%d" % (k, len(v["core0"]["words"])) for k, v in img.items()))

#!/usr/bin/env python3
# SeaTalk 1 칩 프로그램(저장소 2a8d8f9a 의 seatalk1.pe 그대로와 저장소의 결함 대조군 둘)을 어셈블해 images_stk.json 으로 적는 스크립트
"""usage: python3 make_images_stk.py <repository> <out json>   (repository of commit 2a8d8f9a; the SHA-256 of each file is checked)
Keys (core 0, hart 0 only, CTRL 1, no data memory settings):
  stk             firmware/seatalk1.pe unchanged: LINE = P0 (S0), open drain; no gpi
  stk_bug_cmdbit  test/fw_controls/seatalk1_cmdbit_all.pe of the repository: the command bit on every character it sends
  stk_bug_msb     test/fw_controls/seatalk1_msb_first.pe of the repository: the data bits it receives taken MSB first"""
import hashlib, json, os, sys
repo, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble

img = {}
for key, rel, sha in (("stk", "firmware/seatalk1.pe", "c456a0883a271e98befe127b84d0d30ce081e711933d650fd8b5af2e1c1816aa"),
                      ("stk_bug_cmdbit", "test/fw_controls/seatalk1_cmdbit_all.pe", "43717e38e67ad73eaf3c1033095e04e897de373a5da90e00249de43925e6cc5b"),
                      ("stk_bug_msb", "test/fw_controls/seatalk1_msb_first.pe", "b0946992752b3a44171ccc9d3fa9477ceef744b5f21f1019a5ec531ccd5270b9")):
    raw = open(os.path.join(repo, rel), "rb").read()
    if hashlib.sha256(raw).hexdigest() != sha:
        sys.exit("%s is not the file of commit 2a8d8f9a" % rel)
    w, lab = assemble(raw.decode("utf8"))
    img[key] = {"core0": {"words": w, "hart1": lab.get("hart1", 0), "harts": 1}}
with open(out, "w") as f:
    json.dump(img, f)
print(" ".join("%s:%d" % (k, len(v["core0"]["words"])) for k, v in img.items()))

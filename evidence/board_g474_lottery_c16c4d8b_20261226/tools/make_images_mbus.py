#!/usr/bin/env python3
# M-Bus slave 칩 프로그램(저장소 2a8d8f9a 의 mbus.pe 그대로와 결함 사본 둘)을 어셈블해 images_mbus.json 으로 적는 스크립트(data memory 는 보드 스크립트가 시드에서 만듦)
"""usage: python3 make_images_mbus.py <repository> <out json>   (repository: firmware/mbus.pe and tools/peasm.py of commit
2a8d8f9a; the SHA-256 of mbus.pe is checked)
Keys (core 0, hart 0 only, CTRL 1):
  mbus              mbus.pe unchanged: TX P0 (S0), RX P1 (S1), 9600 bit/s 8E1 (MB_PRE 0); no gpi
  mbus_bug_lfield   fpga/zcu104_demo/g474_units/chip/mbus_bug_lfield.pe: the L field of RSP_UD is MB_N + 2
  mbus_bug_rxpar    fpga/zcu104_demo/g474_units/chip/mbus_bug_rxpar.pe: the parity bit of a received character is not checked"""
import hashlib, json, os, sys
repo, out = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
CHIP = os.path.join(HERE, "fpga", "zcu104_demo", "g474_units", "chip")
SHA = "f39878daf37f0654bf07979fc221aaaeb5406f3faf4af61f4453a520f4dc0238"
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble


def asm(path, sha=None):
    with open(path, "rb") as f:
        raw = f.read()
    if sha and hashlib.sha256(raw).hexdigest() != sha:
        sys.exit("%s is not the file of commit 2a8d8f9a" % path)
    return assemble(raw.decode("utf8"))


img = {}
for key, path, sha in (("mbus", os.path.join(repo, "firmware", "mbus.pe"), SHA),
                       ("mbus_bug_lfield", os.path.join(CHIP, "mbus_bug_lfield.pe"), None),
                       ("mbus_bug_rxpar", os.path.join(CHIP, "mbus_bug_rxpar.pe"), None)):
    w, lab = asm(path, sha)
    img[key] = {"core0": {"words": w, "hart1": lab.get("hart1", 0), "harts": 1}}
with open(out, "w") as f:
    json.dump(img, f)
print(" ".join("%s:%d" % (k, len(v["core0"]["words"])) for k, v in img.items()))

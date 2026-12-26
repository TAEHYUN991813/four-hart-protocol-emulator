#!/usr/bin/env python3
# Modbus RTU slave 칩 프로그램(저장소 409b71f6 의 modbus.pe 그대로, 115200 속도 사본, parity 결함 사본)을 어셈블해 레지스터 초기값·계수기 0 과 함께 images_modbus.json 으로 적는 스크립트
"""usage: python3 make_images_modbus.py <repository> <out json>   (repository: firmware/modbus.pe and tools/peasm.py of
commit 409b71f6; the SHA-256 of modbus.pe is checked)
Keys (core 0, hart 0 only, CTRL 1):
  modbus           modbus.pe unchanged: slave address 1 (MADDR 0 -> ADDR), 19200 bit/s 8E1, TX P0, RX P1 (DE P2 is not wired)
  modbus_115k      chip/modbus_115k.pe: the 8 timing constants for 115200 bit/s (docs/modbus.md, Timing), nothing else
  modbus_bug_par   chip/modbus_bug_par.pe: planted bug, odd parity sent (txchar starts its count of ones at 1)
Data memory: 0x00..0x05 (MADDR and the counters) 0; holding register k = (k, 0x5A ^ k) at 0xA0 + 2k (pc/modbus_pc.py
PRESET)."""
import hashlib, json, os, sys
repo, out = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
SHA = "c23abb759309d2251a2552729d957a00c1bfecab47eca7b5a8d7c49f1d217486"
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble


def asm(path, sha=None):
    with open(path, "rb") as f:
        raw = f.read()
    if sha and hashlib.sha256(raw).hexdigest() != sha:
        sys.exit("%s is not the file of commit 409b71f6" % path)
    return assemble(raw.decode("utf8"))


PRESET = [x for k in range(48) for x in (k, 0x5A ^ k)]
DATA = {"0": [0] * 6, "160": PRESET}
img = {}
for key, path, sha, brr in (("modbus", os.path.join(repo, "firmware", "modbus.pe"), SHA, 7500),
                            ("modbus_115k", os.path.join(HERE, "chip", "modbus_115k.pe"), None, 1250),
                            ("modbus_bug_par", os.path.join(HERE, "chip", "modbus_bug_par.pe"), None, 7500)):
    w, lab = asm(path, sha)
    img[key] = {"core0": {"words": w, "hart1": lab.get("hart1", 0), "harts": 1, "data": DATA}, "brr": brr}
with open(out, "w") as f:
    json.dump(img, f)
print(" ".join("%s:%d" % (k, len(v["core0"]["words"])) for k, v in img.items()))

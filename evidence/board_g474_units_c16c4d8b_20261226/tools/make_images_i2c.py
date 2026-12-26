#!/usr/bin/env python3
# I2C 제어기·SMBus 호스트 칩 프로그램(결함 사본 포함)을 어셈블해 보드 스크립트 i2c_board.py 가 읽는 images_i2c.json 으로 적는 스크립트
"""usage: python3 make_images_i2c.py <repository> <out json>
Keys (all on core 0, hart 0 only; the G474 I2C2 target has own address 0x42):
  i2c_h30       chip/i2c_master.pe as in the repository (HALF 30 ticks = 1.2 us half period, about 417 kHz)
  i2c_h125      the same file assembled with HALF = 125 (5 us, 100 kHz): peasm's defines override the .equ, the file is unchanged
  i2c_bug_nack  chip/i2c_master_bug_nack.pe (planted bug: NACK after every byte read), HALF 30
  smb           chip/smbus_host.pe as in the repository (defaults: T_LOW 120, T_HIGH 122 ticks, 100 kHz)
  smb_bug_poly  chip/smbus_host_bug_poly.pe (planted bug: PEC polynomial 0x05)"""
import json, os, sys
repo, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble
HERE = os.path.dirname(os.path.abspath(__file__))
img = {}
for key, name, proto, defines in (("i2c_h30", "i2c_master.pe", "i2c", None), ("i2c_h125", "i2c_master.pe", "i2c", {"HALF": 125}),
                                  ("i2c_bug_nack", "i2c_master_bug_nack.pe", "i2c", None), ("smb", "smbus_host.pe", "smb", None),
                                  ("smb_bug_poly", "smbus_host_bug_poly.pe", "smb", None)):
    with open(os.path.join(HERE, "chip", name), encoding="utf8") as f:
        w, l = assemble(f.read(), defines)
    img[key] = {"proto": proto, "addr": 0x42, "file": name, "defines": defines or {},
                "core0": {"words": w, "hart1": l.get("hart1", 0), "harts": 1}}
with open(out, "w") as f:
    json.dump(img, f)
print(" ".join("%s:%d" % (k, len(v["core0"]["words"])) for k, v in img.items()))

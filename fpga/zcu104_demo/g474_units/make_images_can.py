#!/usr/bin/env python3
# can_gen.pe(코어 0)와 relay2.pe(코어 1)를 어셈블해 보드에 싣는 CAN 이미지 셋(본 펌웨어, 먼저 시작한 상대와 중재하는 사본, CRC 를 틀리게 보내는 심은 결함)을 만드는 스크립트
# usage: make_images_can.py <repository> <out json>
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(sys.argv[1], "tools"))
from peasm import assemble


def core(path, label, harts):
    """One core's program: the start label of its second hart and its run bits of CTRL."""
    words, labels = assemble(open(path, encoding="utf8").read())
    return {"words": words, "hart1": labels[label], "harts": harts}


relay = core(os.path.join(HERE, "chip", "relay2.pe"), "hart3", 0x18)
good = os.path.join(sys.argv[1], "firmware", "can_gen.pe")
join, bug = [os.path.join(HERE, "chip", "can_gen_%s.pe" % k) for k in ("join", "bug_crc")]
img = {"can": {"core0": core(good, "hart1", 0x03), "core1": relay},
       "can_join": {"core0": core(join, "hart1", 0x03), "core1": relay},
       "can_bug_crc": {"core0": core(bug, "hart1", 0x03), "core1": relay}}
diff = [i for i, (a, b) in enumerate(zip(img["can"]["core0"]["words"], img["can_bug_crc"]["core0"]["words"])) if a != b]
assert len(diff) == 1 and len(img["can"]["core0"]["words"]) == len(img["can_bug_crc"]["core0"]["words"])
json.dump(img, open(sys.argv[2], "w"))
for k, v in img.items():
    print(k, " ".join("%s: %d words, hart1 %d, harts 0x%02X" % (c, len(p["words"]), p["hart1"], p["harts"]) for c, p in v.items()))
print("the planted bug changes word %d: %04X -> %04X" % (diff[0], img["can"]["core0"]["words"][diff[0]], img["can_bug_crc"]["core0"]["words"][diff[0]]))

#!/usr/bin/env python3
# 묶음 4e 칩 이미지(45aba6af(RXN) 판, 11-27 지휘 결정 (가)): 10a3853f 트리의 firmware/usb_fs.pe(FINE_PRE 포함)를 고치지 않고 어셈블해 images_b4e.json(word, 원문 sha256)으로 쓰는 스크립트
import hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
WT = sys.argv[1] if len(sys.argv) > 1 else "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/board_45aba6af"
sys.path.insert(0, os.path.join(WT, "tools"))
from peasm import assemble  # noqa: E402
text = open(os.path.join(WT, "firmware", "usb_fs.pe"), encoding="utf8").read()
words, labels = assemble(text)
json.dump({"usb_fs": {"words": words, "src": "firmware/usb_fs.pe", "src_sha256": hashlib.sha256(text.encode()).hexdigest()}},
          open(os.path.join(HERE, "images_b4e.json"), "w"))
print("usb_fs", len(words), "words")

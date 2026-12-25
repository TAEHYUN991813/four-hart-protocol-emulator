#!/usr/bin/env python3
# firmware/usb_fs.pe(첫 줄들이 fine edge 를 켜는 판)를 어셈블해 보드 이미지(images_usbfs.json)로 만드는 스크립트
import hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(T, "tools"))
from peasm import assemble
src = open(os.path.join(T, "firmware", "usb_fs.pe"), encoding="utf8").read()
assert "dlyr.cal r0" in src and "fq_off:" in src, "usb_fs.pe without the fine-edge lines"
words, labels = assemble(src)
json.dump({"usb_fs": {"words": words, "src_sha256": hashlib.sha256(src.encode()).hexdigest()}},
          open(os.path.join(HERE, "images_usbfs.json"), "w"))
print(len(words), "words")

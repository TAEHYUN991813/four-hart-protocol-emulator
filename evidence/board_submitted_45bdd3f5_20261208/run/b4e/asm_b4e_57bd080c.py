#!/usr/bin/env python3
# 6.1 USB 묶음의 칩 이미지: board_57bd080c 트리의 usb_fs_pb.pe(Protocol Block)를 고치지 않고 어셈블해 이 폴더의 images_b4e.json 에 쓰는 스크립트(4e 에서 옛 pe_usb_fs 와 usb_fs.pe 는 빠짐)
import hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
WT = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/board_57bd080c"
sys.path.insert(0, os.path.join(WT, "tools"))
from peasm import assemble  # noqa: E402
from line_presets import commands  # noqa: E402
src = "firmware/usb_fs_pb.pe"
text = open(os.path.join(WT, src), encoding="utf8").read()
words, _ = assemble(text)
out = {"usb_fs_pb": {"words": words, "src": src, "src_sha256": hashlib.sha256(text.encode()).hexdigest(),
                     "host": [list(c) for c in commands("usb_fs")]}}
print("usb_fs_pb", len(words), "words", out["usb_fs_pb"]["src_sha256"][:16], "host", out["usb_fs_pb"]["host"])
json.dump(out, open(os.path.join(HERE, "images_b4e.json"), "w"))

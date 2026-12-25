#!/usr/bin/env python3
# b8d62230 보드 USB 묶음의 칩 이미지: board_b8d62230 트리의 usb_fs.pe(옛 pe_usb_fs)와 usb_fs_pb.pe(Protocol Block)를 고치지 않고 어셈블해 images_b4e.json 에 두 판을 쓰는 스크립트
import hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
WT = sys.argv[1] if len(sys.argv) > 1 else "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/board_b8d62230"
sys.path.insert(0, os.path.join(WT, "tools"))
from peasm import assemble  # noqa: E402
out = {}
for key, src in (("usb_fs", "firmware/usb_fs.pe"), ("usb_fs_pb", "firmware/usb_fs_pb.pe")):
    text = open(os.path.join(WT, src), encoding="utf8").read()
    words, _ = assemble(text)
    out[key] = {"words": words, "src": src, "src_sha256": hashlib.sha256(text.encode()).hexdigest()}
    print(key, len(words), "words", out[key]["src_sha256"][:16])
sys.path.insert(0, os.path.join(WT, "tools"))
from line_presets import commands  # noqa: E402
out["usb_fs_pb"]["host"] = [list(c) for c in commands("usb_fs")]
print("usb_fs_pb host commands", out["usb_fs_pb"]["host"])
json.dump(out, open(os.path.join(HERE, "images_b4e.json"), "w"))

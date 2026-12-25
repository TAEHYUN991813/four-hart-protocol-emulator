#!/usr/bin/env python3
# USB 재열거 시험에 쓰는 칩 이미지 둘(바꾸지 않은 usb_fs_pb.pe, 시작할 때 두 선을 내리는 usb_fs_pb_reenum.pe)을 v4 저장소의 어셈블러로 만들어 JSON 으로 내는 스크립트
"""usage: make_images.py <repository> > images_usbre.json"""
import hashlib, json, os, subprocess, sys
sys.dont_write_bytecode = True
repo = os.path.abspath(sys.argv[1])
sys.path.insert(0, repo + "/tools")
from peasm import assemble          # noqa: E402
from line_presets import commands   # noqa: E402
out = {}
for n in ("usb_fs_pb", "usb_fs_pb_reenum"):
    src = open("%s/firmware/%s.pe" % (repo, n), encoding="utf8").read()
    out[n] = {"src": "firmware/%s.pe" % n, "src_sha256": hashlib.sha256(src.encode()).hexdigest(),
              "words": list(assemble(src, {})[0]), "host": [list(c) for c in commands("usb_fs")]}
json.dump(out, sys.stdout)
print()

#!/usr/bin/env python3
# KD240 USB 시험의 칩 이미지 넷(12-25 make_images.py 의 셋에 두 선을 0 으로 잡는 se0_hold.pe 를 더함)을 v4 저장소의 어셈블러로 만들어 JSON 으로 내는 스크립트
"""usage: make_images_kd.py <repository> > images_usbkd.json"""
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
for n in ("dm_loop", "se0_hold"):
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), n + ".pe"), encoding="utf8").read()
    out[n] = {"src": n + ".pe", "src_sha256": hashlib.sha256(src.encode()).hexdigest(),
              "words": list(assemble(src, {})[0]), "host": [list(c) for c in commands("usb_fs")]}
json.dump(out, sys.stdout)
print()

#!/usr/bin/env python3
# F446 JTAG/SWD 시험용 칩 이미지(jtag.pe 와 swd_host_gen.pe, 핀 define 은 펌웨어 기본값 = preset 6)를 17af48b9 트리 어셈블러로 images_f446.json 에 쓰는 스크립트
# usage: asm_f446.py [<17af48b9 worktree>]
# jtag.pe .equ TCK 0, TMS 1, TDI 2, TDO 3 and swd_host_gen.pe .equ CLK 0, IO 1 are used as written (no defines):
# preset 6 of map1c_f446 puts P0 on S3, P1 on S0, P2 on S2 and P3 on S1, which is the F446 wiring of director 11-26 16:00.
import hashlib, json, os, sys
WT = sys.argv[1] if len(sys.argv) > 1 else "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/board_17af48b9"
sys.path.insert(0, os.path.join(WT, "tools"))
from peasm import assemble  # noqa: E402
out = {}
for name in ("jtag", "swd_host_gen"):
    src = open(os.path.join(WT, "firmware", name + ".pe"), encoding="utf8").read()
    words, labels = assemble(src, {})
    out[name] = {"words": words, "hart1": 0, "harts": 1, "src_sha256": hashlib.sha256(src.encode()).hexdigest()}
    print(name, len(words), "words")
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "images_f446.json"), "w"))

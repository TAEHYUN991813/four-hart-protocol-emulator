#!/usr/bin/env python3
# ISO 7816-3 T=0 카드 칩 프로그램(iso7816_card.pe 와 결함 사본)을 어셈블해 보드 스크립트 card_board.py 가 읽는 images_card.json 으로 적는 스크립트
"""usage: python3 make_images_card.py <repository> <out json>
Keys (core 0, harts 0 and 1; hart 0 makes the unused clock on P2, hart 1 is the card):
  card              chip/iso7816_card.pe (repository firmware/iso7816.pe with CLK 0 -> 2, RST 1 -> 3, IO 2 -> 0)
  card_bug_parity7  chip/iso7816_card_bug_parity7.pe (planted bug: the parity of each sent character from bits 6..0 only)
Data: 0x00..0x1F cleared, MODE (0x00) = 0 card, ATRN (0x01) = 11, the ATR at 0xE0 (TS 3B, T0 95, TA1 11, TD1 80, TD2 01,
historical 'JSE01', TCK). card_board.py adds the seeded file at 0xA0."""
import json, os, sys
repo, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble
HERE = os.path.dirname(os.path.abspath(__file__))
atr = [0x3B, 0x95, 0x11, 0x80, 0x01, 0x4A, 0x53, 0x45, 0x30, 0x31]
x = 0
for v in atr[1:]:
    x ^= v
atr.append(x)
img = {}
for key, name in (("card", "iso7816_card.pe"), ("card_bug_parity7", "iso7816_card_bug_parity7.pe")):
    with open(os.path.join(HERE, "chip", name), encoding="utf8") as f:
        w, l = assemble(f.read())
    img[key] = {"file": name, "core0": {"words": w, "hart1": l["hart1"], "harts": 3,
                                        "data": {"0": [0, len(atr)] + [0] * 30, str(0xE0): atr}}}
with open(out, "w") as f:
    json.dump(img, f)
print(" ".join("%s:%d" % (k, len(v["core0"]["words"])) for k, v in img.items()), "atr", "".join("%02x" % v for v in atr))

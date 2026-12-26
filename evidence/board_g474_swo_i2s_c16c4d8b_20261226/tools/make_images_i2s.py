#!/usr/bin/env python3
# I2S target 수신기 칩 프로그램(chip/i2s_rx_g474.pe, 결함 사본 i2s_rx_g474_bug_bits.pe)을 어셈블해 data memory 설정·시드·조각 크기와 함께 images_i2s.json 으로 적는 스크립트
"""usage: python3 make_images_i2s.py <repository> <out json>   (repository: tools/peasm.py and firmware/i2s.pe of commit 409b71f6;
the SHA-256 of i2s.pe is checked, and the copy here must differ from it only in the lines README_kit_i2s.md lists)
Keys (core 0, hart 1 only: harts 2):
  i2s_rx           chip/i2s_rx_g474.pe: i2s.pe with RWS 4 -> 0 and RSD 5 -> 1 (RSCK 3 as before)
  i2s_rx_bug_bits  chip/i2s_rx_g474_bug_bits.pe: planted bug, the left word's low byte takes 7 bits
Data memory: RXW 16, RXA 0xA0, RXE 0 (ring 0xA0..0xFF, 24 frames). seed: of the G474's frames (g474_i2s_unit.c);
k: frames read per snapshot by i2s_board.py, cap: longest snapshot in ms that it uses (the board arguments k= and cap= override them)."""
import hashlib, json, os, sys
repo, out = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
SHA = "fa0e703728449005de3173237221fa5d3dba89f604064d0b33124bd04356bd43"
SEED = 0x2A5D1C37
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble

orig = open(os.path.join(repo, "firmware", "i2s.pe"), "rb").read()
if hashlib.sha256(orig).hexdigest() != SHA:
    sys.exit("firmware/i2s.pe is not the file of commit 409b71f6")
ol = orig.decode("utf8").split("\n")
copy = open(os.path.join(HERE, "chip", "i2s_rx_g474.pe"), encoding="utf8").read()
cl = copy.split("\n")
# the copy: line 1 (role), one comment line added before the pins, RWS and RSD; everything else as in i2s.pe
want = ol[1:46] + [cl[46]] + ol[46:47] + [".equ RWS, 0", ".equ RSD, 1"] + ol[49:]
if cl[1:] != want or not cl[46].startswith(";"):
    sys.exit("chip/i2s_rx_g474.pe differs from i2s.pe in more than the pins")
DATA = {"8": [16, 0xA0, 0x00]}


def core(text):
    w, lab = assemble(text)
    return {"words": w, "hart1": lab["hart1"], "harts": 2, "data": DATA}


img = {
    "i2s_rx": {"core0": core(copy), "seed": SEED, "k": 6, "cap": 3.0},
    "i2s_rx_bug_bits": {"core0": core(open(os.path.join(HERE, "chip", "i2s_rx_g474_bug_bits.pe"), encoding="utf8").read()), "seed": SEED, "k": 6, "cap": 3.0},
}
with open(out, "w") as f:
    json.dump(img, f)
print(" ".join("%s:%d words hart1 %d" % (k, len(v["core0"]["words"]), v["core0"]["hart1"]) for k, v in img.items()), "seed %08x" % SEED)

#!/usr/bin/env python3
# LIN slave 칩 프로그램(저장소 lin.pe, 9600 사본, 결함 사본)과 S1 -> S0 중계 hart, frame 표를 어셈블해 images_lin.json 으로 적는 스크립트
"""usage: python3 make_images_lin.py <repository> <out json>   (repository: firmware/lin.pe and tools/peasm.py)
Keys (core 0: hart 1 = lin.pe slave; core 1: hart 2 = chip/relay_p1p0.pe):
  lin            repository firmware/lin.pe unchanged (TXD = RXD = P0: the slave reads S0 = the wired-AND), 19200 bit/s
  lin_9600       chip/lin_9600.pe (lin.pe with the slave's 9600 bit/s constants)
  lin_bug_carry  chip/lin_bug_carry.pe (planted bug: no carry in the published checksum)
Frame table at data memory 0xA0 (lin.pe: SNUM entries of 10 bytes: {fid | 0x40 publish | 0x80 classic}, n, 8 data bytes):
  the chip publishes 0x10 (enhanced, 4), 0x3D (classic, 8), 0x20 (enhanced, 8), 0x12 (classic, 4: control, the G474 expects
  enhanced); it subscribes 0x11 (enhanced, 4), 0x3C (classic, 8), 0x21 (enhanced, 2), entries filled with 0xEE.
  Published data: xorshift32 bytes of SEED + entry index (low byte of each new x, as g474_lin_unit.c).
"frames": [fid, chip publishes, classic for the G474, n, entry index] in the order lin_pc.py sends them."""
import json, os, sys
repo, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble
HERE = os.path.dirname(os.path.abspath(__file__))
SEED = 0x1D2C3B4A
TAB, SHDR, SNUM = 0xA0, 0x0E, 0x13
TABLE = [(0x10, 1, 0, 4), (0x3D, 1, 1, 8), (0x20, 1, 0, 8), (0x11, 0, 0, 4), (0x3C, 0, 1, 8), (0x21, 0, 0, 2), (0x12, 1, 1, 4)]

def xs(seed, n):
    x, b = seed, []
    for _ in range(n):
        x ^= (x << 13) & 0xFFFFFFFF; x ^= x >> 17; x ^= (x << 5) & 0xFFFFFFFF
        b.append(x & 0xFF)
    return b

tab, frames = [], []
for k, (fid, pub, cls, n) in enumerate(TABLE):
    d = xs(SEED + k, n) if pub else [0xEE] * n
    tab += [fid | (0x40 if pub else 0) | (0x80 if cls else 0), n] + d + [0] * (8 - n)
    frames.append([fid, pub, 1 if fid in (0x3C, 0x3D) else 0, n, k])

def asm(path):
    with open(path, encoding="utf8") as f: return assemble(f.read())

rw, rl = asm(os.path.join(HERE, "chip", "relay_p1p0.pe"))
img = {}
for key, path, baud in (("lin", os.path.join(repo, "firmware", "lin.pe"), 19200), ("lin_9600", os.path.join(HERE, "chip", "lin_9600.pe"), 9600), ("lin_bug_carry", os.path.join(HERE, "chip", "lin_bug_carry.pe"), 19200)):
    w, l = asm(path)
    img[key] = {"core0": {"words": w, "hart1": l["hart1"], "harts": 2, "data": {str(TAB): tab, str(SHDR): [0, 0, 0], str(SNUM): [len(TABLE), 0, 0, 0]}},
                "core1": {"words": rw, "hart1": 0, "harts": 1}, "baud": baud, "seed": SEED, "frames": frames}
with open(out, "w") as f: json.dump(img, f)
print(" ".join("%s:%d+%d" % (k, len(v["core0"]["words"]), len(rw)) for k, v in img.items()), "seed %08x" % SEED)

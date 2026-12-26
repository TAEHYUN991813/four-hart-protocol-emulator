#!/usr/bin/env python3
# 칩이 SPI 제어기인 시험의 칩 프로그램(프로그램 제어기, 결함 사본, Protocol Block 제어기)을 어셈블해 spic_board.py 가 읽는 images_spic.json 으로 적는 스크립트
"""usage: python3 make_images_spic.py <repository> <out json>   (repository: for tools/peasm.py)
Keys:
  spic_m<mode>_h<HALF>        chip/spi_master_gen_g474.pe, data memory 0x00 MODE, 0x01/0x02 HALF, 0x03 FILL 0;
                            HALF 25 = 500 kHz, 12 = 1.04 MHz, 6 = 2.08 MHz (12.5 MHz / HALF)
  spic_order_m<mode>_h<HALF>  chip/spi_master_gen_g474_bug_order.pe (planted bug: bytes go out LSB first), same settings
  pbspic_m<mode>_d<DIVI>      chip/su_spi_master_g474.pe, 0x00 CLKC = cpol << 7 | cpha << 6 | didle 0x10, 0x01 DIVI
                            (50 = 500 kHz, 25 = 1 MHz, 12 = 2.08 MHz at 50 MHz), 0x02 SMP 1, 0x03 per transfer"""
import json, os, sys
repo, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble
HERE = os.path.dirname(os.path.abspath(__file__))


def asm(name):
    with open(os.path.join(HERE, "chip", name), encoding="utf8") as f:
        return assemble(f.read())


img = {}
for name, pre in (("spi_master_gen_g474.pe", "spic"), ("spi_master_gen_g474_bug_order.pe", "spic_order")):
    w, l = asm(name)
    for m in range(4):
        for h in (25, 12, 6):
            img["%s_m%d_h%d" % (pre, m, h)] = {"kind": "fw", "file": name, "mode": m, "half": h,
                                              "core0": {"words": w, "hart1": l.get("hart1", 0), "harts": 1, "data": {"0": [m, h >> 8, h & 0xFF, 0]}}}
w, l = asm("su_spi_master_g474.pe")
for m in range(4):
    for d in (50, 25, 12):
        clkc = ((m >> 1) << 7) | ((m & 1) << 6) | 0x10
        img["pbspic_m%d_d%d" % (m, d)] = {"kind": "pb", "file": "su_spi_master_g474.pe", "mode": m, "divi": d,
                                         "core0": {"words": w, "hart1": l.get("hart1", 0), "harts": 1, "data": {"0": [clkc, d, 1, 0]}}}
with open(out, "w") as f:
    json.dump(img, f)
print(len(img), "keys")

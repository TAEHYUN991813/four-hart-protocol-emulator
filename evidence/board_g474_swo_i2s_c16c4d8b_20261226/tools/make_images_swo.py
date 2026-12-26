#!/usr/bin/env python3
# SWO 수신 칩 프로그램(chip/swo_p3.pe: 저장소 409b71f6 swo.pe 의 핀만 P3, 결함 사본 swo_p3_bug_ss3.pe)을 어셈블해 방식·단위 데이터 메모리 설정과 함께 images_swo.json 으로 적는 스크립트
"""usage: python3 make_images_swo.py <repository> <out json>   (repository: tools/peasm.py of commit 409b71f6, e.g. ../sim2/base)
Keys (core 0, hart 1 only: run bits 2; hart 0, the transmitter of swo.pe, stays stopped):
  swo_nrz_u<U>        swo_p3.pe, NRZ, bit = U ticks of 40 ns (U 100: 250 kbit/s, 50: 500 kbit/s, 200: 125 kbit/s)
  swo_man_u<U>        swo_p3.pe, Manchester, symbol = U ticks (U 50: 250 kbit/s, 25: 500 kbit/s, 100: 125 kbit/s)
  swo_bug_nrz_u100, swo_bug_man_u50
                      chip/swo_p3_bug_ss3.pe: planted bug, a 4-byte source packet taken as 3 bytes
Data memory (docs/swo.md, Timing and Host interface): 0x00 mode (0 NRZ, 1 Manchester), 0x01 0x02 the unit in ticks, high
byte first; 0x10..0x1F cleared (the counters)."""
import json, os, sys
repo, out = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble


def asm(name):
    with open(os.path.join(HERE, "chip", name), encoding="utf8") as f:
        return assemble(f.read())


def core(a, mode, unit):
    return {"words": a[0], "hart1": a[1]["hart1"], "harts": 2, "data": {"0": [mode, unit >> 8, unit & 0xFF], "16": [0] * 16}}


ok, bug = asm("swo_p3.pe"), asm("swo_p3_bug_ss3.pe")
img = {}
for u in (100, 50, 200):
    img["swo_nrz_u%d" % u] = {"core0": core(ok, 0, u), "mode": 0, "unit": u}
for u in (50, 25, 100):
    img["swo_man_u%d" % u] = {"core0": core(ok, 1, u), "mode": 1, "unit": u}
img["swo_bug_nrz_u100"] = {"core0": core(bug, 0, 100), "mode": 0, "unit": 100}
img["swo_bug_man_u50"] = {"core0": core(bug, 1, 50), "mode": 1, "unit": 50}
with open(out, "w") as f:
    json.dump(img, f)
print(" ".join("%s:%d" % (k, len(v["core0"]["words"])) for k, v in img.items()), "hart1 at", ok[1]["hart1"])

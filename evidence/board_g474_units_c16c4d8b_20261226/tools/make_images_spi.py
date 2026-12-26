#!/usr/bin/env python3
# SPI device 칩 프로그램(spi_device_mode_g474.pe, 결함 사본)과 G474 가 읽을 레지스터 값·CRC 를 어셈블·계산해 images_spi.json 으로 적는 스크립트
"""usage: python3 make_images_spi.py <repository> <out json>   (repository: for tools/peasm.py)
Keys: spi_l0 (level 0x00 at data memory 0xFF: modes 0 and 3), spi_l4 (level 0x04: modes 1 and 2),
spi_bug_level (chip/spi_device_mode_g474_bug_level.pe with level 0x00; its planted bug runs it at 0x04 anyway).
Registers 0x00-0x1F are data memory ("data"), 0x20-0x7F the frame buffer ("frame", FRAME_W word 0 = register 0x20).
Layout, xorshift32 bytes of SEED + k (the low byte of each new x, as g474_spi_unit.c):
  R8   0x00-0x0F data (k = 0), 0x10 CRC8 of [0x00] + data   (the G474 reads 16 at 0x00 with CRC8: CRCERR must stay 0)
  R16  0x11-0x20 data (k = 1), 0x21-0x22 CRC16 of [0x00] + data, high byte first
  RBAD 0x23-0x32 data (k = 2), 0x33 CRC8 of [0x00] + data with bit 0 turned over (control: CRCERR must be 1)
  W8   0x40-0x50 0xEE: the G474 writes 16 bytes (k = 3) with CRC8, the chip stores the CRC frame at 0x50
  W16  0x58-0x69 0xEE: the G474 writes 16 bytes (k = 4) with CRC16, the CRC frames at 0x68, 0x69
  every other register 0xEE. "expect" = the 128 registers after both writes.
CRC: SPI CRC of RM0440 42.5.14 as modelled in sim/spi_dev (non-reflected, init 0, polynomial 0x07 / 0x8005), checked here
against the catalogue check values of "123456789" (CRC-8/SMBUS 0xF4, CRC-16/UMTS 0xFEE8)."""
import json, os, sys
repo, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble
HERE = os.path.dirname(os.path.abspath(__file__))
SEED = 0x5A17C0DE
R8, R16, RBAD, W8, W16 = 0x00, 0x11, 0x23, 0x40, 0x58

def xs(seed, n):
    x, b = seed, []
    for _ in range(n):
        x ^= (x << 13) & 0xFFFFFFFF; x ^= x >> 17; x ^= (x << 5) & 0xFFFFFFFF
        b.append(x & 0xFF)
    return b

def crc(data, nbits):
    poly, top, mask, c = (0x07 if nbits == 8 else 0x8005), 1 << (nbits - 1), (1 << nbits) - 1, 0
    for d in data:
        for i in range(7, -1, -1):
            fb = bool(c & top) ^ ((d >> i) & 1)
            c = (c << 1) & mask
            if fb: c ^= poly
    return [c] if nbits == 8 else [c >> 8, c & 0xFF]

assert crc(b"123456789", 8) == [0xF4] and crc(b"123456789", 16) == [0xFE, 0xE8]
regs = [0xEE] * 128
d = xs(SEED, 16); regs[R8:R8 + 17] = d + crc([0] + d, 8)
d = xs(SEED + 1, 16); regs[R16:R16 + 18] = d + crc([0] + d, 16)
d = xs(SEED + 2, 16); c = crc([0] + d, 8); regs[RBAD:RBAD + 17] = d + [c[0] ^ 1]
exp = list(regs)
d = xs(SEED + 3, 16); exp[W8:W8 + 17] = d + crc([W8] + d, 8)
d = xs(SEED + 4, 16); exp[W16:W16 + 18] = d + crc([W16] + d, 16)

def asm(name):
    with open(os.path.join(HERE, "chip", name), encoding="utf8") as f: return assemble(f.read())

img = {}
for key, name, level in (("spi_l0", "spi_device_mode_g474.pe", 0x00), ("spi_l4", "spi_device_mode_g474.pe", 0x04),
                         ("spi_bug_level", "spi_device_mode_g474_bug_level.pe", 0x00)):
    w, l = asm(name)
    img[key] = {"core0": {"words": w, "hart1": l.get("hart1", 0), "harts": 1, "data": {"0": regs[:32], "255": [level]}},
                "frame": regs[32:], "seed": SEED, "expect": exp, "watch": [0, 128]}
with open(out, "w") as f: json.dump(img, f)
print(" ".join("%s:%d" % (k, len(v["core0"]["words"])) for k, v in img.items()), "seed %08x" % SEED)

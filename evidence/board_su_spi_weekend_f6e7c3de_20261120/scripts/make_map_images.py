# 주말 시험의 지도(MAP) 이미지 su_spi_d{4,2,1}_smp{0..3} 를 이 트리의 SPI_FW 로 다시 만드는 스크립트 (보드의 images_su_spi_map.json 은 복사되지 않음)
"""Rebuild the chip images of the weekend run (su_spi_d<DIVI>_smp<SMP>) from SPI_FW of
test/test_su_chip.py, the same way as fpga/zcu104_demo/g474_spi_slave/asm_su_spi.py builds
images_su_spi.json, with DIVI 4, 2, 1 and SMP 0 to 3. usage: python3 make_map_images.py <out.json>"""
import json, os, re, sys
T = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(T, "tools"))
from peasm import assemble
src = open(os.path.join(T, "test", "test_su_chip.py"), encoding="utf8").read()
words, labels = assemble(re.search(r'SPI_FW = """(.*?)"""', src, re.S).group(1), {})
out = list(b"SU SPI 12.5 MHz from the PE chip")
img = {}
for divi in (4, 2, 1):
    for smp in range(4):
        # 0x00 CLKC 0xD0 (mode 3), 0x01 DIVI (SCK 50 MHz / (2 DIVI)), 0x02 SMP, 0x03 n; bytes sent from 0xA0
        img[f"su_spi_d{divi}_smp{smp}"] = {"words": words, "hart1": labels.get("hart1", 0), "harts": 1,
                                           "data": {"0": [0xD0, divi, smp, len(out)], "160": out}}
json.dump(img, open(sys.argv[1], "w"))
print(len(words), "words;", len(img), "images ->", sys.argv[1])

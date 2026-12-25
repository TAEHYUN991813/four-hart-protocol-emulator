# test_su_chip.py 의 SU SPI master 펌웨어(SPI_FW)를 통합 tree 어셈블러로 12.5 MHz mode 3 시연 이미지(SMP 1, 2, 3)로 만드는 스크립트
import json, os, re, sys
T = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(T, "tools"))
from peasm import assemble
src = open(os.path.join(T, "test", "test_su_chip.py"), encoding="utf8").read()
text = re.search(r'SPI_FW = """(.*?)"""', src, re.S).group(1)
words, labels = assemble(text, {})
out = list(b"SU SPI 12.5 MHz from the PE chip")          # 32 bytes, sent from 0xA0, MISO stored from 0xC0
assert len(out) == 32
img = {}
for smp in (1, 2, 3):
    # 0x00 CLKC 0xD0 (mode 3: CPOL 1, CPHA 1, clocked), 0x01 DIVI 2 (SCK 50 MHz / 4 = 12.5 MHz), 0x02 SMP, 0x03 n.
    # Mode 3, not 0: the FPGA pull-up of J55 pad 7 holds SCK high while the chip releases it
    # (during a load), and a mode 0 slave counts that rise as a bit (board run of 2026-11-20).
    img[f"su_spi_smp{smp}"] = {"words": words, "hart1": labels.get("hart1", 0), "harts": 1,
                               "data": {"0": [0xD0, 2, smp, len(out)], "160": out}}
dst = os.path.join(os.path.dirname(os.path.abspath(__file__)), "images_su_spi.json")
json.dump(img, open(dst, "w"))
print(len(words), "words;", ", ".join(img), "->", dst)

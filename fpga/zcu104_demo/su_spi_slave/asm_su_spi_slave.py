# su_spi_slave.pe 를 통합 tree 어셈블러로 칩 SPI device 시연 이미지(mode 3 early, 그리고 대조로 early 없음)로 만드는 스크립트
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(T, "tools"))
from peasm import assemble
words, labels = assemble(open(os.path.join(HERE, "su_spi_slave.pe"), encoding="utf8").read(), {})
out = list(b"SU SPI device: PE chip to G474..")          # MISO, from 0xA0; the MOSI bytes go to 0xC0
assert len(out) == 32
img = {}
# 0x00 CLKC: 0xF0 mode 3 (CPOL 1, CPHA 1), early, data idle 1; 0xD0 the same without early
# (simulation: right at 9 MHz only with early); 0x03 n = 32
for name, clkc in (("early", 0xF0), ("std", 0xD0)):
    img[f"su_spi_slave_{name}"] = {"words": words, "hart1": labels.get("hart1", 0), "harts": 1,
                                   "data": {"0": [clkc, 0, 0, len(out)], "160": out}}
dst = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "images_su_spi_slave.json")
json.dump(img, open(dst, "w"))
print(len(words), "words;", ", ".join(img), "->", dst)

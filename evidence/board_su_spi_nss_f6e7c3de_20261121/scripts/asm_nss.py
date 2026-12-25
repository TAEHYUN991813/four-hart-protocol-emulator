# 하드웨어 NSS 시험용 칩 이미지: CS(P3)를 내리는 정상 SPI_FW 와, CS 를 High 로 둔 채 같은 전송을 하는 대조 이미지를 만든다
import json, os, re, sys
T = sys.argv[1]; dst = sys.argv[2]
sys.path.insert(0, os.path.join(T, "tools"))
from peasm import assemble
src = open(os.path.join(T, "test", "test_su_chip.py"), encoding="utf8").read()
text = re.search(r'SPI_FW = """(.*?)"""', src, re.S).group(1)
assert text.count("low 3") == 1
out = list(b"SU SPI 12.5 MHz from the PE chip")
img = {}
for name, t in (("cs", text), ("nocs", text.replace("low 3", "high 3"))):
    words, labels = assemble(t, {})
    img["su_spi_smp1" + name] = {"words": words, "hart1": labels.get("hart1", 0), "harts": 1,
                                 "data": {"0": [0xD0, 2, 1, len(out)], "160": out}}
json.dump(img, open(dst, "w"))
print({k: len(v["words"]) for k, v in img.items()}, "->", dst)

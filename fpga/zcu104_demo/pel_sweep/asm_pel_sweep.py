# spi_device_pel_g474.pe 를 통합 tree 어셈블러로 보드 sweep 이미지(images_pel_sweep.json)로 만드는 스크립트
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(T, "tools"))
from peasm import assemble
words, labels = assemble(open(os.path.join(HERE, "spi_device_pel_g474.pe"), encoding="utf8").read(), {})
img = {"pel_sweep_g474": {"words": words, "hart1": labels.get("hart1", 0), "harts": 1}}
dst = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "images_pel_sweep.json")
json.dump(img, open(dst, "w"))
print(len(words), "words ->", dst)

# 자기 조정 시험의 칩 프로그램 다섯을 어셈블해 보드 스크립트가 읽는 images_tune.json 으로 묶는 스크립트
"""usage: python3 -B make_images_tune.py        writes images_tune.json beside this file and prints one line per program
PEASM=<folder of peasm.py> chooses another assembler (default: the repository's tools/)."""
import hashlib
import json
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("PEASM", "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_demo_readme_director_20261225/tools"))
from peasm import assemble  # noqa: E402

KEYS = {"tuned": "spi_device_selftune", "fall": "spi_device_plain", "rise": "spi_device_plain_rise", "shifter": "spi_device_plain_shifter",
        "forced12": "spi_device_selftune_ctl12"}
img = {}
for key, name in KEYS.items():
    text = open(os.path.join(HERE, "..", "fw", name + ".pe"), encoding="utf8").read()
    words, labels = assemble(text, {})
    img[key] = {"source": name + ".pe", "sha256": hashlib.sha256(text.encode()).hexdigest(), "words": words, "hart1": 0, "harts": 1}
    print(f"{key:9s} {name}.pe {len(words)} words, sha256 {img[key]['sha256'][:16]}")
json.dump(img, open(os.path.join(HERE, "images_tune.json"), "w"))

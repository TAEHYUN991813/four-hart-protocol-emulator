# 발사기 없는 탐색 펌웨어를 보드 이미지(images_edge_auto2.json)로 만드는 스크립트: 비트 길이는 칩이 스스로 재고(TOLD = 0), 두 하트가 같은 프로그램을 돌림
# usage: asm_edge_auto2.py [out.json]      keys: edge_auto2 (two harts), edge_auto2_1h (one hart); read by k3b_board.py as images_pel_auto2.json is
import json, os, sys
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_demo_readme_director_20261225/tools")
from peasm import assemble
img = {}
for key, harts in (("edge_auto2", 3), ("edge_auto2_1h", 1)):
    words, labels = assemble(open(os.path.join(HERE, f"spi_device_{key}.pe"), encoding="utf8").read(), {"TOLD": 0})
    img[key] = {"words": words, "hart1": labels.get("hart1", 0), "harts": harts}
dst = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "images_edge_auto2.json")
json.dump(img, open(dst, "w"))
print({k: (len(v["words"]), v["hart1"], v["harts"]) for k, v in img.items()}, "->", dst)

# 01_DESIGN_REPO 의 지정 커밋(기본 d5b7c23a)에서 eeprom24.pe, can_gen.pe 를 그 트리의 peasm 으로 어셈블하고 can_gen 의 속도별 설정(test_can_gen.settings)을 담은 보드 이미지 JSON 을 만드는 도구
"""usage: make_images_i2c_can.py <extracted tree> <out.json> <rev>"""
import json, os, sys
T, out, rev = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, os.path.join(T, "tools")); sys.path.insert(0, os.path.join(T, "test"))
from peasm import assemble
import importlib.util
spec = importlib.util.spec_from_file_location("cgmod", os.path.join(T, "test", "test_can_gen.py"))
src = open(os.path.join(T, "test", "test_can_gen.py")).read()
ns = {}
# only the pure functions are needed (settings, RATES, SJW); take them without importing cocotb
start = src.index("def settings("); end = src.index("\n\n\ndef filt_for(")
exec(src[start:end], ns)
r0 = src.index("RATES = {"); r1 = src.index("\n\n\n", r0)
exec(src[r0:r1], ns)
img = {"rev": rev}
for name in ("eeprom24", "can_gen"):
    text = open(os.path.join(T, "firmware", name + ".pe"), encoding="utf8").read()
    words, labels = assemble(text, {})
    img[name] = {"words": words, "hart1": labels.get("hart1", 0), "harts": 3 if name == "can_gen" else 1}
img["settings"] = {str(kb): ns["settings"](ns["RATES"][kb], round(ns["RATES"][kb] * 0.75), ns["SJW"][ns["RATES"][kb]]) for kb in (125, 250, 500)}
json.dump(img, open(out, "w"))
print("IMAGES %s eeprom24 %d words, can_gen %d words, settings %s" % (rev, len(img["eeprom24"]["words"]), len(img["can_gen"]["words"]), {k: len(v) for k, v in img["settings"].items()}))

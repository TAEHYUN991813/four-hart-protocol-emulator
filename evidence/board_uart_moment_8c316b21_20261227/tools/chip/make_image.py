# 칩 프로그램 uart_moment.pe 를 어셈블해 image.json(명령어, hart 1 시작 주소, 소스 해시)을 만드는 스크립트
"""python3 chip/make_image.py [--check]      --check: fail unless image.json is what the source gives now"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO", "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/c_director_20261227")
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(REPO, "tools"))
from peasm import assemble  # noqa: E402

src = open(os.path.join(HERE, "uart_moment.pe"), encoding="utf-8").read()
words, labels = assemble(src)[:2]
new = {"source": "uart_moment.pe", "sha256": hashlib.sha256(src.encode()).hexdigest(), "hart1": labels["hart1"], "words": words}
path = os.path.join(HERE, "image.json")
if "--check" in sys.argv:
    ok = os.path.exists(path) and json.load(open(path)) == new
    print("IMAGE_%s %d words %s" % ("PASS" if ok else "FAIL", len(words), new["sha256"][:16]))
    sys.exit(0 if ok else 1)
json.dump(new, open(path, "w"), separators=(",", ":"))
print("IMAGE_WRITTEN %d words, hart1 at %d, %s" % (len(words), new["hart1"], new["sha256"][:16]))

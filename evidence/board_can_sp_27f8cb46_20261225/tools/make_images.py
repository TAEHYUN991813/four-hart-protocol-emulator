# 보드에 보낼 펌웨어 이미지(can_ack_auto.pe 의 낱말과 XB 상수)를 json 으로 만드는 도구. usage: make_images.py <repository> <out.json>
import hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(sys.argv[1], "tools"))
from peasm import assemble  # noqa: E402
src = open(os.path.join(HERE, "can_ack_auto.pe"), encoding="utf8").read(); words, _ = assemble(src, {})
json.dump({"can_ack_auto": {"words": words, "sha256": hashlib.sha256(src.encode()).hexdigest()}, "xb": 5}, open(sys.argv[2], "w"))
print(len(words), "words")

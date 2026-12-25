# 5f32caa5 의 inject_can.pe 를 board_57bd080c 의 peasm 으로 조립해 inject_can_board.py 용 이미지 JSON 을 만들고 12-05 이미지와 단어를 대조하는 스크립트
# usage: python3 build_inject_image.py <worktree> <inject_can.pe> <out json> <12-05 images_inject_can.json>
import hashlib, json, sys
wt, pe, out, old = sys.argv[1:5]
sys.path.insert(0, wt + "/tools")
from peasm import assemble  # noqa: E402
src = open(pe).read()
words, _ = assemble(src)
img = {"inject_can": {"words": list(words), "hart1": 0, "source_md5": hashlib.md5(src.encode()).hexdigest()}}
json.dump(img, open(out, "w"))
o = json.load(open(old))["inject_can"]
print("inject_can words %d src %s; 12-05 image: %s" % (len(words), img["inject_can"]["source_md5"][:8],
      "SAME_WORDS_HART1" if list(o["words"]) == list(words) and o["hart1"] == 0 else "DIFFERS"))

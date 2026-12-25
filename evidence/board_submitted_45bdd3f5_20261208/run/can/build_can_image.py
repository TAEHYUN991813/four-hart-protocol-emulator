# board_57bd080c 트리의 firmware/can_gen.pe 를 조립해 can_sp.py 용 이미지 JSON 을 만들고 11-30 보드 이미지와 기계어를 대조하는 스크립트
# usage: python3 build_can_image.py <worktree> <out json> [old images_can_sof.json]
import hashlib, json, sys
wt, out = sys.argv[1:3]
sys.path.insert(0, wt + "/tools")
from peasm import assemble  # noqa: E402
src = open(wt + "/firmware/can_gen.pe").read()
words, sym = assemble(src)
img = {"can_gen": {"words": list(words), "hart1": sym["hart1"], "harts": 3,
                   "source_md5": hashlib.md5(src.encode()).hexdigest()}}
json.dump(img, open(out, "w"))
print("can_gen words %d hart1 %d src %s" % (len(words), sym["hart1"], img["can_gen"]["source_md5"][:8]))
if len(sys.argv) > 3:
    o = json.load(open(sys.argv[3]))["can_gen"]
    same = list(o["words"]) == list(words) and o["hart1"] == sym["hart1"]
    print("OLD_IMAGE", "SAME_WORDS_HART1" if same else "DIFFERS")

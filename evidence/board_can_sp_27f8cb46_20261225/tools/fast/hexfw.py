# 펌웨어 .pe 를 시험대가 읽는 hex 낱말 파일로 옮기는 도구. usage: hexfw.py <repository> <fw.pe> <out.hex>
import sys
sys.path.insert(0, sys.argv[1] + "/tools")
from peasm import assemble  # noqa: E402
w, _ = assemble(open(sys.argv[2], encoding="utf8").read(), {})
open(sys.argv[3], "w").write("\n".join("%04x" % x for x in w) + "\n"); print(len(w), "words")

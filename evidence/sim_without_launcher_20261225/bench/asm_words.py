# .pe 펌웨어를 저장소의 어셈블러로 낱말 목록(한 줄에 하나, 16진)으로 바꾸고 하트 1 의 시작 주소와 쓴 낱말 수를 찍는 도구
# usage: asm_words.py <in.pe> <out.hex> [NAME=value ...]
import os, sys
sys.dont_write_bytecode = True
sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_demo_readme_director_20261225/tools")
from peasm import assemble
words, labels = assemble(open(sys.argv[1], encoding="utf8").read(), {k: int(v, 0) for k, v in (a.split("=") for a in sys.argv[3:])})
open(sys.argv[2], "w").write("\n".join(f"{w:04x}" for w in words) + "\n")
print(labels.get("hart1", 0), len(words))

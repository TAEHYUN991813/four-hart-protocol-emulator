# 펌웨어마다 쓴 낱말 수(.org 가 비운 자리는 빼고 nop 은 셈), 프로그램 메모리에서 차지하는 끝 주소, 발사기 명령의 수를 찍는 도구
# usage: count_words.py <file.pe> ...
import re, sys
sys.dont_write_bytecode = True
sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_demo_readme_director_20261225/tools")
from peasm import assemble
for p in sys.argv[1:]:
    t = open(p, encoding="utf8").read(); w, _ = assemble(t, {"TOLD": 0}); end0 = min(len(w), 512)
    while end0 and w[end0 - 1] == 0: end0 -= 1
    used = end0 + max(0, len(w) - 512)
    code = [re.sub(r";.*", "", l) for l in t.splitlines()]
    pel = sum(bool(re.search(r"\b(pelsel|plaunchr?|pelper)\b", l)) for l in code)
    print("%-32s words used %4d (segment 0: %d, segment 1: %d), end address %4d, launcher instructions %d" % (p.split("/")[-1], used, end0, max(0, len(w) - 512), len(w), pel))

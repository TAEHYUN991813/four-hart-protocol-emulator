# 어셈블한 낱말에 발사기 명령(pelsel, plaunch, plaunchr, pelper)이 하나도 없는지 세는 검사 도구. 발사기를 쓰는 펌웨어를 대조군으로 함께 셈
# usage: check_no_launcher.py <file.pe> ...
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_demo_readme_director_20261225/tools")
from peasm import assemble
one = lambda t: assemble(t, {})[0][0]
PER = {one(f"pelper r{r}, {b}") for r in range(8) for b in ("frac", "int", "hi")}
SEL = {one(f"pelsel{o} {p}, {v}") for o in ("", ".oe") for p in range(8) for v in (0, 1)}
for f in sys.argv[1:]:
    w = assemble(open(f, encoding="utf8").read(), {"TOLD": 1, "OFFLATE": 127})[0]
    n = [sum(x >> 12 == 0xC for x in w), sum(x in SEL for x in w), sum(x in PER for x in w)]
    print(f"{f.split('/')[-1]:34s} {sum(x != 0 for x in w):4d} words that are not 0 of {len(w):4d}: plaunch/plaunchr {n[0]}, pelsel {n[1]}, pelper {n[2]} -> {'no launcher instruction' if not any(n) else 'uses the launcher'}")

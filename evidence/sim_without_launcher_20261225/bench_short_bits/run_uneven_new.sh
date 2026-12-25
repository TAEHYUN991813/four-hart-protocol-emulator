#!/bin/bash
# 고르지 않은 클록의 네 줄을 개발 때 보지 않은 새 난수 씨앗 7 ~ 12 로 다시 재는 실행 (발사기 펌웨어와 발사기 없는 펌웨어)
# usage: run_uneven_new.sh <spi_device_pel_auto2.pe> <spi_device_edge_fast6.pe> <output folder>
export NL_SIM=${NL_SIM:-/dev/shm/jane_fastbits/nl_sim2}; O=$3; T=$(mktemp -d /dev/shm/jane_un.XXXX); taskset -cp 7 $$ > /dev/null; renice -n 10 $$ > /dev/null
python3 -B - $1 $T/launcher.hex $2 $T/program.hex <<'PY'
import sys; sys.dont_write_bytecode = True; sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_demo_readme_director_20261225/tools")
from peasm import assemble
for a, b in zip(sys.argv[1::2], sys.argv[2::2]): open(b, "w").write("\n".join("%04x" % x for x in assemble(open(a, encoding="utf8").read(), {"TOLD": 0})[0]) + "\n")
PY
: > $O/uneven_new_jitter.txt; : > $O/uneven_new_pause.txt
for f in "program 3" "launcher 1"; do set -- $f; for j in "pj=0 fj=0" "pj=4 fj=0" "pj=8 fj=0" "pj=0 fj=8" "pz=10 pq=0.125"; do for s in 7 8 9 10 11 12; do
  [[ $j == "pj=0 fj=0" && $s -gt 8 ]] && continue; o=$O/uneven_new_jitter.txt; [[ $j == pz* ]] && o=$O/uneven_new_pause.txt
  $NL_SIM fw=$T/$1.hex harts=$2 told=0 jit=$s $j restart=1000 pause=2000 gap=100 sets="150,100;228,148" | grep "KA SIM" | sed "s/^/$1 $j seed=$s /" >> $o; done; done; echo "$1 done $(date '+%F %T')"; done
rm -rf $T; echo "ALL DONE $(date '+%F %T')"

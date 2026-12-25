#!/bin/bash
# 정정 자료의 시뮬레이션을 코어 7 하나로 차례로 돌리는 스크립트: 가장 짧은 비트, 비트 길이 바꾸기, 고르지 않은 클록, 읽는 순간의 격자, 보드 모양 464 설정
# usage: run_all.sh <folder with the .pe files> <output folder>      run_fw.py sets nice 10 itself; the other calls get it here
S=$(cd "$(dirname "$0")" && pwd); E4=$1/spi_device_edge_fast6.pe; O=$2; export NL_SIM=${NL_SIM:-/dev/shm/jane_fastbits/nl_sim2}
C="taskset -c 7 nice -n 10"; cd "$S"; mkdir -p "$O"; echo "Q start $(date '+%F %T')"
SH=$(for t in $(seq 80 -1 38); do printf '%d,%d;' $t $((t / 2)); done); SH=${SH%;}
for j in 1 2 3; do python3 -B run_fw.py $O/short_edge2_$j.txt "edge2=$E4:3" "$SH" jit=$j; python3 -B run_fw.py $O/short_edge1_$j.txt "edge1=$E4:1" "$SH" jit=$j; done
echo "Q short done $(date '+%F %T')"
rm -f $O/change_program.txt; $C python3 -B clock_change.py run $O/change_program.txt "program=$E4:3" 1; echo "Q change done $(date '+%F %T')"
HX=/dev/shm/jane_fastbits/edge6_$$.hex; python3 -B - $E4 $HX <<'PY'
import sys; sys.dont_write_bytecode = True; sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_demo_readme_director_20261225/tools")
from peasm import assemble
w, l = assemble(open(sys.argv[1], encoding="utf8").read(), {"TOLD": 0}); open(sys.argv[2], "w").write("\n".join("%04x" % x for x in w) + "\n")
PY
for j in "pj=0 fj=0" "pj=1 fj=0" "pj=2 fj=0" "pj=4 fj=0" "pj=8 fj=0" "pj=0 fj=1" "pj=0 fj=2" "pj=0 fj=4" "pj=0 fj=8"; do for s in 1 2 3 4 5 6; do
  $C $NL_SIM fw=$HX harts=3 told=0 jit=$s $j restart=1000 pause=2000 gap=100 sets="150,100;228,148" | grep "KA SIM" | sed "s/^/program $j seed=$s /"; done; done > $O/uneven_jitter.txt
echo "Q jitter done $(date '+%F %T')"
for j in "pz=10 pq=0.125" "pz=50 pq=0.125" "pz=200 pq=0.125" "pz=50 pq=0.025" "pz=200 pq=0.025" "pz=1000 pq=0.025"; do for s in 1 2 3 4; do
  $C $NL_SIM fw=$HX harts=3 told=0 jit=$s $j restart=1000 pause=2000 gap=100 sets="150,100;228,148" | grep "KA SIM" | sed "s/^/program $j seed=$s /"; done; done > $O/uneven_pause.txt
rm -f $HX; echo "Q pause done $(date '+%F %T')"
GR=$(for t in 46 48 52 56 60 66 72 80; do for q in 42 50 58 66 74 80; do printf '%d,%d;' $t $((t * q / 100)); done; done); python3 -B run_fw.py $O/grid.txt "edge2=$E4:3,edge1=$E4:1" "${GR%;}" jit=5
echo "Q grid done $(date '+%F %T')"
echo "ALL DONE $(date '+%F %T')"

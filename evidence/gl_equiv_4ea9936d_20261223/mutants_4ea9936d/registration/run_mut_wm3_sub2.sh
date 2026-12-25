#!/bin/bash
# window-mini(WSL) 에서 v4 netlist identity 와 window-mini 몫 변이 8 개를 돌리는 실행기 wm3 (sub2, ADD2_sub2.md): identity 와 변이 7 개를 함께 시작하고 여덟째는 자리가 나면, 코어 16-23, nice 19, vvp 와 이 실행의 합 8 이하, 이 실행의 RSS 합 7 GB 아래
# 멈춤: kill -STOP -- -$(cat ~/jane_formal_sub2/PGID) / 다시: kill -CONT -- -$(cat ~/jane_formal_sub2/PGID)
H=$HOME/jane_formal_sub2; T=$H/wm_pack_sub2/tree; O=$H/mutants_wm3; L=$H/mut_wm_summary.txt; cd $T || exit 2
echo $(ps -o pgid= $$ | tr -d ' ') > $H/PGID
export LIB=$H/wm_pack_sub2/pdk/sg13cmos5l_stdcell_typ_1p20V_25C.lib YOSYS=$H/bin/yowasp-yosys ABC=$H/wm_pack_sub2/abc/bin/yosys-abc XDG_CACHE_HOME=$H/cache
export HARD_GATE_ALLOW_SRC_MISMATCH=1 SRC_REV=HEAD
N=$T/runs/wokwi/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v
FIRST="identity tie_rsts_d nor_nand_uo6 swap_txsr0 swap_gpo swap_paddr0 swap_p1addr0 swap_shmwe"
LAST="and_or_shm1we"
mkdir -p $H/mlog3
mine() { ps -eo args= | grep -c '^bash formal/run_equiv_gl_mutants_4ea9936d\.sh'; }
rss_mb() { ps -o rss= -g $(cat $H/PGID) | awk '{s+=$1} END{print int(s/1024)}'; }
start() {
  echo "$(date '+%F %T') start $1 (vvp $(pgrep -cx vvp), mine $(mine), rss ${2} MB)" >> $L
  ( /usr/bin/time -v -o $H/mlog3/$1.time env JOBS=1 MUT_TIMEOUT=14400 taskset -c 16-23 nice -n 19 bash formal/run_equiv_gl_mutants_4ea9936d.sh $N $O $1 > $H/mlog3/$1.log 2>&1
    echo "$(date '+%F %T') end $1 maxrss $(grep -o 'Maximum resident set size (kbytes): [0-9]*' $H/mlog3/$1.time | grep -o '[0-9]*$') kB: $(grep "^$1 " $H/mlog3/$1.log | tail -1)" >> $L ) &
}
echo "$(date '+%F %T') wm3 start, PGID $(cat $H/PGID): $FIRST, then $LAST" >> $L
for m in $FIRST $LAST; do
  while true; do
    v=$(pgrep -cx vvp); k=$(mine); r=$(rss_mb)
    [ $((v + k)) -lt 8 ] && [ $r -lt 6000 ] && break; sleep 60
  done
  start $m $r; sleep 20
done
wait
JUDGE_ONLY=1 bash formal/run_equiv_gl_mutants_4ea9936d.sh $N $O $FIRST $LAST > $H/mut_wm3_judge.log 2>&1
echo "$(date '+%F %T') MUT_WM_DONE" >> $L; cat $O/summary.txt >> $L

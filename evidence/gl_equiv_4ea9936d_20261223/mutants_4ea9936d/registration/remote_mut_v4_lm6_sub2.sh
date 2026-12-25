#!/bin/bash
# v4 netlist 4ea9936d 변이를 linux-mini 에서 돌리는 실행기 lm6 (sub2, lm5 를 대신함, 지휘 12-23 17:4x): identity 와 짧은 7 개를 18:00 뒤 하나씩 넣고, window-mini 몫 8 개는 WM_DONE 에 있으면 건너뛰고 WM_ALIVE 가 20 분 넘게 멈추면 직접 돌림
# 넣는 조건(lm5 와 같음): vvp + 등가 증명 < 16, 가용 메모리 10 GB 이상, SDF_LM_ALL_STARTED 가 없는 동안은 등가 증명 < 2
B=$(readlink -f ~/jane_formal/eqgl_v4_sub2); M=$B/tree; L=$B/mut_summary.txt; cd $M || exit 2
export PDK_ROOT=$HOME/jane_claims_v2/pdk_e73adb40 YOSYS=$HOME/jane_formal/venv/bin/yowasp-yosys ABC=$HOME/jane_formal/bin/yosys-abc XDG_CACHE_HOME=$B/cache_mut
export HARD_GATE_ALLOW_SRC_MISMATCH=1 SRC_REV=HEAD
N=$M/runs/wokwi/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v; O=$B/mutants
LIST1="identity tie_uo2 tie_pinoe0_d nand_nor_st4 swap_st4 xor_xnor_capaddr0 swap_capwe swap_shmaddr0"
LIST2="tie_rsts_d nor_nand_uo6 swap_txsr0 swap_gpo swap_paddr0 swap_p1addr0 swap_shmwe and_or_shm1we"
mkdir -p $B/mlog
nvvp() { ps -eo comm= | grep -cx vvp; }
nproof() { ps -eo args= | grep -E '^bash (/[^ ]*/)?formal/run_equiv_gl\.sh ' | wc -l; }
sdfok() { [ -f $B/SDF_LM_ALL_STARTED ] || [ $(nproof) -lt 2 ]; }
wm_done() { grep -qx "$1" $B/WM_DONE 2>/dev/null; }
wm_alive() { [ -f $B/WM_ALIVE ] && [ $(( $(date +%s) - $(stat -c %Y $B/WM_ALIVE) )) -lt 1200 ]; }
slot() {
  while true; do
    v=$(nvvp); p=$(nproof); a=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
    [ $((v + p)) -lt 16 ] && [ $a -ge 10240 ] && sdfok && return; sleep 60
  done
}
run1() {
  echo "$(date '+%F %T') start $1 (vvp $v, proofs $p, MemAvailable $a MB)" >> $L
  ( /usr/bin/time -v -o $B/mlog/$1.time env JOBS=1 MUT_TIMEOUT=14400 taskset -c 8-23 nice -n 10 bash formal/run_equiv_gl_mutants_4ea9936d.sh $N $O $1 > $B/mlog/$1.log 2>&1
    echo "$(date '+%F %T') end $1 maxrss $(grep -o 'Maximum resident set size (kbytes): [0-9]*' $B/mlog/$1.time | grep -o '[0-9]*$') kB: $(grep "^$1 " $B/mlog/$1.log | tail -1)" >> $L ) &
  sleep 120
}
echo "$(date '+%F %T') lm6 waiting for 18:00; own: $LIST1; window-mini share (skip if in WM_DONE, run here if WM_ALIVE stops for 20 min): $LIST2" >> $L
while [ "$(date +%H%M)" -lt 1800 ]; do sleep 60; done
for m in $LIST1; do slot; run1 $m; done
RAN=""
for m in $LIST2; do
  while ! wm_done $m && wm_alive; do sleep 60; done
  if wm_done $m; then echo "$(date '+%F %T') skip $m (done on window-mini)" >> $L; continue; fi
  echo "$(date '+%F %T') window-mini silent for 20 min: $m runs here" >> $L
  slot; run1 $m; RAN="$RAN $m"
done
wait
JUDGE_ONLY=1 bash formal/run_equiv_gl_mutants_4ea9936d.sh $N $O $LIST1 $RAN > $B/mut_judge.log 2>&1
echo "$(date '+%F %T') MUT_V4_DONE (window-mini ran:$(for m in $LIST2; do wm_done $m && printf ' %s' $m; done))" >> $L; cat $O/summary.txt >> $L

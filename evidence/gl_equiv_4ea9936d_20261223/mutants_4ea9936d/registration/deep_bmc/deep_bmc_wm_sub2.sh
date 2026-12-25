#!/bin/bash
# 미결정 변이 셋(swap_shmaddr0, and_or_shm1we, swap_shmwe)을 window-mini 에서 같은 reduced miter 로 다시 만들고 bmc3 -F 300 -T 10800 을 돌리는 실행기 (sub2, ADD4, DECISION_undecided_director.md)
# formal_deep/ = formal/ 의 사본, 그 안의 run_equiv_gl.sh 만 lemma PDR 을 빼고 reduced.aig 를 쓴 뒤 dprove 없이 끝냄. 변이 스크립트는 사본 그대로(BMC_TIME=10800, KEEP=1).
H=$HOME/jane_formal_sub2; T=$H/wm_pack_sub2/tree; O=$H/mutants_deep; L=$H/deep_bmc.txt; cd $T || exit 2
export LIB=$H/wm_pack_sub2/pdk/sg13cmos5l_stdcell_typ_1p20V_25C.lib YOSYS=$H/bin/yowasp-yosys ABC=$H/wm_pack_sub2/abc/bin/yosys-abc XDG_CACHE_HOME=$H/cache
export HARD_GATE_ALLOW_SRC_MISMATCH=1 SRC_REV=HEAD
N=$T/runs/wokwi/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v
mkdir -p $H/deep_running $H/mlog_deep $O
declare -A WANT=([swap_shmaddr0]=67b37b70b3325d56de5a58406ef7ec9e [and_or_shm1we]=ef3ed318e91ffa77366df993b43a9ef9 [swap_shmwe]=d4c7dab68acf7829975139158426cc10)
rss_mb() { ps -eo rss=,args= | grep "formal_deep\|yosys-abc\|yowasp" | grep -v grep | awk '{s+=$1} END{print int(s/1024)}'; }
for m in swap_shmaddr0 and_or_shm1we swap_shmwe; do
  while [ $(rss_mb) -ge 4500 ]; do sleep 60; done
  touch $H/deep_running/$m; echo "$(date '+%F %T') start $m (vvp $(ps -eo comm= | grep -cx vvp), deep rss $(rss_mb) MB)" >> $L
  ( /usr/bin/time -v -o $H/mlog_deep/$m.time env JOBS=1 MUT_TIMEOUT=14400 BMC_TIME=10800 BMC_FRAMES=300 KEEP=1 taskset -c 16-23 nice -n 19 bash formal_deep/run_equiv_gl_mutants_4ea9936d.sh $N $O $m > $H/mlog_deep/$m.log 2>&1
    got=$(awk '/^md5/{print $2}' $O/$m/mutation.txt)
    echo "$(date '+%F %T') end $m maxrss $(grep -o 'Maximum resident set size (kbytes): [0-9]*' $H/mlog_deep/$m.time | grep -o '[0-9]*$') kB netlist md5 $got ($([ "$got" = "${WANT[$m]}" ] && echo same as the first run || echo DIFFERS from ${WANT[$m]})): $(grep "^$m " $H/mlog_deep/$m.log | tail -1); bmc: $(grep -E 'asserted|No output asserted|Reached|frames' $O/$m/build/bmc_deep.log | tail -1)" >> $L
    rm -f $H/deep_running/$m ) &
  sleep 120
done
wait; echo "$(date '+%F %T') DEEP_BMC_DONE" >> $L

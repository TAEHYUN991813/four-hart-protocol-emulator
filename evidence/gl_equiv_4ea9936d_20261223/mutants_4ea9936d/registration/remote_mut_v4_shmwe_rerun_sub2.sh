#!/bin/bash
# window-mini 에서 KILLED-UNDECIDED 로 끝난 swap_shmwe 를 ADD1 규칙대로 linux-mini 에서 같은 설정으로 한 번 더 돌리는 실행기 (sub2, lm6 의 run1 과 같은 명령, 출력은 따로)
B=$(readlink -f ~/jane_formal/eqgl_v4_sub2); M=$B/tree; cd $M || exit 2
export PDK_ROOT=$HOME/jane_claims_v2/pdk_e73adb40 YOSYS=$HOME/jane_formal/venv/bin/yowasp-yosys ABC=$HOME/jane_formal/bin/yosys-abc XDG_CACHE_HOME=$B/cache_mut
export HARD_GATE_ALLOW_SRC_MISMATCH=1 SRC_REV=HEAD
N=$M/runs/wokwi/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v; O=$B/mutants_rerun_shmwe; mkdir -p $O $B/mlog_rerun
echo "$(date '+%F %T') start swap_shmwe rerun (vvp $(ps -eo comm= | grep -cx vvp), MemAvailable $(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo) MB)" >> $B/rerun_shmwe.txt
/usr/bin/time -v -o $B/mlog_rerun/swap_shmwe.time env JOBS=1 MUT_TIMEOUT=14400 taskset -c 8-23 nice -n 10 bash formal/run_equiv_gl_mutants_4ea9936d.sh $N $O swap_shmwe > $B/mlog_rerun/swap_shmwe.log 2>&1
echo "$(date '+%F %T') end swap_shmwe rerun rc $? maxrss $(awk -F': ' '/Maximum resident/{print $2}' $B/mlog_rerun/swap_shmwe.time) kB: $(grep '^swap_shmwe ' $O/summary.txt | tail -1)" >> $B/rerun_shmwe.txt
echo SHMWE_RERUN_DONE >> $B/rerun_shmwe.txt

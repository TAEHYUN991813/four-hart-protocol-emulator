#!/bin/bash
# window-mini 에서 KILLED-UNDECIDED 로 끝난 and_or_shm1we 를 ADD1 규칙대로 fpga-work 에서 같은 설정으로 한 번 더 돌리는 실행기 (sub2, ADD3): G8 셋이 끝난 뒤 코어 0-9 의 빈 코어 하나, nice 10, 단독
M=$(cd "$(dirname "$0")" && pwd); P=$M/fw_pack_sub2; L=$M/fw_rerun_and_or.txt
log() { echo "$(date '+%F %T') $*" >> $L; }
log "waiting for G8 (pids 1591466 1596455 1602665)"
while ps -p 1591466,1596455,1602665 > /dev/null 2>&1; do sleep 60; done
while :; do
  c=$(python3 - <<'P'
import time
r=lambda:[list(map(int,l.split()[1:])) for l in open("/proc/stat") if l.startswith("cpu") and l[3]!=" "]
a=r(); time.sleep(5); b=r()
idle=[i for i,(x,y) in enumerate(zip(a,b)) if i<=9 and 100*((y[3]+y[4])-(x[3]+x[4]))//max(1,sum(y)-sum(x))>=70]
print(idle[0] if idle else "")
P
); [ -n "$c" ] && break; sleep 60; done
export LIB=$P/pdk/sg13cmos5l_stdcell_typ_1p20V_25C.lib YOSYS=$P/bin/yowasp-yosys ABC=$P/abc/bin/yosys-abc XDG_CACHE_HOME=$P/cache_mut
export HARD_GATE_ALLOW_SRC_MISMATCH=1 SRC_REV=HEAD
cd $P/tree || exit 2; N=$P/tree/runs/wokwi/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v; O=$P/mutants_rerun; mkdir -p $O $P/mlog
log "start and_or_shm1we on core $c (load $(cut -d' ' -f1 /proc/loadavg))"
/usr/bin/time -v -o $P/mlog/and_or_shm1we.time env JOBS=1 MUT_TIMEOUT=14400 taskset -c $c nice -n 10 bash formal/run_equiv_gl_mutants_4ea9936d.sh $N $O and_or_shm1we > $P/mlog/and_or_shm1we.log 2>&1
rc=$?
log "end and_or_shm1we rc $rc maxrss $(awk -F': ' '/Maximum resident/{print $2}' $P/mlog/and_or_shm1we.time) kB: $(grep '^and_or_shm1we ' $O/summary.txt | tail -1)"
log FW_RERUN_DONE

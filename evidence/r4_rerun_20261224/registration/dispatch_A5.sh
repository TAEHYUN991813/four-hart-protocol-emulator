#!/bin/bash
# (dispatch_A4.sh 사본, ADD1: tmp102 를 조각 a·b·c 로, a 와 c 를 맨 앞에; 멈춘 claim 은 세지 않음; 이전: dispatch_A3.sh 사본: taehyun 8 줄(메모리 여유 4 GB 이상일 때만), fpga-work 내 run 4 개, 지휘 07:4x; 이전: dispatch_A2.sh 사본: taehyun 도 실행기 하나를 둘로 세던 것을 claim 기록으로 셈; 원래 dispatch_A.sh 사본: taehyun 셈이 0 개일 때 grep -c 의 종료 코드 1 을 실패로 보던 것과 fpga-work 셈이 run 하나를 둘로 세던 것을 고치고, 이미 잡힌 job 은 건너뜀) 다음 묶음 (가) 28 run 을 오래 걸리는 것부터 taehyun(내 몫 5)과 fpga-work(새 vvp 3, 바쁨 합 10 미만, 부하 40 미만)에 거는 분배기 (sub2, PREREG_r4_rerun_A.md)
RA=$(cd "$(dirname "$0")" && pwd); T=$RA/tree; TT='~/jane_sim/trees/r4_5da4cfa1'; RR='~/jane_sim/runs/r4_rerun_A_sub2'
RUN=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/regress_v4/run_mod.sh
mkdir -p $RA/claim $RA/pc; log() { echo "$(date '+%F %T') $*" >> $RA/dispatch.log; }
jobs="test_tmp102.a test_tmp102.c $(grep -v '^#' $RA/expected_runs_A.tsv | sort -t$'\t' -k5,5nr | cut -f1 | grep -vx test_tmp102)"
TA="COCOTB_TESTCASE=test_tmp102_registers,test_tmp102_comparator_fault_queue,test_tmp102_interrupt_and_alert_response,test_tmp102_read_across_conversion_end,test_tmp102_rates,test_tmp102_shutdown_one_shot,test_tmp102_linux_driver"; TC="COCOTB_TESTCASE=test_tmp102_realtime_linux_driver"
log "begin (dispatch_A5): $(echo $jobs | wc -w) runs, already claimed $(ls $RA/claim | wc -l)"
for j in $jobs; do
  [ -d $RA/claim/$j ] && continue
  case $j in test_tmp102.a) a="$(awk -F'\t' '$1=="test_tmp102"{print $2}' $RA/expected_runs_A.tsv) $TA";; test_tmp102.c) a="$(awk -F'\t' '$1=="test_tmp102"{print $2}' $RA/expected_runs_A.tsv) $TC";; *) a=$(awk -F'\t' -v j=$j '$1==j{print $2}' $RA/expected_runs_A.tsv);; esac
  while :; do
    thd=$(ssh -o BatchMode=yes -o ConnectTimeout=20 taehyun "cut -f1 /home/th/jane_sim/runs/r4_rerun_A_sub2/summary.tsv 2>/dev/null; true" 2>/dev/null) || thd=X
    th=$(ls $RA/claim | while read c; do [ "$(cat $RA/claim/$c/host)" = taehyun ] && [ ! -e $RA/claim/$c/stopped ] && ! echo "$thd" | grep -qx "$c" && echo $c; done | wc -l); [ "$thd" = X ] && th=99
    mem=$(ssh -o BatchMode=yes -o ConnectTimeout=20 taehyun "free -g | awk '/Mem/{print \$7}'" 2>/dev/null); mem=${mem:-0}
    if [ "$th" -lt 8 ] && [ "$mem" -ge 4 ]; then
      ssh -o BatchMode=yes taehyun "mkdir -p $RR; setsid nohup nice -n 10 bash ~/jane_sim/runner/run_mod_remote_v4th.sh $RR $TT $j '$a' > /dev/null 2>&1 < /dev/null &" && { mkdir -p $RA/claim/$j; echo taehyun > $RA/claim/$j/host; log "START taehyun $j (mine there $th, mem avail $mem GB)"; break; }
    fi
    pc=$(ls $RA/claim | while read c; do [ "$(cat $RA/claim/$c/host)" = fpga-work ] && [ ! -e $RA/claim/$c/stopped ] && ! grep -q "^$c	" $RA/pc/summary.tsv 2>/dev/null && echo $c; done | wc -l)
    busy=$(ps -eo comm= | grep -cxE 'vvp|z3|yosys-abc'); load=$(cut -d' ' -f1 /proc/loadavg)
    if [ "$pc" -lt 4 ] && [ "$busy" -lt 10 ] && awk -v l=$load 'BEGIN{exit !(l < 40)}'; then
      mkdir -p $RA/claim/$j; echo fpga-work > $RA/claim/$j/host
      nice -n 19 bash $RUN $RA/pc $T $j "$a" > /dev/null 2>&1 & log "START fpga-work $j (mine $pc, busy $busy, load $load)"; break
    fi
    timeout 60 tail -f /dev/null
  done
  timeout 20 tail -f /dev/null
done
log "all started; waiting"
until [ $(( $(wc -l < $RA/pc/summary.tsv 2>/dev/null || echo 0) + $(ssh -o BatchMode=yes taehyun "wc -l < /home/th/jane_sim/runs/r4_rerun_A_sub2/summary.tsv" 2>/dev/null || echo 0) )) -ge $(( $(echo $jobs | wc -w) + 1 )) ]; do timeout 120 tail -f /dev/null; done
mkdir -p $RA/th; rsync -a --exclude mods taehyun:jane_sim/runs/r4_rerun_A_sub2/ $RA/th/
log ALL_DONE

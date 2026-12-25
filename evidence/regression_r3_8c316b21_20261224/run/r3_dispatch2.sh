#!/bin/bash
# r3_full 의 run 208 개와 ADD4 의 일곱 run(eb4ff994 트리)을 세 PC 의 빈자리에 나눠 띄우고 끝·사망을 기록하는 분배기 (sub2, r3_dispatch.sh 의 사본, q/ 상태를 이어받음)
# slots.conf 를 매 바퀴 다시 읽음(자리 수를 늘릴 때는 그 파일만 고침). PAUSE_<host> 파일이 있으면 그 PC 에는 새 run 을 걸지 않음.
R=$(cd "$(dirname "$0")" && pwd); Q=$R/q; mkdir -p $Q/claim $Q/run
RR='~/jane_sim/runs/r3_sub2'; RT='~/jane_sim/trees/r3_sub2'
log() { echo "$(date '+%F %T') $*" >> $Q/dispatch.log; }
mapfile -t JOBS < <(cut -f1 $R/jobs.tsv)
mapfile -t EXTRA < <(cut -f1 $R/jobs_extra.tsv)
RB='~/jane_sim/trees/r3_blind_sub2'
PROV='^(vvp|yosys|yosys-abc|abc|eqy|sby|yosys-smtbmc|boolector|bitwuzla|yices-smt2|z3|rIC3|pono)$'
claim_next() {  # $1 = head | tail
  local i n
  if [ $1 = head ]; then for ((i=0; i<${#JOBS[@]}; i++)); do n=${JOBS[$i]}; mkdir $Q/claim/$n 2>/dev/null && { echo $n; return; }; done
  else for ((i=${#JOBS[@]}-1; i>=0; i--)); do n=${JOBS[$i]}; mkdir $Q/claim/$n 2>/dev/null && { echo $n; return; }; done; fi
  # after the 208: the seven ADD4 runs
  for n in "${EXTRA[@]}"; do mkdir $Q/claim/$n 2>/dev/null && { echo $n; return; }; done
}
start() {  # host name
  local h=$1 n=$2 tl=$R/tree tr=$RT
  printf '%s\n' "${EXTRA[@]}" | grep -qx "$n" && { tl=$R/tree_blind; tr=$RB; }
  echo $h > $Q/claim/$n/host; mkdir -p $Q/run/$h; date +%s > $Q/run/$h/$n
  case $h in
    fpga-work) setsid nohup bash $R/r3_launch.sh $R/runs_pc $tl $n $R/../regress_v4/run_mod.sh 0-9 > /dev/null 2>&1 < /dev/null & ;;
    linux-mini) ssh -o BatchMode=yes -o ConnectTimeout=20 linux-mini "setsid nohup bash $RR/r3_launch.sh $RR $tr $n ~/jane_sim/runner/run_mod_remote.sh 8-23 > /dev/null 2>&1 < /dev/null &" ;;
    taehyun) ssh -o BatchMode=yes -o ConnectTimeout=20 taehyun "setsid nohup bash $RR/r3_launch.sh $RR $tr $n ~/jane_sim/runner/run_mod_remote_v4th.sh '' > /dev/null 2>&1 < /dev/null &" ;;
  esac
  log "START $h $n"
}
state() {  # host -> lines "DONE name rc" / "ALIVE name" / "LOAD x" / "BUSY n"
  local h=$1
  if [ $h = fpga-work ]; then
    for f in $R/runs_pc/done/*; do [ -e "$f" ] && echo "DONE $(basename $f) $(cat $f)"; done
    ps -eo args= | grep "^bash $R/r3_launch.sh" | awk '{print "ALIVE "$5}'
    echo "LOAD $(cut -d' ' -f1 /proc/loadavg)"; echo "BUSY $(ps -eo comm= | grep -cx vvp)"
  else
    ssh -o BatchMode=yes -o ConnectTimeout=20 $h "cd $RR/done 2>/dev/null && for f in *; do [ -e \"\$f\" ] && echo \"DONE \$f \$(cat \$f)\"; done; ps -eo args= | grep '^bash .*r3_sub2/r3_launch.sh ' | awk '{print \"ALIVE \"\$5}'; echo LOAD \$(cut -d' ' -f1 /proc/loadavg); echo BUSY \$(ps -eo comm= | grep -cE '$PROV')"
  fi
}
cap() { case $1 in fpga-work) echo 9;; taehyun) echo 8;; linux-mini) echo 16;; esac; }
declare -A MISS
log "DISPATCH2 begin pid $$ jobs ${#JOBS[@]} + extra ${#EXTRA[@]} (takes over q/ from r3_dispatch.sh)"
while :; do
  for h in fpga-work taehyun linux-mini; do
    s=$(state $h) || { log "WARN $h unreachable"; continue; }
    [ -n "$s" ] || { log "WARN $h no answer"; continue; }
    # finished and dead runs
    for f in $Q/run/$h/*; do
      [ -e "$f" ] || continue; n=$(basename $f)
      if d=$(echo "$s" | grep "^DONE $n "); then
        rc=${d##* }; log "END $h $n rc $rc"; echo -e "$h\t$n\t$rc\t$(( $(date +%s) - $(cat $f) ))" >> $Q/finished.tsv; rm $f
        if [ $h = fpga-work ]; then sl=$(awk -F'\t' -v n=$n '$1==n' $R/runs_pc/summary.tsv | tail -1)
        else sl=$(ssh -o BatchMode=yes -o ConnectTimeout=20 $h "awk -F'\t' -v n=$n '\$1==n' $RR/summary.tsv | tail -1"); fi
        echo -e "$h\t$sl" >> $Q/summary_all.tsv
        # summary: name tests pass fail skip rc wall; a run fails on rc, a failure, or no passing test
        bad=$(echo "$sl" | awk -F'\t' '{print ($6!=0 || $4!=0 || $3==0) ? 1 : 0}')
        [ "$rc" = 0 ] && [ "$bad" = 0 ] || echo "$(date '+%F %T') $h $n rc $rc summary: $sl" >> $Q/FAIL.txt
      elif echo "$s" | grep -qx "ALIVE $n"; then MISS[$h.$n]=0
      else
        MISS[$h.$n]=$(( ${MISS[$h.$n]:-0} + 1 ))
        if [ ${MISS[$h.$n]} -ge 3 ]; then
          log "DIED $h $n (no process, no done marker); requeued"; echo "$(date '+%F %T') $h $n" >> $Q/died.txt
          rm $f; rm -rf $Q/claim/$n
        fi
      fi
    done
    # new runs
    [ -e $R/PAUSE_$h ] && continue
    slots=$(awk -v h=$h '$1==h{print $2}' $R/slots.conf); slots=${slots:-0}
    load=$(echo "$s" | awk '/^LOAD/{print $2}'); busy=$(echo "$s" | awk '/^BUSY/{print $2}')
    running=$(ls $Q/run/$h 2>/dev/null | wc -l)
    if [ $running -lt $slots ] && [ "${busy:-99}" -lt $(cap $h) ]; then
      [ $h = fpga-work ] && ! python3 -c "import sys; sys.exit(0 if $load < 40 else 1)" && continue
      end=head; [ $h = linux-mini ] && end=tail
      n=$(claim_next $end); [ -n "$n" ] && start $h $n
    fi
  done
  left=$(( ${#JOBS[@]} + ${#EXTRA[@]} - $(ls $Q/claim | wc -l) )); run=$(find $Q/run -type f | wc -l)
  [ $left = 0 ] && [ $run = 0 ] && { log "ALL_DONE"; echo ALL_DONE > $Q/ALL_DONE; exit 0; }
  sleep 30
done

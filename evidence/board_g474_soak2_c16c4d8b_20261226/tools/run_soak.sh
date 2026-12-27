#!/bin/bash
# 등록된 시험 목록을 새 시드로 8시간 되풀이하는 세 번째 시험의 실행기(첫 번째의 사본): 라운드마다 실행 목록(plans_run, 판정 목록 + 기록만 하는 전압 줄)으로 run_units.sh 를 한 번 부르고 결과를 한 줄 남김; 판정은 plans/ 로
# usage: SOAK_GO=1 bash run_soak.sh        (the registered run, once; without SOAK_GO only the check of the files)
set -u
SK=$(cd "$(dirname "$0")" && pwd); LIMIT=28800; L=$SK/SOAK_lines.txt
grep -q "$(sha256sum < $SK/run_soak.sh | cut -c1-64)" $SK/PREREG_soak.md && grep -q "$(sha256sum < $SK/judge_soak.py | cut -c1-64)" $SK/PREREG_soak.md || { echo "SOAK_STOP run_soak.sh or judge_soak.py differs from PREREG_soak.md"; exit 2; }
for p in $SK/plans_run/round_*.tsv; do PLAN=$p PRECHECK_ONLY=1 bash $SK/run_units.sh || exit 2; done       # every file as registered
[ -n "${SOAK_GO:-}" ] || exit 0
[ -s $SK/PREREG_soak.md.ots ] || { echo "SOAK_STOP PREREG_soak.md is not stamped"; exit 2; }
[ -e $L ] && { echo "SOAK_STOP it has run already ($L)"; exit 2; }
T0=$(date +%s); idle=0; echo "SOAK_START $(date '+%F %T') $T0" | tee $L
for p in $SK/plans_run/round_*.tsv; do
  n=$(basename $p .tsv); a=$(( $(date +%s) - T0 )); [ $a -ge $LIMIT ] && break                         # after eight hours no round starts
  PLAN=$p UNITS_GO=1 bash $SK/run_units.sh > $SK/out/$n.txt 2>&1
  d=$(grep '^UNITS_DONE ' $SK/out/$n.txt | tail -n 1 | cut -d' ' -f2); j=$(grep '^UNITS_JUDGE ' $SK/out/$n.txt | tail -n 1); s=$(grep '^UNITS_STOP ' $SK/out/$n.txt | tail -n 1)
  echo "SOAK_ROUND $n from_s $a to_s $(( $(date +%s) - T0 )) folder ${d:--} ${j:-NOT_FINISHED} ${s}" | tee -a $L
  if [ -n "$d" ]; then idle=0; else idle=$(( idle + 1 )); [ $idle -ge 2 ] && { echo "SOAK_BREAK two rounds in a row did not finish" | tee -a $L; break; }; fi
  timeout 65 tail -f /dev/null                                                                         # the name of a round's folder holds the minute
done
echo "SOAK_END $(date '+%F %T') $(date +%s)" | tee -a $L
python3 -B $SK/judge_soak.py $SK | tee $SK/JUDGE_soak.txt

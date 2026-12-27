#!/bin/bash
# linux-mini 의 inv5_prepare.sh 결과(표, READY 행의 재생표·창 계획·기대값·파이프 기록, 모든 행의 시뮬레이션 기록)를 이 PC 의 fetch/lm_inv5 로 가져오는 스크립트 (sub2, 12-26)
# usage: inv5_fetch.sh            -> fetch/lm_inv5/{inv5_table.tsv, boardtab, play, plan, rexp, log, sim}
set -euo pipefail
B=$(cd "$(dirname "$0")/.." && pwd); F=$B/fetch/lm_inv5; L=<home>/jane_sim/b4rest
rm -rf "${F:?}"; mkdir -p $F/{boardtab,play,plan,rexp,log,sim}
scp -q linux-mini:$L/inv5_table.tsv $F/
awk -F'\t' '{print $1}' $F/inv5_table.tsv > $F/jobs.txt
awk -F'\t' '$3 == "READY" {print $1}' $F/inv5_table.tsv > $F/ready.txt
ssh linux-mini "cd $L && tar -cf - \$(for j in \$(cat); do echo sim/\$j/done sim/\$j/sim.log; ls log/\$j.pipe.txt boardtab/\$j.tsv boardtab/\${j}__in.tsv play/\$j.json play/\${j}__in.json plan/\$j.json plan/\${j}__in.json rexp/\$j.json rexp/\${j}_neg.json rexp/\${j}__in.predict 2>/dev/null; done)" < $F/jobs.txt | tar -xf - -C $F
for j in $(cat $F/jobs.txt); do [ -d $F/sim/$j ] && mv $F/sim/$j/done $F/sim/$j.done && mv $F/sim/$j/sim.log $F/sim/$j.log && rmdir $F/sim/$j; done
echo "INV5_FETCH jobs $(wc -l < $F/jobs.txt) ready $(wc -l < $F/ready.txt) files $(find $F -type f | wc -l)"

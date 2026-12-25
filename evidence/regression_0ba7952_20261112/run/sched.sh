#!/bin/bash
# 남은 회귀 작업을 limit 파일의 동시 실행 수 이하로 하나씩 띄우는 스케줄러(동시 cocotb 수 조절용)
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/11_GOLD_INT3_REG_20261112
running() { ps -eo args | grep "^/bin/bash $R/job.sh " | sort -u | wc -l; }
echo "SCHED_START $(date '+%F %T')" >> $R/progress.log
while read -r kind name; do
  while [ "$(running)" -ge "$(cat $R/limit)" ]; do sleep 20; done
  setsid $R/job.sh "$kind" "$name" < /dev/null > /dev/null 2>&1 &
  sleep 3
done < $R/queue_rest.txt
while [ "$(running)" -gt 0 ]; do sleep 20; done
echo "QUEUE_DONE_ALL $(date '+%F %T')" >> $R/progress.log

#!/bin/bash
# 결정 2 실변이: 감염 변이 100개에 대해 300 s 이하 빠진 case(weak 로 미감염인 case 는 건너뜀)를 변이를 넣어 돌리는 사슬(첫 실패에서 그 변이는 멈춤)
X=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/36_MUT6_MISSED41_20261121
M=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/32_MUT6_20261119
echo "start $(date +%H:%M)"
MR_MEM=24G $X/mr.sh run --work $X/work300 --mutants $M/mutants.json --jobs 6 --no-rest --no-formal --medium 300 --only $(cat $X/ids300.txt) > $X/real300.log 2>&1
echo "real300 rc=$? $(date +%H:%M)"; tail -n 4 $X/real300.log

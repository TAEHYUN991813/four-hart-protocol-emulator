#!/bin/bash
# 결정 2: 빠진 41 case 의 sandbox 단독 관문 -> MUT6 baseline 에 합치기 -> 대상 127 의 weak(41 case 만)를 차례로 돌리는 사슬
X=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/36_MUT6_MISSED41_20261121
M=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/32_MUT6_20261119
echo "start $(date +%H:%M)"
$X/mr.sh baseline --work $X/gate --jobs 6 --cases "$(cat $X/cases41_regex.txt)" > $X/gate.log 2>&1
echo "gate rc=$? $(date +%H:%M)"; tail -n 2 $X/gate.log
python3 $X/merge_baseline.py || { echo "gate failed"; exit 1; }
IDS=$(python3 -c "import json;print(' '.join(json.load(open('$X/targets.json'))['targets']))")
$X/mr.sh weak --work $X/work --mutants $M/mutants.json --jobs 6 --ids $IDS --cases "$(cat $X/cases41_regex.txt)" > $X/weak41.log 2>&1
echo "weak rc=$? $(date +%H:%M)"; head -n 1 $X/weak41.log; tail -n 2 $X/weak41.log

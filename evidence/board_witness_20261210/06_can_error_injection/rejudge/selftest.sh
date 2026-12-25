#!/bin/bash
# 부호 허용 판정기 사본의 대조 시험: 12-08 기록에서 bus-errors 만 음수(32 bit 넘친 표시)로 내린 fixture 에서 등록 판정기는 NOT_JUDGED, 사본은 12-08 판정과 같은 줄(기준값 줄의 bus_errors 절대값만 다름)을 내야 함
cd "$(dirname "$0")"; T=$(mktemp -d); ok=1
P=../run1/05_scripts/plan_can_inject.json
cp -r fixture_1208_negative $T/old; cp -r fixture_1208_negative $T/new
python3 ../run1/05_scripts/judge_can_inject.py $P $T/old > $T/old.out; tail -1 $T/old.out | grep -qx "CANINJ NOT_JUDGED kd240_base.txt unreadable" && echo "ok    registered judge on the negative counter: NOT_JUDGED" || { echo "FAIL  registered judge: $(tail -1 $T/old.out)"; ok=0; }
python3 judge_can_inject.py $P $T/new > $T/new.out
diff <(grep -v '^base ' fixture_1208_negative/judge_1208.txt) <(grep -v '^base ' $T/new/03_logs/judge.txt) > $T/d.txt && echo "ok    fixed judge on the negative counter: every step line and the verdict as on 2026-12-08 ($(tail -1 $T/new.out))" || { echo "FAIL  fixed judge differs from 2026-12-08:"; head $T/d.txt; ok=0; }
[ $ok = 1 ] && echo "SELFTEST PASS" || { echo "SELFTEST FAIL"; exit 1; }

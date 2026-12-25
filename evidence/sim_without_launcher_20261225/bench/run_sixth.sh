#!/bin/bash
# 여섯째 묶음: 보드 범위에서 무작위로 뽑은 설정을 두 하트 프로그램과 발사기로 더 많이 돌려, 직선에서 가장 멀리 벗어난 답(판정 한도까지의 여유)을 보는 실행
set -u
taskset -cp 9 $$ > /dev/null; renice -n 10 $$ > /dev/null
S=$(cd "$(dirname "$0")" && pwd); O=$S/out
python3 $S/fast/run_cmp.py $O/hid300_a.txt edge2_self "$(python3 $S/make_sets.py 300 51)" jit=21
python3 $S/fast/run_cmp.py $O/hid300_b.txt launcher "$(python3 $S/make_sets.py 300 51)" jit=21
python3 $S/fast/run_cmp.py $O/hid300_c.txt edge2_self "$(python3 $S/make_sets.py 300 52)" jit=22
echo "ALL DONE $(date '+%F %T')"

#!/bin/bash
# 가짜 G474 로 ka_loop.py 와 judge_ka.py 를 돌려, 결함이 없으면 AGREES, 결함을 심으면 그렇지 않은지 보는 자체 시험(SCK 상승 근처 자리 판, 한 번에 한 경우씩: 프로세스 셋 이하)
# usage: run_selftest.sh <cores> [trials]
set -u
H=$(cd "$(dirname "$0")" && pwd); CORE=${1:-7,8,9}; N=${2:-6000}; W=$(mktemp -d /dev/shm/jane_ka_self.XXXX); bad=0
one() {   # one <kind> <expected verdict>
  local k=$1 want=$2 f v r; mkdir $W/$k
  nice -n 19 python3 -B $H/fake_g474.py $W/$k/dev $k & f=$!
  for i in $(seq 100); do [ -L $W/$k/dev ] && break; sleep 0.1; done
  nice -n 19 python3 -B $H/../ka_loop.py $W/$k/dev $W/$k $N > $W/$k/loop.out 2>&1
  kill $f 2>/dev/null; wait $f 2>/dev/null
  nice -n 19 python3 -B $H/../judge_ka.py --tsv $W/$k/trials.tsv $W/$k/vcp.txt.gz > $W/$k/judge.txt 2>&1
  v=$(grep -o "KA_JUDGE [A-Z_]*" $W/$k/judge.txt | cut -d' ' -f2); [ "$v" = $want ] && r=ok || r=WRONG
  echo "$r $k: ${v:-none} (expected $want) | $(tail -1 $W/$k/loop.out | cut -c1-110)" > $W/$k/line.txt
}
K="good:AGREES stuck:DIFFERS slope:DIFFERS rare:DIFFERS badhash:DIFFERS nosham:TOO_FEW shamhit:DIFFERS slip:DIFFERS errs:DIFFERS mute:DIFFERS late_env:DIFFERS hsi:DIFFERS late5:DIFFERS early3:DIFFERS oldrange:DIFFERS shamclose:AGREES lim44:AGREES lim46:DIFFERS"
taskset -cp $CORE $$ > /dev/null
for m in $K; do one ${m%%:*} ${m##*:}; done
for m in $K; do cat $W/${m%%:*}/line.txt; grep -q "^ok" $W/${m%%:*}/line.txt || bad=1; done
[ $bad = 0 ] && echo "KA_SELFTEST PASS ($W)" || { echo "KA_SELFTEST FAIL ($W)"; exit 1; }

#!/bin/bash
# 가짜 G474 로 여덟 토막을 돌려, 두 펌웨어에 심은 결함마다 judge_cmp.py 의 판정이 기대대로 나오는지 보는 자체 시험
# usage: run_selftest.sh <core> [trials per block, 400]
set -u
H=$(cd "$(dirname "$0")" && pwd); N=${2:-400}; W=$(mktemp -d /dev/shm/jane_cmp_self.XXXX); bad=0
taskset -cp $1 $$ > /dev/null; unset KA_DEV KA_DEV_SPEED
one() {   # one <name> <mode of L> <mode of E> <blocks to run> <expected verdict>
  local c=$W/$1 k=0 f m p v; mkdir $c
  for f in L E E L L E E L; do
    k=$((k + 1)); [ $k -le $4 ] || break
    [ $f = L ] && m=$2 || m=$3; mkdir $c/run_${k}_$f
    python3 -B $H/fake_host.py $c/dev $m & p=$!
    for i in $(seq 100); do [ -L $c/dev ] && [ -e $c/dev ] && break; sleep 0.1; done
    python3 -B $H/../ka_loop.py $c/dev $c/run_${k}_$f $N > $c/run_${k}_$f/loop.out 2>&1
    kill $p 2>/dev/null; wait $p 2>/dev/null; rm -f $c/dev
  done
  python3 -B $H/../judge_cmp.py --trials $N $c > $c/judge.txt 2>&1
  v=$(sed -n 's/^CMP_JUDGE \([A-Z_]*\).*/\1/p' $c/judge.txt)
  echo "$([ "$v" = $5 ] && echo ok || echo WRONG) $1 (L $2, E $3, $4 blocks): ${v:-none}, expected $5 | $(tail -1 $c/judge.txt | cut -c1-150)" > $c/line.txt
}
T="both_good:good:good:8:SAME e_wide:good:wide:8:LAUNCHER_BETTER e_misses:good:miss:8:LAUNCHER_BETTER l_wide:wide:good:8:EDGE_BETTER l_misses:miss:good:8:EDGE_BETTER both_miss:miss:miss:8:NEITHER
 e_stuck:good:stuck:8:LAUNCHER_BETTER l_slip:slip:good:8:EDGE_BETTER e_shamhit:good:shamhit:8:LAUNCHER_BETTER e_badhash:good:badhash:8:INVALID e_late_env:good:late_env:8:INVALID l_errs:errs:good:8:INVALID three_blocks:good:good:3:TOO_FEW"
for t in $T; do IFS=: read a b c d e <<< "$t"; one $a $b $c $d $e & done; wait
for t in $T; do cat $W/${t%%:*}/line.txt; /usr/bin/grep -q '^ok' $W/${t%%:*}/line.txt || bad=1; done
[ $bad = 0 ] && echo "CMP_SELFTEST PASS ($W)" || { echo "CMP_SELFTEST FAIL ($W)"; exit 1; }

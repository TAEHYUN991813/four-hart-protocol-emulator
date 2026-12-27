#!/bin/bash
# step_equiv.py 가 닫은 증명의 회로(AIGER)를 다른 풀이 둘(yices-sat 과 ABC 의 iprove)로 한 번 더 풀어 보는 스크립트 (원격 PC 에서)
# usage: again.sh <core> <out file> <time limit in s> <work dir of a mutant> ..
# One row for each check: folder, base or step, sha256 of the AIGER file, answer of yices-sat, answer of iprove, seconds of each.
c=$1; out=$2; lim=$3; shift 3; run="nice -n 19 taskset -c $c"; Y=$OSS/bin
for d in "$@"; do for t in base step; do
  $run $Y/aigtocnf $d/$t.aig $d/$t.cnf
  s0=$SECONDS; a=$(timeout $lim $run $Y/yices-sat $d/$t.cnf 2>&1 | head -n 1 | cut -c1-40)
  s1=$SECONDS; b=$(timeout $lim $run $Y/yosys-abc -c "read_aiger $d/$t.aig; strash; iprove" 2>&1 | grep -oE "UNSATISFIABLE|SATISFIABLE|UNDECIDED" | tail -n 1)
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(basename $d)" $t "$(sha256sum < $d/$t.aig | cut -c1-16)" "${a:-no answer}" "${b:-no answer}" $((s1 - s0)) $((SECONDS - s1)) >> $out
  rm -f $d/$t.cnf
done; done
echo "end $(date +%T)" >> $out

#!/bin/bash
# sigrok 목록 행마다(시험 하나씩) 시뮬레이션(-DSYNTHESIS) -> 겹침 검사 -> 재생 파이프라인을 돌려, 행마다 READY 여부와 빠질 까닭을 sg_table.tsv 에 적는 스크립트 (inv_prepare.sh 의 사본) (sub2, 12-26)
# usage: CORES=9,11,13 N=3 sg_prepare.sh <work tree> <row list file>
set -u
B=$(cd "$(dirname "$0")/.." && pwd); cd $B; WT=$(realpath "$1"); export CORES=${CORES:-8} WT B ALLPROTO=${ALLPROTO:-$B/allproto}
one() { row=$1; job=sg_$row; t=$(grep -oE '^async def (test_[a-z0-9_]+)' $WT/heldout/sigrok_list/test/test_$row.py | head -1 | awk '{print $3}')
  if ! { [ -f sim/$job/test/tb.vcd ] && grep -q "PASS=1 FAIL=0" sim/$job/done 2>/dev/null; }; then bash tools/sim_sigrok.sh $WT $row $t $job > /dev/null 2>&1; fi
  grep -q "PASS=1 FAIL=0" sim/$job/done 2>/dev/null || { echo -e "$job\t$t\tsimulation did not pass: $(cat sim/$job/done | cut -c1-80)" >> sg_table.tsv; return; }
  ov=$(nice -n 19 taskset -c $CORES python3 tools/overlap_check.py sim/$job/test/tb.vcd $job | awk '{print $6}')
  for n in 0 1 2; do NEG_TRY=$n PIPE_P="nice -n 19 taskset -c $CORES python3" bash tools/pipe_rest.sh $job > log/$job.pipe.txt 2>&1
    grep -q '^PREDICT ' log/$job.pipe.txt && break; grep -q '^NEG_INPUT ' log/$job.pipe.txt || break; done
  rows=$(grep -oE "^BOARDTAB $job [0-9]+" log/$job.pipe.txt | awk '{print $3}')
  s="READY"; grep -q PIPE_DONE log/$job.pipe.txt || s="pipeline did not finish: $(tail -1 log/$job.pipe.txt | cut -c1-80)"
  [ "$s" = READY ] && ! grep -qE "^REPLAY $job SAME" log/$job.pipe.txt && s="the RTL replay of the table differs from the simulation"
  [ "$s" = READY ] && [ -z "$ov" ] && s="overlap check gave no value"
  [ "$s" = READY ] && [ "$ov" != 0 ] && s="shared pin driven by both sides at once with different values in $ov clocks"
  [ "$s" = READY ] && [ "${rows:-0}" -gt 262144 ] && s="table longer than the player: $rows rows"
  echo -e "$job\t$t\t$s\trows ${rows:-?}\ttry $(grep -oE '\(try [0-9]\)' log/$job.pipe.txt | head -1)" >> sg_table.tsv
  [ -n "$ov" ] && grep -q PIPE_DONE log/$job.pipe.txt && rm -f sim/$job/test/tb.vcd; }
export -f one; xargs -a "$2" -P ${N:-1} -I{} bash -c 'one {}'
echo "SG_PREPARE $(grep -c READY sg_table.tsv) of $(wc -l < $2) READY"

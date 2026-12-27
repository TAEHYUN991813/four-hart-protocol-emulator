#!/bin/bash
# 지어낸 프로토콜(5 차)의 시험마다 시뮬레이션(-DSYNTHESIS) -> 겹침 검사 -> 재생 파이프라인을 돌려, 행마다 READY 여부와 빠질 까닭을 inv5_table.tsv 에 적는 스크립트 (sg_prepare.sh 사본) (sub2, 12-26)
# usage: CORES=10,12 N=2 inv5_prepare.sh <stage dir> [tests.tsv]      (tests.tsv: id, test, job, firmware, sha256; default <stage>/tests.tsv)
# Table columns: job, test, status (READY or the reason), rows <n>, try, overlap <clocks both sides enable a pin> differ <clocks
# with different values> bits {pin: clocks}, id. A finished simulation (PASS) is reused. Same rules as sg_prepare.sh; the
# shared-pin rule is differ > 0 (the chip and the test drive a pin at once with different values: the bench shows the chip's
# level, the replay cannot), and every overlap is written in the table.
set -u
B=$(cd "$(dirname "$0")/.." && pwd); cd $B; S=$(realpath "$1"); L=${2:-$S/tests.tsv}; export CORES=${CORES:-10} S B ALLPROTO=${ALLPROTO:-$B/allproto}
one() { IFS=$'\t' read -r id t job _fw _sha <<< "$1"
  if ! { [ -f sim/$job/test/tb.vcd ] && grep -q "PASS=1 FAIL=0 .* ran_by_name 1 " sim/$job/done 2>/dev/null; }; then bash tools/sim_inv5.sh $S/$id $id $t $job > /dev/null 2>&1; fi
  grep -q "PASS=1 FAIL=0 .* ran_by_name 1 " sim/$job/done 2>/dev/null || { echo -e "$job\t$t\tsimulation did not pass: $(cut -c1-90 sim/$job/done 2>/dev/null)\trows ?\ttry -\toverlap ?\t$id" >> inv5_table.tsv; return; }
  o=$(nice -n 19 taskset -c $CORES python3 tools/overlap_check.py sim/$job/test/tb.vcd $job); ov=$(awk '{print $6}' <<< "$o"); oc=$(awk '{print $4}' <<< "$o"); ob=$(cut -d' ' -f8- <<< "$o")
  for n in 0 1 2; do NEG_TRY=$n PIPE_P="nice -n 19 taskset -c $CORES python3" bash tools/pipe_rest.sh $job > log/$job.pipe.txt 2>&1
    grep -q '^PREDICT ' log/$job.pipe.txt && break; grep -q '^NEG_INPUT ' log/$job.pipe.txt || break; done
  rows=$(grep -oE "^BOARDTAB $job [0-9]+" log/$job.pipe.txt | awk '{print $3}')
  s="READY"; grep -q PIPE_DONE log/$job.pipe.txt || s="pipeline did not finish: $(tail -1 log/$job.pipe.txt | cut -c1-80)"
  [ "$s" = READY ] && ! grep -qE "^REPLAY $job SAME" log/$job.pipe.txt && s="the RTL replay of the table differs from the simulation"
  [ "$s" = READY ] && ! grep -qE "^ALLPROTO $job BOARD_OWN_JUDGE:PASS run=$job " log/$job.pipe.txt && s="the RTL capture of the replay does not pass the board judge: $(grep -E "^ALLPROTO $job BOARD" log/$job.pipe.txt | head -1 | grep -oE "states=[0-9/]+ .*" | cut -c1-60)"
  [ "$s" = READY ] && [ -z "$ov" ] && s="overlap check gave no value"
  [ "$s" = READY ] && [ "$ov" != 0 ] && s="the chip and the test drive pin(s) $ob at once with different values in $ov clocks: the bench shows the chip's level, the replay cannot"
  [ "$s" = READY ] && [ "${rows:-0}" -gt 262144 ] && s="table longer than the player: $rows rows"
  echo -e "$job\t$t\t$s\trows ${rows:-?}\ttry $(grep -oE '\(try [0-9]\)' log/$job.pipe.txt | head -1)\toverlap ${oc:-?} differ ${ov:-?} bits ${ob:-?}\t$id" >> inv5_table.tsv
  [ -n "$ov" ] && grep -q PIPE_DONE log/$job.pipe.txt && rm -f sim/$job/test/tb.vcd; }
export -f one; rm -f inv5_table.tsv; tr '\n' '\0' < $L | xargs -0 -P ${N:-1} -I{} bash -c 'one "$1"' _ {}
echo "INV5_PREPARE $(grep -c $'\tREADY\t' inv5_table.tsv) of $(wc -l < $L) READY"

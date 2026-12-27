#!/bin/bash
# 계획의 줄들을 보드 없이 돌리는 실행기: 모사(dapsim) 하나와 보드 스크립트 하나를 띄워 두고, 줄마다 PC 스크립트를 실제 시험과 같은 파일로 부름
# usage: bash jtag_search/sim_plan.sh <plan.tsv> <folder of the results> [options of dapsim]        LINES="<row names>" for some rows only
# DAPSIM=<program> PIN="<taskset ... nice ...>" WORK=<folder for the simulator's files>; the results are in <folder>/run_main/<row>/ like those of the board
set -u
PLAN=$(realpath "$1"); mkdir -p "$2/run_main"; O=$(realpath "$2"); shift 2; K=$(cd "$(dirname "$0")/.." && pwd)
PIN=${PIN:-taskset -c 8 nice -n 19}; DAPSIM=${DAPSIM:-<tmp>/dap/s/dapsim}; OCD=${OCD:?openocd}; PEHOST=${PEHOST:?folder of pehost}
S=$(mktemp -d ${WORK:-<tmp>/dap}/sp.XXXXXX)
mapfile -t L < <(command grep -v '^#' "$PLAN" | command grep -v '^$')
$PIN $DAPSIM out=$S "$@" > $S/dapsim.txt 2>&1 & SIM=$!
for t in $(seq 100); do [ -e $S/tty ] && [ -e $S/host ] && break; sleep 0.1; done
( cd $S && PEHOST=$PEHOST DAP_HOST=$S/host PYTHONPATH=$K/sim exec $PIN python3 -B $K/jtag_search/jfind_board.py ${IMAGES:-$K/jtag_search/images_jfind.json} plain 90000 board.log > $S/board.txt 2>&1 ) & BP=$!
for t in $(seq 300); do [ -e $S/DAP_READY ] && break; sleep 0.1; done
for l in "${L[@]}"; do r=${l%%$'\t'*}; case " ${LINES:-$r} " in *" $r "*) ;; *) continue;; esac
  mkdir -p $O/run_main/$r
  DAP_PATIENCE=100 $PIN timeout $(( ${l##*$'\t'} * 40 )) python3 -B $K/jtag_search/jfind_run.py $S/tty "$l" $O/run_main/$r $OCD $S bash -c > $O/run_main/$r/pc.txt 2>&1
  echo "SIM_ROW $r rc $? $(tail -1 $O/run_main/$r/pc.txt | cut -c1-120)"; done
touch $S/DAP_END; wait $BP; kill $SIM 2>/dev/null; wait $SIM 2>/dev/null
cp $S/board.log $S/board.txt $S/sim.log $O/ 2>/dev/null; tail -1 $O/sim.log; rm -rf $S

#!/bin/bash
# 찾기 시험 한 줄을 보드 없이 돌리는 실행기: 모사(dapsim) + 보드 스크립트(모사 소켓으로) + PC 스크립트를 실제 시험과 같은 파일로 엮음
# usage: bash search/row.sh <plan.tsv> <row name> <folder of the results> [options of dapsim]
# environment: DAPSIM (program), PEHOST (host/ of the repository), OCD (openocd), PIN (prefix, for example "taskset -c 8 nice -n 19")
set -u; K=$(cd "$(dirname "$0")/.." && pwd); PLAN=$1; ROW=$2; O=$3; shift 3
L=$(command grep -P "^$ROW\t" "$PLAN") || { echo "SIM_ROW no row $ROW"; exit 2; }
KEY=$(cut -f2 <<< "$L"); LIMIT=$(cut -f9 <<< "$L"); S=$(mktemp -d <tmp>/dap/row.XXXXXX); mkdir -p "$O"
$PIN $DAPSIM out=$S "$@" > "$O/sim.txt" 2>&1 & SP=$!
for i in $(seq 100); do command grep -q SIM_READY "$O/sim.txt" && break; sleep 0.05; done
( cd $S && PEHOST=$PEHOST DAP_HOST=$S/host PYTHONPATH=$K/sim $PIN python3 -B $K/search/find_board.py $K/search/images_find.json $KEY 3600 board.log > "$O/board.txt" 2>&1 ) & BP=$!
for i in $(seq 200); do [ -f $S/DAP_READY ] && break; sleep 0.05; done
[ -f $S/DAP_READY ] || { echo "SIM_ROW $ROW: board script not ready"; cat "$O/board.txt"; kill $SP $BP; exit 1; }
DAP_PATIENCE=100 $PIN timeout $((LIMIT * 40)) python3 -B $K/search/${RUN:-find_run.py} $S/tty "$L" "$O" $OCD $S bash -c > "$O/pc.txt" 2>&1; RC=$?
touch $S/DAP_END; wait $BP; cp $S/board.log "$O/"
python3 -c "import socket, sys; s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); s.sendall(b'Q\n')" $S/host; wait $SP
cp $S/sim.log "$O/"; [ -f $S/wires.txt ] && mv $S/wires.txt $S/pc.txt <tmp>/dap/ 2>/dev/null; rm -rf $S
echo "SIM_ROW $ROW rc $RC $(tail -1 "$O/pc.txt" | cut -c1-200) | $(tail -1 "$O/sim.log")"

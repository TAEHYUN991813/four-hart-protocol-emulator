#!/bin/bash
# 행마다 모사한 칩을 띄우고 보드에서 쓸 같은 스크립트로 프로그램을 올린 뒤, 이름 공간 안에서 진짜 리눅스의 ping, curl, 크롬을 돌려 보드 실행과 같은 모양의 기록을 남기는 스크립트
# usage: WEBSIM=<program of sim/build.sh> PEHOST=<folder that holds pehost/> PE_DEMO_REAL=<the board's pe_demo.py> bash sim/run_sim.sh <plan.tsv> <folder of the results> [<row> ...]
# Simulated time is 60 to 100 times slower than real time, so the waits of the client scripts are longer here. Nothing else differs.
set -u; K=$(cd "$(dirname "$0")/.." && pwd); PLAN=$1; O=$2; shift 2; ONLY=" $* "; T=${T-taskset -c 7 nice -n 19}
export PEHOST PE_DEMO_REAL WAIT=25 PAGE_LIMIT=500 REFUSE_LIMIT=12 PING_WAIT=10 SETTLE=4
S=$(mktemp -d /dev/shm/websim.XXXXXX); trap 'rm -rf $S' EXIT
mkdir -p "$O/run_main"; cp "$K/chip/images_web.json" "$S/"; cp "$K/chip/images_web.json" "$O/"; head -1 "$PLAN" > "$O/plan.tsv"
while IFS=$'\t' read -r -u 9 plan name key rate set flip rto limit seed kind what; do
  [ "$plan" = plan ] && continue; [ "$ONLY" = "  " ] || [[ "$ONLY" == *" $name "* ]] || continue
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$plan" "$name" "$key" "$rate" "$set" "$flip" "$rto" "$limit" "$seed" "$kind" "$what" >> "$O/plan.tsv"
  D=$O/run_main/$name; rm -rf "$D"; mkdir -p "$D"; rm -f "$S"/K3B_* "$S/host" "$S/tty"
  ( ulimit -v 6000000; exec $T "$WEBSIM" out="$S" ${SIMOPT:-} ) > "$D/sim.txt" 2>&1 & SP=$!
  for i in $(seq 200); do grep -q SIM_READY "$D/sim.txt" && break; sleep 0.1; done
  ( cd "$S" && WEB_HOST=$S/host PYTHONPATH=$K/sim exec $T python3 -B "$K/board/web_board.py" images_web.json "$key" "$limit" "$set" ) > "$D/board.txt" 2>&1 & BP=$!
  for i in $(seq 1200); do [ -f "$S/K3B_READY" ] && break; kill -0 $BP 2>/dev/null || break; sleep 0.1; done
  [ -f "$S/K3B_READY" ] || { echo "SIM_STOP $name: the program did not start"; cat "$D/board.txt"; kill $SP; exit 1; }
  [ "$flip" = - ] && F=- || F=flip=$flip:$seed
  timeout "$limit" $T unshare -Urn bash "$K/pc/ns.sh" "$S/tty" "$rate" "$D" "$F" "$rto" python3 -B "$K/pc/client.py" "$D" "$seed" $kind > "$D/ns.txt" 2>&1
  touch "$S/K3B_END"; wait $BP
  python3 -c "import socket, sys; s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); s.sendall(b'S\n'); print(s.recv(4096).decode().strip()); s.sendall(b'Q\n')" "$S/host" >> "$D/sim.txt"; wait $SP
  echo "SIM_ROW $name $(date +%T) $(tail -1 "$D/ns.txt") $(grep -h 'COUNTS' "$D/board.txt" | cut -d' ' -f2-)"
done 9< "$PLAN"
$T python3 -B "$K/judge_web.py" "$O"

#!/bin/bash
# 모사를 처음부터 끝까지 돌리고, 도는 동안 스크립트가 바뀌지 않았을 때만 판정과 해시를 sim/results 에 남기는 스크립트(보드 실행기가 이 해시를 봄)
# usage: bash sim/keep.sh <folder of the results>        with the variables that run_sim.sh needs
cd "$(dirname "$0")/.."; F="chip/web.pe chip/page.html chip/images_web.json board/web_board.py pc/slip_tun.py pc/ns.sh pc/client.py pc/chrome.sh web_model.py judge_web.py"
rm -f sim/results/scripts.sha256; mkdir -p sim/results; H=$(sha256sum $F)
bash sim/run_sim.sh plan_sim.tsv "$1" | tee "$1.log"
[ "$H" = "$(sha256sum $F)" ] || { echo "KEEP_FAIL a script changed during the simulation"; exit 1; }
grep -E '^(WEB_|    )' "$1.log" > sim/results/judge_sim.txt; tail -1 sim/results/judge_sim.txt | grep -q '^WEB_JUDGE PASS' || { echo "KEEP_FAIL the simulation did not pass"; exit 1; }
echo "$H" > sim/results/scripts.sha256; echo KEEP_OK

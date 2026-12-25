#!/bin/bash
# 3 차 명단을 닫는 순간에 원격 결과를 가져와 표를 다시 만들고, board3 의 행·등록문·해시 목록을 다시 쓰는 스크립트. 닫은 시각은 이 스크립트가 date 로 읽은 값 (sub2, 12-26)
set -eu
W=<work>/GATE/v3v4_20261222/board_rest_v4_20261225; J=<work>; B3=$W/board3
D=$J/02_FPGA_BUILD/zcu104_allproto_play256k_rep_v4_8c316b21_y03_20261223
ssh linux-mini 'cd <home>/jane_sim/b4rest && tar czf - orig rexp play boardtab plan log pipe_summary.tsv $(ls -d sim/*/done)' | tar xzf - -C $W/fetch/lm
WM_STRIP=0 timeout 600 bash $J/GATE/v3v4_20261222/r7_full/wm_ssh.sh window-mini 'cd <home>/jane_sim/b4rest && tar czf - orig rexp play boardtab plan log pipe_summary.tsv overlap.tsv $(ls -d sim/*/done)' | tar xzf - -C $W/fetch/wm 2>/dev/null || true
CLOSE=$(date '+%Y-%m-%d %H:%M:%S %Z')
cd $W && python3 tools/make_table.py $W | tail -1
rm -rf $B3/replay $B3/boardtab $B3/play $B3/plan $B3/rexp $B3/log $B3/PREREG_board_rest3.md $B3/SHA256SUMS_board_rest3.txt
python3 tools/assemble_board3.py $W | grep -E 'TAKE|BOARD3'
python3 tools/assemble_board3.py $W --dry > /dev/shm/left3.txt
cd $B3 && ROWS=rest3_rows.tsv PRECHECK_ONLY=1 REPLAY_OUT=/dev/shm/pre_r3 bash run_replay_rest3_y03.sh $D > /dev/shm/pre_r3.out 2>&1 || { tail -3 /dev/shm/pre_r3.out; exit 1; }
echo "PRECHECK $(tail -1 /dev/shm/pre_r3.out | cut -c1-60) ROWS_OK $(grep -c ROWS_OK /dev/shm/pre_r3.out)"
python3 $W/tools/write_prereg3.py "$CLOSE"
cp $W/table_a.tsv ./table_a.tsv; cp $W/tools/{overlap_check.py,assemble_board3.py,make_negs_rest.py,write_prereg3.py,rebuild_board3.sh} tools/; rm -rf tools/__pycache__
find . -type f ! -name 'SHA256SUMS_board_rest3.txt*' | sort | xargs sha256sum > SHA256SUMS_board_rest3.txt
LC_ALL=C sha256sum -c --quiet SHA256SUMS_board_rest3.txt && echo "REBUILT closed $CLOSE, $(wc -l < SHA256SUMS_board_rest3.txt) files"

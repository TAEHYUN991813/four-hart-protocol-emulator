#!/bin/bash
# 묶음 a 의 대조 단계가 다른 묶음의 파형(uart, modbus, usb, can)을 찾지 못해 멈춘 뒤, 그 파형을 한 폴더에 모아 대조만 다시 내는 스크립트 (sub3, 1225)
# 시뮬레이션은 다시 하지 않음(--rerun 없음: 작업 폴더의 edge log 를 그대로 씀), 보드 캡처와 대조를 함께 냄
set -u
B=/home/th/jane_sim/sigrok_v4
. /home/th/jane_sim/env.sh
export LD_LIBRARY_PATH=$B/root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
export SIGROKDECODE_DIR=$B/root/usr/share/libsigrokdecode/decoders
export SIGROK_CLI=$B/root/usr/bin/sigrok-cli
export PATH=$B/root/usr/bin:$PATH
cd /home/th/jane_sim/trees/sigrok_v4_a || exit 1
rm -rf "${B:?}/work_ctl"; mkdir -p "$B/work_ctl"
cp -a "$B/work_d2/uart" "$B/work_d2/usb" "$B/work_d2/can" "$B/work_c/modbus" "$B/work_ctl/"
cmd=(python3 tools/sigrok_judge.py all uart modbus usb can --ila evidence/board_1110e_selftest/ila --work "$B/work_ctl")
echo "$(date '+%F %T') start ${cmd[*]}" > "$B/run_ctl.log"
taskset -c 20 nice -n 10 "${cmd[@]}" >> "$B/run_ctl.log" 2>&1; rc=$?
echo "$(date '+%F %T') end rc $rc" >> "$B/run_ctl.log"
[ $rc = 0 ] && touch "$B/DONE_ctl" || echo $rc > "$B/FAIL_ctl"

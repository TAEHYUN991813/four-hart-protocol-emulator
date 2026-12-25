#!/bin/bash
# 묶음 d 가 사본에 spec/ 이 없어 eeprom 에서 멈춘 뒤(06:04), 남은 아홉 case 를 코어 23 에서 다시 돌리는 스크립트 (sub3, 1225)
set -u
B=/home/th/jane_sim/sigrok_v4
. /home/th/jane_sim/env.sh
export LD_LIBRARY_PATH=$B/root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
export SIGROKDECODE_DIR=$B/root/usr/share/libsigrokdecode/decoders
export SIGROK_CLI=$B/root/usr/bin/sigrok-cli
export PATH=$B/root/usr/bin:$PATH
cd /home/th/jane_sim/trees/sigrok_v4_d || exit 1
rm -rf "${B:?}/work_d2"; mkdir -p "$B/work_d2"
cmd=(python3 tools/sigrok_judge.py sim eeprom w25q mdio dmx can uart ws2812 i2c usb --work "$B/work_d2" --rerun)
echo "$(date '+%F %T') start ${cmd[*]}" > "$B/run_d2.log"
taskset -c 23 nice -n 10 "${cmd[@]}" >> "$B/run_d2.log" 2>&1; rc=$?
echo "$(date '+%F %T') end rc $rc" >> "$B/run_d2.log"
[ $rc = 0 ] && touch "$B/DONE_d2" || echo $rc > "$B/FAIL_d2"

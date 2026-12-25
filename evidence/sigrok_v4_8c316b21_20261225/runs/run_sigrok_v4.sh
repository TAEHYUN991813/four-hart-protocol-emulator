#!/bin/bash
# linux-mini 에서 sigrok_v4 의 case 를 트리 사본 넷(코어 20 ~ 23)에 나눠 돌리고 요약을 남기는 실행 스크립트 (sub3, 1225)
# usage (linux-mini): bash run_sigrok_v4.sh      -> /home/th/jane_sim/sigrok_v4/work_{a,b,c,d}/, logs run_{a,b,c,d}.log, DONE_{x} / FAIL_{x}
# 나눔은 2026-11-11 결과표의 Sim. s 로 고르게(약 900 s 씩): a 에서 보드 캡처(bit 1110e)와 대조까지 돎(all)
set -u
B=/home/th/jane_sim/sigrok_v4
. /home/th/jane_sim/env.sh
export LD_LIBRARY_PATH=$B/root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
export SIGROKDECODE_DIR=$B/root/usr/share/libsigrokdecode/decoders
export SIGROK_CLI=$B/root/usr/bin/sigrok-cli
export PATH=$B/root/usr/bin:$PATH
declare -A CASES=(
  [a]="rc5 wiegand jtag"
  [b]="cec nec spi swd"
  [c]="dali modbus lin"
  [d]="midi onewire ps2 eeprom w25q mdio dmx can uart ws2812 i2c usb"
)
declare -A CORE=([a]=20 [b]=21 [c]=22 [d]=23)
{ date '+%F %T start'; $SIGROK_CLI --version | head -3; iverilog -V 2>&1 | head -1; python3 -c "import cocotb; print('cocotb', cocotb.__version__)"; } > $B/versions.txt 2>&1
for x in a b c d; do
  (
    T=/home/th/jane_sim/trees/sigrok_v4_$x; cd "$T" || exit 1
    # the core is free when no vvp (a planted-bug control of another session) runs on it in two checks 30 s apart
    c=${CORE[$x]}; free=0; t0=$(date +%s)
    while [ $free -lt 2 ]; do
      if ps -eo psr,comm | awk -v c=$c '$1==c && $2=="vvp"' | grep -q .; then free=0; else free=$((free + 1)); fi
      [ $(( $(date +%s) - t0 )) -gt 7200 ] && { echo "core $c not free after 2 h" > "$B/FAIL_$x"; exit 1; }
      [ $free -lt 2 ] && sleep 30
    done
    echo "$(date '+%F %T') core $c free" > "$B/core_$x.txt"
    rm -rf "${B:?}/work_$x"; mkdir -p "$B/work_$x"
    if [ $x = a ]; then
      cmd=(python3 tools/sigrok_judge.py all ${CASES[$x]} --ila evidence/board_1110e_selftest/ila --work "$B/work_$x" --rerun)
    else
      cmd=(python3 tools/sigrok_judge.py sim ${CASES[$x]} --work "$B/work_$x" --rerun)
    fi
    echo "$(date '+%F %T') start ${cmd[*]}" > "$B/run_$x.log"
    taskset -c ${CORE[$x]} nice -n 10 "${cmd[@]}" >> "$B/run_$x.log" 2>&1; rc=$?
    echo "$(date '+%F %T') end rc $rc" >> "$B/run_$x.log"
    [ $rc = 0 ] && touch "$B/DONE_$x" || echo $rc > "$B/FAIL_$x"
  ) &
done
wait
date '+%F %T all done' >> $B/versions.txt

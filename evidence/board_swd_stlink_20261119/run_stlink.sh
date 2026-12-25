#!/bin/bash
# 칩 SWD target(swd_target_gen)을 ST-Link V2 + OpenOCD 로 속도별로 읽어 DPIDR 를 확인하는 스크립트
# usage: run_stlink.sh [kHz ...]   (기본 480 240 950)
S=/tmp/claude-1000/-home-th/c85835c7-0b76-43fe-85c3-c3330bbdf064/scratchpad; O=$S/openocd/root/usr
# 3차 NPU 보드 MCU 에 물린 ST-Link V2(serial hex 56c3bf71...)는 쓰지 않음(11-19 08:42 사고). 다른 probe 의 serial 을 STLINK_SERIAL 로 줌
[ -z "$STLINK_SERIAL" ] && { echo "STLINK_SERIAL (adapter serial) required"; exit 2; }
case "$STLINK_SERIAL" in 56c3bf71*|*56c3bf71*) echo "refused: NPU board ST-Link"; exit 2;; esac
L=$S/demo/host/stlink_$(date +%m%d_%H%M%S); mkdir -p $L
export LD_LIBRARY_PATH=$(find $S/openocd/root -name "*.so*" -printf '%h\n' | sort -u | paste -sd:)
n=0; for k in ${@:-480 240 950}; do n=$((n+1))
  timeout 20 $O/bin/openocd -s $O/share/openocd/scripts -f interface/stlink-dap.cfg -c "st-link serial $STLINK_SERIAL" \
    -c "transport select dapdirect_swd" -c "adapter speed $k" -c "reset_config none" \
    -c "swd newdap chip cpu -enable" -c "dap create chip.dap -chain-position chip.cpu" \
    -c "init" -c "shutdown" > $L/openocd_$(printf %02d $n)_${k}k.log 2>&1
  echo "$k kHz: $(grep -oE 'Target voltage: [0-9.]+|SWD DPIDR 0x[0-9a-f]+' $L/openocd_$(printf %02d $n)_${k}k.log | paste -sd' ') $(grep -m1 -E '^Error' $L/openocd_$(printf %02d $n)_${k}k.log)"
done
echo "logs $L"

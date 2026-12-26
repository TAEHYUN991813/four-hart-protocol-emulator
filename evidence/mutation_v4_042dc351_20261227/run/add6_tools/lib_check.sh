#!/bin/bash
# pool 의 PC 마다 자리 표의 환경 줄 그대로 시험 라이브러리 셋(cocotbext-i2c, -spi, -uart)이 불러지는지 보는 확인(덧붙임 6). 하나라도 안 되면 종료 코드 1
# usage: lib_check.sh <workers file>
KIT=$(cd "$(dirname "$0")/.." && pwd); SSHW=$KIT/../r5_full/add1_wm/wm_ssh.sh; W=$1; bad=0
echo "# $(date '+%F %T') $(basename "$W"): the environment line of each computer's seats, three imports"
for h in local linux-mini taehyun window-mini; do
  e=$(/usr/bin/grep -E "^(# )?$h [0-9]+ " "$W" | head -n 1 | sed 's/^# //' | cut -d' ' -f5-)
  [ -n "$e" ] || { echo "$h no seat in the table"; continue; }
  c="$e; python3 -B -c 'import cocotb, cocotbext.i2c, cocotbext.spi, cocotbext.uart; from cocotbext.spi.devices.generic import SpiSlaveLoopback; from importlib.metadata import version as v; print(\"LIB_OK cocotb\", v(\"cocotb\"), \"i2c\", v(\"cocotbext-i2c\"), \"spi\", v(\"cocotbext-spi\"), \"uart\", v(\"cocotbext-uart\"))'"
  case $h in local) r=$(bash -c "$c" 2>&1 | tail -n 1);; *) r=$(timeout 60 bash $SSHW $h "$c" 2>&1 | tail -n 1 | tr -d '\r');; esac
  echo "$h $r"; case "$r" in LIB_OK*"i2c 0.1.2 spi 0.6.2 uart 0.1.4"*) ;; *) bad=1;; esac
done
[ $bad = 0 ] && echo LIB_CHECK_PASS || { echo LIB_CHECK_FAIL; exit 1; }

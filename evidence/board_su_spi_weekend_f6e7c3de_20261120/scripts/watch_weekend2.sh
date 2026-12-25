#!/bin/bash
# 주말 SU SPI 무인 시험의 감시(16:41 로거 교체 뒤 판): LONG_END, 보드 프로세스 사망, PC 기록기 사망 중 하나면 끝나고 요약을 남긴다
D=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/40_BOARD_EVIDENCE_20261119/su_spi_weekend
Z="env -u LD_LIBRARY_PATH ssh -o BatchMode=yes -o ConnectTimeout=8 xilinx@<private address>"
for i in $(seq 1 160); do
  timeout 600 tail -f /dev/null
  st=$(timeout 30 $Z 'cd ~/pe_su; grep -c . weekend.log; grep -E "MAPSUM|LONG_END" weekend.log | tail -1; pgrep -f su_spi_weekend.py >/dev/null && echo ALIVE || echo DEAD' 2>&1)
  kill -0 1108582 2>/dev/null && lg=LOGGER_ALIVE || lg=LOGGER_DEAD
  echo "$(date '+%F %T') $lg $(echo $st | tr '\n' ' ')" >> $D/watch.log
  if echo "$st" | grep -q LONG_END || echo "$st" | grep -q DEAD || [ $lg = LOGGER_DEAD ]; then break; fi
done
timeout 60 env -u LD_LIBRARY_PATH scp -q -o BatchMode=yes xilinx@<private address>:pe_su/weekend.log $D/board_weekend.log
grep -E "MAPSUM" $D/board_weekend.log; grep -E "LONG_END|LONG_BAD" $D/board_weekend.log | tail -5; tail -2 $D/watch.log
echo "VCP lines $(grep -c 'SPI ' $D/vcp_weekend.txt)"

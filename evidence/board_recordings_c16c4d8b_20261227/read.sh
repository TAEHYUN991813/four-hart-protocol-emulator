#!/bin/sh
# 보드에서 녹화한 핀(VCD)을 공개 프로그램 sigrok 으로 읽고, 저장해 둔 글과 같은지 견주는 스크립트
# SPDX-License-Identifier: Apache-2.0
# usage: ./read.sh [-s] [launcher|uart|i2c|can|spi_fall|spi_tuned|sd ...]    -s shows what sigrok reads
# needs sigrok-cli and its decoders (Ubuntu: sudo apt-get install sigrok-cli)
cd "$(dirname "$0")" || exit 1
show=0; [ "$1" = -s ] && { show=1; shift; }
SPI="spi:clk=SCK:mosi=MOSI:miso=MISO:cs=CS"
bad=0; n=0
for r in ${@:-uart i2c can spi_fall spi_tuned sd}; do
  case $r in
    uart)  set -- -P uart:rx=TO_CHIP:tx=FROM_CHIP:baudrate=1000000:format=hex -A uart=rx-data:tx-data ;;
    i2c)   set -- -P i2c:scl=SCL:sda=SDA -A i2c=start:repeat-start:address-read:address-write:ack:nack:data-read:data-write:stop ;;
    can)   set -- -P can:can_rx=CAN:nominal_bitrate=500000 -A can=fields ;;
    launcher|spi_*) set -- -P "$SPI" -A spi=mosi-transfer:miso-transfer ;;
    sd)    set -- -P "$SPI,sdcard_spi" -A sdcard_spi ;;
    *)     echo "unknown recording: $r"; exit 2 ;;
  esac
  n=$((n + 1))
  out=$(sigrok-cli -i "$r.vcd" -I vcd "$@" 2>&1)
  [ $show = 1 ] && printf '%s\n' "== $r" "$out"
  if [ -s "$r.txt" ] && [ "$out" = "$(cat "$r.txt")" ]; then echo "$r: $(printf '%s\n' "$out" | wc -l) lines, the same as $r.txt"
  else echo "$r: NOT the same as $r.txt"; bad=$((bad + 1)); fi
done
[ $bad = 0 ] && echo "RECORDINGS PASS ($n read)" || { echo "RECORDINGS FAIL ($bad of $n)"; exit 1; }

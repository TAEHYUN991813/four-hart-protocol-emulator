#!/bin/sh
# 보드에서 녹화한 SWD·JTAG 핀(VCD)을 공개 프로그램 sigrok 으로 읽고, 저장해 둔 글과 같은지 견주는 스크립트
# SPDX-License-Identifier: Apache-2.0
# usage: ./read.sh        needs sigrok-cli and its decoders (Ubuntu: sudo apt-get install sigrok-cli)
cd "$(dirname "$0")" || exit 1
bad=0
one() { out=$(sigrok-cli -i "$1.vcd" -I vcd -P "$2" -A "$3" 2>&1); printf '%s\n' "$out"
  if [ "$out" = "$(cat "$1.txt")" ]; then echo "$1: the same as $1.txt"; else echo "$1: NOT the same as $1.txt"; bad=1; fi; }
one swd swd:swclk=SWCLK:swdio=SWDIO swd
one jtag jtag:tdi=TDI:tdo=TDO:tck=TCK:tms=TMS jtag=bitstring-tdi:bitstring-tdo
[ $bad = 0 ] && echo "RECORDINGS PASS" || { echo "RECORDINGS FAIL"; exit 1; }

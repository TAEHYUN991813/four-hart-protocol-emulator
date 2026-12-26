#!/bin/bash
# G474 진단 프로그램(g474_uart_cause_unit.c)을 이 PC 용으로 컴파일해 F446·S3 전압 모형에 물리고 cause_pc.py 를 끝까지 돌리는 시험(가설이 맞는 경우와 틀린 경우 여럿)
# usage: test_cause.sh [case ...]   (CORE=4 by default, nice 19)
set -eu
K=$(cd "$(dirname "$0")/.." && pwd); T=${EMU_DIR:-/dev/shm/jane_f446dbg/cause_emu}; mkdir -p $T; cd $T; P="taskset -c ${CORE:-4} nice -n 19"
sed 's|^#define REG(a).*|#define REG(a) (Reg{(uint32_t)(a)})|' $K/g474/common.h > common.h
sed -e 's|^#define VREFINT_CAL .*|#define VREFINT_CAL (emu_vrefint_cal())|' -e 's|^#define SP_DR8 .*|#define SP_DR8  REG(SPI1 + 0x0C)|' $K/g474/g474_uart_cause_unit.c > g474_uart_cause_unit.c
if [ -z "${NOBUILD:-}" ]; then cp $K/dev/emu_cause.cpp .
$P g++ -O2 -fpermissive -w -o emu emu_cause.cpp -lutil; fi
run() { local name=$1; shift; rm -f $name.txt ${name}_ev*.txt tty.$name
  env EMU_SECONDS=900 "$@" $P ./emu > tty.$name 2> err.$name & local pid=$! rc=0
  for i in $(seq 50); do [ -s tty.$name ] && break; sleep 0.1; done
  timeout 800 $P python3 -B $K/pc/cause_pc.py $(cat tty.$name) $name.txt ${REL_S:-40} ${QUICK-quick} || rc=$?
  kill $pid 2>/dev/null || true; wait $pid 2>/dev/null || true
  sed "s/^/$name | /" $name.txt | cut -c1-330; echo "$name | exit $rc"; }
[ -n "${BUILD_ONLY:-}" ] && exit 0
for c in ${@:-yes no ones}; do case $c in
  yes)  run yes CHIP_RUN_S=${RUN_S:-3} IDLE_HZ=20000 ;;                       # the hypothesis holds; noise clocks near 1.3 V
  no)   run no CHIP_RUN_S=${RUN_S:-3} SWD_TARGET=0 ;;                          # nobody answers
  ones) run ones CHIP_RUN_S=${RUN_S:-3} J2S_ONES=1 NOISE_MV=20 ;;              # the switch needs 50 ones, no noise clocks: every step of the hypothesis is wrong
esac; done

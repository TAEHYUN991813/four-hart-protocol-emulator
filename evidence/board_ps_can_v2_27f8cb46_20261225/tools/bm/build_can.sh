#!/bin/bash
# ps_can_bm(aarch64 정적, 보드용)과 그 레지스터 모형판(aarch64, qemu 로 실행)을 만드는 빌드 스크립트: embeddedsw canps_v3_6 의 xcanps.c, xcanps_intr.c 를 수정 없이 shim 과 함께 컴파일
set -e
cd "$(dirname "$0")"; mkdir -p build
CS=/tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/canps_v3_6/src; T=/tools/Xilinx/Vitis/2023.1/gnu/aarch64/lin/aarch64-linux; Q=/tools/Xilinx/Vitis/2023.1/data/emulation/qemu/comp/qemu/sysroots/x86_64-petalinux-linux/usr/bin/qemu-aarch64
$T/bin/aarch64-linux-gnu-gcc --sysroot=$T/aarch64-xilinx-linux -O2 -Wall -static -Ishim -I. -I$CS -o build/ps_can_bm ps_can_bm.c ps_bm_io.c $CS/xcanps.c $CS/xcanps_intr.c
$T/bin/aarch64-linux-gnu-gcc --sysroot=$T/aarch64-xilinx-linux -O2 -Wall -static -DPS_BM_FAKE -Ishim -I. -I$CS -o build/ps_can_bm_fake_a64 ps_can_bm.c ps_bm_io.c fake_can.c $CS/xcanps.c $CS/xcanps_intr.c
gcc -O1 -Wall -DPS_BM_FAKE -Ishim -I. -I$CS -o build/ps_can_bm_fake ps_can_bm.c ps_bm_io.c fake_can.c $CS/xcanps.c $CS/xcanps_intr.c   # x86 model build (PRECHECK timing check)
sha256sum $CS/xcanps.c $CS/xcanps_intr.c build/ps_can_bm
for r in 125 250; do printf 'send 123 0 01020304\nsend 1ABCDEF5 1 0102030405060708\nrecv 10\nstatus\nquit\n' | $Q build/ps_can_bm_fake_a64 46875000 $r; printf 'send 7FF 0 aa\nrecv 10\nquit\n' | $Q build/ps_can_bm_fake_a64 46875000 $r loopback; done

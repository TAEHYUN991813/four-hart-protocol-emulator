#!/bin/bash
# ps_iic_bm(aarch64 정적, 보드용)과 x86 모형판을 만드는 빌드 스크립트: embeddedsw iicps_v3_17 의 xiicps.c, xiicps_master.c, xiicps_options.c, xiicps_xfer.c, xiicps_hw.c 를 수정 없이 shim 과 함께 컴파일(INLINE 은 standalone xil_io.h 처럼 inline, 명령줄 -D)
set -e
cd "$(dirname "$0")"; mkdir -p build
ID=/tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/iicps_v3_17/src; T=/tools/Xilinx/Vitis/2023.1/gnu/aarch64/lin/aarch64-linux
SRC="ps_iic_bm.c ps_bm_io.c $ID/xiicps.c $ID/xiicps_master.c $ID/xiicps_options.c $ID/xiicps_xfer.c $ID/xiicps_hw.c"
$T/bin/aarch64-linux-gnu-gcc --sysroot=$T/aarch64-xilinx-linux -O2 -Wall -static -DINLINE=inline -Ishim -I. -I$ID -o build/ps_iic_bm $SRC
gcc -O1 -Wall -DPS_BM_FAKE -DINLINE=inline -Ishim -I. -I$ID -o build/ps_iic_bm_fake $SRC fake_iic.c
sha256sum $ID/xiicps.c $ID/xiicps_master.c $ID/xiicps_options.c $ID/xiicps_xfer.c $ID/xiicps_hw.c build/ps_iic_bm

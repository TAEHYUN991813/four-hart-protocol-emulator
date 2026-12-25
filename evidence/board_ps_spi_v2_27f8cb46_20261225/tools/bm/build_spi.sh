#!/bin/bash
# libps_spi_bm.so(aarch64, 보드용)와 호스트 모형판을 만드는 빌드 스크립트: embeddedsw spips_v3_8 의 xspips.c, xspips_options.c 를 수정 없이 shim 과 함께 컴파일
set -e
cd "$(dirname "$0")"; mkdir -p build
SD=/tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/spips_v3_8/src; T=/tools/Xilinx/Vitis/2023.1/gnu/aarch64/lin/aarch64-linux
$T/bin/aarch64-linux-gnu-gcc --sysroot=$T/aarch64-xilinx-linux -O2 -Wall -shared -fPIC -Ishim -I. -I$SD -o build/libps_spi_bm.so ps_spi_bm.c ps_bm_io.c $SD/xspips.c $SD/xspips_options.c
gcc -O1 -Wall -shared -fPIC -DPS_BM_FAKE -Ishim -I. -I$SD -o build/libps_spi_bm_fake.so ps_spi_bm.c ps_bm_io.c fake_spi.c $SD/xspips.c $SD/xspips_options.c
sha256sum $SD/xspips.c $SD/xspips_options.c build/libps_spi_bm.so
$T/bin/aarch64-linux-gnu-objdump -T build/libps_spi_bm.so | grep -o "GLIBC_[0-9.]*" | sort -u | tr '\n' ' '; echo

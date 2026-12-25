#!/bin/bash
# 저장소에 넣지 않은 AMD 파일 두 개(AXI Quad SPI sim wrapper, glbl.v)를 Vivado 2023.1 로 다시 만들고 md5 를 대조하는 스크립트
# Usage: regen_amd.sh            (needs Vivado 2023.1 and the KD240 board files, see fpga/kd240/build_host.tcl)
set -eu
cd "$(dirname "$(realpath "$0")")"
VIVADO=${XILINX_VIVADO:-/tools/Xilinx/Vivado/2023.1}
source "$VIVADO/settings64.sh" > /dev/null
W=$(realpath ../../fpga)/build/regen_amd    # ignored by git; the next run overwrites it
mkdir -p "$W"
KD240_GEN_ONLY=1 KD240_OUT="$W" vivado -mode batch -nojournal -nolog -source ../../fpga/kd240/build_host.tcl > "$W/gen.log" 2>&1 \
  || { echo "REGEN_FAIL (log $W/gen.log)"; exit 2; }
cp "$W/prj/prj.gen/sources_1/bd/kd240_host_bd/ip/kd240_host_bd_axi_quad_spi_0_0/sim/kd240_host_bd_axi_quad_spi_0_0.vhd" .
cp "$VIVADO/data/verilog/src/glbl.v" .
md5sum -c amd_files.md5 && echo REGEN_OK

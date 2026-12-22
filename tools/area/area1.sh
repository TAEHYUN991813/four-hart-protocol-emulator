#!/bin/bash
# 모듈 하나를 Yosys(OSS CAD Suite) synth -flatten 과 IHP sg13cmos5l typ liberty 로 합성해 셀 면적(µm²)을 내는 면적 측정 스크립트(계획 LINE_UNIT_MERGE_PLAN 7 절과 같은 방법)
# usage: tools/area/area1.sh <top module> <verilog files...>
set -e
TOP=$1; shift
Y=${YOSYS:-yosys}
LIB=${LIB:-$(find "${PDK_ROOT:?set PDK_ROOT (the ciel PDK root) or LIB}" -name sg13cmos5l_stdcell_typ_1p20V_25C.lib | head -1)}
$Y -q -p "read_verilog -sv $*; synth -flatten -top $TOP; dfflibmap -liberty $LIB; abc -liberty $LIB; opt_clean; tee -o /dev/stdout stat -liberty $LIB" 2>&1 | grep -E "Chip area|cells$|DFF|dfr" | head -5

#!/bin/bash
# K3b 용 v4 ZCU104 비트(래퍼만 바꿈: preset 0 + PADS bit 18 에서만 J87-8 로 칩 P1 MISO 구동)를 y03 정상 구역 방식으로 빌드하고 OE·contention·strip 판정까지 하는 실행 스크립트(12-23 sub2 의 것을 12-24 지휘가 v4 src 와 cores.txt 의 코어로 바꿈)
set -u
R=<work>; N=$(cd "$(dirname "$0")" && pwd); V=$R/07_WT/v4_pelper_20261222
source /tools/Xilinx/Vivado/2023.1/settings64.sh
cd $N
{ echo "chip tree: 07_WT/v4_pelper_20261222 $(git -C $V rev-parse HEAD), src tree $(git -C $V rev-parse HEAD^{tree}:src | cut -c1-8): the submitted v4 src 8c316b21 (RTL_REV 0x10)"
  echo "wrapper: source_scratch of zcu104_demo_v2c1c2_886ffd37_y03_20261222 (bit b9921653) with one change, wrapper_k3b.diff: J87-8 (S1) drives pad_out[3] (chip P1) only when pads_spis (preset 0, PADS bit 18, not route_can, not pads_loop) and pad_oe[3]; T = 1 otherwise"
  echo "flow: as b9921653: run_build (pb_board1 X1Y0:X3Y3 CONTAIN_ROUTING, Y3 top 5 rows PROHIBIT, UNUSEDPIN Pullnone, COMPRESS FALSE), replace_edge2.tcl, route_two.tcl (here: every unrouted net), cores 7,9 until 13:35 then 0-4,7,9 (cores.txt), 4 threads, nice 10"
  echo "started $(date '+%F %T')"; git -C $V status --porcelain | head -3; } > built_from.txt
CORES_F=$N/cores.txt; [ -f $CORES_F ] || echo 7,9 > $CORES_F
T() { taskset -c "$(cat $CORES_F)" nice -n 10 "$@"; }   # cores.txt 를 Vivado 를 부를 때마다 다시 읽음(13:35 뒤 0-4 추가)
T vivado -mode batch -nojournal -log build.log -source source_scratch/zcu104_demo/scripts/build.tcl -tclargs $V $N > build.out 2>&1 7>&-
grep -q "^BUILD_OK" build.out || { echo "BUILD_NOT_OK"; grep -m3 -E "ERROR|CRITICAL" build.out; exit 2; }
echo "BUILD_OK $(date +%T) base bit $(md5sum zcu104_demo.bit | cut -c1-8)"
T vivado -mode batch -nojournal -nolog -source replace_edge2.tcl -tclargs $N > replace_edge2.out 2>&1 7>&-
[ -f y03e2_routed.dcp ] || { echo "REPLACE_EDGE2_FAILED"; tail -5 replace_edge2.out; exit 3; }
T vivado -mode batch -nojournal -nolog -source route_two.tcl -tclargs $N > route_two.out 2>&1 7>&-
grep -E "UNROUTED_NETS|^ROUTE |^TIMING" route_two.out | cut -c1-300
[ -f zcu104_demo_e3.bit ] || { echo "ROUTE_TWO_FAILED"; tail -5 route_two.out; exit 4; }
S=$R/BOARD_STAGE_PIPELINE/maps_staging_20261205/scripts/zcu_oe_check.tcl
T vivado -mode batch -nojournal -nolog -source $S -tclargs $N/y03e3_routed.dcp $N/oe_check_e3.txt {j55_io[6]} {j55_io[7]} j87_3 j87_4 j87_6 j87_8 j87_cantx j87_rd > oe_e3.out 2>&1 7>&-
grep -E "j87_8|^OE_CHECK" oe_check_e3.txt | cut -c1-300
python3 $R/ZCU_GUARD_20261127/pmbus_fix_20261222/strip_bit.py zcu104_demo_e3.bit zcu104_demo_e3_strip.bit --pmod > strip_e3.out 2>&1; echo "STRIP rc $?"; tail -4 strip_e3.out
[ -f zcu104_demo_e3_strip.bit ] && md5sum zcu104_demo_e3.bit zcu104_demo_e3_strip.bit
echo "src tree at end $(git -C $V rev-parse HEAD^{tree}:src | cut -c1-8) dirty $(git -C $V status --porcelain | wc -l)"
echo "RUN_K3B_DONE $(date '+%F %T')"

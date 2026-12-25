#!/bin/bash
# ps_hosts 비트(래퍼만 바꿈: preset 7~9 에 PS SPI0/I2C0/CAN0 EMIO)를 K3b 와 같은 y03 정상 구역 방식으로 빌드하고 OE·충돌·strip·뱅크·EMIO 행 확인까지 하는 실행 스크립트(코어 8,9, 지휘 통지 뒤에만)
set -u
R=<work>; P=$(cd "$(dirname "$0")/.." && pwd); V=$R/07_WT/v4_pelper_20261222
N=$R/02_FPGA_BUILD/zcu104_demo_v4ps_8c316b21_y03; mkdir -p $N/source_scratch
[ -e $N/zcu104_demo.bit ] && { echo "BUILD_DIR_NOT_EMPTY $N"; exit 1; }
rm -rf $N/source_scratch/zcu104_demo; cp -r $P/zcu104_demo_ps $N/source_scratch/zcu104_demo
cp $P/build/replace_edge2.tcl $P/build/route_two.tcl $P/build/post_checks.tcl $P/build/contention_check_k3b.py $N/
source /tools/Xilinx/Vivado/2023.1/settings64.sh
cd $N
[ "$(git -C $V rev-parse HEAD^{tree}:src | cut -c1-8)" = 8c316b21 ] || { echo "SRC_NOT_8c316b21"; exit 2; }
{ echo "chip tree: 07_WT/v4_pelper_20261222 $(git -C $V rev-parse HEAD), src tree $(git -C $V rev-parse HEAD^{tree}:src | cut -c1-8) (RTL_REV 0x10)"
  echo "wrapper: $P/zcu104_demo_ps (the K3b wrapper + ps_emio_glue.v; presets 7-9 PS SPI0/I2C0/CAN0 on EMIO; equivalence $P/equiv/equiv_result.txt)"
  echo "flow: as K3b b9921653/e3: run_build (pb_board1 X1Y0:X3Y3 CONTAIN_ROUTING, Y3 top 5 rows PROHIBIT, UNUSEDPIN Pullnone, COMPRESS FALSE), replace_edge2.tcl, route_two.tcl, cores 8,9, 2 threads, -jobs 2, MemoryMax 24G, nice 19"
  echo "started $(date '+%F %T')"; sha256sum source_scratch/zcu104_demo/rtl/*.v source_scratch/zcu104_demo/scripts/build.tcl; } > built_from.txt
T() { systemd-run --user --scope --quiet -p MemoryMax=24G taskset -c 8,9 nice -n 19 "$@"; }
T vivado -mode batch -nojournal -log build.log -source source_scratch/zcu104_demo/scripts/build.tcl -tclargs $V $N > build.out 2>&1 7>&-
grep -q "^BUILD_OK" build.out || { echo "BUILD_NOT_OK"; grep -m5 -E "ERROR|CRITICAL|EMIO PIN MISSING" build.out; exit 2; }
echo "BUILD_OK $(date +%T) base bit $(md5sum zcu104_demo.bit | cut -c1-8) $(grep '^TIMING' build.out)"
T vivado -mode batch -nojournal -nolog -source replace_edge2.tcl -tclargs $N > replace_edge2.out 2>&1 7>&-
[ -f y03e2_routed.dcp ] || { echo "REPLACE_EDGE2_FAILED"; tail -5 replace_edge2.out; exit 3; }
T vivado -mode batch -nojournal -nolog -source route_two.tcl -tclargs $N > route_two.out 2>&1 7>&-
grep -E "UNROUTED_NETS|^ROUTE |^TIMING" route_two.out | cut -c1-300
[ -f zcu104_demo_e3.bit ] || { echo "ROUTE_TWO_FAILED"; tail -5 route_two.out; exit 4; }
S=$R/BOARD_STAGE_PIPELINE/maps_staging_20261205/scripts/zcu_oe_check.tcl
T vivado -mode batch -nojournal -nolog -source $S -tclargs $N/y03e3_routed.dcp $N/oe_check_e3.txt {j55_io[6]} {j55_io[7]} j87_3 j87_4 j87_6 j87_8 j87_cantx j87_rd > oe_e3.out 2>&1 7>&-
grep -E "^OE_CHECK" oe_check_e3.txt | cut -c1-300
T vivado -mode batch -nojournal -nolog -source post_checks.tcl -tclargs $N/y03e3_routed.dcp $N > post_checks.out 2>&1 7>&-
head -1 bank_ports.txt; cat bitgen_props.txt emio_rows.txt
python3 $R/ZCU_GUARD_20261127/pmbus_fix_20261222/strip_bit.py zcu104_demo_e3.bit zcu104_demo_e3_strip.bit --pmod > strip.out 2>&1; echo "STRIP rc $?"; tail -3 strip.out
python3 contention_check_k3b.py --bits map1c,k3b,health_input,idle --presets 0,1,2,3,4,5,6,7,8,9 > contention.txt 2>&1; echo "CONTENTION rc $? $(tail -1 contention.txt)"
O=$P/build; cp built_from.txt build.out route_two.out oe_check_e3.txt bank_ports.txt bitgen_props.txt emio_rows.txt strip.out contention.txt timing_summary.rpt utilization.rpt $O/ 2>/dev/null
[ -f zcu104_demo_e3_strip.bit ] && cp zcu104_demo_e3_strip.bit $O/zcu104_demo_strip.bit && cp zcu104_demo_e3.ltx $O/zcu104_demo.ltx && cp zcu104_demo.xsa $O/ && (cd $O && md5sum zcu104_demo_strip.bit > bit_md5.txt && sha256sum zcu104_demo_strip.bit zcu104_demo.ltx >> bit_md5.txt)
echo "RUN_PS_BUILD_DONE $(date '+%F %T') $(cat $O/bit_md5.txt 2>/dev/null | head -1)"

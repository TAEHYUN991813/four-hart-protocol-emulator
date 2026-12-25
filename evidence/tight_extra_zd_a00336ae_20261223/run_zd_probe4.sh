#!/bin/bash
# linux-mini 에서 게이트 사본 폴더 하나에 tight_extra 판정 파일을 넣고 지연 0 test_zd_probe4 를 돌리는 실행 스크립트
# usage (on linux-mini): run_zd_probe4.sh GL_DIR NETLIST [NL_NAMES]
#   GL_DIR: a gate-level copy prepared like ~/jane_sim/gl/sub3_check_zd2 (src macro tools firmware spec
#           test, test/gate_level_netlist.v made from NETLIST); NETLIST: the netlist whose MD5 picks the
#           hold_ffs table; NL_NAMES: optional nl_names.py holding that table.
# The .py files next to this script are copied into GL_DIR/test. Log: GL_DIR/run_test_zd_probe4.log
set -u
GL_DIR=$1; NETLIST=$2; NL_NAMES=${3:-}
HERE=$(cd "$(dirname "$0")" && pwd)
cp "$HERE"/tight_extra.py "$HERE"/test_zd_probe4.py "$GL_DIR"/test/
cd "$GL_DIR"/test || exit 1
export PATH=/home/linux-mini/jane_sim/iverilog13/bin:/home/linux-mini/jane_sim/venv/bin:$PATH
export PDK_ROOT=/home/linux-mini/jane_sim/pdk_rc1 PDK=ihp-sg13cmos5l CLK_PS=20000 SDF_CORNER=none SDF_FILE=
export NETLIST NL_NAMES
S=$(date +%s)
taskset -c 8-23 nice -n 19 make -B GATES=yes NODUMP=1 COCOTB_TEST_MODULES=test_zd_probe4 COCOTB_TESTCASE=test_zd_probe4 \
    COCOTB_RESULTS_FILE="$GL_DIR"/results_test_zd_probe4.xml > "$GL_DIR"/run_test_zd_probe4.log 2>&1
rc=$?
echo "ZDPROBE4_RUN_DONE rc=$rc wall=$(( $(date +%s) - S ))s" >> "$GL_DIR"/run_test_zd_probe4.log
grep -E "ZDPROBE4|ZDPROBE4_RUN_DONE" "$GL_DIR"/run_test_zd_probe4.log | cut -c1-900
exit $rc

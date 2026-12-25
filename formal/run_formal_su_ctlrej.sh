#!/bin/bash
# shift 장치(pe_pblock)의 프레임 안 CTRL 쓰기 거부 판(ctlrej)을 동기 입력 모델(POSEDGE_IN)로 BMC 하고, 같은 가정의 cover 판으로 가정이 공허하지 않음을 보이는 스크립트
# Usage: run_formal_su_ctlrej.sh [bmc_depth] [cover_depth] [timeout_s]   (logs: ${FORMAL_LOGS:-logs}/su_ctlrej_<timestamp>/)
# Depth 50 BMC takes about 5.5 h and the depth 40 cover about 26 min on one core.
set -u
cd "$(dirname "$(realpath "$0")")"
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-50}; CDEPTH=${2:-40}; TMO=${3:-36000}
L=${FORMAL_LOGS:-logs}/su_ctlrej_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_su_ctlrej_props.sv run_formal_su_ctlrej.sh | tee "$L/src_stamp.txt"
M=$(mktemp -d -p . .ctl.XXXX)
# $3: the extra defines, $4: passes before clk2fflogic (the cover model drops the asserts)
smt() { "$YOSYS" -q -p "read_verilog -formal -DFORMAL -DMULTICLK -DPOSEDGE_IN $3 $1 pe_su_ctlrej_props.sv; prep -top pe_su_ctlrej_props; flatten; $4 clk2fflogic; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1; }
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_pblock.v "$M/pe_pblock.v"
smt "$M/pe_pblock.v" main "" "" || { echo YOSYS_ERR; cat "$L/main.yosys.log"; exit 1; }
smt "$M/pe_pblock.v" cov "-DAB_COVER" "chformal -remove -assert;" || { echo YOSYS_ERR; cat "$L/cov.yosys.log"; exit 1; }
# reachability first (the BMC verdict counts only if every cover of the same assumptions is reached)
timeout "$TMO" "$SMTBMC" -s z3 --presat -c -t "$CDEPTH" "$M/cov.smt2" > "$L/cov.cover.log" 2>&1
r=$(status "$L/cov.cover.log"); echo "SUC_COVER $r (covers a, b, d, e, f, h, i, j, k, l within $CDEPTH)"; [ "$r" = PASS ] || fail=1
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "SUC_BMC $r depth=$DEPTH"; [ "$r" = PASS ] || fail=1
rm -rf "$M"
echo "logs: $L"; [ $fail = 0 ] && echo "SUC_ALL PASS" || { echo "SUC_ALL FAIL"; exit 1; }

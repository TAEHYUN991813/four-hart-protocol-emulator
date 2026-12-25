#!/bin/bash
# 프레임 판정 장치(pe_frule)의 성질을 PDR(무한 길이)과 BMC 로 증명하고, 심은 버그가 반례를 내는지 확인하는 스크립트
# Usage: run_formal_frule.sh [bmc_depth] [timeout_s]   (logs: formal/logs/frule_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
# Tools (formal/README.md): YOSYS, SMTBMC, ABC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}; ABC=${ABC:-yosys-abc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs
for t in "$YOSYS" "$SMTBMC" "$ABC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-20}; TMO=${2:-1800}
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/frule_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_frule_props.sv run_formal_frule.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .fr.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
smt() {  # $1 pe_frule source, $2 tag, $3 extra defines
  "$YOSYS" -q -p "read_verilog -formal -DFORMAL $3 $1 pe_frule_props.sv; prep -top pe_frule_props; flatten; memory_map; opt; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_frule.v "$M/pe_frule.v"
# 1. PDR: unbounded proof of properties 1 to 5. (k-induction is not used: the wrapper's copy
#    of the settings meets the unit's registers only through x_rd at one address a clock, so
#    an induction trace may start from a copy that differs at the other addresses.)
smt "$M/pe_frule.v" main "" || { echo "YOSYS_ERR"; cat "$L/main.yosys.log"; exit 1; }
"$YOSYS" -q -p "read_verilog -formal -DFORMAL $M/pe_frule.v pe_frule_props.sv; prep -top pe_frule_props; flatten; memory_map; opt; async2sync; chformal -cover -remove; setundef -anyseq; opt -keepdc -fast; techmap; opt -fast -nosdff -nodffe; dffunmap; abc -g AND -fast; aigmap; opt_clean; write_aiger -I -B -zinit -map $M/main.aim $M/main.aig" > "$L/main.aig.yosys.log" 2>&1
timeout "$TMO" "$ABC" -c "read_aiger $M/main.aig; fold; strash; pdr -v;" > "$L/main.pdr.log" 2>&1
grep -q "Property proved" "$L/main.pdr.log" && echo "FR_PDR PASS ($(grep -o 'Time = *[0-9.]* sec' "$L/main.pdr.log" | tail -1))" || { echo "FR_PDR FAIL/TIMEOUT"; fail=1; }
# 2. BMC from reset, properties 1 to 5.
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "FR_BMC $r depth=$DEPTH (properties 1 to 5)"; [ "$r" = PASS ] || fail=1
# 3. BMC from reset with property 6 (lane rule n boundary; n up to DEPTH - 2 is reached).
smt "$M/pe_frule.v" lane "-DLANE_PROPS"
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/lane.smt2" > "$L/lane.bmc.log" 2>&1
r=$(status "$L/lane.bmc.log"); echo "FR_BMC_LANE $r depth=$DEPTH (property 6)"; [ "$r" = PASS ] || fail=1
# 4. Planted bugs: each must give a counterexample from reset (BMC).
i=0
while IFS='@' read -r mode from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_frule.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  case $mode in
    bmc)  smt "$M/m$i.v" "m$i" "" ;;
    lane) smt "$M/m$i.v" "m$i" "-DLANE_PROPS" ;;
  esac
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "$mode" "$from" || fail=1
done <<'LIST'
bmc@assign fire\[r\]  = en\[r\] \&\&@assign fire[r]  = 1'b1 \&\&
bmc@f_hit  <= fire \& act_rep;@f_hit  <= fire;
bmc@if (rf_end) begin@if (rf_start) begin
bmc@drop_q <= (drop_q \&\& !rf_start)@drop_q <= (drop_q \&\& !rf_start \&\& !rb_v)
bmc@assign f_rearm = end_rearm || (l_ev \&\& lpat\[5\]);@assign f_rearm = end_rearm || lpat[5];
bmc@2'd2: x_rd = cfg\[x_addr\[3:2\]\];@2'd2: x_rd = cfg[x_addr[1:0]];
lane@(lcnt == lrun - 8'd1)@(lcnt == lrun)
lane@(((ln ^ lpat\[3:2\]) \& lpat\[1:0\]) == 2'd0)@((ln ^ lpat[3:2]) == 2'd0)
LIST
rm -r "${M:?}"
echo "logs: $L"
[ $fail -eq 0 ] && echo "FR_ALL PASS" || { echo "FR_ALL FAIL"; exit 1; }

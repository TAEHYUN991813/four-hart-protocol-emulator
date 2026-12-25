#!/bin/bash
# 주기 펄스 하위 모듈(pe_pulse)의 성질을 k-induction 과 BMC 로 증명하고, 심은 버그가 반례를 내는지 확인하는 스크립트
# Usage: run_formal_pulse.sh [bmc_depth] [timeout_s]   (logs: formal/logs/pulse_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
# Tools (formal/README.md): YOSYS, SMTBMC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-24}; TMO=${2:-1800}
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/pulse_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_pulse_props.sv run_formal_pulse.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .pu.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
smt() {  # $1 pe_pulse source, $2 tag
  "$YOSYS" -q -p "read_verilog -formal -DFORMAL $1 pe_pulse_props.sv; prep -top pe_pulse_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_pulse.v "$M/pe_pulse.v"
# 1. k-induction: unbounded proof of properties 1 to 6.
smt "$M/pe_pulse.v" main || { echo "YOSYS_ERR"; cat "$L/main.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "PULSE_KIND $r (k-induction depth 4, $(grep -o 'induction in step [0-9]*' "$L/main.kind.log" | tail -1))"; [ "$r" = PASS ] || fail=1
# 2. BMC from reset, properties 1 to 6.
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "PULSE_BMC $r depth=$DEPTH (properties 1 to 6)"; [ "$r" = PASS ] || fail=1
# 3. Planted bugs: each must give a counterexample from reset (BMC).
i=0
while IFS='@' read -r from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_pulse.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  smt "$M/m$i.v" "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "bmc, $(grep -o 'Checking assertions in step [0-9]*' "$L/m$i.log" | tail -1)" "$from" || fail=1
done <<'LIST'
assign p_drv  = pls \&\& p_hold \&\& !tx_act;@assign p_drv  = pls \&\& p_hold;
(cnt == per - 20'd1)@(cnt == per)
if (restart || fire) cnt <= 20'd0;@if (fire) cnt <= 20'd0;
hc  <= gap;@hc  <= gap + 16'd1;
hc  <= {8'd0, wid};@hc  <= {8'd0, wid} + 16'd1;
end else if (tx_act \&\& pls) begin@end else if (1'b0) begin
!tx_act \&\& idle_ok \&\& !tx_end;@!tx_act \&\& !tx_end;
wire        rx_rise = rx_frame \&\& !rx_q;@wire        rx_rise = rx_frame;
A_CTL:   ctl        <= x_wd\[4:0\];@A_CTL:   ctl        <= x_wd[4:0] | 5'd1;
LIST
rm -r "$M"
echo "logs: $L"
[ $fail -eq 0 ] && echo "PULSE_ALL PASS" || { echo "PULSE_ALL FAIL"; exit 1; }

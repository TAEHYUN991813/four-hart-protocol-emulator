#!/bin/bash
# shift 장치(pe_pblock) line mode 성질(L3~L6)을 k-induction 과 BMC 로 증명하고 심은 버그가 반례를 내는지 확인하는 스크립트
# Properties L1 to L6 of the line mode (pe_su_line_props.sv, plan section 13).
# Usage: run_formal_su_line.sh [bmc_depth] [timeout_s]   (logs: formal/logs/su_line_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-24}; TMO=${2:-3600}
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/su_line_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_su_line_props.sv run_formal_su_line.sh mutant_lib.sh | tee "$L/src_stamp.txt"
M=$(mktemp -d -p . .sul.XXXX)
smt() { "$YOSYS" -q -p "read_verilog -formal -DFORMAL $1 pe_su_line_props.sv; prep -top pe_su_line_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1; }
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_pblock.v "$M/pe_pblock.v"
smt "$M/pe_pblock.v" main || { echo YOSYS_ERR; cat "$L/main.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 -i -t 6 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "SUL_KIND $r (k-induction depth 6)"; [ "$r" = PASS ] || fail=1
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "SUL_BMC $r depth=$DEPTH"; [ "$r" = PASS ] || fail=1
# planted bugs: each must give a counterexample: bmc = from reset within DEPTH; kind = the
# k-induction fails (the bug needs more clocks than DEPTH to show from reset, for example a
# frame of 64 received bytes)
i=0
while IFS='#' read -r mode from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_pblock.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  smt "$M/m$i.v" "m$i"
  if [ "$mode" = kind ]; then
    timeout "$TMO" "$SMTBMC" -s z3 -i -t 6 "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  else
    timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  fi
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "$mode" "$from" || fail=1
done <<'LIST'
bmc#          if (fpos\[0\]) fb_raddr <= fb_raddr + 6'd1;#          fb_raddr <= fb_raddr + 6'd1;
kind#  wire        r_room   = (rx_len\[10:1\] < {3'd0, r_lim});#  wire        r_room   = (rx_len\[10:1\] <= {3'd0, r_lim});
bmc#  wire        fb_tx  = lcfg\[7\], fb_rx#  wire        fb_tx  = 1'b1, fb_rx
bmc#(tfull || fpush_s)#(tfull)
bmc#          if (cbits <= 6'd8) fst <= f_end;#          if (cbits <= 6'd16) fst <= f_end;
bmc#  wire \[31:0\] crc_fin = ca_free ? crc :#  wire [31:0] crc_fin = ca_free ? crc ^ 32'd1 :
bmc#          if (fpre == 4'd1) fst <= 3'd2;#          if (fpre == 4'd2) fst <= 3'd2;
bmc#  wire        cfg_ok = cfg_we \&\& !fb_go \&\& !fb_busy \&\& !cfg_hold;#  wire        cfg_ok = cfg_we \&\& !fb_go \&\& !cfg_hold;
bmc#fb_go \&\& fb_tx \&\& !fb_busy \&\& !fb_we#fb_go \&\& fb_tx \&\& !fb_we
bmc#  wire        hl_ok  = hl_we \&\& !fb_go \&\& !fb_busy \&\& !cfg_hold;#  wire        hl_ok  = hl_we \&\& !fb_go \&\& !cfg_hold;
bmc#          fst <= imm_l ? 3'd5 :#          fst <= 1'b0 ? 3'd5 :
kind#  wire        r_room   = (rx_len\[10:1\] < {3'd0, r_lim});#  wire        r_room   = 1'b1;
bmc#        if (r_room) begin fb_we <= 1'b1; fb_waddr <= rx_len\[6:1\]; fb_wdata <= {rlo, 8'h00}; end#        begin fb_we <= 1'b1; fb_waddr <= rx_len[6:1]; fb_wdata <= {rlo, 8'h00}; end
bmc#      if (!fb_wbusy) fb_we <= 1'b0;#      if (!fb_wbusy) fb_we <= 1'b0; else fb_waddr <= fb_waddr + 6'd1;
bmc#        if (f_tail2) fst <= 3'd0;#        if (f_tail2) fst <= 3'd7;
bmc#        fpre  <= f_e0 ? pre_n - {3'd0, pre_n != 4'd0} : pre_n;#        fpre  <= pre_n;
bmc#go_ok \&\& fast \&\& pre_on#go_ok \&\& pre_on
LIST
rm -rf "$M"
echo "logs: $L"; [ $fail = 0 ] && echo "SUL_ALL PASS" || { echo "SUL_ALL FAIL"; exit 1; }

#!/bin/bash
# Protocol Block 핀 P4/P5 의 비간섭(P1)과 충돌 가시성(P2)을, pe_pad.v 와 그 입력 조합의 모델(pe_core.v·project.v 줄을 베낌, 글자 일치로 낡음 감시)에서 k-induction 과 BMC 로 증명하는 스크립트(칩 전체판 run_formal_pad_pb.sh 의 무한 깊이 보완)
# Usage: run_formal_pad_pb_model.sh [bmc_steps] [timeout_s]   (logs: formal/logs/pad_pb_<timestamp>/)
# One step is half a clock. Prints PADPBM_KIND (k-induction depth 8), PADPBM_BMC and one MUTANT line
# per planted bug, then PADPBM_ALL. MODEL_STALE: a source line the model copies has changed.
# The formal side of test_spw_pb_concurrent_pads (docs/spacewire.md): P1 is the basis of its
# main run, P2 with m1 the evidence that a collision on a Protocol Block pin is seen.
cd "$(dirname "$0")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}; DEPTH=${1:-24}; TMO=${2:-1800}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs (0.9 has no cutpoint -blackbox)
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch).
L=${FORMAL_LOGS:-logs}/pad_pb_model_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
"$YOSYS" -V | head -1 | tee "$L/yosys_version.txt"  # the Yosys this run used
python3 src_stamp.py ../src pe_pad_pb_model_props.sv run_formal_pad_pb_model.sh mutant_lib.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
# the pad inputs of pe_pad_pb_model_props.sv are a copy of these lines; stop if one of them changed
stale=0
while IFS='|' read -r f line; do
  grep -Fxq -- "$line" "../src/$f" || { echo "MODEL_STALE $f: $line"; stale=1; }
done <<'MODEL'
project.v|  wire [7:0]  pb_low1 = (su_oe & ~su_v1) | (su1_oe & ~su1_v1);
project.v|  wire [7:0]  pb_low2 = (su_oe & ~(su_v1 ^ su_flip)) | (su1_oe & ~(su1_v1 ^ su1_flip));
project.v|  wire [7:0]  pb_oe   = su_oe | su1_oe;
project.v|      .peer_low (c1_low | pb_low1),
project.v|      .peer_high(c1_high | (pb_oe & ~pb_low1)),
project.v|      .peer_oe  (c1_oe | pb_oe),
project.v|      .pb_oe    (pb_oe),
project.v|      .pb_flip  (pb_low1 ^ pb_low2),
project.v|      .other_low(c1_low),
pe_core.v|  wire [7:0] drive_low  = own_low | peer_low;
pe_core.v|  wire [7:0] drive_high = own_high | peer_high;
pe_core.v|  wire [7:0] want_out   = soft_rst ? 8'd0 : (drive_high & ~drive_low);
pe_core.v|  wire [7:0] want_oe    = soft_rst ? 8'd0 : (own_oe | peer_oe);
pe_core.v|      .pb_oe     (soft_rst ? 8'd0 : pb_oe),
pe_core.v|      .pb_flip   (pb_flip),
pe_core.v|      .others_low(own_low | other_low),
MODEL
[ $stale = 0 ] || { echo "PADPBM_ALL FAIL (MODEL_STALE)"; exit 1; }
M=$(mktemp -d -p . .padpbm.XXXX)
trap 'rm -rf "$M"' EXIT
cp ../src/pe_pad.v "$M/pe_pad.v"; cp pe_pad_pb_model_props.sv "$M/props.sv"
smt() { "$YOSYS" -q -p "read_verilog -formal $1 $2; prep -top pe_pad_pb_model_props; flatten; clk2fflogic; opt_clean; write_smt2 -wires $M/$3.smt2" > "$L/$3.yosys.log" 2>&1; }
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
smt "$M/pe_pad.v" "$M/props.sv" main || { echo "YOSYS_ERR"; cat "$L/main.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 -i -t 8 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "PADPBM_KIND $r (k-induction depth 8 steps)"; [ "$r" = PASS ] || fail=1
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "PADPBM_BMC $r steps=$DEPTH (P1, P2)"; [ "$r" = PASS ] || fail=1
# planted bugs (file: pe_pad.v of src/, or props = the model of the project.v wiring in
# pe_pad_pb_model_props.sv); each must give a counterexample within DEPTH steps:
# m1 the flip no longer spares a pin somebody pulls low (P2), m2 core 1's low[3] reaches P4 (P1),
# m3 (pe_pad.v itself) the pad flip-flop of P4 takes the wanted value of P3 (P1)
i=0
while IFS='#' read -r file from to; do
  i=$((i+1))
  case "$file" in pe_pad.v) orig=../src/pe_pad.v;; props) orig=pe_pad_pb_model_props.sv;; esac
  mut_apply $i "$orig" "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  if [ "$file" = props ]; then smt "$M/pe_pad.v" "$M/m$i.v" "m$i"; else smt "$M/m$i.v" "$M/props.sv" "m$i"; fi
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  a=$(grep -o "props.sv:[0-9]*\|m$i.v:[0-9]*" "$L/m$i.log" 2>/dev/null | head -1)
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "bmc, $file${a:+, $a}" "$from" || fail=1
done <<'LIST'
pe_pad.v#  wire \[7:0\] flip       = pb_oe \& pb_flip \& ~others_low \& ~(up_first | down_first);#  wire [7:0] flip       = pb_oe \& pb_flip \& ~(up_first | down_first);
props#  wire \[7:0\] c1_low_m = c1_low; #  wire [7:0] c1_low_m = {c1_low[7:5], c1_low[3], c1_low[3:0]}; 
pe_pad.v#      pin_out <= (want_out | down_first) ^ pin_x;#      pin_out <= ({want_out[7:5], want_out[3], want_out[3:0]} | down_first) ^ pin_x;
LIST
echo "logs: $L"; [ $fail = 0 ] && echo "PADPBM_ALL PASS" || { echo "PADPBM_ALL FAIL"; exit 1; }

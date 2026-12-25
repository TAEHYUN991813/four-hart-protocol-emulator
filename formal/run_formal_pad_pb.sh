#!/bin/bash
# 칩 전체(실제 project.v, pe_core.v, pe_pad.v)에서 Protocol Block 핀 P4/P5 의 비간섭(P1)과 core 1 충돌 가시성(P2)을 BMC 와 k-induction 으로 확인하고, 실제 RTL 에 심은 버그 셋이 반례를 내는지 보는 스크립트
# Usage: run_formal_pad_pb.sh [bmc_steps] [timeout_s]   (logs: formal/logs/pad_pb_<timestamp>/)
# One step is half a clock. Prints PADPB_BMC and one MUTANT line per planted bug, then PADPB_ALL
# (KIND=k adds a k-induction attempt; on the whole chip it did not close at depth 8, the
# unbounded proof is run_formal_pad_pb_model.sh on pe_pad.v with a copied model of its inputs). The formal side of test_spw_pb_concurrent_pads (docs/spacewire.md): P1 is the
# basis of its main run, P2 with m1 the evidence that a collision on a Protocol Block pin is
# seen. Cut points (free outputs): u_pblock, u_pblock1 (the second Protocol Block, core 1), u_core1 and
# the own pin drives of pe_core (core 0's harts); everything else is src/ as it is. CUT_MISSING: a cut point names nothing any more.
cd "$(dirname "$0")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}; DEPTH=${1:-24}; TMO=${2:-3600}; KIND=${KIND:-0}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs (0.9 has no cutpoint -blackbox)
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch).
L=${FORMAL_LOGS:-logs}/pad_pb_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
"$YOSYS" -V | head -1 | tee "$L/yosys_version.txt"  # the Yosys this run used
python3 src_stamp.py ../src pe_pad_pb_props.sv run_formal_pad_pb.sh mutant_lib.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .padpb.XXXX)
trap 'rm -rf "$M"' EXIT
PROBES=$(sed -n 's|^ *// probe \([^ ]*\) \+\([^ ]*\) *$|connect -nomap -set \1 \2|p' pe_pad_pb_props.sv)
TOP=tt_um_taehyun9999_protocol_emulator
smt() {  # $1 RTL folder, $2 tag -> $M/$2.smt2
  { echo "read_verilog $(ls "$1"/*.v | tr '\n' ' ')"
    echo "read_verilog -formal -sv pe_pad_pb_props.sv"
    echo "hierarchy -check -top pe_pad_pb_props"
    echo "proc"
    echo "select -assert-count 1 $TOP/u_pblock"; echo "select -assert-count 1 $TOP/u_pblock1"; echo "select -assert-count 1 $TOP/u_core1"
    echo "select -assert-count 3 pe_core/w:own_low pe_core/w:own_high pe_core/w:own_oe"
    echo "cutpoint -blackbox"
    echo "cutpoint $TOP/u_pblock $TOP/u_pblock1 $TOP/u_core1"
    echo "cutpoint pe_core/w:own_low pe_core/w:own_high pe_core/w:own_oe"
    echo "flatten"
    echo "cd pe_pad_pb_props"; echo "$PROBES"; echo "cd .."
    echo "prep -top pe_pad_pb_props"
    echo "check -assert"
    echo "clk2fflogic"; echo "opt_clean"
    echo "write_smt2 -wires $M/$2.smt2"; } > "$M/$2.ys"
  "$YOSYS" -q "$M/$2.ys" > "$L/$2.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
smt ../src main || { grep -q "select -assert-count" "$L/main.yosys.log" && echo "CUT_MISSING"; echo "YOSYS_ERR"; tail -5 "$L/main.yosys.log"; exit 1; }
if [ "$KIND" -gt 0 ]; then
  timeout "$TMO" "$SMTBMC" -s z3 -i -t "$KIND" "$M/main.smt2" > "$L/main.kind.log" 2>&1
  r=$(status "$L/main.kind.log"); echo "PADPB_KIND $r (k-induction depth $KIND steps, information)"
fi
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "PADPB_BMC $r steps=$DEPTH (P1, P2)"; [ "$r" = PASS ] || fail=1
# planted bugs in src/ itself, each must give a counterexample within DEPTH steps:
# m1 pe_pad.v: the flip no longer spares a pin somebody pulls low (P2)
# m2 project.v: core 1's low[3] reaches P4 through peer_low (P1, P2)
# m3 pe_pad.v: the pad flip-flop of P4 takes the wanted value of P3 (P1, P2)
i=0
while IFS='#' read -r file from to; do
  i=$((i+1))
  rm -rf "$M/s$i"; cp -r ../src "$M/s$i"
  mut_apply $i "../src/$file" "$M/s$i/$file" "s/$from/$to/" || { fail=1; continue; }
  smt "$M/s$i" "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  a=$(grep -o "pe_pad_pb_props.sv:[0-9]*" "$L/m$i.log" 2>/dev/null | head -1)
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "bmc, $file${a:+, $a}" "$from" || fail=1
done <<'LIST'
pe_pad.v#  wire \[7:0\] flip       = pb_oe \& pb_flip \& ~others_low \& ~(up_first | down_first);#  wire [7:0] flip       = pb_oe \& pb_flip \& ~(up_first | down_first);
project.v#      .peer_low (c1_low | pb_low1),#      .peer_low ({c1_low[7:5], c1_low[3], c1_low[3:0]} | pb_low1),
pe_pad.v#      pin_out <= (want_out | down_first) ^ pin_x;#      pin_out <= ({want_out[7:5], want_out[3], want_out[3:0]} | down_first) ^ pin_x;
LIST
echo "logs: $L"; [ $fail = 0 ] && echo "PADPB_ALL PASS" || { echo "PADPB_ALL FAIL"; exit 1; }

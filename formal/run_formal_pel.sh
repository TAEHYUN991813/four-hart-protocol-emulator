#!/bin/bash
# pe_pel 의 발사 규칙 다섯 가지와 넘침 없는 추정기 갱신을 k-induction(무한 길이)과 BMC 로 증명하고, 심은 버그 8개(발사 hart 고정, 12 bit err, 14 bit dph_x, 좁은 창 포함)가 반례를 내는지 확인하는 스크립트
# Usage: run_formal_pel.sh [bmc_depth] [timeout_s]   (logs: formal/logs/pel_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
# Tools (formal/README.md): YOSYS, SMTBMC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-24}; TMO=${2:-900}
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/pel_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_pel_props.sv run_formal_pel.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .pel.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
READ="read_verilog -formal -DFORMAL"
smt() {  # $1 pe_pel source, $2 tag  -> $M/$2.smt2
  "$YOSYS" -q -p "$READ $1 pe_pel_props.sv; prep -top pe_pel_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
# 1. k-induction: unbounded proof of the six properties plus their strengthening.
smt ../src/pe_pel.v main || { echo "YOSYS_ERR"; cat "$L/main.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "PEL_KIND $r (k-induction depth 4, $(grep -o 'induction in step [0-9]*' "$L/main.kind.log" | tail -1))"; [ "$r" = PASS ] || fail=1
# 2. BMC from reset to DEPTH: base case with a larger bound.
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "PEL_BMC $r depth=$DEPTH"; [ "$r" = PASS ] || fail=1
# 3. Planted bugs: each must break the k-induction proof.
i=0
while IFS='|' read -r from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_pel.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  smt "$M/m$i.v" "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/m$i.smt2" > "$L/m$i.kind.log" 2>&1
  r=$(status "$L/m$i.kind.log"); [ "$r" = FAIL ] && echo "MUTANT $i caught (k-induction)" || { echo "MUTANT $i SURVIVED ($r)"; fail=1; }
done <<'LIST'
wire arm_acc = arm \&\& !pend \&\& locked \&\& !cancel;|wire arm_acc = arm \&\& !pend \&\& !cancel;
wire hit  = pend \&\& !cancel \&\& (rem == REM_HIT);|wire hit  = pend \&\& !cancel \&\& (rem == REM_HIT - 17'sd1);
(tsl\[15:1\] >= per\[22:8\]);|(tsl[15:2] >= per[22:8]);
fire    <= hit;|fire    <= hit || past;
fire_hart <= arm_hart;|fire_hart <= {1'b0, arm_hart[0]};
wire signed \[12:0\] err_per    = .*;|wire signed [11:0] err_12 = $signed({d[3:0], 8'd0}) - $signed({4'd0, per[7:0]}); wire signed [12:0] err_per = {err_12[11], err_12};
wire signed \[15:0\] dph_x      =|wire signed [13:0] dph_x      =
(d\[15:3\] == 13'd0)|(d[15:2] == 14'd0)
LIST
rm -r "$M"
echo "logs: $L"
[ $fail -eq 0 ] && echo "PEL_ALL PASS" || { echo "PEL_ALL FAIL"; exit 1; }

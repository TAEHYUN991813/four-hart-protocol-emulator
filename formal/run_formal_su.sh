#!/bin/bash
# shift 장치(pe_pblock)의 성질을 k-induction 과 BMC 로 증명하고, 심은 버그가 반례를 내는지 확인하는 스크립트
# Usage: run_formal_su.sh [bmc_depth] [timeout_s]   (logs: formal/logs/su_<timestamp>/)
# SU_YS (environment): Yosys commands put before prep, as run_formal_su_adv0.sh does with
# 'chparam -set ADV 0 pe_pblock;' to check the second Protocol Block; unset: pe_pblock as written (ADV 1).
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
# Tools (formal/README.md): YOSYS, SMTBMC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-20}; TMO=${2:-3600}
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/su_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_su_props.sv run_formal_su.sh mutant_lib.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .su.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
smt() {  # $1 pe_pblock source, $2 tag, $3 extra defines
  "$YOSYS" -q -p "read_verilog -formal -DFORMAL $3 $1 pe_su_props.sv; ${SU_YS:-}prep -top pe_su_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_pblock.v "$M/pe_pblock.v"
# 1. k-induction step: unbounded proof of properties 1 to 4 (base case in 2).
smt "$M/pe_pblock.v" main "" || { echo "YOSYS_ERR"; cat "$L/main.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "SU_KIND $r (k-induction depth 4, $(grep -o 'induction in step [0-9]*' "$L/main.kind.log" | tail -1))"; [ "$r" = PASS ] || fail=1
# 2. BMC from reset, properties 1 to 4 without any assumption: the base case of 1.
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "SU_BMC $r depth=$DEPTH (properties 1 to 4)"; [ "$r" = PASS ] || fail=1
# 3. BMC from reset, properties 1 to 5 (5 = stuffing, with its assumptions).
smt "$M/pe_pblock.v" stuff "-DSTUFF_PROPS"
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/stuff.smt2" > "$L/stuff.bmc.log" 2>&1
r=$(status "$L/stuff.bmc.log"); echo "SU_BMC_STUFF $r depth=$DEPTH (with the stuffing property)"; [ "$r" = PASS ] || fail=1
# 4. Planted bugs: each must give a counterexample (k-induction for 1 to 4, BMC for 5).
i=0
while IFS='|' read -r mode from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_pblock.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  if [ "$mode" = kind ]; then
    smt "$M/m$i.v" "m$i" ""
    timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  else
    smt "$M/m$i.v" "m$i" "-DSTUFF_PROPS"
    timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  fi
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "$mode" "$from" || fail=1
done <<'LIST'
kind|wire \[7:0\] up_first   = ~pin_oe|wire [7:0] up_first   = 8'd0 \& ~pin_oe
kind|wire \[7:0\] down_first =  pin_oe|wire [7:0] down_first = 8'd0 \&  pin_oe
kind|wire on  = en \&\& (mode != M_OFF) \&\& !clear;|wire on  = en \&\& !clear;
kind|if (tpop) trp <= trp + 1'b1;|if (tpop) trp <= trp;
kind|wire        rspace = !rfull|wire        rspace = 1'b1
kind|if (rp_v \&\& !rspace \&\& !fb_rx \&\& !fr_drop \&\& !rmerge) over <= 1'b1;|if (1'b0) over <= 1'b1;
kind|ucnt  <= ucnt - 9'd1;|ucnt  <= ucnt - 9'd2;
kind|xc    <= acc_rs ? f0_c : f_c;|xc    <= 1'b0;
bmc| \& ~rel_first;|;
kind| nb_kind <= 2'd0;|
bmc|wire unit2    = hm|wire unit2    = 1'b1; wire unit2_x = hm
bmc|wire seg_last = ph|wire seg_last = ph ? 1'b1 : one_seg_n; wire seg_unused = ph
bmc|wire       need_st = st_on \&\& (run_a == stn);|wire       need_st = st_on \&\& (run_a == stn + 4'd1);
kind|  wire        rpop_e = (rpop \&\& (rr_h == 4'd0))|  wire        rpop_e = (rpop \&\& (1'b1))
kind|({rp_h, rp_d} == r_tail)|1'b1
LIST
rm -r "$M"
echo "logs: $L"
[ $fail -eq 0 ] && echo "SU_ALL PASS" || { echo "SU_ALL FAIL"; exit 1; }

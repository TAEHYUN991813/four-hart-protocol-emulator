#!/bin/bash
# shift 장치(pe_pblock)의 반 clock 단위와 finit 을 허용한 stuffing, pad, 단위 길이(4h) 성질을 BMC 로 증명하고 심은 버그가 반례를 내는지 확인하는 스크립트
# Usage: run_formal_su_hm.sh [bmc_depth] [timeout_s]   (logs: formal/logs/su_hm_<timestamp>/)
# SU_YS (environment): Yosys commands put before prep, as run_formal_su_adv0.sh does with
# 'chparam -set ADV 0 pe_pblock;' to check the second Protocol Block; unset: pe_pblock as written (ADV 1).
# G4 follow-up (plan 22.1): pe_su_props.sv with HM_PROPS (CLKC bit 1, finit sel 29/30 and W = 0
# allowed; line settings and raw entries not written) and STUFF_PROPS, then with HM_UNIT
# (property 4h: half-clock unit lengths, CTRL and unit settings written between frames).
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-24}; TMO=${2:-10800}
# 4h (HM_UNIT) is slow: step 14 at 47 min, step 15 not done in 3 h (load 30, 2026-11-25), so
# its BMC stops at DEPTH_UNIT; its planted bugs are caught well within it (7 s to 12 min)
DEPTH_UNIT=${DEPTH_UNIT:-14}
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/su_hm_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_su_props.sv run_formal_su_hm.sh mutant_lib.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .suhm.XXXX)
smt() {  # $1 pe_pblock source, $2 tag, $3 defines
  "$YOSYS" -q -p "read_verilog -formal -DFORMAL $3 $1 pe_su_props.sv; ${SU_YS:-}prep -top pe_su_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_pblock.v "$M/pe_pblock.v"
DS="-DSTUFF_PROPS -DHM_PROPS"; DU="-DHM_PROPS -DHM_UNIT"
smt "$M/pe_pblock.v" stuff "$DS" || { echo "YOSYS_ERR"; cat "$L/stuff.yosys.log"; exit 1; }
smt "$M/pe_pblock.v" unit "$DU" || { echo "YOSYS_ERR"; cat "$L/unit.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/stuff.smt2" > "$L/stuff.bmc.log" 2>&1 &
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH_UNIT" "$M/unit.smt2" > "$L/unit.bmc.log" 2>&1 &
wait
r=$(status "$L/stuff.bmc.log"); echo "SUH_BMC_STUFF $r depth=$DEPTH (properties 1 to 5, half-clock units and finit allowed)"; [ "$r" = PASS ] || fail=1
r=$(status "$L/unit.bmc.log"); echo "SUH_BMC_UNIT $r depth=$DEPTH_UNIT (properties 1 to 4 and 4h)"; [ "$r" = PASS ] || fail=1
# planted bugs: stuff = with STUFF_PROPS, unit = with HM_UNIT; each must give a counterexample
i=0
while IFS='#' read -r mode from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_pblock.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  if [ "$mode" = stuff ]; then smt "$M/m$i.v" "m$i" "$DS"; d=$DEPTH; else smt "$M/m$i.v" "m$i" "$DU"; d=$DEPTH_UNIT; fi
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$d" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "$mode" "$from" || fail=1
done <<'LIST'
stuff#divi == 8'd0 || divi >= 8'd4)#divi == 8'd0 || divi >= 8'd2)
stuff#wire        hme    = act ? hm_f : hm;#wire        hme    = hm;
unit#hrem - 10'd2 + hn_base + {9'd0, acc_rs ? f0_c : f_c}#hrem - 10'd2 + hn_base
unit#wire        t_ini  = start_m ||#wire        t_ini  = start_m; wire t_ini_x = start_m ||
LIST
rm -r "$M"
echo "logs: $L"
[ $fail -eq 0 ] && echo "SUH_ALL PASS" || { echo "SUH_ALL FAIL"; exit 1; }

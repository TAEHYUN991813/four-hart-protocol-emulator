#!/bin/bash
# shift 장치(pe_pblock)의 직결 시프트 모드(seg1, 4f) 성질 F1~F3 을 BMC, cover 로 확인하고 심은 버그가 반례를 내는지 보는 스크립트(초안)
# Usage: run_formal_su_fast.sh [bmc_depth] [timeout_s]   (logs: ${FORMAL_LOGS:-logs}/su_fast_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"
for t in "$YOSYS" "$SMTBMC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-16}; TMO=${2:-3600}; TDEPTH=${TDEPTH:-20}
L=${FORMAL_LOGS:-logs}/su_fast_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_su_fast_props.sv run_formal_su_fast.sh mutant_lib.sh | tee "$L/src_stamp.txt"
M=$(mktemp -d -p . .sup.XXXX)
smt() { "$YOSYS" -q -p "read_verilog -formal -DFORMAL $3 $1 pe_su_fast_props.sv; prep -top pe_su_fast_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1; }
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_pblock.v "$M/pe_pblock.v"
smt "$M/pe_pblock.v" main "" || { echo YOSYS_ERR; cat "$L/main.yosys.log"; exit 1; }
smt "$M/pe_pblock.v" quiet "-DQUIET_SETTINGS" || { echo YOSYS_ERR; cat "$L/quiet.yosys.log"; exit 1; }
# F2, F3 with every write free; F1 with the quiet-settings assumption (BMC only in this draft:
# the k-induction of the direct stage needs invariants that are not written yet)
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "SUF_BMC_F2F3 $r depth=$DEPTH"; [ "$r" = PASS ] || fail=1
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/quiet.smt2" > "$L/quiet.bmc.log" 2>&1
r=$(status "$L/quiet.bmc.log"); echo "SUF_BMC_F1 $r depth=$DEPTH"; [ "$r" = PASS ] || fail=1
timeout "$TMO" "$SMTBMC" -s z3 --presat -c -t "$DEPTH" "$M/quiet.smt2" > "$L/quiet.cover.log" 2>&1
r=$(status "$L/quiet.cover.log"); echo "SUF_COVER $r (two direct bits in a row within $DEPTH)"; [ "$r" = PASS ] || fail=1
# every write free: the covers that need a write inside a frame (the F2 (b) switch, O1, pair_tx
# turned on with the one-segment table) and two direct bits in a row must all be reached
timeout "$TMO" "$SMTBMC" -s z3 --presat -c -t "$DEPTH" "$M/main.smt2" > "$L/main.cover.log" 2>&1
r=$(status "$L/main.cover.log"); echo "SUF_COVER_FREE $r (F2 (b) switch, O1, pair_tx on, two direct bits, STUF taken in a direct frame, STUF 0 in a frame, STUF refused with pair_tx reached within $DEPTH)"; [ "$r" = PASS ] || fail=1
# every write free, with the check that the pst_f suppression (st_sup) is not reached
smt "$M/pe_pblock.v" sup "-DSUP_CHECK" || { echo YOSYS_ERR; cat "$L/sup.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/sup.smt2" > "$L/sup.bmc.log" 2>&1
r=$(status "$L/sup.bmc.log"); echo "SUF_BMC_SUP $r depth=$DEPTH"; [ "$r" = PASS ] || fail=1
# F6: the followed entry's bits in order (TRACK model), BMC and cover
smt "$M/pe_pblock.v" track "-DTRACK" || { echo YOSYS_ERR; cat "$L/track.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$TDEPTH" "$M/track.smt2" > "$L/track.bmc.log" 2>&1
r=$(status "$L/track.bmc.log"); echo "SUF_BMC_F6 $r depth=$TDEPTH"; [ "$r" = PASS ] || fail=1
timeout "$TMO" "$SMTBMC" -s z3 --presat -c -t "$TDEPTH" "$M/track.smt2" > "$L/track.cover.log" 2>&1
r=$(status "$L/track.cover.log"); echo "SUF_COVER_F6 $r (a followed entry fully shown within $TDEPTH)"; [ "$r" = PASS ] || fail=1
# planted bugs (bmc on the quiet-settings model, or with mode free on the model without it). The entry kind check of the
# FIFO side (dh_ok) is not one of them: with the kind check of nb (dir) a raw entry taken there is
# shown by the old path, so F1 to F3 hold; test_su_fast_kind_miss (control fast_kind_unchecked) sees it.
i=0
while IFS='#' read -r mode from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_pblock.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  # mode free: the model without QUIET_SETTINGS (a bug reached only by a write inside the frame)
  d=$DEPTH
  if [ "$mode" = free ]; then smt "$M/m$i.v" "m$i" "";
  elif [ "$mode" = track ]; then smt "$M/m$i.v" "m$i" "-DTRACK"; d=$TDEPTH;
  else smt "$M/m$i.v" "m$i" "-DQUIET_SETTINGS"; fi
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$d" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  mut_verdict $i "$M/m$i.smt2" "$L/m$i.log" "$mode" "$from" || fail=1
done <<'LIST'
bmc#  wire        dh_v   = nb_pop ? tcnt\[1\] : !tempty;#  wire        dh_v   = nb_pop ? 1'b0 : !tempty;
bmc#        cst    <= dt ? 1'b0 : nx_st;#        cst    <= nx_st | dt;
bmc#  wire        dir    = seg1 \&\& !nb_kind\[1\] \&\& #  wire        dir    = seg1 \&\& 
bmc#  wire        dh_ok  = dh_v \&\& (dhead\[14:13\] != K_RXO);#  wire        dh_ok  = dh_v \&\& !dhead[14];
free#      dir_f  <= act ? (seg1 \&\& (dir_f || (d_cfg \&\& sf))) : (seg1 \&\& d_cfg \&\& nb_ok);#      dir_f  <= dir;
free#                      !(seg1 \&\& act \&\& dir_f);#                      1'b1;
track#  assign tpop   = dt ? nb_pop : (t_bit \&\& nx_pop);#  assign tpop   = dt ? (nb_pop || nn_pop) : (t_bit \&\& nx_pop);
free#      nb_cur <= dt ? nn_cur : nx_cur;#      nb_cur <= nn_cur;
free#      csl  = (k == 0) ? ps_ref \^ (clv_in == lv_prev) : ps_ref;#      csl  = (k == 0) ? !ps_ref : ps_ref;
free#  wire stuf_rej = wr_ok \&\& (sel == R_STUF)#  wire stuf_rej = 1'b0 \&\& wr_ok \&\& (sel == R_STUF)
free#                  (!(act ? dir_f : dir) ? stuf_bad : (pair_tx \&\& stuf_txa));#                  (!(act ? dir_f : dir) ? stuf_bad : 1'b0);
free#  wire stuf_bad = (!stuf\[7\] \&\& wdata\[7\]) || (!stuf\[6\] \&\& wdata\[6\]) ||#  wire stuf_bad = 1'b0 ||
free#                  ((wdata\[7\] || wdata\[6\]) \&\& (wdata\[5:0\] != stuf\[5:0\]));#                  1'b0;
LIST
rm -rf "$M"
echo "logs: $L"; [ $fail = 0 ] && echo "SUF_ALL PASS" || { echo "SUF_ALL FAIL"; exit 1; }

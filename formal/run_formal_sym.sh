#!/bin/bash
# 기호층(pe_sym)의 성질을 k-induction 과 BMC 로 증명하고, 심은 버그가 반례를 내는지 확인하는 스크립트
# Usage: run_formal_sym.sh [bmc_depth] [timeout_s]   (logs: formal/logs/sym_<timestamp>/)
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
L=${FORMAL_LOGS:-logs}/sym_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_sym_props.sv run_formal_sym.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .sym.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
smt() {  # $1 pe_sym source, $2 tag
  "$YOSYS" -q -p "read_verilog -formal -DFORMAL $1 pe_sym_props.sv; prep -top pe_sym_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
cp ../src/pe_sym.v "$M/pe_sym.v"
smt "$M/pe_sym.v" main || { echo "YOSYS_ERR"; cat "$L/main.yosys.log"; exit 1; }
# 1. k-induction: unbounded proof of properties 1 to 6.
timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "SYM_KIND $r (k-induction depth 4, $(grep -o 'induction in step [0-9]*' "$L/main.kind.log" | tail -1))"; [ "$r" = PASS ] || fail=1
# 2. BMC from reset.
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "SYM_BMC $r depth=$DEPTH (properties 1 to 6)"; [ "$r" = PASS ] || fail=1
# 2b. Covers (TXPRI v2): H over a waiting M, an H pair due with the next ready, H with the queue full.
timeout "$TMO" "$SMTBMC" -s z3 --presat -c -t "$DEPTH" "$M/main.smt2" > "$L/main.cover.log" 2>&1
r=$(status "$L/main.cover.log"); echo "SYM_COVER $r (class covers reached within $DEPTH)"; [ "$r" = PASS ] || fail=1
# 3. Planted bugs: each must give a counterexample from reset (BMC).
i=0
while IFS='@' read -r from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_sym.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  smt "$M/m$i.v" "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/m$i.smt2" > "$L/m$i.log" 2>&1
  r=$(status "$L/m$i.log"); at=$(grep -o "Assert failed in [^ ]*: [^ ]*" "$L/m$i.log" | head -1)
  st=$(grep -o "Checking assertions in step [0-9]*" "$L/m$i.log" | tail -1)
  [ "$r" = FAIL ] && echo "MUTANT $i caught (bmc, $st; $at): $from" || { echo "MUTANT $i SURVIVED ($r): $from"; fail=1; }
done <<'LIST'
end else if (clear || !tx_on) begin@end else if (clear) begin
(tqn != 2'd2 || ld_q)@(1'b1)
wire ld_fa = ld \&\& !nx_v \&\& !h_v \&\& !m_v \&\& !n_v \&\& fill_on;@wire ld_fa = ld \&\& !nx_v \&\& !h_v \&\& !m_v \&\& fill_on;
end else if (clear || !rx_on || s_sync) begin@end else if (clear || !rx_on) begin
wire       r_on   = rx_on \&\& !s_sync \&\& !rstop;@wire       r_on   = rx_on \&\& !s_sync;
tsr  <= {1'b0, tsr\[10:1\]};@tsr  <= {tsr[0], tsr[10:1]};
wire       s_h = h_v \&\& !(m_v \&\& k_m < k_h) \&\& !(n_v \&\& k_n < k_h);@wire       s_h = h_v \&\& !m_v \&\& !n_v;
wire ld_h  = ld \&\& !nx_v \&\& s_h;@wire ld_h  = ld \&\& s_h;
if (u_more) begin hu0 <= u_val; h_asm <= 1'b1; h_v <= 1'b0; end@if (u_more) begin hu0 <= u_val; h_asm <= 1'b1; h_v <= 1'b1; end
wire       s_m = m_v \&\& !(h_v \&\& k_h < k_m) \&\& !(n_v \&\& k_n < k_m);@wire       s_m = m_v \&\& !(h_v \&\& k_h > k_m) \&\& !(n_v \&\& k_n < k_m);
LIST
rm -r "${M:?}"
echo "logs: $L"
[ $fail -eq 0 ] && echo "SYM_ALL PASS" || { echo "SYM_ALL FAIL"; exit 1; }

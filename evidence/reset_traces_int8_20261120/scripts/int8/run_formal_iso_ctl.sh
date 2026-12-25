#!/bin/bash
# run_formal_iso.sh 에서 만든 파생 스크립트: 주 증명은 건너뛰고, MUTS 에 든 심은 버그만 리셋부터 smtbmc BMC(BD step) 와 ABC bmc3(RD frame, -T TMO)로 반례를 찾음 (같은 front end, props, 변이 목록)
# Usage: run_formal_iso.sh [bmc_depth=12] [timeout_s=3600]   (logs: formal/logs/iso_<timestamp>/)
set -u
ABC=${ABC:-yosys-abc}; BD=${BD:-40}; RD=${RD:-200}; MUTS=" ${MUTS:?MUTS='<numbers>'} "
cd "$(dirname "$(realpath "$0")")"
# Tools (formal/README.md): YOSYS, SMTBMC, ABC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}; ABC=${ABC:-yosys-abc}
for t in "$YOSYS" "$SMTBMC" "$ABC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-12}; TMO=${2:-3600}  # k-induction took 881 s on the 512-word RTL (logs/iso_20261111_120152)
L=logs/iso_ctl_deep_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_core_iso_props.sv run_formal_iso_ctl.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .iso.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
READ="read_verilog -formal -DFORMAL"
SRC="../src/pe_rf.v ../src/pe_hart_regs.v ../src/pe_tickgen.v"
smt() {  # $1 core source, $2 tag  -> $M/$2.smt2
  "$YOSYS" -q -p "$READ $SRC $1 pe_core_iso_props.sv; prep -top pe_core_iso_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1
}
aigx() {  # $1 core source, $2 tag  -> $M/$2.smt2
  "$YOSYS" -q -p "$READ $SRC $1 pe_core_iso_props.sv; prep -top pe_core_iso_props; flatten; async2sync; chformal -cover -remove; setundef -anyseq; opt -keepdc -fast; techmap; opt -fast -nosdff -nodffe; dffunmap; abc -g AND -fast; aigmap; opt_clean; write_aiger -I -B -zinit $M/$2.aig" > "$L/$2.aig.yosys.log" 2>&1
}
aig() {  # $1 core source, $2 tag  -> $M/$2.aig
  "$YOSYS" -q -p "$READ $SRC $1 pe_core_iso_props.sv; prep -top pe_core_iso_props; flatten; async2sync; chformal -cover -remove; setundef -anyseq; opt -keepdc -fast; techmap; opt -fast -nosdff -nodffe; dffunmap; abc -g AND -fast; aigmap; opt_clean; write_aiger -I -B -zinit -map $M/$2.aim $M/$2.aig" > "$L/$2.aig.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
i=0
while IFS='|' read -r from to; do
  i=$((i+1))
  case "$MUTS" in *" $i "*) ;; *) continue;; esac; t0=$SECONDS
  sed "s/$from/$to/" ../src/pe_core.v > "$M/m$i.v"
  cmp -s ../src/pe_core.v "$M/m$i.v" && { echo "MUTANT $i not applied"; fail=1; continue; }
  smt "$M/m$i.v" "m$i"
  aigx "$M/m$i.v" "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$BD" "$M/m$i.smt2" > "$L/m$i.bmcdeep.log" 2>&1
  r=$(status "$L/m$i.bmcdeep.log")
  if [ "$r" = FAIL ]; then echo "MUTANT $i reset trace (smtbmc BMC, $(grep -o 'Checking assertions in step [0-9]*' "$L/m$i.bmcdeep.log" | tail -1), $((SECONDS - t0)) s)"; continue; fi
  echo "MUTANT $i smtbmc BMC to $BD: $r ($((SECONDS - t0)) s)"; t0=$SECONDS
  timeout $((TMO + 600)) "$ABC" -c "read_aiger $M/m$i.aig; fold; strash; print_stats; bmc3 -F $RD -T $TMO -v" > "$L/m$i.bmc3.log" 2>&1
  f=$(sed -n 's/^Output [0-9]* of miter .* was asserted in frame \([0-9]*\).*/\1/p' "$L/m$i.bmc3.log" | head -1)
  [ -n "$f" ] && echo "MUTANT $i reset trace (ABC bmc3, $f clocks, $((SECONDS - t0)) s)" \
    || echo "MUTANT $i no reset trace ($(grep -oE 'No output asserted in [0-9]+ frames' "$L/m$i.bmc3.log" | tail -1); $(grep -oE 'Reached timeout[^.]*|Resource limit[^.]*' "$L/m$i.bmc3.log" | tail -1); $((SECONDS - t0)) s)"
done <<'LIST'
_d\( *\)(\([a-z]*\)B),|_d\1(exec \&\& slot ? \2_d : \2B),
.waddr_a({slot, rd}),|.waddr_a({1'b0, rd}),
ldw_addr <= {slot, rd};|ldw_addr <= {1'b0, rd};
\([a-z]*\)A_n\( *\)= \([a-z]*\)_d;|if (slot) \1B_n\2= \3_d; else \1A_n\2= \3_d;
wire \[7:0\]  oe_q  = oeA;|wire [7:0]  oe_q  = slot ? oeA : oeB;
.wr   (exec \&\& !slot \&\& tf_wr_c),|.wr   (exec \&\& tf_wr_c),
.take (exec \&\& !slot \&\& tf_take_c),|.take (exec \&\& tf_take_c),
tg_ready = slot ? tg_ready_h\[1\] : tg_ready_h\[0\];|tg_ready = tg_ready_h[1];
.run  (run\[0\] \&\& !hlt0_q),|.run  (run[0] \&\& !hlt_q),
hp_mo   <= h_mo;|hp_mo   <= h_mo ^ (slot ? 8'd0 : outB);
wire       su_mine  = slot ? su_own\[1\] : su_own\[0\];|wire       su_mine  = su_own[1];
              rf_wdata = 8'd0;|              rf_wdata = su_rdata;
assign su_wr    = exec \&\& su_op \&\& su_mine \&\& ins\[7\];|assign su_wr    = exec \&\& su_op \&\& ins[7];
.waddr_a({slot, rd}),|.waddr_a({slot, rd}), 
LIST
rm -r "$M"
echo "logs: $L"
[ $fail -eq 0 ] && echo "ISO_ALL PASS" || { echo "ISO_ALL FAIL"; exit 1; }

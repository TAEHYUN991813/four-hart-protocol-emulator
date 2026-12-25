#!/bin/bash
# pe_core 두 벌 miter 로 hart 1 이 hart 0 을 바꾸지 못함을 k-induction(무한 길이)과 PDR 로 증명하고, BMC, 도달 시험, 심은 결합 버그 12개(핀 레지스터 결합 2개, tick 생성기 결합 4개, shift 장치 소유 3개 포함)를 확인하는 스크립트
# Usage: run_formal_iso.sh [bmc_depth=12] [timeout_s=3600]   (logs: formal/logs/iso_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
# Tools (formal/README.md): YOSYS, SMTBMC, ABC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}; ABC=${ABC:-yosys-abc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs
for t in "$YOSYS" "$SMTBMC" "$ABC" z3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-12}; TMO=${2:-3600}  # k-induction took 881 s on the 512-word RTL (logs/iso_20261111_120152)
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/iso_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_core_iso_props.sv run_formal_iso.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .iso.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
READ="read_verilog -formal -DFORMAL"
SRC="../src/pe_rf.v ../src/pe_hart_regs.v ../src/pe_tickgen.v ../src/pe_pad.v"
smt() {  # $1 core source, $2 tag  -> $M/$2.smt2
  "$YOSYS" -q -p "$READ $SRC $1 pe_core_iso_props.sv; prep -top pe_core_iso_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/$2.smt2" > "$L/$2.yosys.log" 2>&1
}
aig() {  # $1 core source, $2 tag  -> $M/$2.aig
  "$YOSYS" -q -p "$READ $SRC $1 pe_core_iso_props.sv; prep -top pe_core_iso_props; flatten; async2sync; chformal -cover -remove; setundef -anyseq; opt -keepdc -fast; techmap; opt -fast -nosdff -nodffe; dffunmap; abc -g AND -fast; aigmap; opt_clean; write_aiger -I -B -zinit -map $M/$2.aim $M/$2.aig" > "$L/$2.aig.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
# 1. k-induction on the strengthened miter: unbounded proof.
smt ../src/pe_core.v main || { echo "YOSYS_ERR"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "ISO_KIND $r (k-induction depth 4, $(grep -o 'induction in step [0-9]*' "$L/main.kind.log" | tail -1))"; [ "$r" = PASS ] || fail=1
# 2. PDR on the same miter: independent unbounded proof.
aig ../src/pe_core.v main
timeout "$TMO" "$ABC" -c "read_aiger $M/main.aig; fold; strash; pdr -v;" > "$L/main.pdr.log" 2>&1
grep -q "Property proved" "$L/main.pdr.log" && echo "ISO_PDR PASS ($(grep -o 'Time = *[0-9.]* sec' "$L/main.pdr.log" | tail -1))" || { echo "ISO_PDR FAIL/TIMEOUT"; fail=1; }
# 3. BMC to DEPTH: base case with the same bound as before.
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "ISO_BMC $r depth=$DEPTH"; [ "$r" = PASS ] || fail=1
# 4. Reachability control: hart 1 must be able to diverge, or the proof is vacuous.
"$YOSYS" -q -p "$READ -D REACH $SRC ../src/pe_core.v pe_core_iso_props.sv; prep -top pe_core_iso_props; flatten; async2sync; dffunmap; opt_clean; write_smt2 -wires $M/reach.smt2" > "$L/reach.yosys.log" 2>&1
timeout "$TMO" "$SMTBMC" -s z3 --presat -t 6 "$M/reach.smt2" > "$L/reach.bmc.log" 2>&1
r=$(status "$L/reach.bmc.log"); [ "$r" = FAIL ] && echo "ISO_REACH PASS (hart 1 does diverge, as intended)" || { echo "ISO_REACH FAIL (hart 1 never diverges: proof may be vacuous)"; fail=1; }
# 5. Planted coupling bugs: each must break the proof.
i=0
while IFS='|' read -r from to; do
  i=$((i+1))
  mut_apply $i ../src/pe_core.v "$M/m$i.v" "s/$from/$to/" || { fail=1; continue; }
  smt "$M/m$i.v" "m$i"
  timeout "$TMO" "$SMTBMC" -s z3 -i -t 4 "$M/m$i.smt2" > "$L/m$i.kind.log" 2>&1
  r=$(status "$L/m$i.kind.log"); [ "$r" = FAIL ] && echo "MUTANT $i caught (k-induction)" || { echo "MUTANT $i SURVIVED ($r)"; fail=1; }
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
LIST
rm -r "$M"
echo "logs: $L"
[ $fail -eq 0 ] && echo "ISO_ALL PASS" || { echo "ISO_ALL FAIL"; exit 1; }

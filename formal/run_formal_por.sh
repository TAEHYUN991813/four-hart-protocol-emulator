#!/bin/bash
# 칩 최상위에서 전원 직후(START 전)와 멈춘 hart 가 칩 밖으로 부작용을 내지 않음을 k-induction 과 PDR 로 증명하고, BMC, 도달 시험, 심은 버그 대조군으로 증명이 실제로 잡는지 확인하는 스크립트
# Usage: run_formal_por.sh [bmc_depth] [timeout_s] [bmc3_frames]   (logs: formal/logs/por_<timestamp>/)
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
# Tools (formal/README.md): YOSYS, SMTBMC, ABC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}; ABC=${ABC:-yosys-abc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs
for t in "$YOSYS" "$SMTBMC" "$ABC" z3 python3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-14}; TMO=${2:-3600}; RDEPTH=${3:-48}
KIND=2    # k-induction depth
MDEPTH=10 # BMC depth for the planted bugs
MBDEPTH=120 # ABC bmc3 depth for the MBIST reachability control
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/por_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_por_props.sv run_formal_por.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .por.XXXX)  # inside this folder: the WebAssembly Yosys only sees the current tree
trap 'rm -rf "$M"' EXIT
# The RTL is read as synthesis reads it (no FORMAL define), without the SRAM black box: the
# model at the end of pe_por_props.sv stands for it. One "connect -nomap -set" per "// probe" line.
PROBES=$(sed -n 's|^ *// probe \([^ ]*\) \+\([^ ]*\) *$|connect -nomap -set \1 \2|p' pe_por_props.sv)
[ "$(echo "$PROBES" | wc -l)" -eq "$(grep -c '^ *// probe ' pe_por_props.sv)" ] || { echo "PROBE_PARSE_ERR"; exit 1; }
front() {  # $1 RTL folder, $2 extra read option -> Yosys script up to the flattened, probed design
  echo "read_verilog $(ls "$1"/*.v | grep -v '/RM_IHPSG13_[^/]*\.v$' | tr '\n' ' ')"
  echo "read_verilog -formal $2 pe_por_props.sv"
  echo "hierarchy -check -top pe_por_props"
  echo "proc"
  echo "flatten"
  echo "cd pe_por_props"
  echo "$PROBES"    # before any optimization, so no probe wire has been narrowed yet
  echo "cd .."
  echo "prep -top pe_por_props"
  echo "check -assert"  # every probe wire has a driver now
}
smt() {  # $1 RTL folder, $2 tag, $3 read option -> $M/$2.smt2
  { front "$1" "${3:-}"; echo "async2sync"; echo "dffunmap"; echo "opt_clean"; echo "write_smt2 -wires $M/$2.smt2"; } > "$M/$2.ys"
  "$YOSYS" -q "$M/$2.ys" > "$L/$2.yosys.log" 2>&1
}
aig() {  # $1 RTL folder, $2 tag, $3 read option -> $M/$2.aig
  { front "$1" "${3:-}"; echo "async2sync"; echo "chformal -cover -remove"; echo "setundef -anyseq"
    echo "opt -keepdc -fast"; echo "techmap"; echo "opt -fast -nosdff -nodffe"; echo "dffunmap"
    echo "abc -g AND -fast"; echo "aigmap"; echo "opt_clean"
    echo "write_aiger -I -B -zinit -map $M/$2.aim -ywmap $M/$2.ywm $M/$2.aig"; } > "$M/$2.aig.ys"
  "$YOSYS" -q "$M/$2.aig.ys" > "$L/$2.aig.yosys.log" 2>&1
}
bmc3() {  # $1 tag: BMC from reset on $M/$1.aig up to RDEPTH clocks; prints "<clock> <assert line>" or nothing
  timeout "$TMO" "$ABC" -c "read_aiger $M/$1.aig; fold; strash; print_stats; bmc3 -F $RDEPTH -v" > "$L/$1.bmc3.log" 2>&1
  local po fr
  read -r po fr < <(sed -n 's/^Output \([0-9]*\) of miter .* was asserted in frame \([0-9]*\).*/\1 \2/p' "$L/$1.bmc3.log" | head -1)
  # The bad-state outputs keep the order of the asserts in the witness map (the folded constraint is last).
  [ -n "${fr:-}" ] && echo "$fr $(python3 -c 'import json,sys,re; a=json.load(open(sys.argv[1]))["asserts"][int(sys.argv[2])][0]; print(re.search(r"pe_por_props\.sv:(\d+)", a).group(1))' "$M/$1.ywm" "$po")"
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
where() { echo "first failing assert $(grep -o 'pe_por_props.sv:[0-9]*' "$1" | head -1 | cut -d: -f2)"; }  # line in pe_por_props.sv
step() { echo "$(grep -o 'Checking assertions in step [0-9]*' "$1" | tail -1 | grep -o '[0-9]*$') clocks, $(where "$1")"; }
fail=0
# 1. k-induction: unbounded proof (with the BMC of step 3 as its base case).
t=$SECONDS
smt ../src main || { echo "YOSYS_ERR (see $L/main.yosys.log)"; tail -5 "$L/main.yosys.log"; exit 1; }
timeout "$TMO" "$SMTBMC" -s z3 -i -t "$KIND" "$M/main.smt2" > "$L/main.kind.log" 2>&1
r=$(status "$L/main.kind.log"); echo "POR_KIND $r (k-induction depth $KIND, $((SECONDS - t)) s)"; [ "$r" = PASS ] || fail=1
# 2. PDR on the same design: independent unbounded proof.
t=$SECONDS
aig ../src main || { echo "YOSYS_AIG_ERR"; fail=1; }
timeout "$TMO" "$ABC" -c "read_aiger $M/main.aig; fold; strash; print_stats; pdr -v;" > "$L/main.pdr.log" 2>&1
grep -q "Property proved" "$L/main.pdr.log" && echo "POR_PDR PASS ($((SECONDS - t)) s)" || { echo "POR_PDR FAIL/TIMEOUT ($((SECONDS - t)) s)"; fail=1; }
# 3. BMC from reset to DEPTH.
t=$SECONDS
timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$DEPTH" "$M/main.smt2" > "$L/main.bmc.log" 2>&1
r=$(status "$L/main.bmc.log"); echo "POR_BMC $r depth=$DEPTH ($((SECONDS - t)) s)"; [ "$r" = PASS ] || fail=1
# 4. Reachability control: the host can start a hart and the hart drives the pins. The host
#    needs about 36 clocks of SPI for START, too deep for smtbmc here: ABC bmc3 on the AIG.
t=$SECONDS
aig ../src reach "-D REACH"
read -r fr ln < <(bmc3 reach)
RLINE=$(sed -n '/^`ifdef REACH$/,/^`endif/{/assert/=}' pe_por_props.sv)
[ -n "${fr:-}" ] && [ "${ln:-}" = "$RLINE" ] \
  && echo "POR_REACH PASS (a started hart drives uio_oe: assert $ln fails at clock $fr from reset, $((SECONDS - t)) s)" \
  || { echo "POR_REACH FAIL (no trace of assert $RLINE within $RDEPTH clocks, got '${fr:-} ${ln:-}': the claims may be vacuous)"; fail=1; }
# 4b. The same for MBIST: the host's command raises A_BIST_EN at a macro (two SPI bytes, about
#     60 clocks), so the MBIST claim is about pins that can change.
t=$SECONDS
aig ../src reachmb "-D REACH_MBIST"
read -r fr ln < <(RDEPTH=$MBDEPTH bmc3 reachmb)
RLINE=$(sed -n '/^`ifdef REACH_MBIST/,/^`endif/{/assert/=}' pe_por_props.sv)
[ -n "${fr:-}" ] && [ "${ln:-}" = "$RLINE" ] \
  && echo "POR_REACH_MBIST PASS (the host's MBIST raises A_BIST_EN: assert $ln fails at clock $fr from reset, $((SECONDS - t)) s)" \
  || { echo "POR_REACH_MBIST FAIL (no trace of assert $RLINE within $MBDEPTH clocks, got '${fr:-} ${ln:-}': the MBIST claim may be vacuous)"; fail=1; }
# 5. Planted bugs in a copy of src/: each must break the proof, by a trace from reset (smtbmc
#    to MDEPTH, else ABC bmc3 to RDEPTH), else by failing the k-induction step. An optional
#    fourth field is a sed address range, for a line that occurs in more than one instance.
#    read splits on every '|': a '|' inside the to field would spill into addr, so none may hold one.
i=0
while IFS='|' read -r file from to addr; do
  i=$((i+1)); t=$SECONDS
  mkdir "$M/m$i"; cp ../src/*.v "$M/m$i/"
  mut_apply $i "../src/$file" "$M/m$i/$file" "${addr}s/$from/$to/" || { fail=1; continue; }
  smt "$M/m$i" "m$i" || { echo "MUTANT $i YOSYS_ERR"; fail=1; continue; }
  timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$MDEPTH" "$M/m$i.smt2" > "$L/m$i.bmc.log" 2>&1
  r=$(status "$L/m$i.bmc.log")
  if [ "$r" = FAIL ]; then echo "MUTANT $i caught (BMC from reset: $(step "$L/m$i.bmc.log"), $((SECONDS - t)) s) $file"; continue; fi
  aig "$M/m$i" "m$i"; read -r fr ln < <(bmc3 "m$i")
  if [ -n "${fr:-}" ]; then echo "MUTANT $i caught (ABC bmc3 from reset: $fr clocks, first failing assert $ln, $((SECONDS - t)) s) $file"; continue; fi
  timeout "$TMO" "$SMTBMC" -s z3 -i -t "$KIND" "$M/m$i.smt2" > "$L/m$i.kind.log" 2>&1
  r=$(status "$L/m$i.kind.log")
  [ "$r" = FAIL ] && echo "MUTANT $i caught (k-induction: $(where "$L/m$i.kind.log"), $((SECONDS - t)) s) $file" \
                  || { echo "MUTANT $i SURVIVED ($r) $file"; fail=1; }
done <<'LIST'
pe_core.v|      if (exec) begin|      if (1'b1) begin
pe_hostif.v|run          <= 4'd0;|run          <= 4'd1;
pe_core.v|\.we_a   (rf_we \&\& exec),|.we_a   (rf_we),
pe_core.v|(exec ? \([a-z_]*\) : \([a-zA-Z]*\)),|(slot ? \1 : (exec ? \1 : \2)),
pe_core.v|assign dm_we    = dm_we_c \&\& exec;|assign dm_we    = dm_we_c;
pe_core.v|assign pel_arm  = pel_arm_c \&\& exec;|assign pel_arm  = pel_arm_c;
pe_core.v|wire exec = (((slot ? run\[1\] : run\[0\])|wire exec = (((slot ? run[1] : run[1])
project.v|wire        fb_we   = dm_we \&\& dm_fb;|wire        fb_we   = dm_fb;
pe_hostif.v|8'h31: arm_r <= 1'b1;|8'h31: run <= 2'b01;
pe_core.v|      \([a-z]*\)A_n\( *\)= \([a-z]*\)_d;|      if (slot) \1B_n\2= \3_d; else \1A_n\2= \3_d;
pe_pad.v|  wire \[7:0\] up_first   = |  wire [7:0] up_first   = 8'd0 \& 
pe_pad.v|  wire \[7:0\] down_first = |  wire [7:0] down_first = 8'd0 \& 
project.v|core_eth_start) \&\& !rx_own;|1'b1) \&\& !rx_own;
pe_core.v|ldw_addr <= {slot, rd};|ldw_addr <= {!slot, rd};
project.v|      .run     (go\[3:2\] \& ~{2{mb_busy}}),|      .run     (go[1:0] \& ~{2{mb_busy}}),
pe_core.v|if (peer_gpo_we \&\& !gpo_we) gpo <= peer_gpo;|if (1'b1) gpo <= peer_gpo;
pe_core.v|assign dly_we   = dly_we_c \&\& exec;|assign dly_we   = dly_we_c;
pe_dly.v|      en_q  <= 8'd0;|      en_q  <= 8'h01;
pe_dly.v|      on_q    <= 8'd0;|      on_q    <= 8'hFF;
pe_dly.v|    end else if (soft_rst) begin|    end else if (1'b0) begin
pe_dly.v|on_q    <= (soft_rst ? 8'd0 : en_q) \&|on_q    <= 8'hFF \&
pe_core.v|.run  (run\[0\] \&\& !hlt0_q),|.run  (run[0]),
pe_core.v|.wr   (exec \&\& slot \&\& tf_wr_c),|.wr   (slot \&\& tf_wr_c),
pe_core.v|.clear(soft_rst),|.clear(1'b0),
pe_tickgen.v|      acc <= 12'd0; pend <= 1'b0; late <= 1'b0;|      acc <= 12'd0; pend <= 1'b1; late <= 1'b0;
pe_mbist.v|bist_en <= {NMAC{1'b0}}; func_hold <= {NMAC{1'b0}};|bist_en <= {NMAC{1'b0}}; func_hold <= {NMAC{1'b1}};
project.v|\.bist_en  (mb_en\[2\]),|.bist_en  (1'b1),
pe_hostif.v|assign mb_start   = byte_valid \&\& (state == S_MBIST) \&\& (run == 4'd0);|assign mb_start   = byte_valid \&\& (run == 4'd0);
pe_shm.v|\.men  (s_men \&\& !bist_hold),|.men  (1'b1),
pe_hostif.v|run      <= mb_busy ? 4'd0 : {rx_byte\[4:3\], rx_byte\[1:0\]};|run      <= {rx_byte[4:3], rx_byte[1:0]};
project.v|      .inj_req (inj_req\[1\] \&\& !mb_busy),|      .inj_req (inj_req[1]),
pe_core.v|assign su_wr    = exec \&\& su_op|assign su_wr    = su_op
pe_pblock.v|wire on  = en \&\& (mode != M_OFF) \&\& !clear;|wire on  = (mode != M_OFF) \&\& !clear;
pe_pblock.v|    end else if (clear) begin|    end else if (1'b0) begin
project.v|\.rst_n   (rst_s),|.rst_n   (1'b1),|/pe_pblock #(.ADV(0)) u_pblock1 (/,/\.rst_n/
LIST
echo "logs: $L"
[ $fail -eq 0 ] && echo "POR_ALL PASS" || { echo "POR_ALL FAIL"; exit 1; }

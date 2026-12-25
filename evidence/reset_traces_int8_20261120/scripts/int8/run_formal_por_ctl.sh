#!/bin/bash
# POR 증명의 심은 버그 가운데 MUTS 에 든 것만 골라 리셋부터의 반례를 찾는 스크립트: STEPS 에 든 판정(bmc = smtbmc BMC MDEPTH, bmc3 = ABC bmc3 RDEPTH -T, kind = k-induction KIND)을 차례로 모두 돌림
# Usage: MUTS='<n> ...' [STEPS='bmc bmc3 kind'] [KIND=2] [MDEPTH=10] run_formal_por_ctl.sh [unused] [timeout_s] [bmc3_frames]
#   (logs: formal/logs/por_mut_<timestamp>/). Derived from run_formal_por.sh: same front end, props and LIST; no main proof.
set -u
cd "$(dirname "$(realpath "$0")")"
# Tools (formal/README.md): YOSYS, SMTBMC, ABC or the default names on PATH; smtbmc runs z3 from PATH.
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}; ABC=${ABC:-yosys-abc}
for t in "$YOSYS" "$SMTBMC" "$ABC" z3 python3; do command -v "$t" > /dev/null || { echo "TOOL_MISSING $t (see formal/README.md)"; exit 2; }; done
DEPTH=${1:-14}; TMO=${2:-3600}; RDEPTH=${3:-48}
KIND=${KIND:-2}    # k-induction depth
MDEPTH=${MDEPTH:-10} # BMC depth for the planted bugs
MUTS=" ${MUTS:?MUTS='<planted bug numbers>'} "; STEPS=" ${STEPS:-bmc bmc3 kind} "
MBDEPTH=120 # ABC bmc3 depth for the MBIST reachability control
L=logs/por_ctl_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_por_props.sv run_formal_por_ctl.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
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
  timeout "$TMO" "$ABC" -c "read_aiger $M/$1.aig; fold; strash; print_stats; bmc3 -F $RDEPTH -T $TMO -v" > "$L/$1.bmc3.log" 2>&1
  local po fr
  read -r po fr < <(sed -n 's/^Output \([0-9]*\) of miter .* was asserted in frame \([0-9]*\).*/\1 \2/p' "$L/$1.bmc3.log" | head -1)
  # The bad-state outputs keep the order of the asserts in the witness map (the folded constraint is last).
  [ -n "${fr:-}" ] && echo "$fr $(python3 -c 'import json,sys,re; a=json.load(open(sys.argv[1]))["asserts"][int(sys.argv[2])][0]; print(re.search(r"pe_por_props\.sv:(\d+)", a).group(1))' "$M/$1.ywm" "$po")"
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
where() { echo "first failing assert $(grep -o 'pe_por_props.sv:[0-9]*' "$1" | head -1 | cut -d: -f2)"; }  # line in pe_por_props.sv
step() { echo "$(grep -o 'Checking assertions in step [0-9]*' "$1" | tail -1 | grep -o '[0-9]*$') clocks, $(where "$1")"; }
fail=0
# 5. Planted bugs in a copy of src/: each must break the proof, by a trace from reset (smtbmc
#    to MDEPTH, else ABC bmc3 to RDEPTH), else by failing the k-induction step.
i=0
while IFS='|' read -r file from to; do
  i=$((i+1)); t=$SECONDS
  case "$MUTS" in *" $i "*) ;; *) continue;; esac
  mkdir "$M/m$i"; cp ../src/*.v "$M/m$i/"
  sed "s/$from/$to/" "../src/$file" > "$M/m$i/$file"
  cmp -s "../src/$file" "$M/m$i/$file" && { echo "MUTANT $i not applied"; fail=1; continue; }
  smt "$M/m$i" "m$i" || { echo "MUTANT $i YOSYS_ERR"; fail=1; continue; }
  echo "MUTANT $i: $file; steps$STEPS; MDEPTH $MDEPTH, RDEPTH $RDEPTH, KIND $KIND, timeout $TMO s"
  case "$STEPS" in *" bmc "*) timeout "$TMO" "$SMTBMC" -s z3 --presat -t "$MDEPTH" "$M/m$i.smt2" > "$L/m$i.bmc.log" 2>&1
    echo "MUTANT $i smtbmc BMC to $MDEPTH: $(status "$L/m$i.bmc.log") $(grep -o "Checking assertions in step [0-9]*" "$L/m$i.bmc.log" | tail -1) ($((SECONDS - t)) s)"; t=$SECONDS;; esac
  case "$STEPS" in *" bmc3 "*) aig "$M/m$i" "m$i"; read -r fr ln < <(bmc3 "m$i")
    echo "MUTANT $i ABC bmc3 to $RDEPTH: ${fr:+trace of $fr clocks, assert $ln}${fr:-no trace; $(grep -oE "No output asserted in [0-9]+ frames|Reached timeout[^.]*|was asserted" "$L/m$i.bmc3.log" | tail -1)} ($((SECONDS - t)) s)"; t=$SECONDS;; esac
  case "$STEPS" in *" kind "*) timeout "$TMO" "$SMTBMC" -s z3 -i -t "$KIND" "$M/m$i.smt2" > "$L/m$i.kind.log" 2>&1
    echo "MUTANT $i k-induction depth $KIND: $(status "$L/m$i.kind.log") ($((SECONDS - t)) s)";; esac
done <<'LIST'
pe_core.v|      if (exec) begin|      if (1'b1) begin
pe_host_spi.v|run          <= 4'd0;|run          <= 4'd1;
pe_core.v|\.we_a   (rf_we \&\& exec),|.we_a   (rf_we),
pe_core.v|(exec ? \([a-z_]*\) : \([a-zA-Z]*\)),|(slot ? \1 : (exec ? \1 : \2)),
pe_core.v|assign dm_we    = dm_we_c \&\& exec;|assign dm_we    = dm_we_c;
pe_core.v|assign pel_arm  = pel_arm_c \&\& exec;|assign pel_arm  = pel_arm_c;
pe_core.v|wire exec = (((slot ? run\[1\] : run\[0\])|wire exec = (((slot ? run[1] : run[1])
project.v|wire        fb_we   = dm_we \&\& dm_fb;|wire        fb_we   = dm_fb;
pe_host_spi.v|8'h31: arm_r <= 1'b1;|8'h31: run <= 2'b01;
pe_core.v|      \([a-z]*\)A_n\( *\)= \([a-z]*\)_d;|      if (slot) \1B_n\2= \3_d; else \1A_n\2= \3_d;
pe_eth_tx.v|    end else if (clear) begin|    end else if (1'b0) begin
pe_core.v|  wire \[7:0\] up_first   = |  wire [7:0] up_first   = 8'd0 \& 
pe_core.v|  wire \[7:0\] down_first = |  wire [7:0] down_first = 8'd0 \& 
project.v|      .start  ((eth_start .. core_eth_start) \&\& !rx_own \&\& rmii_mode),|      .start  (rmii_mode),
project.v|  wire        spw_we  = dm_we \&\& dm_spw;|  wire        spw_we  = dm_spw;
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
pe_host_spi.v|assign mb_start   = byte_valid \&\& (state == S_MBIST) \&\& (run == 4'd0);|assign mb_start   = byte_valid \&\& (run == 4'd0);
pe_shm.v|\.men  (s_men \&\& !bist_hold),|.men  (1'b1),
pe_host_spi.v|run      <= mb_busy ? 4'd0 : {rx_byte\[4:3\], rx_byte\[1:0\]};|run      <= {rx_byte[4:3], rx_byte[1:0]};
project.v|      .inj_req (inj_req\[1\] \&\& !mb_busy),|      .inj_req (inj_req[1]),
pe_core.v|assign su_wr    = exec \&\& su_op|assign su_wr    = su_op
pe_su.v|wire on  = en \&\& (mode != M_OFF) \&\& !clear;|wire on  = (mode != M_OFF) \&\& !clear;
pe_su.v|    end else if (clear) begin|    end else if (1'b0) begin
pe_core.v|      if (exec) begin|      if (exec) begin 
LIST
echo "logs: $L"
echo "logs: $L"

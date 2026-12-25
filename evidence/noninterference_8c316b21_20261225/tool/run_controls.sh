#!/bin/bash
# 대조군: 심은 버그와 뺀 통로마다 주장이 정말 깨지는 실행(반례)을 찾아 보이는 스크립트
# usage: run_controls.sh <half-clock copy of the RTL> <log folder> [chip|harts]        (YOSYS, ABC, STUB as in run_chip.sh; TL: seconds per search, default 600; JOBS: searches at the same time, default 1)
# A control is good when ABC finds a run of the two copies in which a claim is broken (for a planted undefined bit: values of the undefined bits
# that change a register). A proof that does not go through is not enough.
set -u
H=$(cd "$(dirname "$(realpath "$0")")" && pwd); R=$(realpath "$1"); O=$2; WHAT=${3:-both}; export TL=${TL:-600}; JOBS=${JOBS:-1}; mkdir -p "$O"; names=()
clean() { rm -f "$O/$1"/*.map "$O/$1"/*.aig "$O/$1.src"/*.v; rmdir "$O/$1.src" 2> /dev/null; }
run() {  # $1 name, $2 what it is, then the command: runs it and writes its line
  local k=$1 what=$2 t=$SECONDS v w; shift 2; "$@" > "$O/$k.txt" 2>&1; w=$(grep -E '^TRACE |^UNDEF (PASS|FAIL)' "$O/$k.txt" | tail -n 1)
  case $w in "TRACE claim"*|"UNDEF FAIL (SATISFIABLE"*) v=caught ;; "TRACE NONE"*|"UNDEF PASS"*) v="NOT CAUGHT" ;; *) v="ERROR $(tail -n 1 "$O/$k.txt" | cut -c1-90)" ;; esac
  echo "$k | $what | $v | $(echo "${w#TRACE }" | sed 's/ ([0-9]* s)$//') | $((SECONDS - t)) s" > "$O/$k.line"; clean "$k"; }
control() { names+=("$1"); while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do wait -n; done; run "$@" & }
plant() {  # $1 name, $2 file, $3 from, $4 to: a copy of the RTL with the bug, in $m
  m=$O/$1.src; mkdir -p "$m"; cp "$R"/*.v "$m/"; sed "s/$3/$4/" "$R/$2" > "$m/$2"
  cmp -s "$R/$2" "$m/$2" && { names+=("$1"); echo "$1 | NOT APPLIED" > "$O/$1.line"; return 1; }
  diff "$R/$2" "$m/$2" > "$O/$1.diff"; return 0; }
if [ "$WHAT" != harts ]; then
  i=0
  while IFS='|' read -r c file from to; do     # the core whose claims must break: 0, core 1 changes core 0 (the first six: the bugs of formal/run_formal_coreiso.sh); 1, core 0 changes core 1
    i=$((i + 1)); k=chip_bug$i; plant $k "$file" "$from" "$to" || continue
    control $k "core $((1 - c)) changes core $c" bash "$H/run_chip.sh" "$m" "$H/claims_core$c.txt" "$O/$k" trace
  done <<'LIST'
0|pe_core.v|if (peer_sel_we \&\& !sel_we) begin|if (peer_sel_we) begin
0|pe_core.v|if (peer_gpo_we \&\& !gpo_we) gpo <= peer_gpo;|if (peer_gpo_we) gpo <= peer_gpo;
0|project.v|      .arm     ((host_arm .. core_arm) \&\& !rx_own),|      .arm     (((host_arm ^ core_arm) ^ c1_cap_arm) \&\& !rx_own),
0|project.v|  assign in_push  = h_in_push \&\& !hcore;|  assign in_push  = out_push1 ? 1'b1 : (h_in_push \&\& !hcore);
0|pe_dly.v|if (we0 \&\& sel0 == k\[2:0\]) begin|if (we0 \&\& sel0 == k[2:0] \&\& !(we1 \&\& sel1 == k[2:0])) begin
0|project.v|      .wdata   (dm_wdata),|      .wdata   (dm_wdata1),
1|project.v|      .h_wdata(dm_wdata1),|      .h_wdata(dm_we ? dm_wdata : dm_wdata1),
1|project.v|      .dm_gnt  (dm_gnt1),|      .dm_gnt  (dm_gnt1 \&\& !dm_req),
1|project.v|      .rx_own   (1'b0),|      .rx_own   (rx_own),
1|project.v|  assign in_push1 = h_in_push \&\& hcore;|  assign in_push1 = out_push ? 1'b1 : (h_in_push \&\& hcore);
1|project.v|      .wdata   (dm_wdata1),|      .wdata   (dm_wdata),
1|project.v|      .fetch_ins(prog_rdata1),|      .fetch_ins(prog_rdata1 ^ {15'd0, out_push}),
0|project.v|      .pel_fire    (pel_fire \&\& !pel_fire_hart\[1\]),|      .pel_fire    (pel_fire),
1|project.v|      .pel_fire    (pel_fire \&\& pel_fire_hart\[1\]),|      .pel_fire    (pel_fire),
LIST
  for c in 0 1; do for net in $(sed 's/#.*//' "$H/claims_core$c.txt" | awk '$1=="channels"{for(i=2;i<=NF;i++) print $i} $1=="event"{c=$2; sub(/[[=].*/,"",c); print c; for(i=3;i<=NF;i++) if(!index($2,$i)) print $i}'); do
    k=core${c}_without_$net; control $k "channel $net not listed" bash "$H/run_chip.sh" "$R" "$H/claims_core$c.txt" "$O/$k" trace "$net"
  done; done
  plant chip_undef pe_core.v "rf_wdata = 8'd0;" "rf_wdata = 8'dx;" && control chip_undef "an undefined bit reaches a register" bash "$H/run_chip.sh" "$m" "$H/claims_core0.txt" "$O/chip_undef" undef
fi
if [ "$WHAT" != chip ]; then
  i=0
  while IFS='|' read -r h from to; do          # the hart whose claims must break. First of each pair: the bug of formal/run_formal_iso.sh; second: the same bug the other way round
    i=$((i + 1)); k=hart_bug$i; plant $k pe_core.v "$from" "$to" || continue
    control $k "hart $((1 - h)) changes hart $h" bash "$H/run_harts.sh" "$m" "$O/$k" trace "$h"
  done <<'LIST'
0|_d\( *\)(\([a-z]*\)B),|_d\1(exec \&\& slot ? \2_d : \2B),
1|_d\( *\)(\([a-z]*\)B),|_d\1(exec \&\& !slot ? \2_d : \2B),
0|.waddr_a({slot, rd}),|.waddr_a({1'b0, rd}),
1|.waddr_a({slot, rd}),|.waddr_a({1'b1, rd}),
0|ldw_addr <= {slot, rd};|ldw_addr <= {1'b0, rd};
1|ldw_addr <= {slot, rd};|ldw_addr <= {1'b1, rd};
0|\([a-z]*\)A_n\( *\)= \([a-z]*\)_d;|if (slot) \1B_n\2= \3_d; else \1A_n\2= \3_d;
1|\([a-z]*\)A_n\( *\)= \([a-z]*\)_d;|if (!slot) \1B_n\2= \3_d; else \1A_n\2= \3_d;
0|wire \[7:0\]  oe_q  = oeA;|wire [7:0]  oe_q  = slot ? oeA : oeB;
1|wire \[7:0\]  oe_q  = oeA;|wire [7:0]  oe_q  = slot ? oeB : oeA;
0|.wr   (exec \&\& !slot \&\& tf_wr_c),|.wr   (exec \&\& tf_wr_c),
1|.wr   (exec \&\& slot \&\& tf_wr_c),|.wr   (exec \&\& tf_wr_c),
0|.take (exec \&\& !slot \&\& tf_take_c),|.take (exec \&\& tf_take_c),
1|.take (exec \&\& slot \&\& tf_take_c),|.take (exec \&\& tf_take_c),
0|tg_ready = slot ? tg_ready_h\[1\] : tg_ready_h\[0\];|tg_ready = tg_ready_h[1];
1|tg_ready = slot ? tg_ready_h\[1\] : tg_ready_h\[0\];|tg_ready = tg_ready_h[0];
0|.run  (run\[0\] \&\& !hlt0_q),|.run  (run[0] \&\& !hlt_q),
1|.run  (run\[1\] \&\& !hlt1_q),|.run  (run[1] \&\& !hlt_q),
0|hp_mo   <= h_mo;|hp_mo   <= h_mo ^ (slot ? 8'd0 : outB);
1|hp_mo   <= h_mo;|hp_mo   <= h_mo ^ (slot ? outB : 8'd0);
0|wire       su_mine  = slot ? su_own\[1\] : su_own\[0\];|wire       su_mine  = su_own[1];
1|wire       su_mine  = slot ? su_own\[1\] : su_own\[0\];|wire       su_mine  = su_own[0];
0|              rf_wdata = 8'd0;|              rf_wdata = su_rdata;
1|              rf_wdata = 8'd0;|              rf_wdata = su_rdata;
0|assign su_wr    = exec \&\& su_op \&\& su_mine \&\& ins\[7\];|assign su_wr    = exec \&\& su_op \&\& ins[7];
1|assign su_wr    = exec \&\& su_op \&\& su_mine \&\& ins\[7\];|assign su_wr    = exec \&\& su_op \&\& ins[7];
0|if (pel_fire_hart == slot) outA_n\[|if (!slot) outA_n[
1|if (pel_fire_hart == slot) outA_n\[|if (slot) outA_n[
LIST
  plant hart_undef pe_core.v "rf_wdata = 8'd0;" "rf_wdata = 8'dx;" && control hart_undef "an undefined bit reaches a register" bash "$H/run_harts.sh" "$m" "$O/hart_undef" undef
fi
wait; good=0
for k in "${names[@]}"; do cat "$O/$k.line"; grep -q '| caught |' "$O/$k.line" && good=$((good + 1)); rm -f "$O/$k.line"; done
echo "CONTROLS $([ $good = ${#names[@]} ] && echo PASS || echo FAIL) $good of ${#names[@]} caught by a run that breaks a claim"

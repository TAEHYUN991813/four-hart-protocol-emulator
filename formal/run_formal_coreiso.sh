#!/bin/bash
# 칩 두 벌 miter(pe_coreiso_props.sv)로 코어 1 이 정해진 통로 밖으로 코어 0 을 바꿀 수 없음을 k-induction, PDR, BMC 로 확인하고 도달성 대조와 심은 버그를 돌리는 스크립트
# Usage: [MTMO=<s>] run_formal_coreiso.sh [BMC depth] [BMC seconds] [k-induction and PDR seconds, 0 = skip]
#   MTMO: bmc3 seconds for the reachability control and each planted bug (default 3600; 1800 timed
#   out on a loaded machine on 2026-11-24, the same aig found its trace at 2,680 s)
#   (tools of formal/README.md)
# The host needs about 36 clocks of SPI to start a hart (the reachability trace below), so a
# short BMC from reset says nothing; the bounded check is ABC bmc3 from reset to DEPTH
# clocks (default 64), the same for each planted bug (60 clocks, 3,600 s each; the shift
# unit's bug needed 1,698 s for its 40-clock trace, close to the former 1,800 s). The
# unbounded attempts (smtbmc k-induction, ABC pdr) are optional: on the int5 RTL neither finished (the
# induction fails at depth 4 because nothing ties the hidden state of the two copies
# together; pdr ran 1 h without a counterexample or a proof).
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}; ABC=${ABC:-yosys-abc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs
DEPTH=${1:-64}; TMO=${2:-3600}; TU=${3:-0}; MTMO=${MTMO:-3600}
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/coreiso_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_coreiso_props.sv run_formal_coreiso.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .ciso.XXXX)
trap 'rm -rf "$M"' EXIT
probes() {
  sed -n 's|^ *// cprobe \([^ ]*\) \+[0-9]\+ \+\([^ ]*\) *$|connect -nomap -set \1_a a.\2\nconnect -nomap -set \1_b b.\2|p' pe_coreiso_props.sv
  for x in a b; do
    echo "connect -nomap -set $x.u_prog.u_sram.d d_prog0"
    echo "connect -nomap -set $x.u_shm.u_sram.u_sram.d d_shm0"
    echo "connect -nomap -set $x.u_capmem.u_sram.d d_cap"
    echo "connect -nomap -set $x.u_prog1.u_sram.d d_prog1_$x"
    echo "connect -nomap -set $x.u_shm1.u_sram.u_sram.d d_shm1_$x"
  done
}
front() {  # $1 RTL folder, $2 extra read option
  echo "read_verilog $(ls "$1"/*.v | grep -v '/RM_IHPSG13_[^/]*\.v$' | tr '\n' ' ') sram_free_stub.v"
  echo "read_verilog -formal $2 pe_coreiso_props.sv"
  echo "hierarchy -check -top pe_coreiso_props"
  echo "proc"
  echo "flatten"
  echo "cd pe_coreiso_props"
  probes "$2"
  echo "cd .."
  echo "prep -top pe_coreiso_props"
  echo "check -assert"
}
smt() {
  { front "$1" "${3:-}"; echo "async2sync"; echo "dffunmap"; echo "opt_clean"; echo "write_smt2 -wires $M/$2.smt2"; } > "$M/$2.ys"
  "$YOSYS" -q "$M/$2.ys" > "$L/$2.yosys.log" 2>&1
}
aig() {
  { front "$1" "${3:-}"; echo "async2sync"; echo "chformal -cover -remove"; echo "setundef -anyseq"
    echo "opt -keepdc -fast"; echo "techmap"; echo "opt -fast -nosdff -nodffe"; echo "dffunmap"
    echo "abc -g AND -fast"; echo "aigmap"; echo "opt_clean"; echo "write_aiger -I -B -zinit $M/$2.aig"; } > "$M/$2.aig.ys"
  "$YOSYS" -q "$M/$2.aig.ys" > "$L/$2.aig.yosys.log" 2>&1
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
t=$SECONDS
aig ../src main || { echo "CORE_ISO YOSYS_ERR (see $L/main.aig.yosys.log)"; tail -5 "$L/main.aig.yosys.log"; exit 1; }
# bmc3 can run past -T in wall time on a loaded machine (2026-11-18: frame 41 still running at
# TMO + 100 s, killed before the summary line); the outer timeout only guards against a hang.
timeout $((2 * TMO + 600)) "$ABC" -c "read_aiger $M/main.aig; fold; strash; print_stats; bmc3 -F $DEPTH -T $TMO -v;" > "$L/main.bmc3.log" 2>&1
f=$(grep -o "was asserted in frame [0-9]*" "$L/main.bmc3.log" | head -1 | grep -o "[0-9]*$")
d=$(grep -o "No output asserted in [0-9]* frames" "$L/main.bmc3.log" | tail -1 | grep -o "[0-9][0-9]*")
if [ -n "$f" ]; then echo "CORE_ISO_BMC FAIL (frame $f)"; fail=1
elif [ -n "$d" ]; then echo "CORE_ISO_BMC PASS ($d clocks from reset, $((SECONDS - t)) s)"
else echo "CORE_ISO_BMC ERROR (no summary line; last frame done: $(grep -oE '^ *[0-9]+ \+ :' "$L/main.bmc3.log" | tail -1 | grep -oE '[0-9]+'))"; tail -3 "$L/main.bmc3.log"; fail=1; fi
proved=0
if [ "$TU" -gt 0 ]; then
  t=$SECONDS
  smt ../src main || { echo "CORE_ISO YOSYS_ERR (see $L/main.yosys.log)"; exit 1; }
  timeout "$TU" "$SMTBMC" -s z3 -i -t 4 "$M/main.smt2" > "$L/main.kind.log" 2>&1
  r=$(status "$L/main.kind.log"); echo "CORE_ISO_KIND $r (k-induction depth 4, $((SECONDS - t)) s)"
  [ "$r" = PASS ] && proved=1
  t=$SECONDS
  timeout "$TU" "$ABC" -c "read_aiger $M/main.aig; fold; strash; pdr -v;" > "$L/main.pdr.log" 2>&1
  if grep -q "Property proved" "$L/main.pdr.log"; then echo "CORE_ISO_PDR PASS ($((SECONDS - t)) s)"; proved=1
  elif grep -q "was asserted" "$L/main.pdr.log"; then echo "CORE_ISO_PDR FAIL"; fail=1
  else echo "CORE_ISO_PDR UNDECIDED ($((SECONDS - t)) s, last frame $(grep -oE '^ *[0-9]+ :' "$L/main.pdr.log" | tail -1 | tr -dc 0-9))"; fi
fi
t=$SECONDS
aig ../src reach "-D REACH"
# A bmc3 of 60 frames ends with a trace, with all 60 frames done, or at the time limit with
# fewer done; the last is TIMEOUT, not a verdict: the run fails and the aig is kept in the log
# folder to be run again for longer (rule of commit 8d0a6c6 of the simulation track).
frames() { grep -o "No output asserted in [0-9]* frames" "$1" | tail -1 | grep -o "[0-9][0-9]*"; }
done60() { [ "$(frames "$1")" = 60 ] && ! grep -q "Resource limit reached" "$1"; }
timeout $((2 * MTMO + 600)) "$ABC" -c "read_aiger $M/reach.aig; fold; strash; bmc3 -F 60 -T $MTMO -v;" > "$L/reach.bmc3.log" 2>&1
f=$(grep -o "was asserted in frame [0-9]*" "$L/reach.bmc3.log" | head -1 | grep -o "[0-9]*$")
if [ -n "$f" ]; then echo "CORE_ISO_REACH PASS (core 1 differs between the copies: trace of $f clocks, $((SECONDS - t)) s)"
elif done60 "$L/reach.bmc3.log"; then echo "CORE_ISO_REACH FAIL (no trace in 60 clocks: the check may be vacuous)"; fail=1
else cp "$M/reach.aig" "$L/reach.aig"; echo "CORE_ISO_REACH TIMEOUT (no trace in $(frames "$L/reach.bmc3.log") clocks within $MTMO s; not judged, $L/reach.aig kept)"; fail=1; fi
i=0
while IFS='|' read -r file from to; do
  i=$((i+1)); t=$SECONDS
  mkdir "$M/m$i"; cp ../src/*.v "$M/m$i/"
  mut_apply $i "../src/$file" "$M/m$i/$file" "s/$from/$to/" || { fail=1; continue; }
  aig "$M/m$i" "m$i" || { echo "MUTANT $i YOSYS_ERR"; fail=1; continue; }
  timeout $((2 * MTMO + 600)) "$ABC" -c "read_aiger $M/m$i.aig; fold; strash; bmc3 -F 60 -T $MTMO -v;" > "$L/m$i.bmc3.log" 2>&1
  f=$(grep -o "was asserted in frame [0-9]*" "$L/m$i.bmc3.log" | head -1 | grep -o "[0-9]*$")
  if [ -n "$f" ]; then echo "MUTANT $i caught (bmc3 trace of $f clocks, $((SECONDS - t)) s) $file: $from"
  elif done60 "$L/m$i.bmc3.log"; then echo "MUTANT $i SURVIVED (no trace in 60 clocks) $file: $from"; fail=1
  else cp "$M/m$i.aig" "$L/m$i.aig"; echo "MUTANT $i TIMEOUT (no trace in $(frames "$L/m$i.bmc3.log") clocks within $MTMO s; not judged, $L/m$i.aig kept) $file: $from"; fail=1; fi
done <<'LIST'
pe_core.v|if (peer_sel_we \&\& !sel_we) begin|if (peer_sel_we) begin
pe_core.v|if (peer_gpo_we \&\& !gpo_we) gpo <= peer_gpo;|if (peer_gpo_we) gpo <= peer_gpo;
project.v|      .arm     ((host_arm .. core_arm) \&\& !rx_own),|      .arm     (((host_arm ^ core_arm) ^ c1_cap_arm) \&\& !rx_own),
project.v|  assign in_push  = h_in_push \&\& !hcore;|  assign in_push  = out_push1 ? 1'b1 : (h_in_push \&\& !hcore);
pe_dly.v|if (we0 \&\& sel0 == k\[2:0\]) begin|if (we0 \&\& sel0 == k[2:0] \&\& !(we1 \&\& sel1 == k[2:0])) begin
project.v|      .wdata   (dm_wdata),|      .wdata   (dm_wdata1),
LIST
echo "logs: $L"
if [ $fail -ne 0 ]; then echo "CORE_ISO_ALL FAIL"; exit 1
elif [ $proved -eq 1 ]; then echo "CORE_ISO_ALL PASS (unbounded)"
else echo "CORE_ISO_ALL PASS (bounded: BMC from reset, no unbounded proof)"; fi

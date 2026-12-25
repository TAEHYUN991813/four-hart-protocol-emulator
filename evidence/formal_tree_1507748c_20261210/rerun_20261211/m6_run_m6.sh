#!/bin/bash
# run_formal_coreiso.sh 의 planted bug 블록을 MUTANT 6 하나에만 적용하는 래퍼(12-11 taehyun 재부팅으로 끊긴 첫 run 의 나머지)
# built 2026-12-11 09:26:50 from /home/th/jane_formal/trees/claims_formal_ci25k_1507748c/formal/run_formal_coreiso.sh (md5 a392fb308290b328cd39dca4feeddee5): lines 14-59, 88-89, 96-106, 112-114; lines 15 (cd), 18 ($0 dir) and 22 (L=) point at the tree and this folder; i starts at 5
set -u
cd /home/th/jane_formal/trees/claims_formal_ci25k_1507748c/formal
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
YOSYS=${YOSYS:-yowasp-yosys}; SMTBMC=${SMTBMC:-yowasp-yosys-smtbmc}; ABC=${ABC:-yosys-abc}
. /home/th/jane_formal/trees/claims_formal_ci25k_1507748c/formal/yosys_version.sh; need_yosys "$YOSYS"  # line 18 of the script, its $0 folder written out
DEPTH=${1:-64}; TMO=${2:-3600}; TU=${3:-0}; MTMO=${MTMO:-3600}
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=/home/th/jane_formal/out/claims_formal_ci25k_1507748c/rerun2/logs/coreiso_m6_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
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
frames() { grep -o "No output asserted in [0-9]* frames" "$1" | tail -1 | grep -o "[0-9][0-9]*"; }
done60() { [ "$(frames "$1")" = 60 ] && ! grep -q "Resource limit reached" "$1"; }
i=5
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
project.v|      .wdata   (dm_wdata),|      .wdata   (dm_wdata1),
LIST
echo "logs: $L"
echo "MUTANT6_ONLY fail=$fail"

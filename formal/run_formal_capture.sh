#!/bin/bash
# pe_capture(32 entry 와 깊은 512 entry, 트리거, pre-trigger, capview)를 참조 모델과 비교해 무한 증명과 BMC 로 확인하고, 도달성 대조와 심은 버그를 돌리는 스크립트
# Usage: run_formal_capture.sh   (yosys and yosys-abc on PATH, or set YOSYS and ABC; the
#        system Yosys 0.9 is enough)
#
# The props (pe_capture_props.sv) are turned into an AIGER file: assertions become bad
# states, assumptions constraints, and every register starts at its reset value (the
# first step is a reset anyway). ABC then runs:
#   PROOF  dprove (signal correspondence matches the capture's registers with the
#          model's, then interpolation) on every assertion: unbounded. About 6 minutes.
#   REACH  three traces that must exist, or the proof may be vacuous: the 32-entry buffer
#          fills, a deep capture drops old entries before its trigger and keeps 64, and a
#          deep capture fills all 512 entries (a trace of over 500 clocks). dprove finds
#          them much faster than plain BMC (bmc3 needed over 15 minutes for 80 clocks).
#   MUTANTS planted bugs in copies of pe_capture.v; each must give a counterexample.
set -u
cd "$(dirname "$(realpath "$0")")"
python3 src_stamp.py ../src pe_capture_props.sv run_formal_capture.sh  # what this run reads (src tree, md5), first lines of the output
Y=${YOSYS:-yosys}
A=${ABC:-yosys-abc}
W=$(mktemp -d -p . .cap.XXXX)
trap 'rm -r "$W"' EXIT

# dffunmap: opt folds a synchronous reset into $_SDFF_ cells (pe_capture has them since the
# area reduction), which write_aiger does not take.
aig() {  # aig OUT "DEFINES" [CAPTURE_SOURCE]
  "$Y" -q -p "read_verilog -formal $2 ../src/pe_ffmem.v ${3:-../src/pe_capture.v} pe_capture_props.sv
    prep -top pe_capture_props; flatten; async2sync; opt_clean
    setundef -undriven -anyseq; setundef -zero -init
    opt -fast; techmap; opt -fast; dffunmap; abc -g AND; aigmap; opt_clean
    write_aiger -zinit $1" > "$1.log" 2>&1 || { echo "CAPTURE yosys ERROR (see $1.log)"; exit 2; }
}
prove() { timeout "${2:-1800}" "$A" -c "read_aiger $1; fold; orpos; dprove -T ${3:-60}" 2>&1; }
bmc()   { timeout 3600 "$A" -c "read_aiger $1; fold; bmc3 -F $2" 2>&1; }
cex()   { grep -qiE "NOT EQUIVALENT|was asserted in frame"; }

T0=$(date +%s)
aig "$W/full.aig" ""
R=$(prove "$W/full.aig" 3600)
if echo "$R" | grep -q "Networks are equivalent"; then
  echo "CAPTURE_PROOF PASS (unbounded, every assertion, $(( $(date +%s) - T0 )) s)"
elif echo "$R" | cex; then
  echo "$R" | tail -3; echo "CAPTURE_PROOF FAIL"; exit 1
else
  echo "$R" | tail -3; echo "CAPTURE_PROOF UNDECIDED"; exit 2
fi

for r in "REACH -DREACH 32-entry fill" "REACH_RING -DREACH_RING|-DNO_FF_SLOT deep ring drop then trigger at index 64" \
         "REACH_FULL -DREACH_FULL|-DNO_FF_SLOT deep 512-entry fill"; do
  set -- $r
  name=$1; defs=${2//|/ }; shift 2
  T0=$(date +%s)
  aig "$W/$name.aig" "$defs"
  R=$(prove "$W/$name.aig" 1800 600)
  f=$(echo "$R" | grep -o "was asserted in frame [0-9]*" | head -1 | grep -o "[0-9]*$")
  [ -n "$f" ] || { echo "$R" | tail -2; echo "CAPTURE_$name FAIL (no trace: the proof may be vacuous)"; exit 1; }
  echo "CAPTURE_$name PASS ($*: trace of $f clocks found, $(( $(date +%s) - T0 )) s)"
done

# Mutants: "text|replacement|props" (the text must not contain "|"). props P = dprove without the slot check (PDR up to
# 600 s: the 511-entry bug needs a trace of over 500 clocks), F = BMC of every assertion
# at 12 clocks (bugs of the flip-flop memory show at once).
i=0; bad=0
while IFS='|' read -r from to how; do
  i=$((i+1))
  python3 - "../src/pe_capture.v" "$W/m$i.v" "$from" "$to" <<'PY' || { echo "MUTANT $i not applied"; bad=1; continue; }
import sys
src, dst, a, b = sys.argv[1:]
s = open(src).read()
if s.count(a) != 1:
    sys.exit(1)
open(dst, "w").write(s.replace(a, b))
PY
  if [ "$how" = F ]; then
    aig "$W/m$i.aig" "" "$W/m$i.v"; R=$(bmc "$W/m$i.aig" 12)
  else
    aig "$W/m$i.aig" "-DNO_FF_SLOT" "$W/m$i.v"; R=$(prove "$W/m$i.aig" 900 600)
  fi
  if echo "$R" | cex; then echo "MUTANT $i caught: $from -> $to"; else echo "MUTANT $i SURVIVED: $from -> $to"; bad=1; fi
done <<'LIST'
(deep_on ? 9'd511 : 9'd31)|(deep_on ? 9'd511 : 9'd30)|P
last) & mask);|last) & 8'hff);|P
dt <= dt + 8'd1;|dt <= dt + 8'd2;|P
capview[count[4:0]] <= 1'b1;|capview[count[4:0] + 5'd1] <= 1'b1;|F
fb_ok    = (state == S_IDLE) && !ext_busy;|fb_ok    = !ext_busy;|F
end else if (stop) begin|end else if (1'b0) begin|P
        div     <= 15'd0;|        div     <= div;|P
(count[8:0] == {pre_q, 6'd0})|(count[8:0] == {pre_q, 6'd1})|P
(tedge[3] && epin && !elast)|(tedge[3] && !epin && elast)|P
(((pins ^ tval) & tmask) == 8'd0)|(((pins ^ tval) & tmask) != 8'hff)|P
assign mem_addr  = base + (mem_we ? count[8:0] : draddr);|assign mem_addr  = mem_we ? base + count[8:0] : draddr;|P
wire        pause    = ext_busy && !deep_on;|wire        pause    = ext_busy;|P
tpos <= count[8:0];|tpos <= count[8:0] + 9'd1;|P
(deep_on ? 9'd511 : 9'd31)|(deep_on ? 9'd510 : 9'd31)|P
(wr && !deep_on)|(wr)|F
assign mem_we    = wr;|assign mem_we    = wr && deep_on;|P
if (arm && deep && !clear) capview <= 32'd0;|if (1'b0) capview <= 32'd0;|F
if (fbw && !fbw_word[5]) capview|if (1'b0) capview|F
assign view = !vaddr[5] && capview|assign view = capview|F
LIST
[ $bad -eq 0 ] && echo "CAPTURE_MUTANTS PASS ($i caught)" || { echo "CAPTURE_MUTANTS FAIL"; exit 1; }
# every check above exits on a failure, so reaching here means proof, reach and mutants all passed (same _ALL form as iso and shm)
echo "CAPTURE_ALL PASS"

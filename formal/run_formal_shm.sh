#!/bin/bash
# pe_shm(코어 공유 SRAM 중재기)의 읽기 값, hart 허가, queue 지연, 영채움 주장을 PDR 로 무한 증명하고 BMC, 심은 버그를 돌리는 스크립트
# Usage: run_formal_shm.sh [NQ] [PDR seconds]   (yowasp-yosys and yosys-abc, formal/README.md)
# pe_shm_props.sv states the claims; sram_track_stub.v stands in for the SRAM macro and
# keeps one word (tw, chosen by the solver). Steps: BMC_FILL a 134-clock check from reset
# with the real 128-clock zero fill in the reference (the fill, then 6 clocks of reads);
# the others leave the fill out of the reference (-DNOFILL: no claim on a word before its
# first write) and shorten it to 4 clocks (pe_shm FILL = 2): BMC 12 clocks from reset,
# BMC_DEEP as many clocks as fit in half an hour (up to 64), STR_BMC the claims with the
# strengthening invariants (STRENGTHEN) for 16 clocks, PDR and IND (the inductive step of
# k-induction, up to 16) on the claims with the invariants, both unbounded proofs if they
# finish; REACH a trace that must exist (a hart load of a word that is still in the write
# queue, so the forwarding is exercised); MUTANTS planted bugs in copies of pe_shm.v (BMC,
# then BMC_FILL, then a 64-clock BMC with the short fill, then pdr).
set -u
cd "$(dirname "$(realpath "$0")")"
YOSYS=${YOSYS:-yowasp-yosys}; ABC=${ABC:-yosys-abc}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"  # Yosys 0.55 of the logged runs
NQ=${1:-40}; TP=${2:-1800}
# FORMAL_LOGS: another folder for the logs (a run in a work tree sends them to scratch, so the
# evidence check is not broken by untracked folders); unset: formal/logs, as before.
L=${FORMAL_LOGS:-logs}/shm_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src pe_shm_props.sv run_formal_shm.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .shm.XXXX)
trap 'rm -rf "$M"' EXIT
aig() {  # $1 pe_shm source, $2 tag, $3 extra defines, $4 FILL (default 7)
  cat > "$M/$2.ys" <<YS
read_verilog -formal -DFORMAL ${3:-} $1 sram_track_stub.v pe_shm_props.sv
chparam -set NQ $NQ -set FILL ${4:-7} pe_shm_props
hierarchy -check -top pe_shm_props
proc
flatten
cd pe_shm_props
connect -nomap -set dut.u_sram.u_sram.tw tw
$(case "${3:-}" in *STRENGTHEN*) sed -n 's|^ *// sprobe \([^ ]*\) \+\([^ ]*\) *$|connect -nomap -set \1 \2|p' pe_shm_props.sv;; esac)
cd ..
prep -top pe_shm_props
async2sync
chformal -cover -remove
setundef -anyseq
opt -keepdc -fast
techmap
opt -fast -nosdff -nodffe
dffunmap
abc -g AND -fast
aigmap
opt_clean
write_aiger -I -B -zinit -map $M/$2.aim $M/$2.aig
YS
  "$YOSYS" -q "$M/$2.ys" > "$L/$2.yosys.log" 2>&1
}
fail=0; known=0
# Planted bugs no bound here decides, each with its reason (director 2026-11-25, option b): an
# UNDECIDED verdict on one of them is counted and shown in the last line, not failed; any
# other UNDECIDED fails the run.
declare -A KNOWN_UNDECIDED=(
  [4]="age rule removed: a counterexample needs more than NQ = 40 clocks of a waiting word; ABC bmc3 reached 17 frames in 3600 s, &bmcs 19 frames and pdr no answer in 3 h (2026-11-25, plan 22.1)"
)
t=$SECONDS
bmc() {  # $1 tag, $2 frames, $3 log -> echoes the failing frame or nothing; 0 = ran to the end
  timeout 3600 "$ABC" -c "read_aiger $M/$1.aig; fold; strash; bmc3 -F $2 -v;" > "$3" 2>&1
  grep -o "was asserted in frame [0-9]*" "$3" | head -1 | grep -o "[0-9]*$"
}
aig ../src/pe_shm.v fill || { echo "SHM_YOSYS_ERR (see $L/fill.yosys.log)"; tail -5 "$L/fill.yosys.log"; exit 1; }
f=$(bmc fill 134 "$L/fill.bmc3.log")
if [ -n "$f" ]; then echo "SHM_BMC_FILL FAIL (frame $f)"; fail=1
elif grep -q "No output asserted in 134 frames" "$L/fill.bmc3.log"; then echo "SHM_BMC_FILL PASS (134 clocks from reset, the 128-clock zero fill in the reference, $((SECONDS - t)) s)"
else echo "SHM_BMC_FILL ERROR"; tail -3 "$L/fill.bmc3.log"; fail=1; fi
t=$SECONDS
aig ../src/pe_shm.v main -DNOFILL 2
f=$(bmc main 12 "$L/main.bmc3.log")
if [ -n "$f" ]; then echo "SHM_BMC FAIL (frame $f)"; fail=1
elif grep -q "No output asserted in 12 frames" "$L/main.bmc3.log"; then echo "SHM_BMC PASS (12 clocks from reset, short fill, $((SECONDS - t)) s)"
else echo "SHM_BMC ERROR"; tail -3 "$L/main.bmc3.log"; fail=1; fi
t=$SECONDS
# Deeper BMC with the short fill: as many clocks as fit in half an hour, up to 64.
timeout 1900 "$ABC" -c "read_aiger $M/main.aig; fold; strash; bmc3 -F 64 -T 1800 -v;" > "$L/deep.bmc3.log" 2>&1
f=$(grep -o "was asserted in frame [0-9]*" "$L/deep.bmc3.log" | head -1 | grep -o "[0-9]*$")
d=$(grep -o "No output asserted in [0-9]* frames" "$L/deep.bmc3.log" | tail -1 | grep -o "[0-9][0-9]*")
if [ -n "$f" ]; then echo "SHM_BMC_DEEP FAIL (frame $f)"; fail=1
elif [ -n "$d" ]; then echo "SHM_BMC_DEEP PASS ($d clocks from reset, short fill, $((SECONDS - t)) s)"
else echo "SHM_BMC_DEEP ERROR"; tail -3 "$L/deep.bmc3.log"; fail=1; fi
t=$SECONDS
# Unbounded: the claims with the strengthening invariants of pe_shm_props.sv
# (STRENGTHEN). First a BMC of the invariants (they must hold where the claims do),
# then PDR, then the inductive step of k-induction (ABC ind, uniqueness constraints).
aig ../src/pe_shm.v str "-DNOFILL -DSTRENGTHEN" 2
f=$(bmc str 16 "$L/str.bmc3.log")
if [ -n "$f" ]; then echo "SHM_STR_BMC FAIL (an invariant is false: frame $f)"; fail=1
elif grep -q "No output asserted in 16 frames" "$L/str.bmc3.log"; then echo "SHM_STR_BMC PASS (claims and invariants, 16 clocks from reset, $((SECONDS - t)) s)"
else echo "SHM_STR_BMC ERROR"; tail -3 "$L/str.bmc3.log"; fail=1; fi
t=$SECONDS
timeout 1900 "$ABC" -c "read_aiger $M/str.aig; fold; strash; orpos; ind -F 16 -T 1800 -u -v;" > "$L/str.ind.log" 2>&1
if grep -qi "proved\|holds" "$L/str.ind.log"; then echo "SHM_IND PASS (unbounded, $((SECONDS - t)) s)"
else echo "SHM_IND UNDECIDED (no inductive proof up to depth 16, $((SECONDS - t)) s)"; fi
t=$SECONDS
timeout "$TP" "$ABC" -c "read_aiger $M/str.aig; fold; strash; print_stats; pdr -v;" > "$L/main.pdr.log" 2>&1
if grep -q "Property proved" "$L/main.pdr.log"; then echo "SHM_PDR PASS (unbounded, every claim and invariant, NQ = $NQ, $((SECONDS - t)) s)"
elif grep -q "was asserted" "$L/main.pdr.log"; then echo "SHM_PDR FAIL ($(grep -o 'Output [0-9]* of miter' "$L/main.pdr.log" | head -1))"; fail=1
else echo "SHM_PDR UNDECIDED (no proof in $TP s; the BMC results above stand)"; fi
t=$SECONDS
aig ../src/pe_shm.v reach "-DREACH -DNOFILL" 2
timeout 1800 "$ABC" -c "read_aiger $M/reach.aig; fold; strash; bmc3 -F 200 -v;" > "$L/reach.bmc3.log" 2>&1
f=$(grep -o "was asserted in frame [0-9]*" "$L/reach.bmc3.log" | head -1 | grep -o "[0-9]*$")
[ -n "$f" ] && echo "SHM_REACH PASS (a load forwarded from the write queue: trace of $f clocks, $((SECONDS - t)) s)" || { echo "SHM_REACH FAIL (no trace: the read claim may be vacuous)"; fail=1; }
i=0
while IFS= read -r line; do
  from=${line%%' %%% '*}; to=${line#*' %%% '}
  i=$((i+1)); t=$SECONDS
  python3 - ../src/pe_shm.v "$M/m$i.v" "$from" "$to" <<'PY' || { echo "MUTANT $i not applied: $from"; fail=1; continue; }
import sys
src, dst, a, b = sys.argv[1:]
s = open(src).read()
if s.count(a) != 1:
    sys.exit(1)
open(dst, "w").write(s.replace(a, b))
PY
  aig "$M/m$i.v" "m${i}n" -DNOFILL 2
  f=$(bmc "m${i}n" 12 "$L/m${i}n.bmc3.log")
  if [ -n "$f" ]; then echo "MUTANT $i caught (BMC trace of $f clocks, $((SECONDS - t)) s): $from"; continue; fi
  aig "$M/m$i.v" "m$i"
  f=$(bmc "m$i" 134 "$L/m$i.bmc3.log")
  if [ -n "$f" ]; then echo "MUTANT $i caught (BMC_FILL trace of $f clocks, $((SECONDS - t)) s): $from"; continue; fi
  f=$(bmc "m${i}n" 64 "$L/m${i}d.bmc3.log")
  if [ -n "$f" ]; then echo "MUTANT $i caught (deep BMC trace of $f clocks, short fill, $((SECONDS - t)) s): $from"; continue; fi
  timeout 1800 "$ABC" -c "read_aiger $M/m${i}n.aig; fold; strash; pdr -v;" > "$L/m$i.pdr.log" 2>&1
  if grep -q "Property proved" "$L/m$i.pdr.log"; then echo "MUTANT $i SURVIVED: $from"; fail=1
  elif grep -q "was asserted" "$L/m$i.pdr.log"; then echo "MUTANT $i caught (pdr, $((SECONDS - t)) s): $from"
  elif [ -n "${KNOWN_UNDECIDED[$i]:-}" ]; then echo "MUTANT $i UNDECIDED, known (${KNOWN_UNDECIDED[$i]}): $from"; known=$((known+1))
  else echo "MUTANT $i UNDECIDED (no trace within the bounds, pdr gave no answer; counts as not caught): $from"; fail=1; fi
done <<'LIST'
      if (hit[0]) qfind = {1'b1, d0}; %%%       if (1'b0) qfind = {1'b1, d0};
          if (s_wr && s_off[8:2] == 7'd0) vn[s_off[1:0]] = 1'b0; %%%           if (1'b0) vn[s_off[1:0]] = 1'b0;
      if ((s_wr && s_addr == (rd_p ? rd_pw : pw)) || (push && w_word == (rd_p ? rd_pw : pw))) %%%       if (push && w_word == (rd_p ? rd_pw : pw))
  wire        wq_urg = w_full || (w_pend && qage == QAGE); %%%   wire        wq_urg = w_full;
      s_addr = {ic[6], 2'b00, ic[5:0]}; %%%       s_addr = {1'b0, ic[6], 1'b0, ic[5:0]};
      s_bm   = h_addr[0] ? 16'h00FF : 16'hFF00; %%%       s_bm   = h_addr[0] ? 16'hFF00 : 16'h00FF;
  wire [15:0] md0  = mhit[0] ? (qd0 & ~s_bm) | (s_din & s_bm) : qd0; %%%   wire [15:0] md0  = qd0;
  assign h_gnt = sel_h; %%%   assign h_gnt = h_req;
  wire busy_u = init || sel_x || wq_urg || lr_urg; %%%   wire busy_u = init || sel_x || wq_urg;
          if (rd_l && f_off[8:2] == 7'd0) begin %%%           if (rd_l) begin
LIST
echo "logs: $L"
[ $fail -eq 0 ] && echo "SHM_ALL PASS${known:+ ($known known undecided)}" | sed 's/ (0 known undecided)//' || { echo "SHM_ALL FAIL"; exit 1; }

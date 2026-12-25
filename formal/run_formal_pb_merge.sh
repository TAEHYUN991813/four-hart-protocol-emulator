#!/bin/bash
# 두 Protocol Block 의 핀 합성(project.v 의 pb_low1/pb_low2/pb_oe 와 u_core 포트 식)이 core 1 PB 가 꺼져 있으면 PB 하나일 때의 식과 pad 입력이 같고, 둘이 켜져 있으면 반 clock 마다 wired AND 임을 SAT 로 증명하고 심은 버그가 잡히는지 보는 스크립트
# Usage: run_formal_pb_merge.sh [timeout_s]   (logs: formal/logs/pb_merge_<timestamp>/)
# The miter is made from ../src/project.v: the wire lines of pb_low1, pb_low2 and pb_oe and the
# peer_low, peer_high, peer_oe, pb_oe and pb_flip connections of u_core are copied as they are.
# What pe_pad takes from them (pe_core.v: want_out from drive_high & ~drive_low, want_oe, and
# pb_oe & pb_flip, the only use of pb_flip in pe_pad.v) is compared:
#   M1: with su1_oe = 0, equal to the expressions of one Protocol Block (the chip before the
#       second block: peer_low c1_low | (su_oe & ~su_v1), peer_high c1_high | (su_oe & su_v1),
#       peer_oe c1_oe | su_oe, pb_oe su_oe, pb_flip su_flip), for every other input;
#   M2: with no hart driving (own and core 1 hart terms 0), on a pin a block drives, the first
#       half is low exactly when a block drives it low in its first half, and the second half
#       (after pe_pad's flip) exactly when a block drives it low in its second half.
# Prints PBM_M1, PBM_M2, one MUTANT line per planted bug and PBM_ALL.
set -u
cd "$(dirname "$(realpath "$0")")"
. ./mutant_lib.sh  # planted-bug verdicts (SED_ERROR, NOT_APPLIED, YOSYS_ERR, caught, SURVIVED)
YOSYS=${YOSYS:-yowasp-yosys}; TMO=${1:-600}
. "$(dirname "$(realpath "$0")")/yosys_version.sh"; need_yosys "$YOSYS"
L=${FORMAL_LOGS:-logs}/pb_merge_$(date +%Y%m%d_%H%M%S); mkdir -p "$L"
python3 src_stamp.py ../src run_formal_pb_merge.sh mutant_lib.sh | tee "$L/src_stamp.txt"  # what this run reads (src tree, md5)
M=$(mktemp -d -p . .pbm.XXXX)
gen() {  # $1 project.v (or a planted-bug copy), $2 output .sv
  python3 - "$1" "$2" <<'PY'
import re, sys
t = open(sys.argv[1]).read()
wires = [re.search(rf"^\s*wire \[7:0\]\s+{n}\s*=.*?;\s*$", t, re.M | re.S) for n in ("pb_low1", "pb_low2", "pb_oe")]
core = re.search(r"pe_core u_core \((.*?)\n  \);", t, re.S).group(1)
port = {p: re.search(rf"\.{p}\s*\((.*?)\),?\s*$", core, re.M).group(1) for p in ("peer_low", "peer_high", "peer_oe", "pb_oe", "pb_flip")}
assert all(wires), "pb_low1, pb_low2 or pb_oe not found"
body = "\n".join(w.group(0).strip() for w in wires)
sv = f"""module pb_merge_miter (
  input wire [7:0] su_out, su_oe, su_x, su_flip, su1_out, su1_oe, su1_x, su1_flip,
  input wire [7:0] c1_low, c1_high, c1_oe, own_low, own_high, own_oe
);
  wire [7:0] su_v1 = su_out ^ su_x ^ su_flip;
  wire [7:0] su1_v1 = su1_out ^ su1_x ^ su1_flip;
  {body}
  // the chip's expressions (project.v, u_core ports)
  wire [7:0] n_low = {port['peer_low']}, n_high = {port['peer_high']}, n_oe = {port['peer_oe']};
  wire [7:0] n_pboe = {port['pb_oe']}, n_pbfl = {port['pb_flip']};
  // one Protocol Block
  wire [7:0] o_low = c1_low | (su_oe & ~su_v1), o_high = c1_high | (su_oe & su_v1), o_oe = c1_oe | su_oe;
  wire [7:0] o_pboe = su_oe, o_pbfl = su_flip;
  // what pe_pad takes (pe_core.v drive_low, drive_high, want_out, want_oe; pe_pad.v flip)
  wire [7:0] n_wout = (own_high | n_high) & ~(own_low | n_low), o_wout = (own_high | o_high) & ~(own_low | o_low);
  wire [7:0] n_woe = own_oe | n_oe, o_woe = own_oe | o_oe;
  wire [7:0] n_fl = n_pboe & n_pbfl, o_fl = o_pboe & o_pbfl;
  // M2: each block's value in each half, the wired AND of the blocks
  wire [7:0] lo1 = (su_oe & ~su_v1) | (su1_oe & ~su1_v1);
  wire [7:0] lo2 = (su_oe & ~(su_v1 ^ su_flip)) | (su1_oe & ~(su1_v1 ^ su1_flip));
  wire [7:0] on = su_oe | su1_oe;
`ifdef M1
  always @* if (su1_oe == 8'd0) assert (n_wout == o_wout && n_woe == o_woe && n_fl == o_fl);
`else
  always @* if (own_low == 0 && own_high == 0 && own_oe == 0 && c1_low == 0 && c1_high == 0 && c1_oe == 0)
    assert ((n_woe & on) == on && (n_wout & on) == (~lo1 & on) && ((n_wout ^ n_fl) & on) == (~lo2 & on));
`endif
endmodule
"""
open(sys.argv[2], "w").write(sv)
PY
}
prove() {  # $1 sv, $2 define, $3 log; Status line as the smtbmc scripts print it
  timeout "$TMO" "$YOSYS" -p "read_verilog -formal -D$2 $1; prep -top pb_merge_miter; chformal -lower; sat -prove-asserts -verify" > "$3" 2>&1
  if grep -q "SAT proof finished - no model found: SUCCESS" "$3"; then echo "Status: PASSED" >> "$3"
  elif grep -q -E "SAT proof finished - model found: FAIL|proof did fail" "$3"; then echo "Status: FAILED" >> "$3"; fi
}
status() { grep -q "Status: PASSED" "$1" && echo PASS || { grep -q "Status: FAILED" "$1" && echo FAIL || echo ERROR; }; }
fail=0
gen ../src/project.v "$M/main.sv" || { echo "PBM_GEN_ERROR"; exit 1; }
cp "$M/main.sv" "$L/main.sv"
prove "$M/main.sv" M1 "$L/m1.log"; r=$(status "$L/m1.log"); echo "PBM_M1 $r (core 1 block off: pad inputs as with one block)"; [ "$r" = PASS ] || fail=1
prove "$M/main.sv" M2 "$L/m2.log"; r=$(status "$L/m2.log"); echo "PBM_M2 $r (both blocks: wired AND in each half clock)"; [ "$r" = PASS ] || fail=1
# planted bugs in project.v; each must give a counterexample in the property named
i=0
while IFS='#' read -r prop from to; do
  i=$((i+1))
  mut_apply $i ../src/project.v "$M/p$i.v" "s/$from/$to/" || { fail=1; continue; }
  gen "$M/p$i.v" "$M/p$i.sv" 2> "$L/p$i.gen.log" || { echo "MUTANT $i YOSYS_ERR (gen): $from"; fail=1; continue; }
  prove "$M/p$i.sv" "$prop" "$L/p$i.log"
  touch "$M/p$i.smt2"; echo x > "$M/p$i.smt2"   # mut_verdict wants a non-empty model file: the miter was built
  mut_verdict $i "$M/p$i.smt2" "$L/p$i.log" "$prop" "$from" || fail=1
done <<'LIST'
M2#\.pb_flip  (pb_low1 ^ pb_low2),#.pb_flip  (su_flip | su1_flip),
M1#\.pb_flip  (pb_low1 ^ pb_low2),#.pb_flip  (su_flip | su1_flip),
M1#(su_oe \& ~(su_v1 ^ su_flip))#(su_oe \& ~su_v1)
M1#pb_low1 = (su_oe \& ~su_v1) | #pb_low1 = 
M2#\.peer_oe  (c1_oe | pb_oe),#.peer_oe  (c1_oe | su_oe),
M2#(su1_oe \& ~(su1_v1 ^ su1_flip))#(su1_oe \& ~su1_v1)
LIST
rm -rf "$M"
[ $fail -eq 0 ] && echo "PBM_ALL PASS" || echo "PBM_ALL FAIL"

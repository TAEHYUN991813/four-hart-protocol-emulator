#!/usr/bin/env bash
# yosys FSM 재인코딩(fsm 패스)이 pe_hostif 의 출력을 바꾸지 않음을 모듈 단위로 증명하는 스크립트
#
# run_equiv_gl.sh compares the netlist with the RTL after yosys' fsm pass (the hardening
# re-encoded u_host.state and u_eth.state one-hot). This script closes that gap: for each
# module with an extracted FSM it builds a miter of the plain RTL module and the same
# module after "opt; fsm; opt", resets both for three steps, then compares every module
# output on every step for any input sequence, and proves it with ABC (dprove, then pdr).
#
# Usage: formal/run_equiv_fsm.sh [OUT_DIR]
# Env: REPO, YOSYS, ABC as in run_equiv_gl.sh. GATE_SRC: a source folder to read the
#      re-encoded side from instead of src/ (used for the mutant control).
set -euo pipefail
ROOT=${REPO:-$(cd "$(dirname "$0")/.." && pwd)}
OUT=$(mkdir -p "${1:-$ROOT/formal/equiv_fsm_build}" && cd "${1:-$ROOT/formal/equiv_fsm_build}" && pwd)
YOSYS=${YOSYS:-yosys}
ABC=${ABC:-yosys-abc}
cd "$OUT"
fail=0
for MOD in pe_hostif; do
  T0=$(date +%s)
  mkdir -p "$MOD"; cd "$MOD"
  cp "$ROOT/src/$MOD.v" gold_src.v                 # yowasp-yosys sees the work folder only
  "$YOSYS" -q -l gold.log -p "
read_verilog gold_src.v
hierarchy -check -top $MOD; proc; flatten; memory_map; opt_clean
rename $MOD gold
write_rtlil gold.il"
  cp "${GATE_SRC:-$ROOT/src}/$MOD.v" gate_src.v   # yowasp-yosys sees the work folder
  "$YOSYS" -q -l gate.log -p "
read_verilog gate_src.v
hierarchy -check -top $MOD; proc; opt_expr; opt_clean; opt -nodffe -nosdff; fsm; opt
flatten; memory_map; opt_clean
rename $MOD gate
write_rtlil gate.il"
  grep -q "Recoding FSM" gate.log || { echo "$MOD: no FSM was re-encoded (check gate.log)"; }
  python3 - <<'EOF'
import re
def ports(path, top):
    text = open(path).read()
    body = text[text.index(f"module \\{top}\n"):]
    body = body[:body.index("\nend\n")]
    return [(m.group(3), int(m.group(1) or 1), m.group(2)) for m in
            re.finditer(r"^\s*wire (?:width (\d+) )?(input|output) \d+ \\(\S+)$", body, re.M)]
g, t = ports("gold.il", "gold"), ports("gate.il", "gate")
assert sorted(g) == sorted(t), set(g) ^ set(t)
ins = [p for p in g if p[2] == "input"]
outs = [p for p in g if p[2] == "output"]
esc = lambda n: "\\" + n + " "
L = ["module top("]
L += [f"  input wire [{w-1}:0] {esc(n)}," for n, w, _ in ins]
L += ["  output wire bad);",
      "  reg [2:0] steps = 3'd0;",
      "  always @($global_clock) if (steps != 3'd7) steps <= steps + 3'd1;",
      "  reg clk_r = 1'b0;",
      "  always @($global_clock) clk_r <= ~clk_r;",
      "  wire in_reset = (steps < 3'd3);",
      "  wire compare = (steps > 3'd3);"]
for n, w, _ in outs:
    L += [f"  wire [{w-1}:0] {esc('g.' + n)}, {esc('t.' + n)};"]
def conns(pfx):
    c = []
    for n, w, _ in ins:
        src = {"rst_n": "(" + esc("rst_n") + "& ~in_reset)", "clk": "clk_r"}.get(n, esc(n))
        c.append(f"    .{esc(n)}({src})")
    for n, w, _ in outs:
        c.append(f"    .{esc(n)}({esc(pfx + n)})")
    return ",\n".join(c)
L += ["  gold u_gold (", conns("g."), "  );", "  gate u_gate (", conns("t."), "  );"]
diff = " | ".join(f"({esc('g.' + n)} != {esc('t.' + n)})" for n, w, _ in outs)
L += [f"  assign bad = compare & ({diff});", "endmodule"]
open("miter.v", "w").write("\n".join(L) + "\n")
print(f"miter: {len(outs)} outputs ({sum(w for n, w, _ in outs)} bits) compared")
EOF
  "$YOSYS" -q -l aig.log -p "
read_rtlil gold.il
read_rtlil gate.il
read_verilog -formal miter.v
hierarchy -top top
proc; flatten
clk2fflogic
setundef -undriven -anyseq
setundef -zero -init
opt -fast; techmap; opt -fast
dffunmap
abc -g AND; aigmap; opt_clean
write_aiger -zinit miter.aig"
  "$ABC" -c "read_aiger miter.aig; print_stats; dprove -v" > dprove.log 2>&1 || true
  if ! grep -q "Networks are equivalent" dprove.log; then
    "$ABC" -c "read_aiger miter.aig; print_stats; pdr -v -T 1800" > pdr.log 2>&1 || true
  fi
  if grep -q "Networks are equivalent" dprove.log || grep -q "Property proved" pdr.log 2>/dev/null; then
    echo "PASS: $MOD after fsm re-encoding is sequentially equivalent ($(( $(date +%s) - T0 )) s)"
  else
    echo "FAIL: $MOD, see $OUT/$MOD/dprove.log and pdr.log"; fail=1
  fi
  cd "$OUT"
done
exit $fail

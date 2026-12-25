#!/usr/bin/env bash
# v1 RTL(rtl-freeze-v1 의 src)과 v2 RTL(C1 pelsel.oe, C2 경합 플래그와 호스트 CONT_R 을 더한 src)이 새 부호를 쓰지 않는 한 칩 핀과 매크로 핀에서 순차적으로 같음을 ABC 로 증명하는 스크립트
#
# Method: formal/run_equiv_gl.sh (the 5.5 equivalence harness) with both sides RTL.
#  Gold = the v1 src (V1_REV, default c067445e = rtl-freeze-v1, src a5e5cff8), gate = the src
#  of this tree (v2). Both are read the same way as the gold of run_equiv_gl.sh with
#  CUT_DLY=1: PE_DLY_CELLS and the liberty, yosys' fsm pass, the SRAM macros and the 1,196
#  delay cells cut out by instance name (their inputs compared from step 0, their outputs
#  free inputs shared by both sides), clk2fflogic (one step = one clock edge), reset held for
#  steps 0..2, the chip outputs compared from step 4 on, every register at its reset value.
#  Constraint (scorr -c -N 1, then fold): in no step does a hart of either core execute
#  pelsel.oe (op 0, ins[3:0] = 7 with ins[4] = 1; v1 ignores ins[4]; u_core.exec /
#  u_core1.exec and ins of the v2 side), and in no step does the host interface of the v2
#  side load a CONT_R byte (cont_take, a v2-only wire, tapped on the gate side only; yosys'
#  fsm pass recodes u_host.state, so the state itself is not a usable tap). After host
#  command 0x35 (ignored by v1) every byte the host clocks loads a CONT_R byte, the command
#  byte included, and that load is the first step where v2 can answer differently, so the
#  constraint removes every use of CONT_R (GATE/v2_20261220/SPEC_C1_C2.md). The two sides
#  agree on the core taps until the first difference. The proof then says: as long as no firmware executes pelsel.oe and no host
#  sends CONT_R, v2 drives the same chip pins and the same macro and delay cell pins as v1 at
#  every step. The launch mode bit (pel_ref_oe, fire_oe) and the contention flag registers of
#  v2 are not observable then and are left to signal correspondence.
#  Control (CONTROL=1): the same miter without the constraint must be NOT equivalent (CONT_R
#  answers the flags in v2 and 0 in v1).
#  RTL_REV: v2 raises the STATUS byte 11 constant (0x0E); v1 has 0x0D. By default (REV_PIN=1)
#  the gate is a copy of the v2 src whose RTL_REV line carries the v1 value; the run checks
#  that this one line is the only difference of the copy. REV_PIN=0 (negative control) leaves
#  the constant as it is and must FAIL; REV_PIN=v1 instead gives the v1 copy the v2 value.
#
# Usage: PDK_ROOT=<IHP PDK> [V1_REV=<rev>] [V2_SRC=<dir>] [CONTROL=1] [REV_PIN=1|0|v1] formal/run_equiv_v1v2.sh [out_dir]
#   V2_SRC: the v2 src (default src/ of this tree); a planted mutant copy must FAIL.
# Env: YOSYS (>= 0.40), ABC (default yosys-abc), LIB or PDK_ROOT.
# Last line: EQUIV_V1V2 PASS / FAIL (counterexample) / UNDECIDED (exit 3, no verdict)
#   (CONTROL=1: EQUIV_V1V2_CONTROL PASS when not equivalent).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/.." && pwd)
V1_REV=${V1_REV:-c067445e}
OUT=$(mkdir -p "${1:-$ROOT/formal/equiv_v1v2_build}" && cd "${1:-$ROOT/formal/equiv_v1v2_build}" && pwd)
YOSYS=${YOSYS:-yosys}
ABC=${ABC:-yosys-abc}
[ -n "${LIB:-}" ] || [ -n "${PDK_ROOT:-}" ] || { echo "run_equiv_v1v2.sh: set PDK_ROOT (or LIB)" >&2; exit 2; }
LIB=${LIB:-$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib}
TOP=tt_um_taehyun9999_protocol_emulator
cd "$OUT"
T0=$(date +%s)
# v1 src: from git when the tree has it, else a v1_src/ left by an earlier run (a copy
# without .git, e.g. on a remote machine).
if git -C "$ROOT" rev-parse -q --verify "$V1_REV^{commit}" > /dev/null 2>&1; then
  rm -rf -- "${OUT:?}/v1_src"; mkdir v1_src
  git -C "$ROOT" archive "$V1_REV" src | tar -x -C v1_src
  echo "v1: $V1_REV src tree $(git -C "$ROOT" rev-parse "$V1_REV:src")" | tee v1_rev.txt
fi
[ -d v1_src/src ] || { echo "run_equiv_v1v2.sh: no v1 src ($V1_REV)" >&2; exit 2; }
V2_SRC=$(cd "${V2_SRC:-$ROOT/src}" && pwd)
REV_PIN=${REV_PIN:-1}
REVL='localparam \[7:0\] RTL_REV = '
rev_of() { grep -o "${REVL}8'h[0-9A-Fa-f]*" "$1/pe_hostif.v" | grep -o "8'h.*"; }
R1=$(rev_of v1_src/src); R2=$(rev_of "$V2_SRC")
pin_copy() {  # $1 = src dir, $2 = copy dir, $3 = value; the copy may differ in that line only
  rm -rf -- "${2:?}"; cp -r "$1" "$2"
  sed -i "s/${REVL}8'h[0-9A-Fa-f]*;/localparam [7:0] RTL_REV = $3;/" "$2/pe_hostif.v"
  n=$(diff "$1/pe_hostif.v" "$2/pe_hostif.v" | grep -c '^[<>]' || true)
  diff -rq "$1" "$2" | grep -v pe_hostif.v && { echo "rev pin: other files differ" >&2; exit 2; }
  [ "$n" = 2 ] || [ "$3" = "$(rev_of "$1")" ] || { echo "rev pin: $n diff lines" >&2; exit 2; }
}
case "$REV_PIN" in
  1)  pin_copy "$V2_SRC" "$OUT/v2_src_pin" "$R1"; V2_SRC=$OUT/v2_src_pin ;;
  v1) pin_copy v1_src/src "$OUT/v1_src_pin" "$R2"; rm -rf -- v1_src/src; mv "$OUT/v1_src_pin" v1_src/src ;;
  0)  ;;
  *)  echo "REV_PIN must be 1, 0 or v1" >&2; exit 2 ;;
esac
echo "RTL_REV: v1 $R1, v2 $R2, REV_PIN=$REV_PIN (gold $(rev_of v1_src/src), gate $(rev_of "$V2_SRC"))" | tee rev_pin.txt
echo "v2: $(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo no-git) src $V2_SRC md5 $(cat "$V2_SRC"/*.v | md5sum | cut -c1-12)" | tee v2_rev.txt

blackboxes() {  # $1 = files or modules, $2.. = .v files
  python3 -c 'import re, sys
bb = {f: re.findall(r"\(\*\s*blackbox\s*\*\)\s*module\s+(\w+)", open(f).read()) for f in sys.argv[2:]}
print(" ".join([f for f in bb if bb[f]] if sys.argv[1] == "files" else [m for f in bb for m in bb[f]]))' "$@"
}
printf '(* blackbox *)\nmodule pe_dlycell (input A, output X);\nendmodule\n' > dlycell_bb.v
side() {  # $1 = name (gold/gate), $2 = src dir
  local src=$2 msrc mods rtl sel="" m
  msrc=$(blackboxes files "$src"/*.v); mods="$(blackboxes modules "$src"/*.v) pe_dlycell"
  rtl=$(ls "$src"/*.v | grep -vxF -f <(printf '%s\n' $msrc) | tr '\n' ' ')
  local cut="select -assert-count 1196 $TOP/t:pe_dlycell"
  for m in $mods; do cut="$cut
select -write macros_$1.$m.txt $TOP/t:$m"; sel="$sel $TOP/t:$m"; done
  cut="$cut
expose -evert$sel
select -assert-none$sel"
  rm -f macros_$1.*.txt
  "$YOSYS" -q -l $1.log -p "
read_liberty -ignore_miss_func -ignore_miss_dir $LIB
read_verilog -DPE_DLY_CELLS $rtl
read_verilog $msrc
read_verilog -sv dlycell_bb.v
chtype -set pe_dlycell t:sg13cmos5l_dlygate4sd3_1 c:*dlyc0 c:*dlyc1 %u %i
hierarchy -check -top $TOP; proc; opt_expr; opt_clean; opt -nodffe -nosdff; fsm; opt
hierarchy -check -top $TOP; proc; flatten; memory_map; opt_clean
$cut
expose w:u_core.exec w:u_core.ins w:u_core1.exec w:u_core1.ins $3
rename $TOP $1
write_rtlil $1.il"
  python3 "$HERE/set_reset_init.py" $1.il $1.r.il
  mv $1.r.il $1.il
}
side gold v1_src/src ""
side gate "$V2_SRC" w:cont_take

CONTROL=${CONTROL:-0} python3 - <<'EOF'
import glob, os, re
CONTROL = os.environ["CONTROL"] == "1"
def macros(side):
    m = {}
    for f in glob.glob(f"macros_{side}.*.txt"):
        typ = f[len(f"macros_{side}."):-len(".txt")]
        for line in open(f).read().split():
            m[line.split("/", 1)[1]] = typ
    return m
mac = macros("gold")
assert mac == macros("gate"), "macro instances differ"
is_mac = lambda n: any(n.startswith(i + ".") for i in mac)
TAPS = {"u_core.exec", "u_core.ins", "u_core1.exec", "u_core1.ins"}
GATE_TAPS = {"cont_take"}  # v2-only wires, left open on the gold side
def ports(path, top):
    text = open(path).read()
    body = text[text.index(f"module \\{top}\n"):]
    body = body[:body.index("\nend\n")]
    return [(m.group(3), int(m.group(1) or 1), m.group(2)) for m in
            re.finditer(r"^\s*wire (?:width (\d+) )?(input|output) \d+ \\(\S+)$", body, re.M)]
g, t = ports("gold.il", "gold"), ports("gate.il", "gate")
assert {p[0] for p in t if p[0] not in {n for n, w, d in g}} == GATE_TAPS, set(g) ^ set(t)
t_only = [p for p in t if p[0] in GATE_TAPS]
assert sorted(g) == sorted(p for p in t if p[0] not in GATE_TAPS), set(g) ^ set(t)
assert TAPS <= {n for n, w, d in g if d == "output"}, "taps missing"
ins = [p for p in g if p[2] == "input"]
outs = [p for p in g if p[2] == "output"]
pins = [p for p in outs if not is_mac(p[0]) and p[0] not in TAPS]
mac_in = [p for p in outs if is_mac(p[0])]
esc = lambda n: "\\" + n + " "
L = ["module top("]
L += [f"  input wire [{w-1}:0] {esc(n)}," for n, w, _ in ins]
L += ["  output wire bad, output wire cons);",
      "  reg [2:0] steps = 3'd0;",
      "  always @($global_clock) if (steps != 3'd7) steps <= steps + 3'd1;",
      "  reg clk_r = 1'b0;",
      "  always @($global_clock) clk_r <= ~clk_r;",
      "  wire in_reset = (steps < 3'd3);",
      "  wire compare = (steps > 3'd3);"]
for n, w, _ in outs + t_only:
    L += [f"  wire [{w-1}:0] {esc('g.' + n)}, {esc('t.' + n)};"]
def conns(pfx):
    c = [f"    .{esc(n)}({esc(pfx + n)})" for n, w, _ in (t_only if pfx == 't.' else [])]
    for n, w, _ in ins:
        src = {"rst_n": "(" + esc("rst_n") + "& ~in_reset)", "clk": "clk_r"}.get(n, esc(n))
        c.append(f"    .{esc(n)}({src})")
    for n, w, _ in outs:
        c.append(f"    .{esc(n)}({esc(pfx + n)})")
    return ",\n".join(c)
L += ["  gold u_gold (", conns("g."), "  );", "  gate u_gate (", conns("t."), "  );"]
diff = lambda ps: "|{" + ", ".join(f"({esc('g.' + n)} != {esc('t.' + n)})" for n, w, _ in ps) + "}"
newop = lambda c: (f"({esc('t.' + c + '.exec')} && {esc('t.' + c + '.ins')}[15:12] == 4'h0 && "
                   f"{esc('t.' + c + '.ins')}[3:0] == 4'd7 && {esc('t.' + c + '.ins')}[4])")
contr = esc('t.cont_take')
cons = "1'b0" if CONTROL else newop("u_core") + " | " + newop("u_core1") + " | " + contr
L += [f"  assign bad = (compare & ({diff(pins)})) | ({diff(mac_in)});",
      f"  assign cons = {cons};",
      "endmodule"]
open("miter.v", "w").write("\n".join(L) + "\n")
bits = lambda ps: sum(w for n, w, _ in ps)
print(f"miter: {len(pins)} chip outputs ({bits(pins)} bits), {len(mac_in)} macro/delay cell input pins "
      f"({bits(mac_in)} bits) compared; {len(mac)} instances cut; constraint {'none (control)' if CONTROL else 'no pelsel.oe executed, no CONT_R'}")
EOF

"$YOSYS" -q -l aig.log -p "
read_rtlil gold.il
read_rtlil gate.il
read_verilog -formal -sv miter.v
hierarchy -top top
proc; flatten
clk2fflogic
setundef -undriven -anyseq
setundef -zero -init
opt -fast; techmap; opt -fast
dffunmap
abc -g AND; aigmap; opt_clean
write_aiger -zinit miter.aig"

"$ABC" -c "read_aiger miter.aig; print_stats; scorr -c -N 1 -v; print_stats; fold; print_stats; dprove -v" > dprove.log 2>&1 || true
echo "elapsed: $(( $(date +%s) - T0 )) s" | tee -a dprove.log
grep -E "^top|Networks are|EQUIVALENT|SATISFIABLE|Property" dprove.log | tail -4 || true
eq=0; neq=0
grep -qE "Networks are equivalent|^UNSATISFIABLE" dprove.log && ! grep -qiE "NOT EQUIVALENT|asserted|^SATISFIABLE" dprove.log && eq=1
grep -qiE "NOT EQUIVALENT|asserted|^SATISFIABLE" dprove.log && neq=1
# neither proved nor refuted (dprove UNDECIDED, timeout): no verdict, never a PASS of a control
[ $eq = 0 ] && [ $neq = 0 ] && { echo "EQUIV_V1V2 UNDECIDED (no verdict; see $OUT/dprove.log)"; exit 3; }
if [ "${CONTROL:-0}" = 1 ]; then
  [ $neq = 1 ] && echo "EQUIV_V1V2_CONTROL PASS (not equivalent without the constraint)" || { echo "EQUIV_V1V2_CONTROL FAIL (see $OUT/dprove.log)"; exit 1; }
else
  [ $eq = 1 ] && echo "EQUIV_V1V2 PASS (v1 $V1_REV and v2 equal while no pelsel.oe executes and no CONT_R is sent)" || { echo "EQUIV_V1V2 FAIL (see $OUT/dprove.log)"; exit 1; }
fi

#!/usr/bin/env bash
# RTL(src/)과 하드닝된 gate-level netlist 가 리셋 뒤 순차적으로 같은지 ABC 로 증명하는 스크립트
#
# Method (one miter; registers are matched by function, not by name, except the lemma taps):
#  1. Gold = the RTL, flattened, with yosys' fsm pass applied per module (the hardening's
#     synthesis re-encoded u_eth.state and u_usb.state one-hot; that this changes no
#     module output is proved separately by formal/run_equiv_fsm.sh).
#     Gate = the netlist, its cells modelled from the liberty file (fill, decap and antenna
#     cells have no function and vanish; buffers, delay cells and inverters are logic).
#     SRAM macros (every module of src/ marked (* blackbox *): ports only, the flow places
#     the hard macro) are cut out of both sides by instance name (yosys expose -evert):
#     every input pin of an instance (clock, enables, address, data, bit mask, BIST pins)
#     becomes an output of the design and its read data A_DOUT becomes an input. Both sides
#     must have the same instances, by name and type.
#  2. Both are put side by side and driven from the same pins; the gold and the gate
#     instance of the same macro get one shared free input as read data. Default
#     MODEL=clk2ff: one step = one clock edge (clk toggles every step, clk2fflogic), so the
#     single falling-edge flip-flop of pe_eth_tx and the asynchronous resets are timed
#     exactly; rst_n is held low for steps 0..2, then all inputs are free, and uo_out,
#     uio_out and uio_oe (24 bits) are compared on every step from step 4 on, the macro input
#     pins on every step from step 0 on. MODEL=sync: one step = one rising edge
#     (async2sync), faster, but the falling-edge flip-flop is then sampled with the others.
#     Every register starts at its reset value (set_reset_init.py).
#  3. Lemma, in every reachable state, for each state machine of LEMMA_FSMS (default u_host
#     only, which run_equiv_fsm.sh covers; one missing from the RTL is skipped; netlists of
#     RTL_REV 0x0A and before also had u_eth and u_usb): if the netlist kept its bit 0 (binary: the host FSM since it has 32 states,
#     the 5-bit code space is full, so both sides keep the binary encoding), all N state
#     bits of the RTL equal the netlist flip-flops of the same name; else (one-hot: the
#     netlist stores bit 0, the reset state, inverted under another name) the RTL state is
#     one-hot, and signal correspondence matches its bits to the netlist's. Proved by PDR on
#     the same miter (property = the lemma), from the same initial state.
#  4. Main: ABC signal correspondence with the lemma as a constraint (scorr -c) matches the
#     registers of both designs by function, then the constraint is folded into the
#     property (fold) and dprove closes what is left.
#  Without the lemma, signal correspondence fails: a one-hot FSM is only correct on one-hot
#  states, so the two one-hot implementations differ on unreachable states and the
#  induction cannot start. With the host FSM still one-hot and no lemma, dprove ended
#  UNDECIDED after 34 minutes. On the int3 netlist (USB line unit, one-hot u_usb.state) with
#  the lemma on the host FSM only, signal correspondence removed 5.5 % of the latches and
#  dprove had not ended 25 minutes later. A lemma that also equated the one-hot bits of
#  u_eth and u_usb across the two sides made the main proof pass, but PDR left that lemma
#  UNDECIDED after 1,800 s; one-hot alone is proved in seconds.
#
# Why cutting the macros loses nothing: the proof shows that for every sequence of read
# data, the same on both sides, the two designs give the same pin outputs and drive the same
# values on every macro input pin at every step. A macro instance of the same type is the
# same PDK cell on both sides: a deterministic machine whose read data depends only on what
# it was driven with so far and on its content at power-on. Taking that content to be the
# same in both chips (an unwritten word is unknown in both), equal pin values give equal
# read data, so a real run of the two chips is one of the runs the proof covers. No
# property of the macro is assumed, not even the synchronous read (the free input may
# change on any step, a real macro only after a rising A_CLK); the proof covers any memory
# content, while the earlier version, with the PDK functional model on both sides, started
# every word at zero. What the macro does with its pins is the PDK's model and silicon,
# outside this proof as before. The macro inputs are compared from step 0, so the macros
# also see the same writes while reset is held.
#
# Delay lines (src/pe_dly.v): by default the gold is read without PE_DLY_CELLS, so a tap is a
# wire (the SYNTHESIS branch of pe_dly_tap) and the tap and bypass multiplexers are RTL; on the
# gate side the 1,196 delay cells of the lines (13 chains of 46 taps, two cells each) are
# buffers (sg13cmos5l_dlygate4sd3_1, liberty function X = A) and the mux4_1 and mux2_1 cells logic. Both sides then compute the same
# calibration value, 46 (no tap of the chain differs from tap 1 when every tap is a wire or a
# buffer), which is out of range, so every line is bypassed in every reachable state and the
# tap multiplexers and the wiring of the tap registers to them never reach a pin: the proof
# says nothing about them (the registers themselves are read back by dlyr and are covered).
# CUT_DLY=1 covers them too: the gold is read with PE_DLY_CELLS and the liberty (the same
# cells by name as the netlist), and on both sides the 1,196 delay cells under u_dly (the
# dlygate4sd3_1 instances named dlyc0 and dlyc1; the flow also uses this cell type for its
# hold buffers, which stay buffers) get the type pe_dlycell, a port-only module that is cut
# out like a macro: every delay cell's input is compared from step 0 and its output is a free
# input shared by the gold and the gate cell of the same name. The calibration samples and
# every tap then take any value at any step, the calibration value can be in range and the
# lines switch on, so the proof holds for any delay of the chains.
#
# Usage: formal/run_equiv_gl.sh [NETLIST] [OUT_DIR]
#   NETLIST  default tt_submission/tt_um_taehyun9999_protocol_emulator.v
#   OUT_DIR  default formal/equiv_gl_build
# Env: REPO (repo root, default the parent of formal/), YOSYS (default yosys, >= 0.40),
#      ABC (default yosys-abc), LIB (stdcell liberty) or PDK_ROOT, LEMMA_FSMS (step 3),
#      CUT_DLY (1: cut the delay cells out, above).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=${REPO:-$(cd "$HERE/.." && pwd)}
NET=$(realpath "${1:-$ROOT/tt_submission/tt_um_taehyun9999_protocol_emulator.v}")
# The netlist must come from the src/ of REPO (tools/hard_gate.py of this script's tree, so REPO
# may be a checkout without it). SRC_REV only names the commit of a netlist without a
# src_tree.txt stamp; its src/ must still equal HEAD:src of REPO, so a netlist of another commit
# is checked with REPO set to a checkout of that commit, not with SRC_REV alone.
python3 "$HERE/../tools/hard_gate.py" verify-src "$NET" --tree "$ROOT" ${SRC_REV:+--src-rev "$SRC_REV"} || exit 2
OUT=$(mkdir -p "${2:-$ROOT/formal/equiv_gl_build}" && cd "${2:-$ROOT/formal/equiv_gl_build}" && pwd)
YOSYS=${YOSYS:-yosys}
ABC=${ABC:-yosys-abc}
[ -n "${LIB:-}" ] || [ -n "${PDK_ROOT:-}" ] || { echo "run_equiv_gl.sh: set PDK_ROOT (or LIB)" >&2; exit 2; }
LIB=${LIB:-$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib}
[ -e "$NET" ] || { echo "run_equiv_gl.sh: no netlist at $NET" >&2; exit 2; }
TOP=tt_um_taehyun9999_protocol_emulator
# SRAM macros: the modules of src/ marked (* blackbox *) (port-only, an unresolved cell in
# the netlist). Both sides read these port lists and every instance is cut out (step 1).
blackboxes() {  # $1 = files (print the files that declare one) or modules (their names)
  python3 -c 'import re, sys
bb = {f: re.findall(r"\(\*\s*blackbox\s*\*\)\s*module\s+(\w+)", open(f).read()) for f in sys.argv[2:]}
print(" ".join([f for f in bb if bb[f]] if sys.argv[1] == "files" else [m for f in bb for m in bb[f]]))' "$1" "$ROOT"/src/*.v
}
MACRO_SRC=$(blackboxes files)
MACROS=$(blackboxes modules)
if [ "${CUT_DLY:-0}" = 1 ]; then
  MACROS="$MACROS pe_dlycell"
  GOLD_LIB="read_liberty -ignore_miss_func -ignore_miss_dir $LIB"
  GOLD_DEF="-DPE_DLY_CELLS"
  # After the design is read, before flatten: the delay cells of the lines become pe_dlycell
  # (dlycell_bb.v, written below); cut() asserts 1,196 of them on each side.
  DLY_BB="read_verilog -sv dlycell_bb.v
chtype -set pe_dlycell t:sg13cmos5l_dlygate4sd3_1 c:*dlyc0 c:*dlyc1 %u %i"
else
  GOLD_LIB=; GOLD_DEF=; DLY_BB=
fi
RTL=$(ls "$ROOT"/src/*.v | grep -vxF -f <(printf '%s\n' $MACRO_SRC) | tr '\n' ' ')
PREP="hierarchy -check -top $TOP; proc; flatten; memory_map; opt_clean"
# Cut: list the instances of each macro type (macros_<side>.<type>.txt), turn their pins
# into ports, and check that none is left. No macro type, no command (expose without a
# selection would expose every wire).
cut() {
  [ -n "$MACROS" ] || return 0
  local sel="" m
  [ "${CUT_DLY:-0}" = 1 ] && echo "select -assert-count 1196 $TOP/t:pe_dlycell"
  for m in $MACROS; do
    echo "select -write macros_$1.$m.txt $TOP/t:$m"
    sel="$sel $TOP/t:$m"
  done
  echo "expose -evert$sel"
  echo "select -assert-none$sel"
}
cd "$OUT"
T0=$(date +%s)
[ "${CUT_DLY:-0}" = 1 ] && printf '(* blackbox *)\nmodule pe_dlycell (input A, output X);\nendmodule\n' > dlycell_bb.v
# A copy in the work folder: yowasp-yosys (WebAssembly) only sees some directories.
cp "$NET" gate_netlist.v
md5sum "$NET" | tee netlist.md5

rm -f macros_gold.*.txt macros_gate.*.txt
"$YOSYS" -q -l gold.log -p "
$GOLD_LIB
read_verilog $GOLD_DEF $RTL
${MACRO_SRC:+read_verilog $MACRO_SRC}
$DLY_BB
hierarchy -check -top $TOP; proc; opt_expr; opt_clean; opt -nodffe -nosdff; fsm; opt
$PREP
$(cut gold)
rename $TOP gold
write_rtlil gold0.il"

"$YOSYS" -q -l gate.log -p "
read_liberty -ignore_miss_func -ignore_miss_dir $LIB
read_verilog gate_netlist.v
${MACRO_SRC:+read_verilog $MACRO_SRC}
$DLY_BB
$PREP
$(cut gate)
rename $TOP gate
write_rtlil gate0.il"

python3 "$HERE/set_reset_init.py" gold0.il gold1.il
python3 "$HERE/set_reset_init.py" gate0.il gate1.il

# Lemma taps, per state machine of LEMMA_FSMS: the RTL state (N bits) and, for a binary one,
# the netlist flip-flops that kept the names <fsm>.state[0..N-1]. A one-hot one (the netlist
# stores bit 0, the reset state, inverted under another name) needs only the RTL side.
LEMMA_FSMS=${LEMMA_FSMS:-u_host} python3 - <<'EOF'
import os, re
def tap(src, dst, mod, decls):
    t = open(src).read()
    i = t.index(f"module \\{mod}\n"); j = t.index("\nend\n", i)
    # The tap is a new port, numbered after the last one (the macro cut adds ports).
    last = max(int(n) for n in re.findall(r"^\s*wire (?:width \d+ )?(?:input|output|inout) (\d+) ", t[i:j], re.M))
    open(dst, "w").write(t[:j] + "\n" + decls.replace("PORT", str(last + 1)) + t[j:])
gold, gate = open("gold1.il").read(), open("gate1.il").read()
taps = []
for f in os.environ["LEMMA_FSMS"].split():
    m = re.search(rf"^\s*wire width (\d+) \\{re.escape(f)}\.state$", gold, re.M)
    if not m:
        assert f != "u_host", "RTL lacks u_host.state"
        print(f"lemma: no {f}.state in the RTL, skipped")
        continue
    N = int(m.group(1))
    has = lambda i: f"\\{f}.state[{i}] " in gate or f"\\{f}.state[{i}]\n" in gate
    # Binary (the host FSM: every 5-bit code is a state, 32 since the two-byte START1, so fsm
    # keeps the RTL encoding and so does the hardening): the netlist kept all N bits.
    # One-hot (yosys fsm recoded it): bit 0 is stored inverted under another name.
    kind = "binary" if has(0) else "onehot"
    missing = [i for i in range(N) if not has(i)] if kind == "binary" else []
    assert not missing, f"netlist lacks {f}.state bits {missing}"
    taps.append((f, N, kind))
    print(f"lemma: {f}.state {N} bits, {kind}")
open("lemma_n.txt", "w").write("".join(f"{f} {N} {k}\n" for f, N, k in taps))
# One tap port per side: the state machines concatenated, the first one in the MSBs; the
# netlist side has the binary ones only (or a constant if there is none).
gsig = " ".join(f"\\{f}.state" for f, N, k in taps)
tsig = " ".join(f"\\{f}.state[{i}]" for f, N, k in taps if k == "binary" for i in range(N - 1, -1, -1)) or "1'0"
tw = sum(N for f, N, k in taps if k == "binary")
tap("gold1.il", "gold.il", "gold", f"  wire width {sum(N for f, N, k in taps)} output PORT "
    f"\\lemma_state\n  connect \\lemma_state {{ {gsig} }}")
tap("gate1.il", "gate.il", "gate", f"  wire width {max(tw, 1)} output PORT "
    f"\\lemma_state\n  connect \\lemma_state {{ {tsig} }}")
EOF

MODEL=${MODEL:-clk2ff} python3 - <<'EOF'
import glob, os, re
taps = [(f, int(N), k) for f, N, k in (l.split() for l in open("lemma_n.txt"))]
CLK2FF = os.environ["MODEL"] == "clk2ff"
# Macro instances cut out of each side: {instance: type}; both sides must agree.
def macros(side):
    m = {}
    for f in glob.glob(f"macros_{side}.*.txt"):
        typ = f[len(f"macros_{side}."):-len(".txt")]
        for line in open(f).read().split():
            m[line.split("/", 1)[1]] = typ
    return m
mac = macros("gold")
assert mac == macros("gate"), f"macro instances differ: gold {mac}, gate {macros('gate')}"
is_mac = lambda n: any(n.startswith(i + ".") for i in mac)
def ports(path, top):
    text = open(path).read()
    body = text[text.index(f"module \\{top}\n"):]
    body = body[:body.index("\nend\n")]
    return [(m.group(3), int(m.group(1) or 1), m.group(2)) for m in
            re.finditer(r"^\s*wire (?:width (\d+) )?(input|output) \d+ \\(\S+)$", body, re.M)]
g = [p for p in ports("gold.il", "gold") if p[0] != "lemma_state"]
t = [p for p in ports("gate.il", "gate") if p[0] != "lemma_state"]
assert sorted(g) == sorted(t), set(g) ^ set(t)
ins = [p for p in g if p[2] == "input"]
outs = [p for p in g if p[2] == "output"]
pins = [p for p in outs if not is_mac(p[0])]     # chip outputs, compared from step 4 (2)
mac_in = [p for p in outs if is_mac(p[0])]       # macro input pins, compared from step 0
mac_out = [p for p in ins if is_mac(p[0])]       # macro read data, shared free inputs
for i in mac:
    for ps in (mac_in, mac_out):
        assert any(n.startswith(i + ".") for n, w, _ in ps), f"{i}: ports missing after the cut"
esc = lambda n: "\\" + n + " "
def miter(lemma_only):
    L = ["module top("]
    L += [f"  input wire [{w-1}:0] {esc(n)}," for n, w, _ in ins]
    L += ["  output wire bad" + ("" if lemma_only else ", output wire cons") + ");",
          "  reg [2:0] steps = 3'd0;",
          "  always @($global_clock) if (steps != 3'd7) steps <= steps + 3'd1;",
          "  reg clk_r = 1'b0;",
          "  always @($global_clock) clk_r <= ~clk_r;",
          "  wire in_reset = (steps < 3'd3);" if CLK2FF else "  wire in_reset = (steps < 3'd2);",
          "  wire compare = (steps > 3'd3);" if CLK2FF else "  wire compare = (steps >= 3'd2);",
          f"  wire [{sum(N for f, N, k in taps) - 1}:0] gs;",
          f"  wire [{max(sum(N for f, N, k in taps if k == 'binary'), 1) - 1}:0] ts;"]
    for n, w, _ in outs:
        L += [f"  wire [{w-1}:0] {esc('g.' + n)}, {esc('t.' + n)};"]
    def conns(pfx, tap):
        c = []
        for n, w, _ in ins:
            src = {"rst_n": "(" + esc("rst_n") + "& ~in_reset)"}.get(n, esc(n))
            if CLK2FF and n == "clk":
                src = "clk_r"
            c.append(f"    .{esc(n)}({src})")
        for n, w, _ in outs:
            c.append(f"    .{esc(n)}({esc(pfx + n)})")
        c.append(f"    .lemma_state({tap})")
        return ",\n".join(c)
    L += ["  gold u_gold (", conns("g.", "gs"), "  );", "  gate u_gate (", conns("t.", "ts"), "  );"]
    # Lemma, one term per state machine (slices from the LSB, the last tapped first):
    # binary, the RTL state equals the netlist state; one-hot, the RTL state is one-hot.
    terms, go, to = [], 0, 0
    for f, N, k in reversed(taps):
        g = f"gs[{go + N - 1}:{go}]"
        if k == "binary":
            terms.append(f"({g} != ts[{to + N - 1}:{to}])")
            to += N
        else:
            terms.append(f"!$onehot({g})")
        go += N
    lemma = " | ".join(f"({x})" for x in terms)
    if lemma_only:
        L += [f"  assign bad = {lemma};"]
    else:
        # A reduction OR over a concatenation, not a chain of |: with the delay cells cut
        # (CUT_DLY=1) there are over 1,200 terms, and a chain that long nests the parser's
        # expression tree so deep that yowasp-yosys runs out of call stack.
        diff = lambda ps: ("|{" + ", ".join(f"({esc('g.' + n)} != {esc('t.' + n)})" for n, w, _ in ps) + "}"
                           if ps else "1'b0")
        L += [f"  assign bad = (compare & ({diff(pins)})) | ({diff(mac_in)});",
              f"  assign cons = {lemma};"]
    L += ["endmodule"]
    return "\n".join(L) + "\n"
open("miter.v", "w").write(miter(False))
open("lemma.v", "w").write(miter(True))
bits = lambda ps: sum(w for n, w, _ in ps)
print(f"miter: {len(pins)} outputs ({bits(pins)} bits) compared")
for i, typ in sorted(mac.items()):
    mi = [p for p in mac_in if p[0].startswith(i + ".")]
    mo = [p for p in mac_out if p[0].startswith(i + ".")]
    print(f"macro {i} ({typ}) cut: {len(mi)} input pins ({bits(mi)} bits) compared from step 0, "
          f"{len(mo)} output pins ({bits(mo)} bits) a shared free input")
EOF

# MODEL=sync: one step = one rising edge, async2sync.
# MODEL=clk2ff (default): one step = one clock edge (clk toggles every step), clk2fflogic, so the
# falling-edge flip-flop and the asynchronous resets are timed exactly.
if [ "${MODEL:-clk2ff}" = clk2ff ]; then FFMODEL="clk2fflogic"; else FFMODEL="async2sync; dffunmap"; fi
for M in miter lemma; do
"$YOSYS" -q -l aig_$M.log -p "
read_rtlil gold.il
read_rtlil gate.il
read_verilog -formal -sv $M.v
hierarchy -top top
proc; flatten
$FFMODEL
setundef -undriven -anyseq
setundef -zero -init
opt -fast; techmap; opt -fast
dffunmap
abc -g AND; aigmap; opt_clean
write_aiger -zinit -map $M.map $M.aig"
done
# AIG_BUILD_ONLY=1: stop here with miter.aig and miter.map for formal/replay_mutants.sh (exit 3)
if [ "${AIG_BUILD_ONLY:-0}" = 1 ]; then echo "AIG_BUILD_ONLY: lemma.aig and miter.aig written, no proof"; exit 3; fi

# Lemma: PDR on the full miter with the lemma as the only property.
"$ABC" -c "read_aiger lemma.aig; print_stats; pdr -v -T 1800" > lemma.log 2>&1 || true
# Main: constrained signal correspondence, fold the constraint into the property, dprove.
"$ABC" -c "read_aiger miter.aig; print_stats; scorr -c -N 1 -v; print_stats; fold; print_stats; write_aiger reduced.aig; dprove -v" > dprove.log 2>&1 || true
T1=$(date +%s)
echo "elapsed: $((T1 - T0)) s" | tee -a dprove.log

lemma_ok=0; main_ok=0
grep -q "Property proved" lemma.log && lemma_ok=1
if grep -qE "Networks are equivalent|^UNSATISFIABLE" dprove.log && ! grep -qiE "NOT EQUIVALENT|asserted|^SATISFIABLE" dprove.log; then main_ok=1; fi
echo "lemma (state machines):$([ $lemma_ok = 1 ] && echo PROVED || echo NOT PROVED)"
echo "main (outputs equal under the lemma): $([ $main_ok = 1 ] && echo PROVED || echo NOT PROVED)"
if [ $lemma_ok = 1 ] && [ $main_ok = 1 ]; then
  echo "PASS: $(basename "$NET") is sequentially equivalent to the RTL (after reset)"
else
  echo "FAIL: see $OUT/lemma.log and $OUT/dprove.log"; exit 1
fi

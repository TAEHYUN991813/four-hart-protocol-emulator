#!/usr/bin/env bash
# 하드닝 netlist 사본에 셀 하나씩 변이를 넣어 run_equiv_gl.sh 의 등가 증명이 모두 실패하는지 확인하는 대조군 스크립트
#
# A proof that cannot fail shows nothing. This script copies the hardened netlist, changes
# one standard cell in each copy (a mutant) and runs formal/run_equiv_gl.sh, unchanged, on
# every copy. Each mutant must fail the proof; the unmodified copy (IDENTITY=1) must pass.
# The original netlist is only read.
#
# Mutants: one table per netlist, picked by the md5 of NETLIST (the script stops on another
# netlist, or if an instance is missing or has another cell type).
# Netlist of commit 7c40aac (md5 06966f3f, one SRAM macro):
#   tie_uo2     _34196_ buf_1 that drives uo_out[2] from gpo[0]: input A tied to 1
#   tie_oe0_d   _31689_ flip-flop of uio_oe[0]: D tied to 1
#   and_or_st4  _17527_ and2_1 in the next-state logic of u_host.state[4]: becomes or2_1
#   swap_st     _17415_ a21oi_1 shared by the next state of u_host.state[0,2,3,4]: A1 <-> B1
#   xnor_xor_td _16690_ xnor2_1 TD+ = a_p ^ b of the Ethernet transmitter: becomes xor2_1
#   swap_txsr0  _27473_ o21ai_1 in the D input of u_host.tx_sr[0] (MISO shift): A1 <-> B1
#   nand_nor_gpo _18994_ nand2_1 in the write enable of gpo[0] (core): becomes nor2_1
# Together: a type change of AND, NAND and XNOR cells, two input pin swaps on cells whose
# function is not symmetric in those pins, and two inputs tied to a constant. They reach
# the compared outputs through no host transfer (tie_uo2, tie_oe0_d), one or two host SPI
# bytes (the host FSM, TD+, MISO), or a program load and run (gpo).
# Netlist of int3 422ec10 (md5 0a081fd1, two SRAM macros): the same seven kinds of change
# at the matching places (uio_oe[0] is now a multiplexer, the D of its core pin register
# core_pin_oe[0] is tied instead; the MISO cell is an a21oi_1), and three on macro input
# pins, which the cut-out macros (run_equiv_gl.sh, step 1) leave to the comparison of the
# macro pins:
#   tie_uo2      _38453_ buf_1 uo_out[2] from gpo[0]: A tied to 1
#   tie_pinoe0_d _38248_ flip-flop of core_pin_oe[0] (uio_oe[0] outside USB mode): D tied to 1
#   and_or_st4   _21951_ and2_1 in the next-state logic of u_host.state[4]: becomes or2_1
#   swap_st      _21854_ a21oi_1 shared by the next state of u_host.state[2,4]: A1 <-> B1
#   xnor_xor_td  _21194_ xnor2_1 TD+ of the Ethernet transmitter (uo_out[6]): becomes xor2_1
#   swap_txsr0   _24441_ a21oi_1 in the D input of u_host.tx_sr[0] (MISO shift): A1 <-> B1
#   nand_nor_gpo _30679_ nand2_1 in the write enable of gpo[0] (core): becomes nor2_1
#   swap_paddr0  _20901_ a22oi_1 address multiplexer bit 0 of u_prog.u_sram (its only load
#                is A_ADDR[0]): A1 <-> B1
#   xor_xnor_capaddr0 _20419_ xor2_1 capmem_addr[0] = base[0] ^ offset of u_capmem.u_sram
#                (only load A_ADDR[0]): becomes xnor2_1
#   nand_nor_capwe _20312_ nand2_1 of the write enable of u_capmem.u_sram (A_WEN, and the
#                capture counters): becomes nor2_1
# Netlist of int5b H1 (hardening of 617cb98, the RTL of 698c6c5 to 7db2927; md5 e620f13b,
# five SRAM macros, two cores, reset synchronizer): the same kinds of change, chosen again
# in this netlist (no and2 or xnor2 sits at the places used above, so a nand2 or a pin swap
# is used there), on every macro and on the reset synchronizer:
#   tie_uo2       _36423_ buf_1 uo_out[2] from gpo[0]: A tied to 1
#   tie_pinoe0_d  _35636_ flip-flop of core_pin_oe[0]: D tied to 1
#   nand_nor_st4  _18996_ nand2_1 in the next-state logic of u_host.state[4]: becomes nor2_1
#   swap_st4      _19025_ a22oi_1 in the next-state logic of u_host.state[4]: A1 <-> B1
#   nand_nor_uo6  _30471_ nand2_1 of the uo_out[6] multiplexer (eth_en): becomes nor2_1
#   swap_txsr0    _23724_ o21ai_1 in the D input of u_host.tx_sr[0] (MISO shift): A1 <-> B1
#   swap_gpo      _27339_ o21ai_1 in the next value of gpo[0] (core): A1 <-> B1
#   swap_paddr0   _32329_ a22oi_1 address bit 0 of u_prog.u_sram (A_ADDR[0]): A1 <-> B1
#   swap_p1addr0  _32850_ a22oi_1 address bit 0 of u_prog1.u_sram (core 1): A1 <-> B1
#   xor_xnor_capaddr0 _31881_ xor2_1 capmem_addr[0] of u_capmem.u_sram: becomes xnor2_1
#   swap_capwe    _31811_ o21ai_1 capmem_we (A_WEN of u_capmem.u_sram): A1 <-> B1
#   swap_shmaddr0 _31253_ a21oi_1 shm_sword[0] (A_ADDR[0] of u_shm.u_sram.u_sram): A1 <-> B1
#   swap_shmwe    _31888_ nand2b_1 u_shm.s_we (A_WEN of u_shm.u_sram.u_sram): A_N <-> B
#   and_or_shm1we _31895_ and3_1 before u_shm1.s_we (A_WEN of u_shm1.u_sram.u_sram): or3_1
#   tie_rsts_d    _35585_ flip-flop rst_s of the reset synchronizer: D tied to 1 (rst_m
#                 skipped, the blocks leave reset one clock early)
# Final netlist of the RTL in src/ (md5 d5e01a4c, tree a5e5cff8): the fifteen kinds of change
# of H1 at the same places, chosen again in this netlist as the nearest cell of that kind in the
# fan-in of the same pin or flip-flop (GATE nlcone.py). This RTL has no Ethernet transmitter, so
# uo_out[6] is gpo[4] and its change is in the next value of gpo[4]; uio_oe[0] goes through
# the delay line, so the core's output enable register u_core.oeA[0] is tied; u_prog has no
# a22oi before A_ADDR[0], an o21ai is swapped instead:
#   tie_uo2       place7319 buf_8 uo_out[2] from gpo[0]: A tied to 1
#   tie_pinoe0_d  _45322_ flip-flop u_core.oeA[0]: D tied to 1
#   nand_nor_st4  _22229_ nand2_1 in the next-state logic of u_host.state[4]: becomes nor2_1
#   swap_st4      _22884_ a22oi_1 in the next-state logic of u_host.state[4]: A1 <-> B1
#   nor_nand_uo6  _43114_ nor2_1 in the next value of gpo[4] (uo_out[6]): becomes nand2_1
#   swap_txsr0    _25007_ o21ai_1 in the D input of u_host.tx_sr[0] (MISO shift): A1 <-> B1
#   swap_gpo      _22926_ o21ai_1 in the next value of gpo[0]: A1 <-> B1
#   swap_paddr0   _30472_ o21ai_1 before A_ADDR[0] of u_prog.u_sram: A1 <-> B1
#   swap_p1addr0  _43959_ a22oi_1 before A_ADDR[0] of u_prog1.u_sram: A1 <-> B1
#   xor_xnor_capaddr0 _26320_ xor2_1 before A_ADDR[0] of u_capmem.u_sram: becomes xnor2_1
#   swap_capwe    _40898_ o21ai_1 before A_WEN of u_capmem.u_sram: A1 <-> B1
#   swap_shmaddr0 _24784_ a21oi_1 before A_ADDR[0] of u_shm.u_sram.u_sram: A1 <-> B1
#   swap_shmwe    _23984_ nand2b_1 before A_WEN of u_shm.u_sram.u_sram: A_N <-> B
#   and_or_shm1we _27039_ and3_1 before A_WEN of u_shm1.u_sram.u_sram: becomes or3_1
#   tie_rsts_d    _44851_ flip-flop rst_s of the reset synchronizer: D tied to 1
# Final netlist of the v2 RTL in src/ (md5 a00336ae, tree a3aca5e2): the same fifteen changes,
# chosen again with the same rule, depth 8 (GATE pick_v2.py). Three kinds have no cell of that
# kind within depth 8, so, as for u_prog of d5e01a4c, the same operation is put on the nearest
# cell that takes it: gpo[0] has no o21ai, the a22oi at depth 1 is swapped; u_prog1 has no
# a22oi before A_ADDR[0], the o21ai at depth 2 is swapped; the write enable of u_shm1 has no
# and3, the and2 at depth 6 becomes or2. The gpo flip-flops are the nearest flip-flops of
# uo_out[2] and uo_out[6] (this netlist keeps no gpo names):
#   tie_uo2       place7383 buf_8 uo_out[2] from gpo[0]: A tied to 1
#   tie_pinoe0_d  _45353_ flip-flop u_core.oeA[0]: D tied to 1
#   nand_nor_st4  _22505_ nand2_1 in the next-state logic of u_host.state[4]: becomes nor2_1
#   swap_st4      _22572_ a22oi_1 in the next-state logic of u_host.state[4]: A1 <-> B1
#   nor_nand_uo6  _43452_ nor2_1 in the next value of gpo[4] (uo_out[6]): becomes nand2_1
#   swap_txsr0    _25425_ o21ai_1 in the D input of u_host.tx_sr[0] (MISO shift): A1 <-> B1
#   swap_gpo      _43454_ a22oi_1 in the next value of gpo[0]: A1 <-> B1
#   swap_paddr0   _38714_ o21ai_1 before A_ADDR[0] of u_prog.u_sram: A1 <-> B1
#   swap_p1addr0  _37842_ o21ai_1 before A_ADDR[0] of u_prog1.u_sram: A1 <-> B1
#   xor_xnor_capaddr0 _26575_ xor2_1 before A_ADDR[0] of u_capmem.u_sram: becomes xnor2_1
#   swap_capwe    _39361_ o21ai_1 before A_WEN of u_capmem.u_sram: A1 <-> B1
#   swap_shmaddr0 _24282_ a21oi_1 before A_ADDR[0] of u_shm.u_sram.u_sram: A1 <-> B1
#   swap_shmwe    _41233_ nand2b_1 before A_WEN of u_shm.u_sram.u_sram: A_N <-> B
#   and_or_shm1we _41501_ and2_1 before A_WEN of u_shm1.u_sram.u_sram: becomes or2_1
#   tie_rsts_d    _44886_ flip-flop rst_s of the reset synchronizer: D tied to 1
#
# Verdicts: KILLED-CEX (a counterexample trace: the lemma or the main property was
# asserted in some frame), KILLED-UNDECIDED (no proof and no trace within MUT_TIMEOUT),
# SURVIVED (the proof passed), ERROR (the proof did not run, e.g. a yosys error).
# The BMC inside dprove looks only 20 frames deep, and a change that needs host SPI bytes
# to show takes more. So when a proof ends without a trace, ABC bmc3 (BMC_FRAMES frames,
# BMC_TIME seconds) runs on the miter that signal correspondence reduced (reduced.aig, the
# constraint folded in; miter.aig if the proof stopped before it), and a trace it finds
# counts as KILLED-CEX (column "bmc").
#
# Usage: formal/run_equiv_gl_mutants.sh [NETLIST] [OUT_DIR] [MUTANT ...]
#   NETLIST  default tt_submission/tt_um_taehyun9999_protocol_emulator.v
#   OUT_DIR  default formal/equiv_gl_mutants
#   MUTANT   names from the list above (default: all of them)
# Env: as formal/run_equiv_gl.sh (PDK_ROOT or LIB, YOSYS, ABC), plus
#      JOBS         proofs at a time (default 1)
#      MUT_TIMEOUT  seconds per proof (default 3600)
#      IDENTITY=1   also prove the unmodified copy first (control: must PASS)
#      KEEP=1       keep the large intermediate files (*.il, *.aig, the netlist copy)
#      JUDGE_ONLY=1 run nothing, only judge the logs already in OUT_DIR (to merge runs
#                   split over two invocations)
#      BMC_FRAMES   frames of the extra BMC (default 300), BMC_TIME its seconds (default 900)
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=${REPO:-$(cd "$HERE/.." && pwd)}
NET=$(realpath "${1:-$ROOT/tt_submission/tt_um_taehyun9999_protocol_emulator.v}")
OUT=$(mkdir -p "${2:-$ROOT/formal/equiv_gl_mutants}" && cd "${2:-$ROOT/formal/equiv_gl_mutants}" && pwd)
shift $(( $# >= 2 ? 2 : $# ))
JOBS=${JOBS:-1}
MUT_TIMEOUT=${MUT_TIMEOUT:-3600}
[ -e "$NET" ] || { echo "run_equiv_gl_mutants.sh: no netlist at $NET" >&2; exit 2; }
case $(md5sum < "$NET" | cut -c1-8) in
  06966f3f) ALL="tie_uo2 tie_oe0_d and_or_st4 swap_st xnor_xor_td swap_txsr0 nand_nor_gpo" ;;
  0a081fd1) ALL="tie_uo2 tie_pinoe0_d and_or_st4 swap_st xnor_xor_td swap_txsr0 nand_nor_gpo swap_paddr0 xor_xnor_capaddr0 nand_nor_capwe" ;;
  e620f13b) ALL="tie_uo2 tie_pinoe0_d nand_nor_st4 swap_st4 nand_nor_uo6 swap_txsr0 swap_gpo swap_paddr0 swap_p1addr0 xor_xnor_capaddr0 swap_capwe swap_shmaddr0 swap_shmwe and_or_shm1we tie_rsts_d" ;;
  d5e01a4c) ALL="tie_uo2 tie_pinoe0_d nand_nor_st4 swap_st4 nor_nand_uo6 swap_txsr0 swap_gpo swap_paddr0 swap_p1addr0 xor_xnor_capaddr0 swap_capwe swap_shmaddr0 swap_shmwe and_or_shm1we tie_rsts_d" ;;
  4ea9936d) ALL="tie_uo2 tie_pinoe0_d nand_nor_st4 swap_st4 nor_nand_uo6 swap_txsr0 swap_gpo swap_paddr0 swap_p1addr0 xor_xnor_capaddr0 swap_capwe swap_shmaddr0 swap_shmwe and_or_shm1we tie_rsts_d" ;;
  a00336ae) ALL="tie_uo2 tie_pinoe0_d nand_nor_st4 swap_st4 nor_nand_uo6 swap_txsr0 swap_gpo swap_paddr0 swap_p1addr0 xor_xnor_capaddr0 swap_capwe swap_shmaddr0 swap_shmwe and_or_shm1we tie_rsts_d" ;;
  *) echo "run_equiv_gl_mutants.sh: no mutant table for this netlist" >&2; exit 2 ;;
esac
SEL=${*:-$ALL}
[ "${IDENTITY:-0}" = 1 ] && SEL="identity $SEL"
md5sum "$NET" | tee "$OUT/netlist.md5"
if [ "${JUDGE_ONLY:-0}" != 1 ]; then

# Write one netlist copy per mutant. Each edit must change exactly one instance.
python3 - "$NET" "$OUT" $SEL <<'EOF'
import hashlib, re, sys
net, out, names = sys.argv[1], sys.argv[2], sys.argv[3:]
src = open(net).read()
# name: (instance, expected cell, operation, arguments), one table per netlist md5
TABLES = {
  "06966f3f": {
    "tie_uo2":      ("_34196_", "sg13cmos5l_buf_1", "tie", ("A", "1'b1")),
    "tie_oe0_d":    ("_31689_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
    "and_or_st4":   ("_17527_", "sg13cmos5l_and2_1", "type", ("sg13cmos5l_or2_1", {})),
    "swap_st":      ("_17415_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "xnor_xor_td":  ("_16690_", "sg13cmos5l_xnor2_1", "type", ("sg13cmos5l_xor2_1", {"Y": "X"})),
    "swap_txsr0":   ("_27473_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "nand_nor_gpo": ("_18994_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
  },
  "0a081fd1": {
    "tie_uo2":      ("_38453_", "sg13cmos5l_buf_1", "tie", ("A", "1'b1")),
    "tie_pinoe0_d": ("_38248_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
    "and_or_st4":   ("_21951_", "sg13cmos5l_and2_1", "type", ("sg13cmos5l_or2_1", {})),
    "swap_st":      ("_21854_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "xnor_xor_td":  ("_21194_", "sg13cmos5l_xnor2_1", "type", ("sg13cmos5l_xor2_1", {"Y": "X"})),
    "swap_txsr0":   ("_24441_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "nand_nor_gpo": ("_30679_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
    "swap_paddr0":  ("_20901_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "xor_xnor_capaddr0": ("_20419_", "sg13cmos5l_xor2_1", "type", ("sg13cmos5l_xnor2_1", {"X": "Y"})),
    "nand_nor_capwe": ("_20312_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
  },
  "e620f13b": {
    "tie_uo2":      ("_36423_", "sg13cmos5l_buf_1", "tie", ("A", "1'b1")),
    "tie_pinoe0_d": ("_35636_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
    "nand_nor_st4": ("_18996_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
    "swap_st4":     ("_19025_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "nand_nor_uo6": ("_30471_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
    "swap_txsr0":   ("_23724_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_gpo":     ("_27339_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_paddr0":  ("_32329_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "swap_p1addr0": ("_32850_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "xor_xnor_capaddr0": ("_31881_", "sg13cmos5l_xor2_1", "type", ("sg13cmos5l_xnor2_1", {"X": "Y"})),
    "swap_capwe":   ("_31811_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_shmaddr0": ("_31253_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "swap_shmwe":   ("_31888_", "sg13cmos5l_nand2b_1", "swap", ("A_N", "B")),
    "and_or_shm1we": ("_31895_", "sg13cmos5l_and3_1", "type", ("sg13cmos5l_or3_1", {})),
    "tie_rsts_d":   ("_35585_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
  },
  "d5e01a4c": {
    "tie_uo2":      ("place7319", "sg13cmos5l_buf_8", "tie", ("A", "1'b1")),
    "tie_pinoe0_d": ("_45322_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
    "nand_nor_st4": ("_22229_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
    "swap_st4":     ("_22884_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "nor_nand_uo6": ("_43114_", "sg13cmos5l_nor2_1", "type", ("sg13cmos5l_nand2_1", {})),
    "swap_txsr0":   ("_25007_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_gpo":     ("_22926_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_paddr0":  ("_30472_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_p1addr0": ("_43959_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "xor_xnor_capaddr0": ("_26320_", "sg13cmos5l_xor2_1", "type", ("sg13cmos5l_xnor2_1", {"X": "Y"})),
    "swap_capwe":   ("_40898_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_shmaddr0": ("_24784_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "swap_shmwe":   ("_23984_", "sg13cmos5l_nand2b_1", "swap", ("A_N", "B")),
    "and_or_shm1we": ("_27039_", "sg13cmos5l_and3_1", "type", ("sg13cmos5l_or3_1", {})),
    "tie_rsts_d":   ("_44851_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
  },
  "4ea9936d": {
    "tie_uo2":      ("wire13212", "sg13cmos5l_buf_4", "tie", ("A", "1'b1")),
    "tie_pinoe0_d": ("_45422_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
    "nand_nor_st4": ("_40776_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
    "swap_st4":     ("_41131_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "nor_nand_uo6": ("_39462_", "sg13cmos5l_nor2_1", "type", ("sg13cmos5l_nand2_1", {})),
    "swap_txsr0":   ("_25062_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_gpo":     ("_22619_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_paddr0":  ("_24273_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_p1addr0": ("_39965_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "xor_xnor_capaddr0": ("_26141_", "sg13cmos5l_xor2_1", "type", ("sg13cmos5l_xnor2_1", {"X": "Y"})),
    "swap_capwe":   ("_38503_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_shmaddr0": ("_23186_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "swap_shmwe":   ("_22620_", "sg13cmos5l_nand2b_1", "swap", ("A_N", "B")),
    "and_or_shm1we": ("_43019_", "sg13cmos5l_and3_1", "type", ("sg13cmos5l_or3_1", {})),
    "tie_rsts_d":   ("_44955_", "sg13cmos5l_dfrbpq_2", "tie", ("D", "1'b1")),
  },
  "a00336ae": {
    "tie_uo2":      ("place7383", "sg13cmos5l_buf_8", "tie", ("A", "1'b1")),
    "tie_pinoe0_d": ("_45353_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
    "nand_nor_st4": ("_22505_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
    "swap_st4":     ("_22572_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "nor_nand_uo6": ("_43452_", "sg13cmos5l_nor2_1", "type", ("sg13cmos5l_nand2_1", {})),
    "swap_txsr0":   ("_25425_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_gpo":     ("_43454_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "swap_paddr0":  ("_38714_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_p1addr0": ("_37842_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "xor_xnor_capaddr0": ("_26575_", "sg13cmos5l_xor2_1", "type", ("sg13cmos5l_xnor2_1", {"X": "Y"})),
    "swap_capwe":   ("_39361_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_shmaddr0": ("_24282_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "swap_shmwe":   ("_41233_", "sg13cmos5l_nand2b_1", "swap", ("A_N", "B")),
    "and_or_shm1we": ("_41501_", "sg13cmos5l_and2_1", "type", ("sg13cmos5l_or2_1", {})),
    "tie_rsts_d":   ("_44886_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
  },
}
MUT = {"identity": (None, None, None, None), **TABLES[hashlib.md5(src.encode()).hexdigest()[:8]]}
for name in names:
    if name not in MUT:
        sys.exit(f"unknown mutant {name}; known: {' '.join(MUT)}")
    inst, cell, op, arg = MUT[name]
    text = src
    desc = "unmodified copy"
    if inst:
        pat = re.compile(r"^(\s*)(sg13cmos5l_\w+)(\s+" + re.escape(inst) + r"\s*\()(.*?)(\);)", re.M | re.S)
        hits = list(pat.finditer(src))
        assert len(hits) == 1, f"{name}: {len(hits)} instances named {inst}"
        m = hits[0]
        assert m.group(2) == cell, f"{name}: {inst} is {m.group(2)}, expected {cell}"
        typ, body = m.group(2), m.group(4)
        pins = re.findall(r"\.(\w+)\(([^()]*)\)", body)
        conn = {p: v for p, v in pins}
        if op == "tie":
            pin, val = arg
            desc = f"{inst} {typ}: .{pin}({conn[pin].strip()}) -> .{pin}({val})"
            conn[pin] = val
        elif op == "swap":
            a, b = arg
            desc = f"{inst} {typ}: nets of {a} ({conn[a].strip()}) and {b} ({conn[b].strip()}) swapped"
            conn[a], conn[b] = conn[b], conn[a]
        elif op == "type":
            new, ren = arg
            desc = f"{inst} {typ} -> {new}" + "".join(f", pin {o} -> {n}" for o, n in ren.items())
            typ = new
            conn = {ren.get(p, p): v for p, v in conn.items()}
        new_body = ",\n    ".join(f".{p}({v})" for p, v in conn.items())
        text = src[:m.start()] + m.group(1) + typ + m.group(3) + new_body + m.group(5) + src[m.end():]
        assert text != src
    d = f"{out}/{name}"
    import os
    os.makedirs(d, exist_ok=True)
    open(f"{d}/netlist.v", "w").write(text)
    open(f"{d}/mutation.txt", "w").write(f"{name}: {desc}\nmd5 {hashlib.md5(text.encode()).hexdigest()}\n")
    print(f"{name}: {desc}")
EOF
[ $? = 0 ] || exit 2

run_one() {
  local name=$1 d="$OUT/$1" t0 t1 rc
  t0=$(date +%s)
  timeout --kill-after=30 "$MUT_TIMEOUT" bash "$HERE/run_equiv_gl.sh" "$d/netlist.v" "$d/build" > "$d/run.log" 2>&1
  rc=$?
  t1=$(date +%s)
  echo "rc $rc elapsed $((t1 - t0))" >> "$d/run.log"
  if ! grep -qs "asserted in frame" "$d/build/lemma.log" "$d/build/dprove.log" && [ "$rc" != 0 ]; then
    local aig="$d/build/reduced.aig"
    [ -s "$aig" ] || aig="$d/build/miter.aig"
    if [ -s "$aig" ]; then
      timeout --kill-after=30 $((${BMC_TIME:-900} + 60)) "${ABC:-yosys-abc}" -c \
        "read_aiger $aig; print_stats; bmc3 -F ${BMC_FRAMES:-300} -T ${BMC_TIME:-900} -v" > "$d/build/bmc_deep.log" 2>&1
      echo "bmc on $(basename "$aig") elapsed $(( $(date +%s) - t1 ))" >> "$d/run.log"
    fi
  fi
  if [ "${KEEP:-0}" != 1 ]; then
    rm -f "$d"/build/*.il "$d"/build/*.aig "$d"/build/gate_netlist.v "$d/netlist.v"
  fi
}

# Run the proofs, JOBS at a time.
for name in $SEL; do
  while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do wait -n; done
  echo "$(date '+%F %T') start $name"
  run_one "$name" &
done
wait
fi

# Judge each run from its logs.
python3 - "$OUT" $SEL <<'EOF' | tee "$OUT/summary.txt"
import re, sys
out, names = sys.argv[1], sys.argv[2:]
def frame(text):
    m = re.search(r"asserted in frame (\d+)", text)
    return int(m.group(1)) if m else None
def part(path, proved):
    try:
        t = open(path).read()
    except OSError:
        return "missing", None
    f = frame(t)
    if f is not None or re.search(r"NOT EQUIVALENT|^SATISFIABLE", t, re.M | re.I):
        return "cex", f
    if re.search(proved, t, re.M):
        return "proved", None
    return "undecided", None
bad = 0
print(f"{'mutant':14} {'lemma':16} {'main':16} {'bmc':12} {'seconds':>7}  verdict")
for n in names:
    d = f"{out}/{n}"
    log = open(f"{d}/run.log").read() if __import__("os").path.exists(f"{d}/run.log") else ""
    m = re.search(r"^rc (\d+) elapsed (\d+)", log, re.M)
    rc, sec = (int(m.group(1)), int(m.group(2))) if m else (None, 0)
    lem, lf = part(f"{d}/build/lemma.log", r"Property proved")
    main, mf = part(f"{d}/build/dprove.log", r"Networks are equivalent|^UNSATISFIABLE")
    bmc, bf = part(f"{d}/build/bmc_deep.log", r"No output asserted")
    bmc = "-" if bmc == "missing" else ("no trace" if bmc != "cex" else bmc)
    show = lambda s, f: s + (f"@{f}" if f is not None else "")
    if lem == "missing" or (main == "missing" and rc not in (124, 137)):
        v = "ERROR"
    elif lem == "proved" and main == "proved" and rc == 0:
        v = "PASS" if n == "identity" else "SURVIVED"
    elif "cex" in (lem, main) or bmc == "cex":
        v = "KILLED-CEX"
    else:
        v = "KILLED-UNDECIDED"
    ok = (v == "PASS") if n == "identity" else v.startswith("KILLED")
    bad += not ok
    print(f"{n:14} {show(lem, lf):16} {show(main, mf):16} {show(bmc, bf):12} {sec:7d}  {v}{'' if ok else '  <-- unexpected'}")
print("all as expected" if bad == 0 else f"{bad} unexpected")
sys.exit(1 if bad else 0)
EOF

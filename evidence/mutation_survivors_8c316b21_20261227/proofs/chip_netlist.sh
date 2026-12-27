#!/bin/bash
# 칩 전체를 Yosys 로 펼쳐 쓰이지 않는 것을 지운 넷리스트로, pe_ffmem 이 칩에 없음과 pe_sym 의 st_fill 이 아무것도 몰지 않음을 보이는 스크립트
# usage: chip_netlist.sh <original src> <pe_sym_085 src> <pe_sym_002 src (control)> <work dir>
# 1. unused: the modules the top level reaches (hierarchy -top) do not include pe_ffmem.
# 2. pe_sym_085: the flattened chip without what drives nothing (opt_clean -purge, no other
#    optimization) is the same text for the original and the mutant. Controls: before the
#    clean-up the two texts differ, and the mutant pe_sym_002 (a flip-flop that is read)
#    still differs after it.
set -u
ORIG=$1 M085=$2 M002=$3 W=$(realpath -m "$4")
YOSYS=${YOSYS:-yosys}
TOP=tt_um_taehyun9999_protocol_emulator
mkdir -p "$W"
net() {  # $1 src folder, $2 tag. Yosys runs in the folder: the names it makes hold the file names
  ( cd "$1" && "$YOSYS" -q -l "$W/$2.log" -p "read_verilog -DPE_DLY_CELLS $(ls *.v | tr '\n' ' '); hierarchy -top $TOP
    tee -q -o $W/$2.modules.txt ls
    proc; flatten; write_rtlil $W/$2.before.il
    tee -q -o $W/$2.ff_before.txt select -list w:*u_sym.st_fill %ci1 w:*u_sym.tunit %ci1 %u t:*dff* %i
    opt_clean -purge; write_rtlil $W/$2.after.il
    tee -q -o $W/$2.ff_after.txt select -list w:*u_sym.st_fill %ci1 w:*u_sym.tunit %ci1 %u t:*dff* %i" ) > /dev/null 2> "$W/$2.err" \
    || { echo "YOSYS_ERR $2"; tail -5 "$W/$2.log"; exit 1; }
}
net "$ORIG" orig; net "$M085" m085; net "$M002" m002
fail=0
say() { echo "$1"; case "$1" in FAIL*) fail=1;; esac; }
sum() { sha256sum < "$1" | cut -c1-16; }
echo "Yosys: $("$YOSYS" -V)"
echo "modules reached from $TOP: $(grep -c '^  ' "$W/orig.modules.txt")"
if grep -q pe_pulse "$W/orig.modules.txt" && ! grep -q pe_ffmem "$W/orig.modules.txt"; then
  say "PASS unused: pe_ffmem is not among them (pe_pulse, the check of the list, is)"
else say "FAIL unused"; fi
b0=$(sum "$W/orig.before.il") b1=$(sum "$W/m085.before.il") a0=$(sum "$W/orig.after.il") a1=$(sum "$W/m085.after.il") a2=$(sum "$W/m002.after.il")
echo "flattened chip, sha256: before the clean-up original $b0 pe_sym_085 $b1; after it original $a0 pe_sym_085 $a1 pe_sym_002 $a2"
echo "flip-flop cells: before $(grep -c 'cell \$[a-z_]*dff' "$W/orig.before.il"), after $(grep -c 'cell \$[a-z_]*dff' "$W/orig.after.il"); of st_fill and tunit: before $(grep -c . "$W/orig.ff_before.txt"), after $(grep -c . "$W/orig.ff_after.txt")"
[ "$b0" != "$b1" ] && say "PASS control: before the clean-up the mutant's netlist differs ($(diff "$W/orig.before.il" "$W/m085.before.il" | grep -c '^>') lines)" || say "FAIL control: the mutation is not in the netlist"
[ "$a0" = "$a1" ] && say "PASS pe_sym_085: the chip without what drives nothing is the same netlist" || say "FAIL pe_sym_085"
[ "$a0" != "$a2" ] && say "PASS control: pe_sym_002 still differs ($(diff "$W/orig.after.il" "$W/m002.after.il" | grep -c '^>') lines)" || say "FAIL control: pe_sym_002 is not seen"
[ $fail -eq 0 ] && echo "CHIP_NETLIST PASS" || { echo "CHIP_NETLIST FAIL"; exit 1; }

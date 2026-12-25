#!/bin/bash
# 칩 한 벌을 읽어, 다른 코어와 나누는 통로를 끊고 이름표가 붙은 AIG 로 내보내는 스크립트
# usage: export_chip.sh <RTL folder> <sram stub> <out prefix> <channel nets...> -- <nets to name...>
#   Every channel net NET is cut: the logic that drives it stays as output NET, the logic that reads
#   it gets the free input NET.i. The nets after -- become outputs, so that they keep their names.
#   Writes <out>.aig, <out>.map (names), <out>.regnets (the registers), <out>.log, <out>.ys. YOSYS: the Yosys to use. TOP: another top module.
set -eu
R=$1; STUB=$2; O=$3; shift 3
T=${TOP:-tt_um_taehyun9999_protocol_emulator}; C=(); while [ $# -gt 0 ] && [ "$1" != -- ]; do C+=("$1"); shift; done; shift
{ echo "read_verilog $(ls "$R"/*.v | grep -v '/RM_IHPSG13_[^/]*\.v$' | tr '\n' ' ') $STUB"
  echo "hierarchy -check -top $T"
  echo "proc"
  echo "setattr -set keep 1 $(printf "$T/w:%s " "$@")"       # names that nothing reads (the test probes u_hart0.*, u_hart1.*)
  echo "opt_clean $T"
  [ ${#C[@]} -eq 0 ] || echo "expose -cut $(printf "$T/w:%s " "${C[@]}")"
  echo "flatten"
  echo "tee -o $O.regnets select -list t:\$adff %co1:+[Q] w:* %i w:*\$* %d"      # every register, by its own name (a $ marks a variable of a loop or a function)
  echo "setattr -set keep 1 t:\$adff %co1:+[Q] w:* %i w:*\$* %d"
  echo "expose $(printf 'w:%s ' "$@")"
  echo "opt_clean"               # drops the loop variables, the only registers without a reset
  echo "check"
  echo "select -assert-none t:\$dff t:\$dffe t:\$sdff t:\$sdffe t:\$adffe t:\$aldff t:\$dffsr t:\$dlatch t:\$adlatch t:\$ff t:\$mem*"
  echo "tee -o $O.regs select -count t:\$adff"   # every register has an asynchronous reset, so the reset of the first clock sets the whole state
  echo "zinit -all t:\$adff"                     # which value a register held before that reset cannot be seen: 0
  echo "async2sync"
  echo "setundef -anyseq"       # an undefined bit becomes a free input; core_iso.py undef proves that none can matter
  echo "opt -keepdc -fast"
  echo "techmap"
  echo "opt -keepdc -fast -nosdff -nodffe"
  echo "dffunmap"
  echo "aigmap"
  echo "opt_clean"
  echo "setundef -anyseq"
  echo "aigmap"
  echo "opt_clean"
  echo "stat"
  echo "write_aiger -zinit -symbols -vmap $O.map $O.aig"; } > "$O.ys"
"${YOSYS:-yowasp-yosys}" -l "$O.log" -q "$O.ys" > "$O.out" 2>&1

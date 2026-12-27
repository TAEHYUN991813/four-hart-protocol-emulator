#!/bin/bash
# 살아남은 변이 16개의 판정을 저장소 사본 하나로 다시 확인하는 스크립트: 새 시험이 원본에서 통과하고 잡힌 변이 9개에서 실패하는지, 쓰이지 않는 모듈과 증명 셋이 맞는지, 대조가 실패하는지
# usage: run_survivors.sh <copy of the repository> [work dir]
#
# Needs iverilog, make and cocotb 2.0.1 (VENV: the folder with cocotb-config, if it is not in PATH), and
# yosys, yosys-smtbmc and z3 (OSS: the folder of oss-cad-suite, if they are not in PATH).
# CORES (default 0,1,2,3): the processor cores to use, one job on each. VERILATOR=1: the original
# also in Verilator (from OSS). Nothing is written into the repository copy. The work folder
# (default a new one under TMPDIR) is kept; it takes about 250 MB.
# Not run here: finding/, whose test_sv_pel_h_write.py fails on the original on purpose (the erratum).
# Last line: SURVIVORS PASS or SURVIVORS FAIL.
set -u
[ $# -ge 1 ] || { sed -n '3,12p' "$0"; exit 2; }
HERE=$(dirname "$(realpath "$0")"); REPO=$(realpath "$1")
W=${2:-$(mktemp -d "${TMPDIR:-/tmp}/survivors.XXXX")}; mkdir -p "$W/log" "$W/res"; W=$(realpath "$W")
CORES=${CORES:-0,1,2,3}; JOBS=$(tr ',' '\n' <<< "$CORES" | wc -l)
OSSPATH=${OSS:+$OSS/bin:}; SIMPATH=${VENV:+$VENV:}$PATH
export HERE REPO W CORES OSSPATH SIMPATH PYTHONDONTWRITEBYTECODE=1
PIN="taskset -c $CORES nice -n 10"; export PIN
echo "start $(date '+%F %T')  repository $REPO  src $(cd "$REPO/src" && cat *.v | sha256sum | cut -c1-16)  work $W"

# 1. one source tree for each mutant
rm -rf "$W/mut"; python3 "$HERE/mkmut.py" "$REPO" "$HERE/mutants16.json" "$W/mut" $(grep -o '"id": "[a-z0-9_]*"' "$HERE/mutants16.json" | cut -d'"' -f4) > "$W/log/mutants.txt" \
  || { echo "FAIL the mutants do not fit this src"; echo "SURVIVORS FAIL"; exit 1; }

# 2. simulation: source tree (base or a mutant), module, the tests that must fail (- none); all others must pass
cat > "$W/plan.txt" <<'PLAN'
base test_sv_pel_harts -
base test_sv_core1_half_clock -
base test_sv_edge_inv -
base test_sv_linemode -
base test_sv_sym_ranks -
pe_core_137 test_sv_pel_harts test_launch_enable_each_hart
project_031 test_sv_pel_harts test_launch_enable_each_hart,test_launch_output_each_hart
project_006 test_sv_core1_half_clock test_core1_half_clock_edges
project_081 test_sv_core1_half_clock test_core1_half_clock_edges
pe_pblock_366 test_sv_edge_inv test_edge_inv_interval_sum,test_edge_inv_manchester,test_edge_inv_nrz
pe_pblock_468 test_sv_edge_inv test_edge_inv_interval_sum,test_edge_inv_manchester,test_edge_inv_nrz
pe_pblock_432 test_sv_linemode test_linemode_rx_crc_init0
pe_pblock_550 test_sv_linemode test_linemode_tail_units
pe_sym_098 test_sv_sym_ranks test_sym_class_ranks
PLAN
one() {  # $1 tree, $2 module, $3 tests that must fail, $4 simulator
  local v=$1 m=$2 want=$3 sim=${4:-icarus} d="$W/run/$1.$2.${4:-icarus}" src="$REPO/src" log="$W/log/$1.$2.${4:-icarus}.log" x bad n note
  [ "$v" = base ] || src="$W/mut/$v/src"
  rm -rf "$d"; mkdir -p "$d"; cp -r "$REPO/test" "$d/test"; cp "$HERE"/tests/*.py "$d/test/"
  for x in macro tools firmware info.yaml; do ln -sfn "$REPO/$x" "$d/$x"; done; ln -sfn "$src" "$d/src"
  if [ "$sim" = icarus ]; then
    (cd "$d/test" && PATH="$SIMPATH" $PIN make NODUMP=1 COCOTB_TEST_MODULES="$m") > "$log" 2>&1
  else
    (cd "$d/test" && VERILATOR_ROOT="$OSS/share/verilator" PATH="$OSSPATH$SIMPATH" $PIN make -j"$JOBS" SIM=verilator FST= COCOTB_TEST_MODULES="$m" \
      EXTRA_ARGS="--timing -O3 -Wno-fatal -Wno-lint -Wno-style") > "$log" 2>&1
  fi
  # the result lines of cocotb: ** module.test PASS|FAIL ...
  grep -a "\*\* $m\." "$log" | awk '{for (i = 1; i < NF; i++) if ($i ~ /^test_sv_/) {print $i, $(i + 1); break}}' | sort > "$d/res.txt"
  bad=$(awk '$2 != "PASS" {sub(/.*\./, "", $1); print $1}' "$d/res.txt" | sort | paste -sd,); [ -n "$bad" ] || bad=-
  n=$(wc -l < "$d/res.txt")
  # a mutant must fail in an assertion of the test, not in a build or in the bench
  note=$(grep -a "AssertionError: " "$log" | head -1 | sed 's/.*AssertionError: //' | cut -c1-150)
  if [ "$n" -gt 0 ] && [ "$bad" = "$want" ] && { [ "$want" = - ] || [ -n "$note" ]; }; then
    echo "PASS $v $m $sim: $n tests, failing: $bad${note:+  ($note)}" > "$W/res/$v.$m.$sim"
  else
    echo "FAIL $v $m $sim: $n tests, failing: $bad, expected: $want  (log $log)" > "$W/res/$v.$m.$sim"
  fi
  rm -rf "$d"
}
export -f one
rm -f "$W"/res/*
xargs -P "$JOBS" -L 1 bash -c 'one "$@"' _ < "$W/plan.txt"
if [ "${VERILATOR:-0}" = 1 ]; then
  export OSS JOBS
  for m in pel_harts core1_half_clock edge_inv linemode sym_ranks; do one base test_sv_$m - verilator; done
fi
while read -r v m want; do cat "$W/res/$v.$m.icarus"; done < "$W/plan.txt"
[ "${VERILATOR:-0}" = 1 ] && cat "$W"/res/base.*.verilator

# 3. the chip netlist: pe_ffmem (four mutants) is not in the chip, pe_sym_085 changes nothing that drives anything
export PATH="$OSSPATH$PATH"
$PIN bash "$HERE/proofs/chip_netlist.sh" "$REPO/src" "$W/mut/pe_sym_085/src" "$W/mut/pe_sym_002/src" "$W/net" > "$W/log/chip_netlist.txt" 2>&1
grep -E '^(PASS|FAIL|CHIP_NETLIST|YOSYS_ERR)' "$W/log/chip_netlist.txt" | sed 's/^CHIP_NETLIST PASS/PASS chip_netlist.sh/; s/^CHIP_NETLIST FAIL/FAIL chip_netlist.sh/; s/^YOSYS_ERR/FAIL Yosys/' | tee "$W/res/net"
grep -q '^PASS chip_netlist.sh' "$W/res/net" || echo "FAIL chip_netlist.sh did not finish" | tee -a "$W/res/net"

# 4. two proofs, and the same tool on two copies with a real difference
P="$HERE/proofs/prove_masked.py"
say() { echo "$2" | tee "$W/res/prf.$1"; }
pr() { $PIN python3 "$P" "$@" 2>&1 | tail -1; }
r=$(pr "$REPO/src/pe_sym.v" "$W/mut/pe_sym_002/src/pe_sym.v" pe_sym tunit:tcnt "$W/prf/pe_sym_002")
[[ $r == PROVED* ]] && say 1 "PASS pe_sym_002: $r" || say 1 "FAIL pe_sym_002: $r"
r=$(pr "$REPO/src/pe_pulse.v" "$W/mut/pe_pulse_004/src/pe_pulse.v" pe_pulse pls:hc "$W/prf/pe_pulse_004")
[[ $r == PROVED* ]] && say 2 "PASS pe_pulse_004: $r" || say 2 "FAIL pe_pulse_004: $r"
mkdir -p "$W/ctl"
sed '136s/pls <= 1.b0;/pls <= 1'"'"'b1;/' "$REPO/src/pe_pulse.v" > "$W/ctl/pe_pulse.v"
sed '305s/tunit   <= ld_fb || (ld_fa \&\& !fill_two);/tunit   <= ld_fb;/' "$REPO/src/pe_sym.v" > "$W/ctl/pe_sym.v"
for c in "pe_pulse pls:hc" "pe_sym tunit:tcnt"; do
  set -- $c
  cmp -s "$REPO/src/$1.v" "$W/ctl/$1.v" && { say "c$1" "FAIL control $1: the fault was not planted"; continue; }
  r=$(pr "$REPO/src/$1.v" "$W/ctl/$1.v" "$1" "$2" "$W/prf/ctl_$1" --outputs-only --bmc 16)
  [[ $r == COUNTEREXAMPLE* ]] && say "c$1" "PASS control $1 with a planted fault: $r" || say "c$1" "FAIL control $1: $r"
done
echo "end $(date '+%F %T')  checks: $(cat "$W"/res/* | grep -c '^PASS') passed, $(cat "$W"/res/* | grep -c '^FAIL') failed"
if [ "$(cat "$W"/res/* | grep -c '^FAIL')" = 0 ] && [ "$(ls "$W"/res/*.icarus | wc -l)" = "$(wc -l < "$W/plan.txt")" ]; then echo "SURVIVORS PASS"; else echo "SURVIVORS FAIL"; exit 1; fi

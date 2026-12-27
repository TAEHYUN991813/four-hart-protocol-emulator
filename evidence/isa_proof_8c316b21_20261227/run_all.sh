#!/bin/bash
# 증명 전체(모델 검사, 모든 낱말, 상태, 연결, 대조군, 둘째 풀이기)를 한 번에 돌리고 단계마다 한 줄씩 내는 스크립트
# Usage, anywhere in the repository:  evidence/isa_proof_8c316b21_20261227/run_all.sh [OUT] [JOBS]
#   OUT    folder for the results (default runs/isa_proof, which git ignores)
#   JOBS   proofs at the same time (default 1); one needs less than 1 GB of memory
#   CHANGED=1 in the environment: also the proof on each of the 195 changed circuits (about 4 hours on one core)
#   CHANGED=pe_core_124,pe_hart_regs_014  only on these (names in changed_circuits.tsv)
# In the PATH: yosys, yosys-smtbmc, bitwuzla, yices-smt2, iverilog and vvp (all in the OSS CAD Suite), python3, git is not needed.
set -u
export LC_ALL=C
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/../.." && pwd)"
OUT=$(realpath -m --relative-to="$ROOT" "${1:-$ROOT/runs/isa_proof}"); JOBS=${2:-1}
cd "$ROOT"; mkdir -p "$OUT"; PROOF=$(realpath --relative-to="$ROOT" "$HERE/proof"); AUTHOR=$(realpath --relative-to="$ROOT" "$HERE/model")
export SRC=src
n=0; good=0; start=$(date +%s)
stage() {  # name, command: its output goes to OUT/<name>.txt; the last line is the result, exit code 0 = passed
  local name=$1 t0 rc; shift; t0=$(date +%s)
  "$@" > "$OUT/$name.txt" 2>&1; rc=$?
  n=$((n + 1)); [ $rc = 0 ] && good=$((good + 1))
  printf '%-16s %-6s %5d s  %s\n' "$name" "$([ $rc = 0 ] && echo ok || echo FAILED)" $(($(date +%s) - t0)) "$(tail -n 1 "$OUT/$name.txt")"
}
versions() {
  yosys -V; bitwuzla --version | sed 's/^/Bitwuzla /'; yices-smt2 --version | head -1; iverilog -V 2>/dev/null | head -1; python3 -V
  echo "tools found"
}
circuit() { sha256sum --quiet -c "$PROOF/src.sha256" && echo "CIRCUIT PASS ($(wc -l < "$PROOF/src.sha256") files of src/ are those that were proven)"; }
model_cases() { mkdir -p "$OUT/model"; cp "$AUTHOR"/*.py "$AUTHOR/isa_step.v" "$OUT/model/"; python3 "$OUT/model/isa_check.py"; }
make_model() { python3 "$PROOF/readings.py" "$AUTHOR/isa_step.v" "$OUT/isa_step_r.v"; }
flags() {
  mkdir -p "$OUT/flags"
  yosys -q -l "$OUT/flags/flags.yosys.log" -p "read_verilog $OUT/isa_step_r.v; read_verilog -formal -sv $PROOF/flags_cover.sv; hierarchy -check -top flags_cover; proc; flatten; async2sync; opt -full; opt_clean; write_smt2 -wires $OUT/flags/flags.smt2"
  yosys-smtbmc -s yices --noprogress -c -t 1 "$OUT/flags/flags.smt2" > "$OUT/flags/flags.log" 2>&1
  python3 "$PROOF/make_flags.py" "$AUTHOR/isa_step.v" "$OUT/flags/flags.log" "$OUT/flags/flags.tsv"
}
groups() { local d=$1; shift; "$PROOF/run_groups.py" "$OUT/$d" --jobs "$JOBS" "$@"; }

stage tools          versions
stage circuit        circuit
stage model_cases    model_cases
stage model          make_model
export MODEL=$OUT/isa_step_r.v
stage words          groups words --defs=-DALL_WORDS
stage words_at_once  groups words_at_once --groups every --defs=-DALL_WORDS
stage listed_words   groups listed_words
stage state          python3 "$PROOF/run_state.py" "$OUT/state"
stage glue           "$PROOF/run_glue.sh" "$OUT/glue"
stage cover          python3 "$PROOF/run_cover.py" "$OUT/cover"
stage flags          flags
stage second_solver  groups second_solver --solver yices --defs=-DALL_WORDS
stage left_out       python3 "$PROOF/controls/left_out.py" "$AUTHOR/isa_step.v" "$OUT/left_out" "$JOBS"
stage plants_words   python3 "$PROOF/controls/open_plants.py" src/pe_core.v "$OUT/plants_words" "$JOBS"
stage plants_glue    python3 "$PROOF/controls/glue_plants.py" src/project.v "$OUT/plants_glue" "$JOBS"
stage plants_state   python3 "$PROOF/run_state.py" "$OUT/plants_state" --controls
stage plants_checks  python3 "$PROOF/controls/each_check.py" src/pe_core.v "$OUT/plants_checks" "$OUT/plants_state.txt" "$JOBS"
stage simulation     "$PROOF/sim/run_sim.sh" "$OUT/simulation"
if [ -n "${CHANGED:-}" ]; then
  [ "$CHANGED" = 1 ] && CHANGED=
  stage changed      python3 "$PROOF/planted.py" evidence/mutation_v4_042dc351_20261227/data/mutants.json \
                       evidence/mutation_open252_8c316b21_20261227/account_1650.tsv "$OUT/changed" --jobs "$JOBS" --ids "$CHANGED"
fi
echo "ISA PROOF $([ $good = $n ] && echo PASS || echo FAIL) ($good of $n stages, $(($(date +%s) - start)) s)"
[ $good = $n ]

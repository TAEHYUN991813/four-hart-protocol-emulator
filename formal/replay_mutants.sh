#!/bin/bash
# 결론이 나지 않은 netlist 변이를 RTL 시험의 입력 열로 miter 에서 재생해 리셋부터의 반례를 aigsim 으로 찾는 스크립트
#
# formal/run_equiv_gl_mutants.sh decides a mutant by proof and by a BMC of BMC_FRAMES frames
# (one frame is one clock edge, so 300 frames are 150 clocks). A mutant whose difference only
# shows after the shared memories are cleared (128 clocks) or after the harts run is left
# UNDECIDED. This script builds the same miter (run_equiv_gl.sh, AIG_BUILD_ONLY=1, KEEP=1),
# turns the dump of one RTL test into input vectors of that miter, and simulates it with
# aigsim (oss-cad-suite). A step where output 0 (bad) is 1 while output 1 (the constraint)
# has never been 1 is a counterexample from reset, and the stimulus file is the witness.
#
# Usage: formal/replay_mutants.sh [NETLIST] [OUT_DIR] [MUTANT ...]
#   NETLIST, MUTANT as formal/run_equiv_gl_mutants.sh; OUT_DIR default formal/replay_mutants
# Env: as formal/run_equiv_gl_mutants.sh, plus
#      TEST_MODULE / TESTCASE  the RTL test that gives the inputs (default test_shm,
#                  test_shm_dummy_read_no_steal: all four harts use both shared memories)
#      STEPS       steps to replay (default 300000)
#      AIGSIM      default aigsim
# Controls (always run): identity (the unmodified netlist) must give no bad step; give one
# mutant already KILLED-CEX by the script (swap_txsr0) to see that the replay finds it.
# Output: OUT_DIR/replay.tsv, one row per miter: name, miter md5, steps, first bad step (-1 =
# none), first constraint step (-1 = none), verdict CEX | NONE | INVALID.
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=${REPO:-$(cd "$HERE/.." && pwd)}
NET=$(realpath "${1:-$ROOT/tt_submission/tt_um_taehyun9999_protocol_emulator.v}")
OUT=$(mkdir -p "${2:-$ROOT/formal/replay_mutants}" && cd "${2:-$ROOT/formal/replay_mutants}" && pwd)
shift $(( $# >= 2 ? 2 : $# ))
STEPS=${STEPS:-300000}
AIGSIM=${AIGSIM:-aigsim}
command -v "$AIGSIM" > /dev/null || { echo "replay_mutants.sh: no $AIGSIM (oss-cad-suite)" >&2; exit 2; }
command -v fst2vcd > /dev/null || { echo "replay_mutants.sh: no fst2vcd (gtkwave)" >&2; exit 2; }

# 1. The miters, without proofs (rc 3 of each run is expected).
KEEP=1 AIG_BUILD_ONLY=1 IDENTITY=1 bash "$HERE/run_equiv_gl_mutants.sh" "$NET" "$OUT" "$@" > "$OUT/build.log" 2>&1
# 2. The dump of the RTL test.
( cd "$ROOT/test" && rm -f tb.fst results.xml && make -B COCOTB_TEST_MODULES="${TEST_MODULE:-test_shm}" \
    COCOTB_TESTCASE="${TESTCASE:-test_shm_dummy_read_no_steal}" > "$OUT/dump_test.log" 2>&1 )
python3 "$ROOT/tools/ci_shards.py" judge "$ROOT/test/results.xml" "${TESTCASE:-test_shm_dummy_read_no_steal}" | tee "$OUT/dump_test.verdict"
[ -s "$ROOT/test/tb.fst" ] || { echo "replay_mutants.sh: no tb.fst (NODUMP set?)" >&2; exit 2; }
# 3. Replay each miter.
printf 'name\tmiter_md5\tsteps\tfirst_bad\tfirst_cons\tverdict\n' > "$OUT/replay.tsv"
for d in "$OUT"/*/; do
  m=$(basename "$d"); aig=$d/build/miter.aig; map=$d/build/miter.map
  [ -s "$aig" ] && [ -s "$map" ] || continue
  n=$(head -1 "$aig" | awk '{print $3}')
  fst2vcd "$ROOT/test/tb.fst" 2>/dev/null | python3 "$HERE/vcd2stim.py" "$map" "$n" "$d/stim.txt" "$STEPS" > "$d/stim.log"
  "$AIGSIM" "$aig" "$d/stim.txt" 2> "$d/aigsim.err" | awk -v m="$m" -v md5="$(md5sum < "$aig" | cut -c1-8)" -v want="$STEPS" '
    NF >= 4 && $3 ~ /^[01x]+$/ { if (b < 0 && substr($3, 1, 1) == "1") b = s; if (c < 0 && substr($3, 2, 1) == "1") c = s; s++ }
    BEGIN { b = -1; c = -1; s = 0 }
    END { v = (s != want) ? "INVALID" : (b >= 0 && (c < 0 || c > b)) ? "CEX" : "NONE"
          printf "%s\t%s\t%d\t%d\t%d\t%s\n", m, md5, s, b, c, v }' >> "$OUT/replay.tsv"
  [ "$(tail -1 "$OUT/replay.tsv" | cut -f6)" = CEX ] || rm -f "$d/stim.txt"
done
column -t "$OUT/replay.tsv"
awk -F'\t' '$1 == "identity" && $6 != "NONE" { bad = 1 } END { exit bad }' "$OUT/replay.tsv" \
  || { echo "REPLAY CONTROL FAIL: identity is not NONE"; exit 1; }

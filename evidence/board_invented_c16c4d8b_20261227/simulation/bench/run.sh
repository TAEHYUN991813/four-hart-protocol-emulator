#!/bin/bash
# 칩의 판정 프로그램과 상대 장치 프로그램 g474/inv_<id>.c 를 네 선 위에서 함께 시뮬레이션하고 judge/<id>.py 로 판정하는 실행 스크립트
# usage: bash sim/run.sh <id> <kind> <seed hex> <n> [1|2|3]        (the number: a version of the chip's program with a planted mistake; sim/README.md)
# environment: WAVES=1 writes every wire change to wires.txt; PPM=<n> clock difference; RISE=<ns>[,<ns of W1>] rise time; SEEN=<ns>[,<ns of W1>] the same rise as the input of the FPGA sees it; SECONDS_GO=<s> for "go"
# exit 0 only when the judge says PASS and nothing else went wrong (with a bug: only when the judge says FAIL)
set -u
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=${IW_ROOT:-$HERE/..}; ROOT=$(cd "$ROOT" && pwd)
if [ $# -lt 4 ] || [ $# -gt 5 ]; then sed -n 2,6p "$0"; exit 2; fi
ID=$1 KIND=$2 SEED=$3 N=$4 BUG=${5:-}
if [ -z "${IW_PINNED:-}" ]; then exec env IW_PINNED=1 taskset -c "${CORES:-4,8,9}" nice -n 19 bash "$HERE/run.sh" "$@"; fi
case $ID in w1|cd|ds) FIRST=node ;; w2|od|fd|dp|cb) FIRST=partner ;; *) echo "RUN_ERROR unknown id $ID"; exit 2 ;; esac
for f in "$ROOT/g474/inv_$ID.c" "$ROOT/lists/$ID.py" "$ROOT/judge/$ID.py"; do [ -f "$f" ] || { echo "RUN_ERROR missing: ${f#$ROOT/}"; exit 2; }; done
KEY=$(python3 -I - "$HERE/../chip/images_inv.json" "$ID" "$BUG" <<'PY'
import json, sys
keys, i, b = json.load(open(sys.argv[1])), sys.argv[2], sys.argv[3]
bugs = sorted(k for k in keys if k.startswith(i + "_"))
if not b: print(i if i in keys else "?")
elif b.isdigit(): print(bugs[int(b) - 1] if 0 < int(b) <= len(bugs) else "?%d" % len(bugs))
else: print(i + "_" + b if i + "_" + b in keys else "?%d" % len(bugs))
PY
)
case $KEY in \?*) echo "RUN_ERROR no such version of the chip's program; the planted mistakes are 1 to ${KEY#?}"; exit 2 ;; esac
[ -f "$HERE/build/iwsim.o" ] || { echo "RUN_ERROR the simulation is not built (bash sim/build.sh chip)"; exit 2; }
mkdir -p "$HERE/runs"; T=$(date +%m%d_%H%M%S); D=$HERE/runs/${ID}_${KIND}_${SEED}_${N}${BUG:+_$BUG}_$T
mkdir "$D" 2>/dev/null || { D=${D}_$$; mkdir "$D" || exit 2; }
echo "RUN $ID $KIND seed=$SEED n=$N${BUG:+ bug=$BUG} folder=$D"
cp "$ROOT/g474/inv_$ID.c" "$D/"; cp "$ROOT/lists/$ID.py" "$D/lists_$ID.py"; cp "$ROOT/judge/$ID.py" "$D/judge_$ID.py"    # what this run used
( cd "$ROOT" && python3 "lists/$ID.py" "$KIND" "$SEED" "$N" "$D" ) > "$D/lists.log" 2>&1 || { echo "RUN_ERROR lists/$ID.py failed:"; tail -5 "$D/lists.log"; exit 2; }
for f in partner.txt computer.txt truth.json; do [ -f "$D/$f" ] || { echo "RUN_ERROR lists/$ID.py wrote no $f"; exit 2; }; done
IW_BUILD=$D/arm bash "$ROOT/g474/build.sh" "$ID" > "$D/arm.log" 2>&1 || { echo "RUN_ERROR the program does not build for the microcontroller:"; tail -15 "$D/arm.log"; exit 2; }
python3 -I "$HERE/arm2cpp.py" "$D/arm/inv_${ID}_flash.elf" "$D/partner.cpp" > "$D/compile.log" 2>&1 && g++ -std=c++17 -O1 -w -I"$HERE" -c -o "$D/partner.o" "$D/partner.cpp" >> "$D/compile.log" 2>&1 \
  || { echo "RUN_ERROR the machine code cannot be translated:"; tail -5 "$D/compile.log"; exit 2; }
rm -f "$D/partner.cpp"
g++ -o "$D/iwsim" "$D/partner.o" "$HERE/build/iwsim.o" "$HERE/build/chip/libVchip.a" "$HERE/build/chip/libverilated.a" -pthread -latomic 2> "$D/link.log" || { echo "RUN_ERROR link:"; head -10 "$D/link.log"; exit 2; }
GO=${SECONDS_GO:-$(python3 -c "import math; print(math.ceil($N * 0.06 + 2))")}
"$D/iwsim" image="$HERE/../chip/images_inv.json" key="$KEY" partner="$D/partner.txt" computer="$D/computer.txt" out="$D" id="$ID" seed="$SEED" \
  first=$FIRST go="$GO" ${PPM:+ppm=$PPM} ${RISE:+rise=$RISE} ${SEEN:+seen=$SEEN} ${WAVES:+waves=$WAVES} > "$D/iwsim.out" 2>&1; RC=$?
command grep -E "^(CLASH|FLOAT|SIM_ERROR|SIM_TIMEOUT|LATE|COMPUTER|TIME|SIM_END)" "$D/iwsim.out" | head -30
[ $RC = 0 ] || { tail -3 "$D/iwsim.out"; }
( cd "$ROOT" && python3 -I "judge/$ID.py" "$D/truth.json" "$D/partner.log" "$D/computer.log" ) > "$D/judge.txt" 2>&1; JRC=$?
head -6 "$D/judge.txt"
J=$(command grep -m1 "^INV $ID $KIND " "$D/judge.txt" | cut -d' ' -f4)
LATE=$(command grep -m1 "^LATE" "$D/iwsim.out" | cut -d' ' -f2); CL=$(command grep -c "^CLASH" "$D/iwsim.out")
ok=0
if [ -n "$BUG" ]; then [ $RC = 0 ] && [ "$J" = FAIL ] && ok=1
else [ $RC = 0 ] && [ "$J" = PASS ] && [ "${LATE:-1}" = 0 ] && [ "$CL" = 0 ] && ok=1; fi
rm -f "$D/iwsim" "$D/partner.o"
echo "RUN_$([ $ok = 1 ] && echo OK || echo NOT_OK) $ID $KIND seed=$SEED n=$N${BUG:+ bug=$BUG}: judge ${J:-none} (exit $JRC), simulation exit $RC, late ${LATE:-?}, clashes $CL"
echo "$(date '+%F %T') $ID $KIND $SEED $N ${BUG:--} judge=${J:-none} rc=$RC late=${LATE:-?} clashes=$CL ${D##*/}" >> "$HERE/runs/RUNS.txt"
[ $ok = 1 ]

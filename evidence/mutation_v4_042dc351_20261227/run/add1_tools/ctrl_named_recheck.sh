#!/bin/bash
# 변이 시험 대조군 관문 재확인(ADD1)을 실행기와 같은 도구, 코어, nice 로 부르는 껍데기
# 사용법: ctrl_named_recheck.sh <kit 폴더> <코어 목록> <run_mut_v4.sh 의 출력 폴더>
#   출력: 화면과 <출력 폴더>/mut/ctrl_named/RECHECK.txt, RECHECK.json. 종료 코드는 ctrl_named_recheck.py 의 것(0 통과, 1 실패, 2 판정 불가)
set -u
[ $# -eq 3 ] || { echo "사용법: $(basename "$0") <kit 폴더> <코어 목록> <출력 폴더>" >&2; exit 2; }
HERE=$(dirname "$(realpath "$0")"); KIT=$(realpath "$1"); CORES=$2; OUT=$(realpath "$3")
. "$KIT/common_v4.sh"
taskset -c "$CORES" true || die "코어 목록 $CORES 를 쓸 수 없습니다"
for f in mut/ctrl/records.jsonl mut/ctrl/baseline.json mut/controls.json tree/test/controls_su.sh tree/tools/mutation/mutrun.py; do
  [ -s "$OUT/$f" ] || die "$OUT/$f 가 없습니다"
done
if [ -s "$OUT/run.pid" ] && kill -0 "$(cat "$OUT/run.pid")" 2>/dev/null; then die "실행기($(cat "$OUT/run.pid"))가 아직 돌고 있습니다"; fi
find_tools; icarus_path
export PATH=$VENV/bin:$ICARUS:$PATH PYTHONDONTWRITEBYTECODE=1
mkdir -p "$OUT/mut/ctrl_named"
{ echo "== $(date '+%F %T') host $(hostname) cores $CORES $($ICARUS/iverilog -V 2>/dev/null | head -1)"
  taskset -c "$CORES" nice -n 10 "$VENV/bin/python" -B "$HERE/ctrl_named_recheck.py" "$OUT"; rc=$?
  echo "== $(date '+%F %T') rc $rc"; exit $rc; } 2>&1 | tee -a "$OUT/mut/ctrl_named/RECHECK.txt"
exit "${PIPESTATUS[0]}"

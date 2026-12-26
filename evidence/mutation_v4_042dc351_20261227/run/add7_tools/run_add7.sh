#!/bin/bash
# 덧붙임 7 의 처리: 첫 보고를 보관하고, 출력 연결을 바꾼 변이의 감염 기록을 고치고, 살아남은 하나에 cheap 규칙을 다시 적용한 뒤 확인과 보고를 다시 하는 스크립트
# usage: run_add7.sh <cores> <jobs>      last line ADD7_DONE or ADD7_STOP <why>
set -u
HERE=$(dirname "$(realpath "$0")"); C=$(dirname "$HERE"); . "$C/common_v4.sh"
check_args 042dc35171080525e515d21f223cc09a0ad38156 "$1" "$2" "$C/mut_v4_042dc351_fw"
stop() { log "ADD7_STOP $*"; exit 3; }
log() { echo "$(date '+%F %T') $*" | tee -a "$OUT/run.log"; }
[ -s "$C/PREREG_mut_v4_ADD7.md.ots" ] && (cd "$C" && sha256sum -c --quiet PREREG_mut_v4_ADD7.md.sha256) || { echo "ADD7_STOP the addendum is not stamped or a file changed"; exit 2; }
find_tools; icarus_path; export PATH=$VENV/bin:$ICARUS:$PATH PYTHONDONTWRITEBYTECODE=1
exec 8> "$OUT/run.lock"; flock -n 8 || { echo "ADD7_STOP the main run is active"; exit 2; }
echo $$ > "$OUT/run.pid"; M=$OUT/mut; T=$OUT/tree/tools/mutation; W=$M/work; PY="taskset -c $CORES nice -n 19 $VENV/bin/python -B"
[ -e "$M/done_report" ] && [ ! -e "$M/first_report" ] || stop "no first report, or this ran before"
log "ADD7 start, cores $CORES, jobs $JOBS"
mkdir "$M/first_report" && cp -p "$M"/{final_tables.md,report_final.md,status.json,weakcheck.log,weakcheck.ids,weakcheck.rx} "$M/first_report/" || stop "the first report was not kept"
$PY "$HERE/outport.py" list "$OUT" > "$M/add7_list.txt" || stop "list"
ids=$($PY - "$M" <<'PY'
import json, sys
m = sys.argv[1]; st = json.load(open(m + "/status.json"))
print(*[l.split("\t")[0] for l in open(m + "/add7_list.txt") if "\t" in l and st[l.split("\t")[0]] in ("undecided", "gap", "unreached", "timeout_not_confirmed")])
PY
)
[ -n "$ids" ] || stop "no survivor in the list"; log "ADD7 survivors of the list: $ids"
$PY "$HERE/outport.py" fix "$OUT" > "$M/add7_fix.log" 2>&1 || stop "fix"; log "ADD7 $(tail -n 1 "$M/add7_fix.log")"
$PY "$T/mutrun.py" run --work "$W" --mutants "$M/mutants.json" --jobs "$JOBS" --no-rest --no-formal --medium 10 --only $ids > "$M/add7_cheap.log" 2>&1 || stop "cheap"
log "ADD7 cheap: $(/usr/bin/grep -E ' (killed|survived|parked)' "$M/add7_cheap.log" | tail -n 3 | tr '\n' ';' | cut -c1-300)"
$PY "$T/mutrun.py" verify-timeouts --work "$W" --mutants "$M/mutants.json" --jobs "$JOBS" > "$M/add7_timeouts.log" 2>&1 || stop "timeouts"; log "ADD7 timeouts: $(tail -n 1 "$M/add7_timeouts.log" | cut -c1-200)"
$PY "$T/mutrun.py" weak-check --work "$W" > "$M/add7_weakcheck.log" 2>&1 || stop "weak-check"; log "ADD7 weak-check: $(tail -n 1 "$M/add7_weakcheck.log" | cut -c1-300)"
tail -n 1 "$M/add7_weakcheck.log" | /usr/bin/grep -q "not infected: \[\]$" || stop "a pair is still not infected"
$PY "$C/mut_tools/stage_v4.py" report "$OUT/tree" "$M" > "$M/add7_report.log" 2>&1 || stop "report"
log "ADD7_DONE $(/usr/bin/grep -F '| **total** |' "$M/final_tables.md" | cut -c1-160)"

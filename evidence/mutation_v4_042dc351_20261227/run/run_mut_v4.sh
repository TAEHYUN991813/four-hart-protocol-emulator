#!/bin/bash
# v4 RTL 의 변이 시험을 옛 4차 캠페인(MUT6-SU)의 단계 순서로 돌리는 실행기 (34_MUT6SU_20261121 의 mr.sh 와 chain_*.sh 를 옮겨 고친 것)
# 사용법: run_mut_v4.sh <커밋 40자리> <코어 목록> <동시 실행 수, 12 이하> <출력 폴더>
#   MUT_STOP_AFTER=<단계>  그 단계까지만 한다: prep, monitors, baseline, controls, quick, first, timeouts, equiv, weak, cheap, timeouts2, weakcheck, report
#   COVMUT_TAR=<tar>       저장소가 없는 PC 에서 쓰는 git archive tar (커밋 번호를 대조한다)
# 같은 출력 폴더로 다시 부르면 끝난 단계는 건너뛰고, 멈춘 단계는 records.jsonl 에서 이어서 한다.
# 멈추기: kill -TERM $(cat <출력 폴더>/run.pid)  돌던 시뮬레이션까지 모두 끝내고 나간다(프로세스 묶음에 보내도 같다).
set -u
HERE=$(dirname "$(realpath "$0")"); . "$HERE/common_v4.sh"
check_args "$@"; [ "$JOBS" -le 12 ] || die "mutrun.py 의 한도는 12 입니다"
find_tools; icarus_path
export PATH=$VENV/bin:$ICARUS:$PATH PYTHONDONTWRITEBYTECODE=1
for y in $JANE/04_LOCAL_FLOW/venv/bin/yowasp-yosys /home/th/jane_formal/venv/bin/yowasp-yosys; do [ -x $y ] && { export MUT_YOSYS=$y; break; }; done
[ -n "${MUT_YOSYS:-}" ] || die "yowasp-yosys 가 없습니다"
# 복사한 venv 는 첫 줄(#!)의 경로가 틀릴 수 있으므로 실제로 불러 본다
v=$(cocotb-config --version 2>&1) && [ "$v" = 2.0.1 ] || die "cocotb-config 가 돌지 않거나 2.0.1 이 아닙니다: $v"
v=$("$MUT_YOSYS" -V 2>&1) && [[ $v == *Yosys* ]] || die "$MUT_YOSYS 가 돌지 않습니다: $v"
prepare_out; extract_tree
exec 8> "$OUT/run.lock"; flock -n 8 || die "$OUT 에서 이미 실행 중입니다"
echo $$ > "$OUT/run.pid"
M=$OUT/mut; T=$OUT/tree/tools/mutation; W=$M/work; mkdir -p "$W"
PY="taskset -c $CORES nice -n 10 $VENV/bin/python -B"
log() { echo "$(date '+%F %T') $*" | tee -a "$OUT/run.log"; }
stage() { $PY "$HERE/mut_tools/stage_v4.py" "$1" "$OUT/tree" "$M" "${@:2}"; }
# mutrun.py 는 뒤에서 돌리고 기다린다: 신호가 오면 bash 가 바로 받아 넘긴다 (taskset 과 nice 는 exec 이라 PID 가 같다)
CH=
mr() { local rc; $PY "$T/mutrun.py" "$@" & CH=$!; wait $CH; rc=$?; CH=; return $rc; }
on_stop() { trap '' TERM INT; [ -n "$CH" ] && { kill -TERM $CH 2>/dev/null; wait $CH; }; log "stopped by signal"; exit 143; }
trap on_stop TERM INT
# step <이름> <함수>: 끝난 단계는 건너뛰고, 실패하면 전체를 멈춘다
step() {
  if [ ! -e "$M/done_$1" ]; then
    log "start $1"; "$2" > "$M/$1.log" 2>&1 || { log "FAIL $1"; tail -5 "$M/$1.log"; exit 3; }
    touch "$M/done_$1"; log "done $1: $(tail -1 "$M/$1.log" | cut -c1-300)"
  fi
  [ "${MUT_STOP_AFTER:-}" = "$1" ] && { log "stop after $1"; exit 0; }
  return 0
}

s_prep() {   # 고친 도구를 사본에만 덮는다. 커밋의 도구가 준비 때와 다르면 멈춘다
  if [ ! -e "$M/tools_checked" ]; then
    (cd "$OUT/tree" && grep 'tools/mutation/' "$HERE/mut_tools/base_tools.sha256" | sha256sum -c --quiet) || { echo "커밋의 tools/mutation 이 준비 때와 다릅니다"; return 1; }
    touch "$M/tools_checked"
  fi
  cp "$HERE"/mut_tools/{vparse,mutgen,mutrun,mutequiv,mutinf}.py "$T/" || return 1
  $PY "$T/mutgen.py" --seed 7 --src "$OUT/tree/src" --out "$M/mutants.json" $(sed 's/^/--cap /' "$HERE/mut_tools/caps_v4.txt") || return 1
  stage instrument-check || return 1
  stage controls
}
s_monitors() { mr monitor-check --work "$M" --mutants "$M/mutants.json"; }   # weak 와 weakcheck 가 쓸 감시본의 컴파일
s_baseline() {
  stage baseline "$HERE/mut_tools/baseline_seed.json" || return 1
  [ -s "$M/measure.txt" ] && { mr baseline --work "$M/bl_new" --jobs "$JOBS" --times "$HERE/mut_tools/baseline_seed.json" --cases "$(cat "$M/measure.txt")" || return 1; }
  stage baseline-merge && stage check-list || return 1
  mr baseline --work "$M/bl_chk" --jobs "$JOBS" --times "$HERE/mut_tools/baseline_seed.json" --cases "$(cat "$M/check.rx")" || return 1
  stage check-gate
}
s_controls() {
  mkdir -p "$M/ctrl"; cp "$W/baseline.json" "$M/ctrl/baseline.json"
  stage controls-cases || return 1
  mr run --work "$M/ctrl" --mutants "$M/controls.json" --jobs "$JOBS" --no-rest --no-formal --first "$(cat "$M/controls.rx")" || return 1
  stage controls-gate
}
s_quick() { mr run --work "$W" --mutants "$M/mutants.json" --jobs "$JOBS" --no-rest --no-formal; }
s_first() {
  local g
  stage first || return 1
  for g in su host core rest; do
    [ -s "$M/first_$g.ids" ] || continue
    mr run --work "$W" --mutants "$M/mutants.json" --jobs "$JOBS" --no-rest --no-formal --first "$(cat "$M/first_$g.rx")" --only $(cat "$M/first_$g.ids") || return 1
  done
}
s_timeouts() { mr verify-timeouts --work "$W" --mutants "$M/mutants.json" --jobs "$JOBS"; }
s_equiv() { stage survivors && mr equiv --work "$W" --mutants "$M/mutants.json" --jobs "$(( JOBS < 2 ? JOBS : 2 ))" --ids $(cat "$M/survivors.txt"); }
s_weak() {
  local g; stage survivors || return 1; g=$(stage weak-group) || return 1
  case $g in
    done) echo "weak already complete" ;;
    "") mr weak --work "$W" --mutants "$M/mutants.json" --jobs "$JOBS" --ids $(cat "$M/survivors.txt") ;;
    *) mr weak --work "$W" --mutants "$M/mutants.json" --jobs "$JOBS" --resume "$g" ;;
  esac
}
s_cheap() { stage cheap && mr run --work "$W" --mutants "$M/mutants.json" --jobs "$JOBS" --no-rest --no-formal --medium 10 --only $(cat "$M/cheap.txt"); }
s_weakcheck() {
  stage weakcheck || return 1
  mr weak --work "$W" --mutants "$M/mutants.json" --jobs "$JOBS" --ids $(cat "$M/weakcheck.ids") --cases "$(cat "$M/weakcheck.rx")" || return 1
  mr weak-check --work "$W"
}
s_report() { stage report; }

log "commit $COMMIT, cores $CORES, jobs $JOBS, host $(hostname), $($ICARUS/iverilog -V 2>/dev/null | head -1), yosys $MUT_YOSYS"
step prep s_prep; step monitors s_monitors; step baseline s_baseline; step controls s_controls; step quick s_quick; step first s_first
step timeouts s_timeouts; step equiv s_equiv; step weak s_weak; step cheap s_cheap; step timeouts2 s_timeouts; step weakcheck s_weakcheck; step report s_report

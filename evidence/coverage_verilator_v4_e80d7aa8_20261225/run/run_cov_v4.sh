#!/bin/bash
# v4 RTL 의 line/toggle coverage 를 Verilator 5.053 으로 재는 실행기 (11-20 측정의 worker.sh 와 all.sh 를 옮겨 고친 것)
# 사용법: run_cov_v4.sh <커밋 40자리> <코어 목록> <동시 실행 수> <출력 폴더>
#   COV_ONLY=<정규식>  이름이 맞는 run 만 돌린다 (확인 실행용)
#   COVMUT_TAR=<tar>   저장소가 없는 PC 에서 쓰는 git archive tar (커밋 번호를 대조한다)
# 같은 출력 폴더로 다시 부르면 끝난 run 은 건너뛴다.
set -u
HERE=$(dirname "$(realpath "$0")"); . "$HERE/common_v4.sh"
check_args "$@"; find_tools
[ -n "$OSS" ] || die "Verilator 5.053 이 든 oss-cad-suite 가 없습니다"
export VERILATOR_ROOT=$OSS/share/verilator PATH=$VENV/bin:$OSS/bin:$PATH
verilator --version | grep -q "^Verilator 5.053 devel rev v5.052-240-g640607a0d" || die "Verilator 판이 옛 측정과 다릅니다: $(verilator --version)"
prepare_out; extract_tree
mkdir -p "$OUT/out"; touch "$OUT/results.tsv"
exec 8> "$OUT/run.lock"; flock -n 8 || die "$OUT 에서 이미 실행 중입니다"

# 대상 run: ci_shards.py 의 run 가운데 칩의 test/Makefile 을 쓰는 것 전부. 자기 Makefile.<x> 를 쓰는 run 은 excluded.txt 로 간다
python3 -B "$OUT/tree/tools/ci_shards.py" runs > "$OUT/runs_all.tsv" || die "ci_shards.py runs 실패"
grep -E -- '-f Makefile\.' "$OUT/runs_all.tsv" > "$OUT/excluded.txt"
grep -vE -- '-f Makefile\.' "$OUT/runs_all.tsv" > "$OUT/runs_chip.tsv"
python3 -B "$HERE/cov_tools/make_queue.py" "$OUT/runs_chip.tsv" "$HERE/expected_s.tsv" "$OUT/results.tsv" "${COV_ONLY:-.}" > "$OUT/queue.tsv" || die "대기열을 만들지 못했습니다"
echo "commit $COMMIT, runs $(wc -l < "$OUT/runs_chip.tsv") (excluded $(wc -l < "$OUT/excluded.txt")), queue $(wc -l < "$OUT/queue.tsv"), jobs $JOBS, cores $CORES, host $(hostname), start $(date '+%F %T')" | tee -a "$OUT/run.log"

worker() {
  local w=$OUT/w$1 line run cmd t0 rc f
  if [ ! -d "$w" ]; then
    mkdir -p "$w"
    # 시험이 쓰는 폴더는 worker 마다 복사하고, 나머지는 사본(tree)을 가리키는 읽기용 링크로 둔다
    for f in $(ls -A "$OUT/tree"); do
      case $f in src|test|macro|tools|firmware) cp -a "$OUT/tree/$f" "$w/";; *) ln -s "$OUT/tree/$f" "$w/$f";; esac
    done
  fi
  cd "$w/test" || return 1
  export PWD=$w/test
  while :; do
    line=$(flock "$OUT/queue.lock" bash -c 'l=$(head -1 "$1"); [ -n "$l" ] && sed -i 1d "$1"; echo "$l"' _ "$OUT/queue.tsv")
    [ -z "$line" ] && break
    run=${line%%$'\t'*}; cmd=${line#*$'\t'}
    t0=$SECONDS; rm -rf sim_build coverage.dat results.xml
    timeout 28800 $cmd SIM=verilator FST= EXTRA_ARGS="--coverage-line --coverage-toggle --timing -Wno-fatal -Wno-lint -Wno-style" > "$OUT/out/$run.log" 2>&1 < /dev/null; rc=$?
    [ -f coverage.dat ] && mv coverage.dat "$OUT/out/$run.dat"
    [ -f results.xml ] && mv results.xml "$OUT/out/$run.xml"
    echo -e "$run\trc=$rc\t$((SECONDS - t0)) s\t$(grep -E 'TESTS=' "$OUT/out/$run.log" | tail -1 | sed 's/  */ /g')" >> "$OUT/results.tsv"
  done
}
export -f worker; export OUT
for k in $(seq "$JOBS"); do taskset -c "$CORES" nice -n 10 bash -c "worker $k" 8>&- & done; wait
echo "runs done $(date '+%F %T')" | tee -a "$OUT/run.log"
python3 -B "$HERE/cov_tools/cov_report_v4.py" "$OUT" "$HERE/cov_tools/cov_summary.py" | tee -a "$OUT/run.log"

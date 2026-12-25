#!/bin/bash
# 도는 coverage 실행(run_cov_v4.sh)의 대기열에 일꾼을 더하는 보조 도구: 등록한 실행기의 worker 함수를 그대로 꺼내 같은 출력 폴더에서 돌림
# 사용: cov_add_workers.sh <커밋 40자리> <코어 목록> <더할 수> <출력 폴더>
#   일꾼 번호는 w100 부터 비어 있는 번호를 씀. 본 실행이 먼저 끝나 보고를 냈으면, 이 도구가 끝난 뒤 run_cov_v4.sh 를 같은 인자로 한 번 더 불러 보고를 다시 만듦(끝난 run 은 건너뜀)
set -u
HERE=$(dirname "$(dirname "$(realpath "$0")")"); . "$HERE/common_v4.sh"
check_args "$@"; find_tools
[ "$(sha256sum < "$HERE/run_cov_v4.sh" | cut -c1-16)" = "${COV_SHA16:?등록한 run_cov_v4.sh 의 sha256 앞 16 자를 COV_SHA16 으로 줍니다}" ] || die "run_cov_v4.sh 가 등록한 파일과 다릅니다"
[ "$(cat "$OUT/COMMIT" 2>/dev/null)" = "$COMMIT" ] && [ -d "$OUT/tree" ] && [ -f "$OUT/queue.tsv" ] || die "$OUT 이 이 커밋의 coverage 출력 폴더가 아닙니다"
export VERILATOR_ROOT=$OSS/share/verilator PATH=$VENV/bin:$OSS/bin:$PATH
verilator --version | grep -q "^Verilator 5.053 devel rev v5.052-240-g640607a0d" || die "Verilator 판이 다릅니다"
eval "$(sed -n '/^worker() {/,/^}/p' "$HERE/run_cov_v4.sh")"; export -f worker; export OUT
[ "$(type -t worker)" = function ] || die "worker 함수를 꺼내지 못했습니다"
k=100; ks=(); while [ ${#ks[@]} -lt "$JOBS" ]; do exec {fd}> "$OUT/w$k.lock"; flock -n $fd && ks+=("$k") || exec {fd}>&-; k=$((k + 1)); done
echo "add $JOBS workers (${ks[*]}) cores $CORES host $(hostname) queue $(grep -c . "$OUT/queue.tsv") $(date '+%F %T')" | tee -a "$OUT/run.log"
for k in "${ks[@]}"; do taskset -c "$CORES" nice -n 10 bash -c "worker $k" & done; wait
echo "added workers done (${ks[*]}) $(date '+%F %T'), queue left $(grep -c . "$OUT/queue.tsv")" | tee -a "$OUT/run.log"

#!/bin/bash
# 멈춘 변이 본 실행의 출력 폴더를 다른 경로·PC 로 옮기고 원래 폴더를 막는 도구 (sub3; kit 은 고치지 않음)
# usage: mut_move.sh <원래 출력 폴더(이 PC 의 절대 경로)> <대상: [host:]절대 경로> <까닭>
#   전제: 본 실행이 멈춰 있을 것(run.lock 을 아무도 쥐지 않음). 쥐고 있으면 2 로 끝남.
#   rsync 로 옮김(sb_* 샌드박스와 run.pid 는 뺌: 샌드박스는 다시 부를 때 새로 만들어짐).
#   원래 폴더: COMMIT 을 COMMIT.moved 로 옮기고 COMMIT 에 "MOVED ..." 를 씀 -> kit 의 prepare_out 이
#   "다른 커밋으로 만든 폴더" 로 멈추므로 원래 폴더에서는 다시 돌 수 없음. MOVED 파일에 시각·대상·까닭.
#   대상 폴더의 run.log 에 "moved from ..." 줄을 덧붙임(다음 호출의 commit/host 줄과 함께 단계마다 돈 PC 가 남음).
#   대상에서 다시 부르기: 같은 kit 의 run_mut_v4.sh <커밋> <코어> <동시 수> <대상 경로> (COVMUT_TAR 불필요: COMMIT 이 있음)
set -u
SRC=$(realpath "${1:?source}"); DST=${2:?target}; WHY=${3:?reason}
[ -f "$SRC/COMMIT" ] && [ -d "$SRC/mut" ] || { echo "STOP: $SRC 는 run_mut_v4.sh 의 출력 폴더가 아닙니다"; exit 2; }
grep -q "^MOVED" "$SRC/COMMIT" && { echo "STOP: $SRC 는 이미 옮겨졌습니다: $(cat "$SRC/MOVED")"; exit 2; }
exec 8>> "$SRC/run.lock"; flock -n 8 || { echo "STOP: 본 실행이 $SRC/run.lock 을 쥐고 있습니다(먼저 kill -TERM \$(cat $SRC/run.pid))"; exit 2; }
case $DST in *:*) H=${DST%%:*}; P=${DST#*:}; RS="$H:$P"; RUN="ssh -o BatchMode=yes $H";; *) H=$(hostname); P=$DST; RS=$P; RUN="bash -c";; esac
$RUN "test ! -e '$P' || [ -z \"\$(ls -A '$P' 2>/dev/null)\" ]" || { echo "STOP: 대상 $DST 가 비어 있지 않습니다"; exit 2; }
t0=$(date '+%F %T')
rsync -a --exclude 'sb_*' --exclude 'run.pid' --exclude 'mut/work/sb_*' "$SRC/" "$RS/" || { echo "STOP: rsync 실패(원래 폴더는 그대로)"; exit 3; }
n1=$(find "$SRC" -path '*/sb_*' -prune -o -type f -name 'records.jsonl' -print0 | xargs -0 sha256sum | sort -k2 | sed "s#$SRC##" | sha256sum | cut -c1-16)
n2=$($RUN "cd '$P' && find . -path '*/sb_*' -prune -o -type f -name records.jsonl -print0 | xargs -0 sha256sum | sort -k2 | sed 's#\./#/#' | sha256sum | cut -c1-16")
[ "$n1" = "$n2" ] || { echo "STOP: 옮긴 records.jsonl 의 해시가 다릅니다($n1 / $n2), 원래 폴더는 그대로"; exit 3; }
$RUN "echo '$(date '+%F %T') moved from $(hostname):$SRC ($WHY)' >> '$P/run.log'"
mv "$SRC/COMMIT" "$SRC/COMMIT.moved"
echo "MOVED $t0 to $H:$P ($WHY)" > "$SRC/COMMIT"; cp "$SRC/COMMIT" "$SRC/MOVED"
echo "$(date '+%F %T') moved to $H:$P ($WHY); this folder is closed (COMMIT -> COMMIT.moved)" >> "$SRC/run.log"
echo "MOVED_OK $SRC -> $H:$P records $n1"

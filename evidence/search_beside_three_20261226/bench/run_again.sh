#!/bin/bash
# 이 폴더의 시험(빌드, 프로그램 낱말, 모든 실행, 판정)을 한 코어에서 처음부터 다시 돌리는 스크립트
# usage: run_again.sh <this repository> <empty work folder> [core] [commit]     about 40 minutes on one core
# commit: any commit whose src/ is tree 8c316b21, HEAD unless given (the recorded run took the same tree from de2a623b, a commit of the development repository)
# SETS="s8" runs only these setting files and stops before the judge
set -eu
R=$(realpath "$1"); M=$(realpath -m "$2"); C=${3:-4}; COMMIT=$(git -C "$R" rev-parse "${4:-HEAD}^{commit}"); mkdir -p "$M/bench"
F=$(cd "$(dirname "$0")" && pwd); O=$(dirname "$F")
cp "$F"/*.v "$F"/*.cpp "$M/bench/"; sed "s/de2a623b/$COMMIT/g" "$F/build.sh" > "$M/bench/build.sh"
OSS=$(sed -n 's/^OSS=\([^;]*\);.*/\1/p' "$F/build.sh"); [ -d "$OSS" ] || sed -i '/^OSS=/d' "$M/bench/build.sh"     # then Verilator is the one of the PATH
ulimit -v 1048576
bash "$M/bench/build.sh" "$R" "$M" "$C"
for v in base: nop_pel:nop_pel nop_dshot:nop_dshot; do
  taskset -c "$C" nice -n 19 python3 -B "$F/make_images.py" "$M/repo" "$M/img_${v%%:*}" ${v#*:}
done
mkdir -p "$M/again"
taskset -c "$C" nice -n 19 python3 -B "$F/run.py" "$M/obj/sb_sim" "$M" "$M/again" ${SETS:-others s37 rand100 s8 ctl nack}
[ -z "${SETS:-}" ] || { echo "RAN $SETS, not judged"; exit 0; }
taskset -c "$C" nice -n 19 python3 -B "$F/judge.py" "$M/again"
cmp "$M/again/tables/per_setting.tsv" "$O/tables/per_setting.tsv" && echo "AGAIN the same table"

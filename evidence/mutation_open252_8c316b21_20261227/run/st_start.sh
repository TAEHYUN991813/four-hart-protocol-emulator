#!/bin/bash
# step_equiv.py 를 원격 PC 의 주어진 코어에서 새로 시작하는 스크립트 (같은 이름의 앞 실행은 먼저 끝냄)
# usage: st_start.sh <name> <cores>      reads st/<name>.ids and st/<name>.json (masks), writes st/<name>.tsv
cd "$(dirname "$0")/.."
export OSS=$HOME/ispd27/rootfs/opt/oss-cad-suite
p=$(cat st/$1.pid 2>/dev/null)
if [ -n "$p" ] && grep -qa step_equiv.py /proc/$p/cmdline 2>/dev/null; then
  list=$p; k=$p; while [ -n "$k" ]; do n=""; for q in $k; do n="$n $(cat /proc/$q/task/*/children 2>/dev/null)"; done; k=$(echo $n); list="$list $k"; done; kill $list; sleep 1
fi
rm -f st/$1.tsv; mkdir -p st
setsid nohup nice -n 19 python3 -B tools/step_equiv.py --src base/src --mutants mutants.json --spec st/$1.json --ids st/$1.ids --work st/w_$1 --out st/$1.tsv --cores $2 > st/$1.log 2>&1 < /dev/null &
echo $! > st/$1.pid; sleep 1; echo "started $1 $(cat st/$1.pid) $(date +%T)"

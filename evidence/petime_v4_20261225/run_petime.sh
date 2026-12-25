#!/bin/bash
# 펌웨어 파일마다 petime 을 두 설정으로 한 번씩 따로 돌리고 판정을 표로 모으는 실행기
# usage: run_petime.sh <repository> <output folder> [jobs]   (one file after the other needs hours; jobs run side by side)
set -eu
R=$(cd "$1" && pwd); mkdir -p "$2"; O=$(cd "$2" && pwd); J=${3:-2}; cd "$R"; rm -rf "$O/one"; mkdir -p "$O/one"; export O
one() {
  n=$(echo "$1" | tr / _); a=0; b=0
  timeout 900 python3 -B tools/petime.py "$1" > "$O/one/$n.a" 2>&1 || a=$?
  timeout 900 python3 -B tools/petime.py --data-default 0 "$1" > "$O/one/$n.b" 2>&1 || b=$?
  echo "$a $b $1" >> "$O/one/rc.txt"
}
export -f one; ls firmware/*.pe firmware/gen/*.pe | xargs -P "$J" -I{} bash -c 'one {}'
python3 "$(dirname "$0")/count_petime.py" "$O/one" "$O"

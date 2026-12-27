#!/bin/bash
# 글이 끝난 뒤 시험 작성, 프로그램 작성, 판정을 에이전트 명령 하나로 이어서 돌리는 스크립트
# usage: docs/your_protocol/all.sh NAME 'COMMAND OF YOUR AGENT'   (from any folder; README.md says more)
here=$(dirname "$0"); name=$1; agent=$2
[ $# = 2 ] || { echo "usage: $0 NAME 'COMMAND OF YOUR AGENT'   (it gets its task on the standard input, in the folder where it has to write)" >&2; exit 2; }
folder=${YOUR_PROTOCOL_DIR:-$HOME/your_protocol}/$name
stop() { echo "STOP: $*. What is done stays: go on with the single steps of README.md" >&2; exit 2; }
for who in tests program; do
    "$here/task.sh" $who "$name" || stop "task.sh $who says above what is not as it must be"
    echo "$(date '+%F %T') your agent writes the $who in $folder/$who"
    (cd "$folder/$who" && bash -c "$agent" < TASK.md) || stop "your agent ended with exit code $? while it wrote the $who"
done
echo "$(date '+%F %T') your agent is done"
"$here/check.sh" "$name"

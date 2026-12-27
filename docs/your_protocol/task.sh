#!/bin/bash
# 시험이나 프로그램을 쓸 사람(에이전트)의 폴더와 지시문을 만드는 스크립트
# usage: docs/your_protocol/task.sh tests NAME [again] | task.sh program NAME   (from any folder; README.md says more)
command -v python3 > /dev/null || { echo "STOP: python3 is missing. On Ubuntu: sudo apt-get install python3 python3-venv" >&2; exit 2; }
export CALLED_AS=$(dirname "$0")
exec python3 -B "$CALLED_AS/kit/engine.py" task "$@"

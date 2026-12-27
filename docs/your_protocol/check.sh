#!/bin/bash
# 지어낸 프로토콜의 시험을 제출 회로에서 돌려 PASS / FAIL 을 내는 스크립트
# usage: docs/your_protocol/check.sh NAME   (from any folder; README.md says more)
command -v python3 > /dev/null || { echo "STOP: python3 is missing. On Ubuntu: sudo apt-get install python3 python3-venv" >&2; exit 2; }
export CALLED_AS=$(dirname "$0")
exec python3 -B "$CALLED_AS/kit/engine.py" check "$@"

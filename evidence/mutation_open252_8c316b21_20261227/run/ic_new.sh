#!/bin/bash
# 새 시험과 변이의 짝을 원격 PC 에서 Icarus 로 하나씩 돌리는 스크립트 (원본을 먼저 한 번)
# usage: ic_new.sh <name> <core> "<module.test> <mutant> <mutant> .." ["<module.test> .."]     writes icn/<name>.jsonl; env VENV: the bin folder of cocotb
cd "$(dirname "$0")/.."; export VENV=${VENV:-$HOME/jane_sim/venv/bin} PATH=$HOME/jane_sim/bin:$PATH PYTHONDONTWRITEBYTECODE=1
export LD_LIBRARY_PATH=$(dirname $VENV)/lib/python3.10/site-packages/cocotb/libs PYTHONPATH=$PWD/tests_new
n=$1; c=$2; shift 2; mkdir -p icn; : > icn/$n.jsonl
for x in "$@"; do set -- $x; t=$1; shift; python3 -B run/ic_one.py . icn/w_$n $c $t orig "$@" >> icn/$n.jsonl 2>&1; done
echo "end $(date +%T)" >> icn/$n.jsonl

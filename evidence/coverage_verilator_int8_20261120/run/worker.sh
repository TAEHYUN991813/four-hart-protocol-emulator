#!/bin/bash
# Verilator 5 로 cocotb 모듈을 하나씩 돌려 모듈별 coverage.dat 와 결과 줄을 남기는 작업자 (queue.tsv 를 flock 으로 나눠 가짐)
export PATH=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/static_k/.venv3p/bin:/mnt/ext/60_CONTEST_WORK/61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite/bin:$PATH VERILATOR_ROOT=/mnt/ext/60_CONTEST_WORK/61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite/share/verilator
w=$1; cd /tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/simv/cov/w$w/test
while :; do
  line=$(flock /tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/simv/cov/queue.lock bash -c 'l=$(head -1 /tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/simv/cov/queue.tsv); [ -n "$l" ] && sed -i 1d /tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/simv/cov/queue.tsv; echo "$l"')
  [ -z "$line" ] && break
  run=${line%%$'\t'*}; cmd=${line#*$'\t'}
  t0=$SECONDS; rm -f coverage.dat results.xml
  timeout 5400 nice -n 10 $cmd SIM=verilator FST= EXTRA_ARGS="--coverage-line --coverage-toggle --timing -Wno-fatal -Wno-lint -Wno-style" > /tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/simv/cov/out/$run.log 2>&1; rc=$?
  [ -f coverage.dat ] && mv coverage.dat /tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/simv/cov/out/$run.dat
  echo -e "$run\trc=$rc\t$((SECONDS - t0)) s\t$(grep -E 'TESTS=' /tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/simv/cov/out/$run.log | tail -1 | sed 's/  */ /g')" >> /tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/simv/cov/results.tsv
done

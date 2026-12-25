#!/bin/bash
# 작업자 6개로 큐를 모두 돌리는 커버리지 측정 실행기
for w in 1 2 3 4 5 6; do bash /tmp/claude-1000/-home-th/7d1422a9-06ba-44f1-bb3f-5c2a4700d902/scratchpad/simv/cov/worker.sh $w & done; wait; echo "all done $(date +%T)"

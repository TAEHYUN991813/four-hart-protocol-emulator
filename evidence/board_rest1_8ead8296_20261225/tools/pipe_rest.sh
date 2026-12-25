#!/bin/bash
# [board_rest_v4 사본, sub2 12-25: 트리 tree_e2efae78, 코어 8 nice 19 기본] 재생 행 하나의 벡터를 만드는 스크립트(pipe_v4.sh 를 linux-mini 에서도 돌게 바꾼 판, 순서와 도구는 같음)(add9v/w/tools/pipe.sh 와 같은 순서): VCD -> 재생표 -> 3 클럭 밀기 -> 보드 표 -> 창 계획 -> 기대값 -> 음성 대조 -> RTL 재생 확인 -> 캡처 모의와 판정 예행
# usage: [TREE=tree_a637e2c4] [PFX=v4] [ALLPROTO=dir] [PIPE_P='nice -n 10 taskset -c 8-23 python3'] pipe_row.sh <row>
set -euo pipefail
R=$1; B=$(cd "$(dirname "$0")/.." && pwd); cd $B; V=$B/sim/$R/test/tb.vcd; T=$B/${TREE:-tree_e2efae78}; export PFX=${PFX:-rest}; X=tools
A=${ALLPROTO:-<work>/GATE/allproto_board_20261216}
[ -f $V ] || gunzip -k $V.gz
export PYTHONDONTWRITEBYTECODE=1; P="${PIPE_P:-nice -n 19 taskset -c 8 python3}"
$P $X/vcd2play_v2.py $V $R orig/$R.json | tail -1
$P $X/own_replay_expect_e.py $V $R rexp/$R.json | tail -1
$P $X/make_negs_rest.py $R orig/$R.json rexp/$R.json rexp/${R}_neg.json orig/${R}__in.json
$P $X/decode_v4.py $R orig/$R.json rexp/$R.json | tee log/$R.values_sim.txt | tail -30
for k in $R ${R}__in; do
  $P $X/shift_play.py orig/$k.json play/$k.json | tail -1
  $P $X/play2board.py play/$k.json boardtab/$k.tsv | tail -1
  $P $X/plan_playt.py $V play/$k.json plan/$k.json --depth 65536 | tail -1
  $P - $k <<'E'
import json, os, sys
f = "plan/%s.json" % sys.argv[1]; d = json.load(open(f)); d["play_json"] = "%s/play/%s.json" % (os.environ["PFX"], sys.argv[1]); d["vcd"] = os.path.relpath(d["vcd"]); json.dump(d, open(f, "w"))
E
  $P $X/replay_check_board_t.py play/$k.json $V $T rwork rcheck/${k}_t.json 2>&1 | grep "^REPLAY" | cut -c1-260
  $P $X/mock_capture.py play/$k.json plan/$k.json $T rwork rwork/$k | tail -1
  w=$(python3 -c "import json; print(' '.join('rwork/$k' + '_w%d.csv' % x['i'] for x in json.load(open('plan/$k.json'))['windows']))")
  $P $A/add9g/stitch_csv_r3.py plan/$k.json play/$k.json rwork/$k.csv $w | tail -1
  t0=$($P $A/replay/replay_ila.py t0 rwork/$k.csv boardtab/$k.tsv | tail -1); echo "$k $t0"; t0=$(echo $t0 | awk '{print $2}')
  J="$P $A/add14b/own_replay_judge_d.py"
  $J $R rwork/$k.csv rexp/$R.json --t0-ts $t0 --watch ffff --run $k --pre-start 1 > log/$k.mock_judge.txt; cut -c1-200 log/$k.mock_judge.txt
  if [ $k = $R ]; then $J $R rwork/$k.csv rexp/${R}_neg.json --t0-ts $t0 --watch ffff --run ${k}_neg --pre-start 1 > log/$k.mock_neg.txt; cut -c1-200 log/$k.mock_neg.txt
    $P $X/decode_v4.py $R orig/$R.json rwork/$k.csv > log/$k.values_mock.txt; diff -q log/$k.values_mock.txt log/$k.values_sim.txt && echo "VALUES_SAME $k"
  else $P $X/decode_v4.py $R orig/$k.json rwork/$k.csv > log/$k.values_mock.txt
    python3 -c "
import json
i=next(json.loads(l[9:]) for l in open('log/$k.mock_judge.txt') if l.startswith('OWN_INFO'))
open('rexp/$k.predict','w').write('FAIL %d\n' % i['first_mismatch'][0][0]); print('PREDICT $k first mismatch', i['first_mismatch'][0], 'count', i['mismatch'])"
  fi
  rm -f rwork/$k.csv rwork/${k}_w*.csv
done
rm -f $V.tmp; echo "PIPE_DONE $R $(date +%T)"

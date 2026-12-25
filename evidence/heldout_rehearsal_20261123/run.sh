#!/bin/bash
# 추첨 리허설을 저장소 루트에서 다시 실행해 run.txt 와 같은 출력을 내는 스크립트(봉인 v2 는 읽기만, 네트워크 없음)
set -u
E=evidence/heldout_rehearsal_20261123
R=$(python3 -c "import json;print(json.load(open('$E/drand/round_6662846_api.drand.sh.json'))['randomness'])")
S=$(python3 -c "import json;print(json.load(open('$E/drand/round_6662846_api.drand.sh.json'))['signature'])")
CH=8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce
T=$(mktemp -d)
echo "== round arithmetic"; python3 tools/heldout.py round --draw-utc 2026-11-22T03:00:00Z --genesis 1595431050 --period 30
python3 tools/heldout.py round --draw-utc 2026-12-06T03:00:00Z --genesis 1595431050 --period 30
echo "== randomness = sha256(signature) on all three endpoints"
for f in $E/drand/round_6662846_*.json; do python3 -c "import json,hashlib,sys;d=json.load(open(sys.argv[1]));print(sys.argv[1].split('/')[-1], d['round'], hashlib.sha256(bytes.fromhex(d['signature'])).hexdigest()==d['randomness'], d['randomness'][:16])" $f; done
echo "== rehearsal commitment (same list and tool, past round)"
python3 tools/heldout.py commit heldout/candidates.tsv --k 8 --draw-utc 2026-11-22T03:00:00Z --chain-hash $CH --genesis 1595431050 --period 30 -o $T/c.json | sed "s#$T/##"
cmp $T/c.json $E/rehearsal_commitment.json && echo "same as rehearsal_commitment.json"
echo "== draw twice"
python3 tools/heldout.py draw $E/rehearsal_commitment.json --randomness $R --signature $S -o $T/a.json | sed "s#$T/##"
python3 tools/heldout.py draw $E/rehearsal_commitment.json --randomness $R --signature $S -o $T/b.json | sed "s#$T/##"
cmp $T/a.json $T/b.json && cmp $T/a.json $E/rehearsal_record_a.json && echo "both records identical to rehearsal_record_a.json"
echo "== independent implementation"; python3 -I $E/indep_draw.py heldout/candidates.tsv 6662846 $R 8
echo "== controls of the draw"
python3 tools/heldout.py draw $E/rehearsal_commitment.json --randomness ${R:0:63}0 | tail -1
python3 tools/heldout.py draw $E/rehearsal_commitment.json --randomness $R --round 6662847 | tail -1
echo "== verify (without --git: the result-commit control needs the scratch commit, see README)"
for f in $E/rehearsal_record_a.json $E/rehearsal_record_filled.json $E/controls/ctl_late_tag.json $E/controls/ctl_swapped_picks.json $E/controls/ctl_pass_no_commit.json; do echo "-- ${f#$E/}"; python3 tools/heldout.py verify $f | grep -v NOTE; done
rm -rf "${T:?}"

#!/bin/bash
# 겹침 단위 하나를 한 PC 의 같은 자리에서 pool 과 같은 명령으로 다시 돌리고, 작업 폴더와 로그를 지우지 않고 남기는 확인 도구(덧붙임 6)
# usage: dup_check.sh <host> <core> <seat dir> <case> <label> [env command]     줄: DUPCHECK <label> <host>:<core> <verdict> <s> infected <n> sha <..>
set -u
KIT=$(cd "$(dirname "$0")/.." && pwd); H=$1; CORE=$2; SEAT=$3; CASE=$4; L=$5; ENVC=${6:-. /home/th/jane_sim/env.sh; export PYTHONDONTWRITEBYTECODE=1}
GEN=$(python3 -B - "$KIT/add2_tools/weak_pool.py" <<'PY'
import base64, importlib.util, sys
s = importlib.util.spec_from_file_location("wp", sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
print(base64.b64encode(m.GEN.encode()).decode())
PY
)
G=$(python3 -c "import json;print(json.load(open('$KIT/pool_weak/units.json'))['group'])")
ssh -o BatchMode=yes "$H" "taskset -c $CORE bash -s" <<REMOTE
cd $SEAT/w$CORE || exit 3
exec 9> ../w$CORE.lock; flock -w 60 9 || { echo "seat busy"; exit 75; }
$ENVC
ud=chk6_$L; [ -e \$ud ] && { echo "\$ud exists"; exit 4; }; mkdir \$ud; echo '$CASE' > \$ud/cases; cp baseline.json \$ud/
echo '$GEN' | base64 -d > \$ud/gen.py; python3 \$ud/gen.py \$ud < \$ud/cases
nice -n 19 python3 -B tree/tools/mutation/mutrun.py weak --work \$PWD/\$ud --mutants \$PWD/mutants.json --jobs 1 --resume '$G' > \$ud/weak.log 2>&1; echo "rc \$?"
python3 - \$ud '$CASE' '$L' '$H:$CORE' <<'PY'
import hashlib, json, sys
ud, case, lab, seat = sys.argv[1:]
r = [json.loads(l) for l in open(ud + "/records.jsonl") if '"weakcase"' in l]
r = [x for x in r if x.get("case") == case and "verdict" in x][-1]
print("DUPCHECK", lab, seat, r["verdict"], r["time"], "infected", len(r["infected"]), "sha", hashlib.sha256(",".join(sorted(r["infected"])).encode()).hexdigest()[:16], "detail", repr(r.get("detail"))[:120])
PY
ls \$ud; /usr/bin/grep -rlE "cocotbext|3P SKIPPED" \$ud 2>/dev/null | head -n 5
REMOTE

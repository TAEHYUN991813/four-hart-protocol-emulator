#!/bin/bash
# (run_claims_A_v4_4l.sh 사본, claims A ADD6) 여덟 행을 linux-mini 코어 14 하나에 한 줄로, 짧은 행부터 차례로 돌리고 결과를 가져오는 실행기 (sub2)
# usage: run_claims_A_v4_c14.sh <commit>
set -u
G=$(cd "$(dirname "$0")" && pwd); H=linux-mini; W=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_docs_wip_20261223
K=$(git -C $W rev-parse "$1"); P=$(ssh -n -o BatchMode=yes $H 'echo $HOME')/jane_claims_v2/pdk_e73adb40
log() { echo "$(date '+%F %T') $*" >> $G/progress_A.txt; }
git -C $W show $K:docs/claims.md > $G/claims_A_$K.md
python3 - $G/claims_A_$K.md $P $G/cmds_A_c14.tsv <<'PY'
import re,sys
rows={}
for l in open(sys.argv[1]):
    if not l.startswith("| `"): continue
    c=[x.strip() for x in re.split(r"(?<!\\)\|",l)[1:-1]]
    rows[c[0].strip("`")]=c[4][1:-1].replace("\\|","|").replace("<pdk>",sys.argv[2])
ORDER=["shard_su","fw_controls","test_py","shard_mbist","shard_dly","shard_pel","shard_usb_fs","equiv_gl"]   # ADD5 times, shortest first
assert sorted(ORDER)==sorted(["equiv_gl","shard_su","test_py","fw_controls","shard_usb_fs","shard_dly","shard_mbist","shard_pel"])
open(sys.argv[3],"w").write("".join("%s\t%s\n"%(i,rows[i]) for i in ORDER))
PY
R=jane_claims_v4/runA_${K:0:8}_c14
git -C $W archive --format=tar $K | ssh -o BatchMode=yes $H "mkdir -p $R/tree && tar -x -C $R/tree && cd $R/tree && git init -q && git add -A -f && git -c user.name=TAEHYUN9999 -c user.email=TAEHYUN9999@users.noreply.github.com commit -q -m tree && git rev-parse HEAD^{tree}" > $G/treehash_A_${K:0:8}_c14.txt
echo "commit tree $(git -C $W rev-parse $K^{tree}) copy tree $(cat $G/treehash_A_${K:0:8}_c14.txt)" >> $G/treehash_A_${K:0:8}_c14.txt
scp -q $G/qrun_v4_c14.sh $G/cmds_A_c14.tsv $H:$R/
ssh -n -o BatchMode=yes $H "cd $R && (setsid nohup bash qrun_v4_c14.sh cmds_A_c14.tsv tree out > qrun.out 2>&1 < /dev/null &)"
log "CLAIMS_A ADD6 started on linux-mini $R (one line, cpu 14)"
while :; do s=$(ssh -n -o BatchMode=yes -o ConnectTimeout=20 $H "grep -q CLAIMS_V4_DONE $R/out/env.txt 2>/dev/null && echo done || ([ \$(ps -eo args= | grep -c '^bash qrun_v4_c1[4].sh cmds_A_c14') -gt 0 ] && echo wait || echo gone)"); [ "$s" = done ] && break; [ "$s" = gone ] && { sleep 30; s2=$(ssh -n -o BatchMode=yes $H "grep -q CLAIMS_V4_DONE $R/out/env.txt && echo done || echo gone"); [ "$s2" = done ] && break; log "CLAIMS_A ADD6 ERROR (qrun gone)"; break; }; sleep 120; done
mkdir -p $G/outA_${K:0:8}_c14; rsync -a $H:$R/out/ $G/outA_${K:0:8}_c14/out/; cp $G/outA_${K:0:8}_c14/out/runs.tsv $G/outA_${K:0:8}_c14/runs_A.tsv
log "CLAIMS_A ADD6 rows $(wc -l < $G/outA_${K:0:8}_c14/runs_A.tsv)"; cut -f1-3,5 $G/outA_${K:0:8}_c14/runs_A.tsv

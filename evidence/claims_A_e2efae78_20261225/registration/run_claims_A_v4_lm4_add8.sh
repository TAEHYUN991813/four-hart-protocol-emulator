#!/bin/bash
# (run_claims_A_v4_c14.sh 사본, claims A ADD8) 여덟 행을 linux-mini 코어 8, 9, 10, 11 에 한 줄씩 네 줄로 돌리고 결과를 가져오는 실행기 (지휘)
# usage: run_claims_A_v4_lm4.sh <commit>
set -u
G=$(cd "$(dirname "$0")" && pwd); H=linux-mini; W=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_demo_readme_director_20261225
K=$(git -C $W rev-parse "$1"); P=$(ssh -n -o BatchMode=yes $H 'echo $HOME')/jane_claims_v2/pdk_e73adb40; T=${K:0:8}_lm4
log() { echo "$(date '+%F %T') $*" >> $G/progress_A.txt; echo "$(date '+%F %T') $*"; }
git -C $W show $K:docs/claims.md > $G/claims_A_$K.md
python3 - $G/claims_A_$K.md $P $G/cmds_A8_1.tsv $G/cmds_A8_2.tsv $G/cmds_A8_3.tsv $G/cmds_A8_4.tsv <<'PY'
import re,sys
rows={}
for l in open(sys.argv[1]):
    if not l.startswith("| `"): continue
    c=[x.strip() for x in re.split(r"(?<!\\)\|",l)[1:-1]]
    rows[c[0].strip("`")]=c[4][1:-1].replace("\\|","|").replace("<pdk>",sys.argv[2])
L=[["equiv_gl"],["shard_su","shard_usb_fs"],["fw_controls","shard_pel"],["test_py","shard_mbist","shard_dly"]]
assert sorted(sum(L,[]))==sorted(["equiv_gl","shard_su","test_py","fw_controls","shard_usb_fs","shard_dly","shard_mbist","shard_pel"])
for f,ids in zip(sys.argv[3:7],L): open(f,"w").write("".join("%s\t%s\n"%(i,rows[i]) for i in ids))
PY
R=jane_claims_v4/runA_$T; TH=$G/treehash_A_$T.txt
ssh -n -o BatchMode=yes $H "test ! -e $R" || { log "CLAIMS_A ADD8 NOT_STARTED: $R exists on linux-mini"; exit 2; }
git -C $W archive --format=tar $K | ssh -o BatchMode=yes $H "mkdir -p $R/tree && tar -x -C $R/tree && cd $R/tree && git init -q && git add -A -f && git -c user.name=TAEHYUN9999 -c user.email=TAEHYUN9999@users.noreply.github.com commit -q -m tree && git rev-parse HEAD^{tree}" > $TH
echo "commit tree $(git -C $W rev-parse $K^{tree}) copy tree $(cat $TH)" >> $TH
[ "$(git -C $W rev-parse $K^{tree})" = "$(head -1 $TH)" ] || { log "CLAIMS_A ADD8 ERROR: the copy's tree differs"; exit 2; }
scp -q $G/qrun_v4_core.sh $G/cmds_A8_[1-4].tsv $H:$R/
ssh -n -o BatchMode=yes $H "cd $R && for i in 2 3 4; do cp -a tree tree\$i; done && mv tree tree1 && md5sum tree1/gl/*.v && ls \$HOME/jane_claims_v2/abcbin/yosys-abc $P/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib" >> $G/progress_A.txt 2>&1 || { log "CLAIMS_A ADD8 ERROR: tool or liberty missing"; exit 2; }
ssh -n -o BatchMode=yes $H "cd $R && for i in 1 2 3 4; do (setsid nohup bash qrun_v4_core.sh cmds_A8_\$i.tsv tree\$i out\$i \$((7 + i)) > qrun\$i.out 2>&1 < /dev/null &); done"
log "CLAIMS_A ADD8 started on linux-mini $R (four lines, cpu 8 9 10 11)"
st() { ssh -n -o BatchMode=yes -o ConnectTimeout=20 $H "n=0; for i in 1 2 3 4; do grep -q CLAIMS_V4_DONE $R/out\$i/env.txt 2>/dev/null && n=\$((n + 1)); done; echo \$n \$(ps -eo args= | grep -c '^bash qrun_v4_cor[e].sh cmds_A8_')" 2>/dev/null; }
miss=0
while :; do sleep 60; s=$(st); n=${s%% *}; a=${s##* }
  [ -z "$s" ] && { miss=$((miss + 1)); [ $miss -ge 15 ] && { log "CLAIMS_A ADD8 UNREACHABLE for 15 checks"; exit 3; }; continue; }; miss=0
  [ "$n" = 4 ] && break
  [ $((n + a)) -lt 4 ] && { sleep 30; s=$(st); [ $((${s%% *} + ${s##* })) -lt 4 ] && { log "CLAIMS_A ADD8 ERROR: $s (done, alive)"; break; }; }
done
O=$G/outA_$T; mkdir -p $O; for i in 1 2 3 4; do rsync -a $H:$R/out$i/ $O/out$i/; done
cat $O/out[1-4]/runs.tsv > $O/runs_A.tsv; mkdir -p $O/logs; cp $O/out[1-4]/logs/*.log $O/logs/
log "CLAIMS_A ADD8 rows $(wc -l < $O/runs_A.tsv)"; cut -f1-3,5 $O/runs_A.tsv

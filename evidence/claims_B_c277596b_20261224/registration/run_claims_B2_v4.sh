#!/bin/bash
# (run_claims_B_v4.sh 사본: A 행을 뺄지 fp_A_ADD5.txt(claims A ADD5, 042dc351) 와 견줌; 이전: v4 사본; 12-24 04:20:17 고침(파일 mtime): alive 의 패턴을 qrun_B_v4.sh 로, dead 는 30 s 뒤 한 번 더 보고 판정) GO_B 파일에 커밋을 적으면 그 커밋의 docs/claims.md 에서 A 행(지문이 ADD3 와 같을 때)을 뺀 B 행을 linux-mini 의 단일 커밋 사본에서 돌리는 실행기 (sub2, v2 의 run_claims_B2f.sh 사본)
# claims_v2/GO_B 에 최종 커밋 번호가 적히면 그 커밋으로 claims B 묶음을 한 번 더 돌리는 두 번째 실행. 사본은 git add -A -f 로 만들어 .gitignore 에 걸리지만 repo 가 추적하는 파일도 넣음(예행의 evidence 90 errors 원인) (sub3, 12-23)
set -u
G=$(cd "$(dirname "$0")" && pwd); H=linux-mini; W=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_docs_wip_20261223

until [ -s $G/GO_B ]; do sleep 60; done
echo "$(date +%T) GO seen" >> $G/progress_B.txt
K=$(git -C $W rev-parse --verify "$(head -1 $G/GO_B | tr -d '[:space:]')^{commit}") || { echo "CLAIMS_B ERROR (GO is not a commit of docs-wip)" >> $G/progress_B.txt; exit 2; }
echo "$(date +%T) commit $K (from GO)" >> $G/progress_B.txt
python3 $G/claims_fp.py compare $W $G/fp_A_ADD5.txt $K > $G/fp_compare_B_${K:0:8}.txt; FPRC=$?; cat $G/fp_compare_B_${K:0:8}.txt >> $G/progress_B.txt
P=/home/th/jane_claims_v2/pdk_e73adb40   # linux-mini 의 홈은 /home/th; jane_sim/pdk_rc1 에는 liberty 가 없어 e73adb40 의 stdcell typ lib 만 복사해 둠(12-23 11:19)
git -C $W show $K:docs/claims.md > $G/claims_B_$K.md
python3 - $G/claims_B_$K.md $P $FPRC > $G/cmds_B.tsv <<'PY'
import re,sys
A={"equiv_gl","shard_usb_fs","shard_dly","shard_mbist","shard_pel","shard_su","test_py","fw_controls"}
for l in open(sys.argv[1]):
    if not l.startswith("| `"): continue
    c=[x.strip() for x in re.split(r"(?<!\\)\|",l)[1:-1]]
    i=c[0].strip("`")
    if i in A and sys.argv[3]=="0": continue
    print(i+"\t"+c[4][1:-1].replace("\\|","|").replace("<pdk>",sys.argv[2]))
PY
echo "$(date +%T) B list $(wc -l < $G/cmds_B.tsv) commands (fingerprint rc $FPRC)" >> $G/progress_B.txt
R=jane_claims_v4/runB_${K:0:8}
git -C $W archive --format=tar $K | ssh -o BatchMode=yes $H "mkdir -p $R/tree && tar -x -C $R/tree && cd $R/tree && git init -q && git add -A -f && git -c user.name=TAEHYUN9999 -c user.email=TAEHYUN9999@users.noreply.github.com commit -q -m 'v2 claims rerun copy of $K' && git rev-parse HEAD:src" >> $G/progress_B.txt 2>&1 || { echo "CLAIMS_B ERROR (copy)" >> $G/progress_B.txt; exit 2; }
scp -q $G/qrun_B_v4.sh $G/cmds_B.tsv $H:$R/
ssh -n -o BatchMode=yes $H "cd $R && B_CORES=${B_CORES:-8-23} B_NICE=${B_NICE:-5} setsid nohup bash qrun_B_v4.sh cmds_B.tsv tree out > qrun.out 2>&1 < /dev/null &"
echo "$(date +%T) started on $H cores ${B_CORES:-8-23} nice ${B_NICE:-5} $R" >> $G/progress_B.txt
alive() { ssh -n -o BatchMode=yes -o ConnectTimeout=20 $H "grep -q CLAIMS_V2_DONE $R/out/env.txt && echo done || (ps -eo args | grep -q '[q]run_B_v4.sh cmds_B.tsv' && echo run || echo dead)" 2>/dev/null || echo unreach; }
while :; do st=$(alive); [ "$st" = done ] && break; [ "$st" = dead ] && { sleep 30; st=$(alive); }; [ "$st" = done ] && break; [ "$st" = dead ] && { echo "CLAIMS_B ERROR (qrun gone without done line, seen dead twice 30 s apart)" >> $G/progress_B.txt; break; }; sleep 120; done
mkdir -p $G/outB_${K:0:8}; rsync -a $H:$R/out/ $G/outB_${K:0:8}/; scp -q $H:$R/qrun.out $G/outB_${K:0:8}/
echo "$(date +%T) CLAIMS_B $st rows $(wc -l < $G/outB_${K:0:8}/runs.tsv)" >> $G/progress_B.txt; tail -1 $G/progress_B.txt

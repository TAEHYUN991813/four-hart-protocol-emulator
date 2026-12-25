#!/bin/bash
# (run_claims_B3_v4.sh 사본, claims B3 ADD1: 마지막 문서 커밋에서 be162494 뒤로 입력이 바뀐 B 여섯 행만; GO_B3_ADD1·progress_B3_ADD1·outB3A1_ 이름, A 행과 지문 비교 없음)
# (run_claims_B2_v4.sh 사본, claims B3: r5 증거 커밋에서; A 행을 뺄지 fp_A_ADD6.txt(claims A ADD6, e80d7aa8) 와 견줌; GO_B3·progress_B3·outB3_ 이름, 공용 도구는 claims_v4 에서 읽음) GO_B3 파일에 커밋을 적으면 그 커밋의 docs/claims.md 에서 A 행을 뺀 B 행을 linux-mini 의 단일 커밋 사본에서 돌리는 실행기 (r5_prep)
set -u
G=$(cd "$(dirname "$0")" && pwd); S=$(dirname "$G"); H=linux-mini; W=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_docs_wip_20261223

until [ -s $G/GO_B3_ADD1 ]; do sleep 60; done
echo "$(date +%T) GO seen" >> $G/progress_B3_ADD1.txt
K=$(git -C $W rev-parse --verify "$(head -1 $G/GO_B3_ADD1 | tr -d '[:space:]')^{commit}") || { echo "CLAIMS_B ERROR (GO is not a commit of docs-wip)" >> $G/progress_B3_ADD1.txt; exit 2; }
echo "$(date +%T) commit $K (from GO)" >> $G/progress_B3_ADD1.txt
FPRC=0   # ADD1: the A rows are not run (their inputs are compared in the registration, not here)
P=/home/th/jane_claims_v2/pdk_e73adb40   # linux-mini 의 홈은 /home/th; jane_sim/pdk_rc1 에는 liberty 가 없어 e73adb40 의 stdcell typ lib 만 복사해 둠(12-23 11:19)
git -C $W show $K:docs/claims.md > $G/claims_B3A1_$K.md
python3 - $G/claims_B3A1_$K.md $P $FPRC > $G/cmds_B3A1.tsv <<'PY'
import re,sys
A={"equiv_gl","shard_usb_fs","shard_dly","shard_mbist","shard_pel","shard_su","test_py","fw_controls"}
for l in open(sys.argv[1]):
    if not l.startswith("| `"): continue
    c=[x.strip() for x in re.split(r"(?<!\\)\|",l)[1:-1]]
    i=c[0].strip("`")
    if i not in {"evidence","ledger","readme_numbers","doclinks","doc_controls","phmap"}: continue   # ADD1: the six rows
    print(i+"\t"+c[4][1:-1].replace("\\|","|").replace("<pdk>",sys.argv[2]))
PY
echo "$(date +%T) B list $(wc -l < $G/cmds_B3A1.tsv) commands (fingerprint rc $FPRC)" >> $G/progress_B3_ADD1.txt
R=jane_claims_v4/runB3A1_${K:0:8}
git -C $W archive --format=tar $K | ssh -o BatchMode=yes $H "mkdir -p $R/tree && tar -x -C $R/tree && cd $R/tree && git init -q && git add -A -f && git -c user.name=TAEHYUN9999 -c user.email=TAEHYUN9999@users.noreply.github.com commit -q -m 'v4 claims B3 copy of $K' && git rev-parse HEAD:src" >> $G/progress_B3_ADD1.txt 2>&1 || { echo "CLAIMS_B ERROR (copy)" >> $G/progress_B3_ADD1.txt; exit 2; }
scp -q $S/qrun_B_v4.sh $H:$R/ && scp -q $G/cmds_B3A1.tsv $H:$R/cmds_B.tsv
ssh -n -o BatchMode=yes $H "cd $R && B_CORES=${B_CORES:-8-23} B_NICE=${B_NICE:-5} setsid nohup bash qrun_B_v4.sh cmds_B.tsv tree out > qrun.out 2>&1 < /dev/null &"
echo "$(date +%T) started on $H cores ${B_CORES:-8-23} nice ${B_NICE:-5} $R" >> $G/progress_B3_ADD1.txt
alive() { ssh -n -o BatchMode=yes -o ConnectTimeout=20 $H "grep -q CLAIMS_V2_DONE $R/out/env.txt && echo done || (ps -eo args | grep -q '[q]run_B_v4.sh cmds_B.tsv' && echo run || echo dead)" 2>/dev/null || echo unreach; }
while :; do st=$(alive); [ "$st" = done ] && break; [ "$st" = dead ] && { sleep 30; st=$(alive); }; [ "$st" = done ] && break; [ "$st" = dead ] && { echo "CLAIMS_B ERROR (qrun gone without done line, seen dead twice 30 s apart)" >> $G/progress_B3_ADD1.txt; break; }; sleep 120; done
mkdir -p $G/outB3A1_${K:0:8}; rsync -a $H:$R/out/ $G/outB3A1_${K:0:8}/; scp -q $H:$R/qrun.out $G/outB3A1_${K:0:8}/
echo "$(date +%T) CLAIMS_B $st rows $(wc -l < $G/outB3A1_${K:0:8}/runs.tsv)" >> $G/progress_B3_ADD1.txt; tail -1 $G/progress_B3_ADD1.txt

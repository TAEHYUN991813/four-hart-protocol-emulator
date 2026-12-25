#!/bin/bash
# (run_claims_A_v4.sh 사본, 지휘 12-24: 같은 여덟 행을 네 줄로 나눔. 줄 1 equiv_gl, 줄 2 shard_usb_fs·shard_su, 줄 3 shard_dly·test_py, 줄 4 shard_mbist·shard_pel·fw_controls; 줄마다 트리 사본) v4 claims A 묶음(긴 여덟 행)을 고정 커밋의 단일 커밋 사본에서 linux-mini 에 두 줄로 돌리는 순서 스크립트 (sub2, v2 의 run_claims_A.sh 를 바꿈). 시작 조건: lm6 의 변이 여덟이 모두 시작, SDF G1 과 G5 여섯 실행이 끝남, linux-mini 의 vvp 와 등가 증명 합이 14 이하
# usage: run_claims_A_v4.sh <commit>
set -u
G=$(cd "$(dirname "$0")" && pwd); H=linux-mini; W=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_docs_wip_20261223
S=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/sdf_v4
K=$(git -C $W rev-parse "$1"); P=$(ssh -n -o BatchMode=yes $H 'echo $HOME')/jane_claims_v2/pdk_e73adb40
LM="identity tie_uo2 tie_pinoe0_d nand_nor_st4 swap_st4 xor_xnor_capaddr0 swap_capwe swap_shmaddr0"
log() { echo "$(date '+%F %T') $*" >> $G/progress_A.txt; }
ok_mut() { s=$(ssh -n -o BatchMode=yes -o ConnectTimeout=20 $H 'cat ~/jane_formal/eqgl_v4_sub2/mut_summary.txt' 2>/dev/null) || return 1
  for m in $LM; do echo "$s" | grep -q "start $m (" || return 1; done; }
ok_sdf() { for r in fast_G1 typ_G1 slow_G1 fast_G5 typ_G5 slow_G5; do grep -q " ${r}_lm " $S/done.txt || return 1; done; }
room() { n=$(ssh -n -o BatchMode=yes -o ConnectTimeout=20 $H 'echo $(( $(ps -eo comm= | grep -cxE "vvp|z3|bitwuzla|yosys-abc|abc") + $(ps -eo args= | grep -E "^bash (/[^ ]*/)?formal/run_equiv_gl\.sh " | wc -l) ))' 2>/dev/null) || return 1
  [ "${n:-99}" -le 12 ]; }   # four lines: at most 16 after the start
log "A waiting for commit ${K:0:8}: mutants started, G1 and G5 done, two places"
until ok_mut && ok_sdf && room; do sleep 120; done
log "conditions met (vvp + proofs $n)"
git -C $W show $K:docs/claims.md > $G/claims_A_$K.md
python3 - $G/claims_A_$K.md $P $G/cmds_A1.tsv $G/cmds_A2.tsv $G/cmds_A3.tsv $G/cmds_A4.tsv <<'PY'
import re,sys
rows={}
for l in open(sys.argv[1]):
    if not l.startswith("| `"): continue
    c=[x.strip() for x in re.split(r"(?<!\\)\|",l)[1:-1]]
    rows[c[0].strip("`")]=c[4][1:-1].replace("\\|","|").replace("<pdk>",sys.argv[2])
L=[["equiv_gl"],["shard_usb_fs","shard_su"],["shard_dly","test_py"],["shard_mbist","shard_pel","fw_controls"]]
assert sorted(sum(L,[]))==sorted(["equiv_gl","shard_su","test_py","fw_controls","shard_usb_fs","shard_dly","shard_mbist","shard_pel"])
for f,ids in zip(sys.argv[3:7],L):
    open(f,"w").write("".join("%s\t%s\n"%(i,rows[i]) for i in ids))
PY
R=jane_claims_v4/runA_${K:0:8}
git -C $W archive --format=tar $K | ssh -o BatchMode=yes $H "mkdir -p $R/tree && tar -x -C $R/tree && cd $R/tree && git init -q && git add -A -f && git -c user.name=TAEHYUN9999 -c user.email=TAEHYUN9999@users.noreply.github.com commit -q -m 'v4 claims A, a copy of ${K}' && git rev-parse HEAD:src HEAD:gl"  >> $G/progress_A.txt
scp -q $G/qrun_v4.sh $G/cmds_A1.tsv $G/cmds_A2.tsv $G/cmds_A3.tsv $G/cmds_A4.tsv $H:$R/
ssh -n -o BatchMode=yes $H "cd $R && cp -a tree tree2 && cp -a tree tree3 && cp -a tree tree4 && md5sum tree/gl/*.v && ls \$HOME/jane_claims_v2/abcbin/yosys-abc $P/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib" >> $G/progress_A.txt 2>&1 || { log "CLAIMS_A ERROR: tool or liberty missing"; exit 2; }
ssh -n -o BatchMode=yes $H "cd $R && (setsid nohup bash qrun_v4.sh cmds_A1.tsv tree out1 > qrun1.out 2>&1 < /dev/null &) && (setsid nohup bash qrun_v4.sh cmds_A2.tsv tree2 out2 > qrun2.out 2>&1 < /dev/null &) && (setsid nohup bash qrun_v4.sh cmds_A3.tsv tree3 out3 > qrun3.out 2>&1 < /dev/null &) && (setsid nohup bash qrun_v4.sh cmds_A4.tsv tree4 out4 > qrun4.out 2>&1 < /dev/null &)"
log "CLAIMS_A started on linux-mini $R (four lines)"
st() { ssh -n -o BatchMode=yes -o ConnectTimeout=20 $H "for o in out1 out2 out3 out4; do grep -q CLAIMS_V4_DONE $R/\$o/env.txt 2>/dev/null && echo done || echo wait; done | sort | uniq -c | tr '\n' ' '; ps -eo args | grep -c '[q]run_v4.sh cmds_A'" 2>/dev/null; }
while :; do s=$(st); case "$s" in *"4 done"*) break;; esac; case "$s" in *wait*" 0") log "CLAIMS_A ERROR (qrun gone: $s)"; break;; esac; sleep 120; done
mkdir -p $G/outA_${K:0:8}; for o in out1 out2 out3 out4; do rsync -a $H:$R/$o/ $G/outA_${K:0:8}/$o/; done
cat $G/outA_${K:0:8}/out1/runs.tsv $G/outA_${K:0:8}/out2/runs.tsv $G/outA_${K:0:8}/out3/runs.tsv $G/outA_${K:0:8}/out4/runs.tsv > $G/outA_${K:0:8}/runs_A.tsv
log "CLAIMS_A $s rows $(wc -l < $G/outA_${K:0:8}/runs_A.tsv)"; tail -1 $G/progress_A.txt; cut -f1-3,5 $G/outA_${K:0:8}/runs_A.tsv

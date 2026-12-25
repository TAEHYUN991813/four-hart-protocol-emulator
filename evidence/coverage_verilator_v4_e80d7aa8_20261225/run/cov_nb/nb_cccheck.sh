#!/bin/bash
# 노트북 작업 공간 안에서 같은 coverage run 을 ccache 가 빈 상태와 찬 상태로 두 번 재는 확인(결과 .dat 를 pass1, pass2 로 남김)
# 사용: nb_cccheck.sh <커밋> <코어> <run 이름>
A=$1; CORE=$2; R=$3; P=/home/th/jane_covmut_v4_prep; O=$P/cccheck_042dc351
. $P/cc_env.sh; export COV_ONLY="^$R\$" COVMUT_TAR=$P/tree_$A.tar
[ -e $O ] && { echo "STOP: $O 가 이미 있습니다"; exit 2; }
ccache -C > /dev/null; ccache -z > /dev/null
for n in 1 2; do
  bash $P/run_cov_v4.sh $A $CORE 1 $O > $O.pass$n.out 2>&1; echo "pass$n rc $? $(grep "^$R" $O/results.tsv | cut -f1-3 | tr '\t' ' ')"
  mkdir -p $O/pass; mv $O/out/$R.dat $O/pass/$R.pass$n.dat; ccache -s | grep -E "Hits|Misses|Uncacheable" | head -3 | tr '\n' ';'; echo; : > $O/results.tsv
done

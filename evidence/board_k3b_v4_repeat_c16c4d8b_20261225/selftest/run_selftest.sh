#!/bin/bash
# 반복 시험 도구의 자가 시험: 가짜 G474 로 정상, 결함 넷, 무응답, 전류 한도, STOP, 하한 미달, 끊긴 원문을 돌려 봄(보드를 쓰지 않음)
# 사용: run_selftest.sh <임시 폴더>
Q=$(cd "$(dirname "$0")/.." && pwd); T=${1:?임시 폴더}; cd "$Q/selftest"
one() { local nm=$1 sec=$2; shift 2; mkdir -p $T/$nm; rm -f $T/$nm/pty; python3 fake_g474.py $T/$nm/pty "$@" & local fp=$!; while [ ! -s $T/$nm/pty ]; do sleep 0.05; done
  python3 $Q/rep_loop.py $(cat $T/$nm/pty) $T/$nm $sec $T/$nm/cur.tsv > $T/$nm/loop.out; local rc=$?; echo "$(tail -1 $T/$nm/loop.out) rc $rc"; kill $fp; wait $fp 2>/dev/null; }
jd() { python3 $Q/judge_rep.py "$@"; echo "  -> rc $?"; }
echo "== 1 정상 두 구간"; one a/seg01 3; one a/seg02 3; jd --need 10 $T/a/seg*/vcp.txt.gz
echo "== 2 둘째 구간에 결함 넷"; one b/seg01 3; one b/seg02 3 3=lo 6=diff 10=round 14=drop; jd --need 10 $T/b/seg*/vcp.txt.gz
echo "== 3 답 없음 다섯 번 이어짐"; REP_T=0.3 one c/seg01 30 4=mute 5=mute 6=mute 7=mute 8=mute; jd --need 1 $T/c/seg*/vcp.txt.gz | tail -2
echo "== 4 3.3 V 전류 한도"; mkdir -p $T/d/seg01; printf 'a\tb\tc\t1300\na\tb\tc\t1310\n' > $T/d/seg01/cur.tsv; one d/seg01 5
echo "== 5 STOP 파일"; mkdir -p $T/e; touch $T/e/STOP; one e/seg01 5
echo "== 6 하한 미달"; jd --need 100000 $T/a/seg*/vcp.txt.gz | tail -2
echo "== 7 끊긴 원문"; mkdir -p $T/f; head -c 20000 $T/a/seg01/vcp.txt.gz > $T/f/vcp.txt.gz; jd --need 10 $T/a/seg02/vcp.txt.gz $T/f/vcp.txt.gz | tail -5

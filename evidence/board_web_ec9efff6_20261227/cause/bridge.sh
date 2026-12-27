#!/bin/bash
# 등록된 다리와 고친 다리를 모사한 칩에 붙이고, 명령이 끝난 뒤에 오는 마지막 패킷의 답이 pcap 에 남는지 견주는 스크립트
# usage: bridge.sh <kit with the bridge to try> <registered kit> <folder of the failed row> <folder of the development helpers> <SETTLE>
S=$1; K=$2; F=$3; DEV=$4; export SETTLE=$5; N=cause; RUN=<tmp>/web/run_$N; T="taskset -c 22 nice -n 19"; cd $DEV; mkdir -p $RUN; rm -f $RUN/READY $RUN/STOP; rm -rf $RUN/out; mkdir $RUN/out
( ulimit -v 6000000; exec $T python3 -B serve.py 3000000 w3.pe $N ) > $RUN/serve.txt 2>&1 & SP=$!
for i in $(seq 600); do [ -f $RUN/READY ] && break; kill -0 $SP || exit 1; sleep 0.1; done
$T unshare -Urn bash $S/pc/ns.sh $RUN/tty 3000000 $RUN/out - - python3 -B $K/second/cause/late_packet.py $K $F
sleep 3; touch $RUN/STOP; wait $SP; grep SLIP_TUN $RUN/out/slip_tun.txt; grep "SERVE end" $RUN/serve.txt
python3 -B -c "
import sys; sys.path.insert(0, '$K'); import judge_web as j
for t, to, p in j.read_pcap(open('$RUN/out/line.pcap', 'rb').read()): print('  pcap', '->' if to else '<-', '%.3f' % (t % 100), p.hex())"

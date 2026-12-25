#!/bin/bash
# ps_hosts 연결 시뮬레이션을 01_DESIGN_REPO 의 지정 커밋(TREE_REV, src 8c316b21) 트리를 git archive 로 펼친 사본과 tb_ps.v 로 linux-mini 의 CORE(기본 12) 하나에서 돌리고 결과를 가져오는 스크립트(코어 12 가 비었을 때만 시작)
# usage: run_sim_remote.sh [test modules, default test_ps_spi,test_ps_smoke] [filter]
set -u
S=$(cd "$(dirname "$0")" && pwd); P=$(dirname $S)
TREE_REV=${TREE_REV:-d5b7c23a}; REPO=<work>/01_DESIGN_REPO
W=$S/tree_$TREE_REV; rm -rf $W; mkdir -p $W; git -C $REPO archive $TREE_REV src macro tools firmware test fpga/zcu104_demo/pel_auto fpga/zcu104_demo/pel_sweep | tar -x -C $W || exit 4
H=<account>@<address>; MODS=${1:-test_ps_spi,test_ps_smoke}; FILT=${2:-}; CORE=${CORE:-12}
RD=jane_sim/ps_hosts_sub2/$(date +%H%M%S)c$CORE; L=$S/stage_tip_c$CORE; rm -rf $L; mkdir -p $L/test
[ "$(git -C $REPO rev-parse $TREE_REV^{tree}:src | cut -c1-8)" = 8c316b21 ] || { echo "SIM_STOP src is not 8c316b21"; exit 2; }
cp $W/test/*.py $W/test/Makefile $W/test/tb.v $L/test/
python3 $S/make_tb_ps.py $W/test/tb.v $L/test/tb_ps.v
cp $P/zcu104_demo_ps/rtl/ps_emio_glue.v $S/test_ps_*.py $L/test/; cp $W/firmware/eeprom24.pe $W/firmware/can_gen.pe $L/test/
cp $W/fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe $W/fpga/zcu104_demo/pel_sweep/spi_device_pel_g474.pe $L/test/
echo "TREE_REV $TREE_REV" > $S/stage_sha256_tip.txt; sha256sum $L/test/*.pe $L/test/ps_emio_glue.v $L/test/tb_ps.v $S/test_ps_*.py >> $S/stage_sha256_tip.txt
# core 12 must be free: no process placed on it using more than 20 % CPU
for i in $(seq 1 90); do
  busy=$(ssh -n -o BatchMode=yes -o ConnectTimeout=20 $H "ps -eo psr,pcpu,pid,comm | awk '\$1==$CORE && \$2>20' | wc -l" 2>/dev/null || echo 9)
  [ "$busy" = 0 ] && break; echo "$(date +%T) core $CORE busy ($busy), waiting"; sleep 60
done
[ "$busy" = 0 ] || { echo "SIM_STOP core $CORE still busy after 90 min"; exit 3; }
ssh -n -o BatchMode=yes $H "mkdir -p $RD" || exit 4
for x in src macro tools firmware; do rsync -a "$W/$x/" "$H:$RD/$x/" || exit 4; done
rsync -a "$L/" "$H:$RD/" || exit 4
ssh -n -o BatchMode=yes $H "cd $RD/test && { setsid nohup bash -c 'export PATH=<home>/jane_sim/iverilog13/bin:<home>/jane_sim/venv/bin:\$PATH; ulimit -t 20000; taskset -c $CORE nice -n 10 make -B TB_TOP=tb_ps NODUMP=1 SIM_BUILD=sim_build/ps COCOTB_TEST_MODULES=$MODS ${FILT:+COCOTB_TEST_FILTER=$FILT} COCOTB_RESULTS_FILE=<home>/$RD/results.xml > ../run.log 2>&1; echo \$? > ../REMOTE_DONE' > /dev/null 2>&1 < /dev/null & echo \$! > ../REMOTE_PID; }" || exit 4
sleep 5; pid=$(ssh -n -o BatchMode=yes $H "cat $RD/REMOTE_PID"); echo "SIM started on linux-mini core $CORE pid=$pid dir=~/$RD at $(date +%T)"
while :; do
  sleep 60
  st=$(ssh -n -o BatchMode=yes -o ConnectTimeout=20 $H "if [ -f $RD/REMOTE_DONE ]; then echo DONE; elif kill -0 $pid 2>/dev/null; then echo RUN; else echo DEAD; fi" 2>/dev/null) || continue
  [ "$st" = RUN ] && continue
  break
done
R_ID=$(basename $RD); rsync -a "$H:$RD/run.log" "$S/run_$R_ID.log" 2>/dev/null; rsync -a "$H:$RD/results.xml" "$S/results_$R_ID.xml" 2>/dev/null
grep -E "PS (AUTO2 [a-z0-9]+ BR|SWEEP|AGREE|PRESET0|I2C|CAN)|PEL_R|TESTS=|FAIL |Error|assert|passed|failed" $S/run_$R_ID.log | grep -v "AUTO2 VCP" | cut -c1-220 > $S/sim_summary_$R_ID.txt
grep "PS AUTO2 VCP" $S/run_$R_ID.log | sed 's/.*PS AUTO2 VCP [a-z0-9]* //' > $S/vcp_sim_$R_ID.txt
echo "SIM_END $st $(grep -o 'TESTS=[0-9]* PASS=[0-9]* FAIL=[0-9]* SKIP=[0-9]*' $S/run_$R_ID.log | tail -1) $R_ID"

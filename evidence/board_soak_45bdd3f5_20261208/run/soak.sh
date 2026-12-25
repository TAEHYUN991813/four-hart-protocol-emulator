#!/bin/bash
# 6.2 최종 비트(안 A 45bdd3f5) 8 시간 soak: MBIST+bringup, F446 V2(아침 기록과 바이트 일치), ETH_TX(ILA_ETH AGREES 6)를 한 주기로 반복하고 ping 과 AMS 온도를 기록하며 첫 실패에서 멈추는 실행기
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; D=$R/BOARD_STAGE_PIPELINE/soak_6_2_45bdd3f5_20261208; cd $D
F=$R/BOARD_STAGE_PIPELINE/rerun_6_1_planA_45bdd3f5_20261208; E=$R/40_BOARD_EVIDENCE_20261119; S=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208
BIT=$R/02_FPGA_BUILD/zcu104_demo_planA_c19a351a_map1c_f446_b1pb_s1m9u_20261208; export BIT_DIR=$BIT
source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
exec 7>/tmp/jane_zcu104_soak.lock; flock -n 7 || { echo "SOAK_LOCK_BUSY"; exit 9; }
START=$(date +%s); END=$((START + 8*3600))
echo "sub2 6.2 soak 45bdd3f5 pid $$ start $(date -d @$START '+%F %T') end_by $(date -d @$END '+%F %T') ($D)" > /tmp/jane_zcu104.owner
rm -f link.stop temp.stop; bash linkwatch.sh link.txt link.stop & LW=$!
TEMP=$(sed -n "5s/^TEMP='//; 5s/'\$//p" $R/ZCU_GUARD_20261127/fan_verify.sh)
( while [ ! -e link.stop ]; do l=$(timeout 20 ssh -o BatchMode=yes xilinx@<private address> "$TEMP" 2>&1 | tail -1); echo "$(date +%T) $l" >> temp.txt
    ps=$(echo "$l" | grep -oE 'ps [0-9.]+' | cut -d' ' -f2); pl=$(echo "$l" | grep -oE 'pl [0-9.]+' | cut -d' ' -f2)
    python3 -c "import sys; sys.exit(0 if max(float('${ps:-0}'), float('${pl:-0}')) >= 90 else 1)" && { echo "$(date +%T) OVERTEMP ps $ps pl $pl" | tee -a temp.txt; touch temp.stop; }
    timeout 120 tail -f /dev/null; done ) & TW=$!
fin() { cd $D; touch link.stop; wait $LW; kill $TW 2>/dev/null; rm -f /tmp/jane_zcu104.owner; echo "$(date +%T) SOAK_END $1 cycles_done $((c-1)) elapsed_min $(( ($(date +%s)-START)/60 ))" | tee -a steps.log; exit $2; }
chk() { grep -q LOST $D/link.txt && fin "FAIL LINK_LOST after $1" 2; [ -e $D/temp.stop ] && fin "STOP OVERTEMP after $1" 6; }
step() { echo "$(date +%T) c$c $1 START" >> $D/steps.log; bash $2 > $3 2>&1; rc=$?; echo "$(date +%T) c$c $1 END rc $rc" >> $D/steps.log; chk "c$c $1"; return $rc; }
mkdir -p out; c=1
step ACCEPT "$F/accept_bit.sh $BIT" out/accept.out || fin "FAIL ACCEPT" 1
while [ $(date +%s) -lt $END ]; do
  cd $F
  step MBIST "run_mbist.sh $BIT" $D/out/c${c}_mbist.out; rc=$?
  grep -q "mbist rc 0: RESULT mbist PASS" $D/out/c${c}_mbist.out && grep -qE "bringup rc 0: .*PASS" $D/out/c${c}_mbist.out && [ $rc = 0 ] || { cd $D; fin "FAIL c$c MBIST rc $rc" 3; }
  grep -q "PIN_GATE_AFTER changed" $D/out/c${c}_mbist.out && { cd $D; fin "FAIL c$c MBIST pin gate after" 4; }
  step F446_V2 f446/run_f446_v2_57bd080c_hp.sh $D/out/c${c}_f446v2.out
  P=$(ls -td $E/regress_45bdd3f5_f446_jtag_swd_v2_* | head -1); M=$E/regress_60158602_f446_jtag_swd_v2_20261208_0536
  cmp -s $P/03_logs/f446.jsonl $M/03_logs/f446.jsonl && cmp -s $P/03_logs/judge.txt $M/03_logs/judge.txt || { cd $D; fin "FAIL c$c F446_V2 differs ($P)" 5; }
  echo "SAME c$c F446_V2 $(basename $P)" >> $D/steps.log
  step ETH_TX "eth/run_eth_ila_57bd080c_hp.sh $BIT" $D/out/c${c}_ethtx.out || { cd $D; fin "FAIL c$c ETH_TX rc" 5; }
  a=$(grep -c 'ILA_ETH AGREES' $D/out/c${c}_ethtx.out)
  [ "$a" = 6 ] && ! grep -qE "ILA_ETH DIFFERS|STOP" $D/out/c${c}_ethtx.out || { cd $D; fin "FAIL c$c ETH_TX agrees $a" 5; }
  echo "SAME c$c ETH_TX ILA_ETH AGREES 6" >> $D/steps.log
  cd $D; echo "$(date +%T) CYCLE_OK $c" >> steps.log; c=$((c+1))
done
fin "PASS 8h" 0

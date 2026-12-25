#!/bin/bash
# 6.1 안 A 재측정 앞 단계: 수용, MBIST 3 회, F446 V2/JTAGDP/SWDSH, ETH_TX 를 차례로 돌리고 아침(60158602) 결과와 다르면 그 항목에서 멈추는 순서 실행기
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; F=$R/BOARD_STAGE_PIPELINE/rerun_6_1_planA_45bdd3f5_20261208; cd $F
E=$R/40_BOARD_EVIDENCE_20261119; S=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208
BIT=$R/02_FPGA_BUILD/zcu104_demo_planA_c19a351a_map1c_f446_b1pb_s1m9u_20261208; export BIT_DIR=$BIT
source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
rm -f link.stop; bash linkwatch.sh link.txt link.stop & LW=$!
fin() { touch link.stop; wait $LW; echo "$(date +%T) SEQ_A_END $1" | tee -a steps.log; exit $2; }
step() { echo "$(date +%T) $1 START" >> steps.log; bash $2 > $3 2>&1; rc=$?; echo "$(date +%T) $1 END rc $rc" >> steps.log; grep -q LOST link.txt && fin "LINK_LOST in $1" 2; return $rc; }
same() { cmp -s "$1" "$2" && echo "SAME $(basename $(dirname $(dirname $1)))/$(basename $1)" >> steps.log || fin "DIFFERS $3: $1 vs $2" 5; }
step ACCEPT "accept_bit.sh $BIT" accept.out || fin "ACCEPT_FAIL" 1
[ -f $BIT/BIT_ACCEPTED_45bdd3f5 ] || fin "ACCEPT no BIT_ACCEPTED_45bdd3f5" 1
for i in 1 2 3; do
  step MBIST_$i "run_mbist.sh $BIT" mbist_$i.out; rc=$?
  grep -q "mbist rc 0: RESULT mbist PASS" mbist_$i.out && grep -qE "bringup rc 0: .*PASS" mbist_$i.out && [ $rc = 0 ] || fin "MBIST_$i FAIL rc $rc" 3
  grep -q "PIN_GATE_AFTER changed" mbist_$i.out && fin "PIN_GATE_AFTER changed mbist $i" 4
done
step F446_V2 f446/run_f446_v2_57bd080c_hp.sh f446/v2.out
D=$(ls -td $E/regress_45bdd3f5_f446_jtag_swd_v2_* | head -1); M=$E/regress_60158602_f446_jtag_swd_v2_20261208_0536
same $D/03_logs/f446.jsonl $M/03_logs/f446.jsonl F446_V2; same $D/03_logs/judge.txt $M/03_logs/judge.txt F446_V2
step F446_JTAGDP f446/run_f446_jtagdp_57bd080c_hp.sh f446/jtagdp.out
D=$(ls -td $E/regress_45bdd3f5_f446_jtagdp_* | head -1); same $D/03_logs/f446.jsonl $E/regress_60158602_f446_jtagdp_20261208_0540/03_logs/f446.jsonl F446_JTAGDP
grep -q "JTAGDP_JUDGE INCOMPLETE (48 checks, 3 expectations missing)" f446/jtagdp.out || fin "DIFFERS F446_JTAGDP judge line" 5
step F446_SWDSH f446/run_f446_swdsh_57bd080c_hp.sh f446/swdsh.out
grep -q STOP f446/swdsh.out && fin "DIFFERS F446_SWDSH STOP" 5
k() { grep -E "^swd_host_gen|-> correct$|-> wrong" $1 | sed 's/^[^ ]*\.csv/CSV/'; }
diff <(k $S/f446/swdsh_hp.out) <(k f446/swdsh.out) > f446/swdsh_vs_morning.diff && echo "SAME SWDSH summary lines" >> steps.log || fin "DIFFERS F446_SWDSH summary (f446/swdsh_vs_morning.diff)" 5
step ETH_TX "eth/run_eth_ila_57bd080c_hp.sh $BIT" eth/ethtx.out || fin "ETH_TX rc $?" 6
a=$(grep -c 'ILA_ETH AGREES' eth/ethtx.out); b=$(grep -c 'ILA_ETH AGREES' $S/eth/ethtx_hp3.out)
[ "$a" = "$b" ] && ! grep -qE "ILA_ETH DIFFERS|STOP" eth/ethtx.out || fin "DIFFERS ETH_TX agrees $a (morning $b)" 5
echo "SAME ETH_TX ILA_ETH AGREES $a" >> steps.log
grep -q LOST link.txt && fin LINK_LOST 2
fin ALL_SAME 0

#!/bin/bash
# F446 V2 를 45bdd3f5 20 회, 57bd080c 10 회 반복해 아침 기준과 바이트 비교로 SWD 간헐 실패 발생률을 재는 실행기(PREREG bb772257)
R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; D=$R/BOARD_STAGE_PIPELINE/f446rep_45bdd3f5_57bd080c_20261208; cd $D
F=$R/BOARD_STAGE_PIPELINE/rerun_6_1_planA_45bdd3f5_20261208; E=$R/40_BOARD_EVIDENCE_20261119
M=$E/regress_60158602_f446_jtag_swd_v2_20261208_0536
BA=$R/02_FPGA_BUILD/zcu104_demo_planA_c19a351a_map1c_f446_b1pb_s1m9u_20261208
BB=$R/02_FPGA_BUILD/zcu104_demo_57bd080c_map1c_f446_b1pb_s1m9u_20261207
source $R/BOARD_STAGE_PIPELINE/bench_state.env; export PIN_GATE_KEY PIN_GATE_MASK
exec 7>/tmp/jane_zcu104_soak.lock; flock -n 7 || { echo "LOCK_BUSY"; exit 9; }
echo "sub2 F446 rep 20+10 pid $$ start $(date '+%F %T') end_by ~$(date -d '+150 min' '+%F %T') ($D)" > /tmp/jane_zcu104.owner
rm -f temp.stop stop.flag; mkdir -p out
TEMP=$(sed -n "5s/^TEMP='//; 5s/'\$//p" $R/ZCU_GUARD_20261127/fan_verify.sh)
( while [ ! -e stop.flag ]; do l=$(timeout 20 ssh -o BatchMode=yes xilinx@<private address> "$TEMP" 2>&1 | tail -1); echo "$(date +%T) $l" >> temp.txt
    ps=$(echo "$l" | grep -oE 'ps [0-9.]+' | cut -d' ' -f2); pl=$(echo "$l" | grep -oE 'pl [0-9.]+' | cut -d' ' -f2)
    python3 -c "import sys; sys.exit(0 if max(float('${ps:-0}'), float('${pl:-0}')) >= 90 else 1)" && { echo "$(date +%T) OVERTEMP ps $ps pl $pl" | tee -a temp.txt; touch temp.stop; }
    timeout 120 tail -f /dev/null; done ) & TW=$!
fin() { touch $D/stop.flag; kill $TW 2>/dev/null; rm -f /tmp/jane_zcu104.owner; echo "$(date +%T) REP_END $1" | tee -a $D/runs.log; exit $2; }
n=0
for spec in "45bdd3f5 $BA 20" "60158602 $BB 10"; do
  set -- $spec; tag=$1; bit=$2; cnt=$3
  for i in $(seq 1 $cnt); do
    n=$((n+1)); [ -e $D/temp.stop ] && fin "STOP OVERTEMP before $tag#$i" 6
    echo "$(date +%T) $tag#$i START" >> runs.log
    cd $F; BIT_DIR=$bit bash f446/run_f446_v2_57bd080c_hp.sh > $D/out/${tag}_$i.out 2>&1; rc=$?; cd $D
    O=$(grep -o "RUN_F446_END .*" out/${tag}_$i.out | tail -1 | cut -d' ' -f2)
    [ $rc -ne 0 ] || [ -z "$O" ] && fin "INVALID $tag#$i rc $rc (out/${tag}_$i.out)" 5
    if cmp -s $O/03_logs/f446.jsonl $M/03_logs/f446.jsonl && cmp -s $O/03_logs/judge.txt $M/03_logs/judge.txt; then v=SAME; else v=DIFF; fi
    echo "$(date +%T) $tag#$i $v rc $rc $O" >> runs.log
    [ $v = DIFF ] && { echo "== $tag#$i $O"; grep "^WRONG swd" $O/03_logs/judge.txt; } >> diff_lines.txt
  done
done
fin "DONE $(grep -c ' SAME ' runs.log) SAME $(grep -c ' DIFF ' runs.log) DIFF" 0

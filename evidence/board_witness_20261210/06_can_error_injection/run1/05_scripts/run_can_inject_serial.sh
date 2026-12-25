#!/bin/bash
# [12-10 사본: 스냅숏을 sudo 없는 ZCU104 AMS 온도와 KD240 시리얼 can0 기록(temp_can0_snap.sh)으로, 판정 불변(지휘 (가))]
# [시리얼판 2026-12-08: KD240 can0 읽기를 ssh 대신 micro USB 콘솔(kd240_serial/kd_serial.py)로]
# [6.1 사본 12-08: 비트 60158602(칩 57bd080c), host_preset pe_demo 8750af1b + board_57bd080c pehost, 이미지는 57bd080c peasm 재조립(12-05 와 같은 JSON 4d072dd8)] CAN 결함 주입 보드 실행기: ZCU104 칩(a50a2d70, J87-5/7) 이 inject_can.pe 의 15 단계를 보내고, 기존 KD240 can0 의 오류 계수를 단계마다 읽기만 해서 판정기로 대조함
# usage: run_can_inject.sh <run dir>     DRY=1: zcu_exec mock + 가짜 칩(시뮬 기록 재생) + 가짜 KD240(기대 REC 로 만든 출력), 보드 접속 없음
#        DRY=1 BREAK=<step>: 가짜 칩 기록 하나를 틀리게 해 판정기가 DIFFERS 를 내는지 보는 음성 대조
#        DRY=1 DRY_H=H1|H2 (기본 H2): 가설 그룹 단계의 가짜 KD240 값, DRY_KD=<step>:<rec>:<state> 한 단계 덮어쓰기, DRY_BASE_REC=<n> 기준값 REC (개정 3)
set -u
H=$(cd "$(dirname "$0")" && pwd); R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102
O=${1:?run dir}; mkdir -p $O/03_logs $O/05_scripts; cp $H/*.py $H/*.sh $H/*.json $O/05_scripts/ 2>/dev/null
BIT_DIR=$R/02_FPGA_BUILD/zcu104_demo_planA_c19a351a_map1c_f446_b1pb_s1m9u_20261208; BM=45bdd3f5; MAP=planA_c19a351a_map1c_f446_b1pb_s1m9u_20261208
HP=$R/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset; PH6=$R/07_WT/board_57bd080c/host/pehost
source $R/BOARD_STAGE_PIPELINE/require_accepted.sh $BIT_DIR
ZE=$R/BOARD_STAGE_PIPELINE/zcu_exec/zcu_exec.sh; SNAP=$H/temp_can0_snap.sh; RD=pe_caninj
KS="python3 $R/BOARD_STAGE_PIPELINE/kd240_serial/kd_serial.py"; K="timeout 60 $KS run"   # serial 2026-12-08: KD240 Ethernet removed, micro USB console
log() { echo "$(date '+%F %T') $*" | tee -a $O/03_logs/run.txt; }
stop() { log "STOP $*"; exit 3; }
if [ -n "${DRY:-}" ]; then
  export ZCU_EXEC_MOCK=$O/mock; mkdir -p $ZCU_EXEC_MOCK; export INJ_FAKE=1 INJ_FAKE_BREAK=${BREAK:-}
  kd240() { python3 - "$1" $H/plan_can_inject.json <<'PY'
import json, sys
n = sys.argv[1]; p = json.load(open(sys.argv[2]))
r = {s["name"]: s for s in p["steps"]}
import os
h = os.environ.get("DRY_H") or "H2"
rec, st = (int(os.environ.get("DRY_BASE_REC") or 0), "ERROR-ACTIVE") if n == "base" else (r[n]["rec"], r[n]["state"])
rec = rec[h] if isinstance(rec, dict) else rec
st = st[h] if isinstance(st, dict) else st
rec = rec[1] if isinstance(rec, list) else rec
o = (os.environ.get("DRY_KD") or "::").split(":")
if o[0] == n:
    rec, st = int(o[1]), o[2]
print("    can state %s (berr-counter tx 0 rx %d) restart-ms 100 \n\t  bitrate 250000 sample-point 0.800 \n\t  re-started bus-errors arbit-lost error-warn error-pass bus-off\n\t  0          7590000000 0          3          3          0" % (st, rec))
PY
  }
else
  kd240() { $K 'ip -details -statistics link show can0'; }
fi
# 1. static checks: the bit and its CAN pins (J87-5 K8 TXD, J87-7 L8 RXD; no J55 CAN)
[ "$(md5sum < $BIT_DIR/zcu104_demo.bit | cut -c1-8)" = $BM ] || stop "local bit md5 not $BM"
X=$BIT_DIR/source_scratch/zcu104_demo/xdc/zcu104_demo.xdc
grep -q "PACKAGE_PIN K8 \[get_ports j87_cantx\]" $X && grep -q "PACKAGE_PIN L8 \[get_ports j87_canrx\]" $X || stop "xdc CAN pins not K8/L8"
grep -n "j87_cantx\|j87_canrx" $X > $O/03_logs/xdc_can_pins.txt; log "bit $BM, xdc CAN pins K8/L8 ok"
# 2. ZCU104 temperature (AMS) and state before anything
if [ -z "${DRY:-}" ]; then bash $SNAP $O/03_logs/snapshot_before.txt >/dev/null 2>&1; tail -1 $O/03_logs/snapshot_before.txt | grep -q "SNAPSHOT OK" || stop "snapshot before: $(tail -1 $O/03_logs/snapshot_before.txt)"; fi
# 3. KD240 baseline (read only) and the bit time the chip must use
kd240 base > $O/03_logs/kd240_base.txt 2>&1 || stop "KD240 read failed (base)"
BR=$(grep -o "bitrate [0-9]*" $O/03_logs/kd240_base.txt | cut -d' ' -f2)
case "$BR" in 250000) BIT=100 ;; 500000|496031) BIT=50 ;; *) stop "KD240 bitrate '$BR' is neither 250k nor 500k (no ip link set: not run)" ;; esac
log "KD240 base: $(grep -o 'can state.*' $O/03_logs/kd240_base.txt | head -1), bitrate $BR -> chip BIT $BIT ticks"
# 4. load the bit through zcu_exec (chip state), files to the board dir
ZCU_HOST=xilinx@<private address> ZE_TIMEOUT=180 bash $ZE load $BIT_DIR/zcu104_demo.bit chip $MAP $RD > $O/03_logs/load.txt 2>&1
grep -q BS_LOADED $O/03_logs/load.txt || stop "load: $(tail -1 $O/03_logs/load.txt)"
if [ -n "${DRY:-}" ]; then cp $H/inject_can_board.py $H/images_inject_can.json $H/plan_can_inject.json $ZCU_EXEC_MOCK/home/$RD/
else scp -q $H/inject_can_board.py $H/images_inject_can.json $H/plan_can_inject.json xilinx@<private address>:$RD/ || stop "scp to the board"
  # 6.1: host_preset pe_demo.py (8750af1b) and board_57bd080c pehost (4a2/4e host ABI)
  # .py only: a zcu_exec mmio run (sudo) leaves root-owned pehost/__pycache__ that cp -r cannot overwrite (eof7cap_0914)
  ssh -o BatchMode=yes xilinx@<private address> "mkdir -p ~/$RD/pehost" && scp -q $HP/pe_demo.py xilinx@<private address>:$RD/ && scp -q $PH6/*.py xilinx@<private address>:$RD/pehost/ || stop "host scp"
  ssh -o BatchMode=yes xilinx@<private address> "md5sum ~/$RD/pe_demo.py ~/$RD/inject_can_board.py ~/$RD/images_inject_can.json" > $O/03_logs/board_files.txt 2>&1
  grep -q "^8750af1b" $O/03_logs/board_files.txt || stop "board pe_demo.py is not 8750af1b: $(head -1 $O/03_logs/board_files.txt)"; fi
log "bit loaded: $(grep BS_LOADED $O/03_logs/load.txt)"
# 5. the steps: chip step, then KD240 counters
for s in $(python3 -c "import json;print(' '.join(x['name'] for x in json.load(open('$H/plan_can_inject.json'))['steps']))"); do
  if [ -n "${DRY:-}" ]; then (cd $ZCU_EXEC_MOCK/home/$RD && bash $ZE mmio $RD python3 inject_can_board.py images_inject_can.json plan_can_inject.json $BIT $s) > $O/03_logs/$s.chip 2>&1
  else ZCU_HOST=xilinx@<private address> ZE_TIMEOUT=60 bash $ZE mmio $RD python3 inject_can_board.py images_inject_can.json plan_can_inject.json $BIT $s > $O/03_logs/$s.chip 2>&1; fi
  rc=$?; grep -q "^CHIP $s bit" $O/03_logs/$s.chip || stop "step $s: chip rc $rc: $(tail -1 $O/03_logs/$s.chip) (A53 stall? stop and report)"
  kd240 $s > $O/03_logs/kd240_$s.txt 2>&1 || stop "KD240 read failed after $s (A53 stall? stop and report)"
  log "$s: $(grep -o 'answer.*' $O/03_logs/$s.chip | cut -c1-80) | KD240 $(grep -o 'can state.*)' $O/03_logs/kd240_$s.txt)"
done
# 6. after: temperature again, judge
if [ -z "${DRY:-}" ]; then bash $SNAP $O/03_logs/snapshot_after.txt >/dev/null 2>&1; log "snapshot after: $(tail -1 $O/03_logs/snapshot_after.txt)"; fi
python3 $H/judge_can_inject.py $H/plan_can_inject.json $O | tail -1 | tee -a $O/03_logs/run.txt

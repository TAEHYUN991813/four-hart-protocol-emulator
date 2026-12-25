#!/bin/bash
# [코어 11 판, ADD1 을 기다리지 않음] c1050123 트리로 modbus256, dmx512, spi_device_mode, spi_master_mcs 를 다시 돌리고 CAN 대조 2 개(tx_blind_sof, rx_idle_gap)를 taehyun 코어 11 에서 하나씩 돌린 뒤 로그를 가져오는 사슬
set -u
J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; S=$J/GATE/v2_20261220/evid_c1050123
G=$J/01_DESIGN_REPO; R=jane_sim/evid_c1050123
git -C $G rev-parse --verify -q c1050123^{commit} >/dev/null || { echo "EVID ERROR (no c1050123)"; exit 2; }
ssh -o BatchMode=yes taehyun "mkdir -p ~/$R" || { echo "EVID ERROR (ssh)"; exit 2; }
git -C $G archive c1050123 firmware test src tools host macro spec | ssh -o BatchMode=yes taehyun "cd ~/$R && tar xf -" || { echo "EVID ERROR (copy)"; exit 2; }
echo "$(date '+%F %T') tree c1050123 copied"
echo "$(date '+%F %T') start on core 11 (director 07:17: no wait for ADD1)"
ssh -o BatchMode=yes taehyun "bash -s" <<'REMOTE'
cd ~/jane_sim/evid_c1050123/test
export LC_ALL=C PATH=$HOME/jane_sim/sdf_env/iverilog13/bin:$HOME/jane_sim/sdf_env/py310/bin:$PATH
mkdir -p logs
run() { local name=$1; shift; local s=$(date +%s)
  taskset -c 11 make -B NODUMP=1 "$@" > logs/$name.log 2>&1
  echo "$name rc=$? $(( $(date +%s) - s ))s $(grep -o 'TESTS=.*SKIP=[0-9]*' logs/$name.log | tail -1)" >> logs/summary.txt; }
: > logs/summary.txt
run test_modbus256 COCOTB_TEST_MODULES=test_modbus256
run test_dmx512 COCOTB_TEST_MODULES=test_dmx512
run test_spi_device_mode COCOTB_TEST_MODULES=test_spi_device_mode
run test_spi_master_mcs COCOTB_TEST_MODULES=test_spi_master_mcs
s=$(date +%s); CTRL_LOG=$PWD/logs/controls_can_tx taskset -c 11 bash controls_can_tx.sh 'tx_blind_sof|rx_idle_gap' > logs/controls_can_tx.out 2>&1
echo "controls_can_tx rc=$? $(( $(date +%s) - s ))s $(tail -1 logs/controls_can_tx.out)" >> logs/summary.txt
echo EVID_DONE >> logs/summary.txt
REMOTE
mkdir -p $S/logs; rsync -a --exclude '*.pe' --exclude '*.xml' taehyun:$R/test/logs/ $S/logs/; rsync -a taehyun:$R/test/logs/controls_can_tx/summary.txt $S/logs/controls_can_tx_summary.txt 2>/dev/null
cat $S/logs/summary.txt

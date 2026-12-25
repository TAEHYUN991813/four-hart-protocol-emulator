#!/bin/bash
# ILA 시험 뒤 두 보드의 QSPI 브리지 비트와 x4 데몬을 시험 전 상태로 복구하는 스크립트
# KD240 앱 이름은 QSPI_debug 쪽이 바꿀 수 있으니(11-05 부터 qspi-rise) 쓰기 전에 그 세션에 확인한다.
set -u
KD_APP=${KD_APP:-qspi-rise}
bash "$(dirname "$(realpath "$0")")/stop_daemons.sh" zcu104 kd240 || { echo "ABORT restore: a daemon or /dev/mem user is still alive"; exit 2; }
timeout 60 ssh kd240 "sudo xmutil unloadapp; sudo xmutil loadapp $KD_APP; sudo rm -rf /lib/firmware/xilinx/pe-peer; sudo xmutil listapps"
timeout 90 ssh zcu104 'cd ~/qspi_bridge && sudo python3 -c "from pynq import Bitstream; Bitstream(\"zcu104_bridge.bit\").download()" && rm -rf ~/pe_test'
nohup ssh kd240 'sudo mkdir -p /run/qspi_bridge; sudo chrt -f 80 python3 -u ~/qspi_bridge/kd_cam_daemon.py --cmd-x4 --rsp-x4 serve --link tcp --tcp-port 5600 --rec --trace /run/qspi_bridge/kd_trace_rec_x4.jsonl 2>&1 | sudo tee -a /run/qspi_bridge/kd_cam_daemon.log' >/tmp/kd_restore.log 2>&1 &
sleep 3
nohup ssh zcu104 'cd ~/qspi_bridge && sudo python3 -u zcu_mcu_daemon.py --cmd-x4 --rsp-x4 serve --port 5555 --fast-slot --record /home/xilinx/qspi_bridge/logs/rec_serve_x4.jsonl 2>&1 | tee -a logs/zcu_mcu_daemon.log' >/tmp/zcu_restore.log 2>&1 &
sleep 6
timeout 10 ssh kd240 'pgrep -af kd_cam_daemon | cut -c1-120'
timeout 10 ssh zcu104 'pgrep -af zcu_mcu_daemon | cut -c1-120'

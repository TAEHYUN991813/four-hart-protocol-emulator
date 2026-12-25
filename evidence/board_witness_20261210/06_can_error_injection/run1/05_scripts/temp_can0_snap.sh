#!/bin/bash
# 12-10 오류 주입 시리얼판용 sudo 없는 스냅숏: board_snapshot.sh 의 ZCU104 AMS 온도 읽기(같은 줄, pl 80 C 한계)와 KD240 시리얼 can0 기록만, 마지막 줄 SNAPSHOT OK | SNAPSHOT WARN
# usage: temp_can0_snap.sh <out file>
set -u; O=${1:?out}; Z=xilinx@<private address>; R=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; w=""
{
date '+%F %T'
z=$(timeout 30 ssh -o BatchMode=yes -o ConnectTimeout=10 $Z 'uptime; d=$(dirname $(grep -l ams /sys/bus/iio/devices/iio:device*/name)); for n in ps_temp pl_temp; do echo "raw $n $(cat $d/in_temp*_${n}_raw) $(cat $d/in_temp*_${n}_offset) $(cat $d/in_temp*_${n}_scale)"; done; echo "fpga_manager $(cat /sys/class/fpga_manager/fpga0/state)"' 2>&1) || w="$w zcu104_ssh"
echo "$z" | grep -v "^raw "
echo "$z" | awk '/^raw /{printf "%s %.1f C\n", $2, ($3+$4)*$5/1000}'
pl=$(echo "$z" | awk '/^raw pl_temp/{printf "%.1f", ($3+$4)*$5/1000}'); [ -n "$pl" ] && awk -v t="$pl" 'BEGIN{exit !(t+0 <= 80)}' || w="$w pl_temp"
echo "== KD240 can0 (serial)"
timeout 60 python3 $R/BOARD_STAGE_PIPELINE/kd240_serial/kd_serial.py run 'ip -details -statistics link show can0' 2>&1 || w="$w kd240_serial"
[ -z "$w" ] && echo "SNAPSHOT OK" || echo "SNAPSHOT WARN$w"
} > $O 2>&1

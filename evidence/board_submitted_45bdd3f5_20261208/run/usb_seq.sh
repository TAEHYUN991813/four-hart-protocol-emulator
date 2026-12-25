#!/bin/bash
# 6.1 안 A 재측정에서 READY_FOR_USB 를 남기고 지휘의 USB_OK 를 15 분 기다린 뒤 usb_go.sh 를 돌리는 대기 실행기
F=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/BOARD_STAGE_PIPELINE/rerun_6_1_planA_45bdd3f5_20261208; cd $F
grep -q "ALL_SAME" steps.log || { echo "NO_ALL_SAME in seq_a"; exit 2; }
rm -f b4e/USB_OK; touch b4e/READY_FOR_USB; echo "$(date +%T) READY_FOR_USB" >> steps.log
for i in $(seq 1 180); do [ -f b4e/USB_OK ] && break; sleep 5; done
[ -f b4e/USB_OK ] || { echo "$(date +%T) USB_OK TIMEOUT" | tee -a steps.log; exit 3; }
echo "$(date +%T) USB_OK seen" >> steps.log
bash usb_go.sh; rc=$?
grep -E "^run [0-9]|B4E_JUDGE|STOP|ILA_USBFS" b4e/usb_pb_hp.out | tail -8; exit $rc

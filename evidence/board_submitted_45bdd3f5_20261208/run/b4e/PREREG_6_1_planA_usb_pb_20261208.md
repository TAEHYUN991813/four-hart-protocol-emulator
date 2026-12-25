<!-- 안 A 비트(45bdd3f5)로 USB_PB host_preset 판을 ETH_TX 뒤, CAN 앞에 돌리는 사전 기록: 예측은 11-30 PASS 와 같음 -->
# PREREG 6.1 안 A USB_PB 덧붙임 (2026-12-08 14:53:49, sub2, 지휘 14:5x 지시, 실행 전)

## 배경
- 지휘 14:5x: 사용자가 USB 케이블을 연결했고, 14:52 에 1-3-port3 이 not attached 에서 default 로 바뀌었습니다. ETH_TX 가 도는 동안의 descriptor read error -32 는 예상한 결과입니다.
- 이 덧붙임은 상위 사전 기록 ../PREREG_6_1_planA_45bdd3f5_20261208.md(sha a31a3170)의 순서 5 항 "USB 는 뺌" 을 바꿉니다. 순서는 ETH_TX -> USB_PB -> CAN 500k -> CAN 주입입니다.

## 실행
- 실행기: ../usb_go.sh (B4E_MODE=pb B4E_REP=3 B4E_SECS=20, b4e/run_b4e_57bd080c_hp.sh; 아침 _hp 사본과 다른 점은 F6 경로와 built_from 검사 "board_planA_c19a351a" 두 곳).
- 이 실행은 sudo 를 쓰지 않습니다.
- 시작 직전에 b4e/READY_FOR_USB 를 남기고, 지휘가 1-3-port3 을 재열거(disable 1->0)한 뒤 b4e/USB_OK 를 두면 시작합니다. 15 분 안에 USB_OK 가 없으면 시작하지 않고 알립니다.
- 앞 단계 seq_a 가 ALL_SAME 으로 끝나지 않으면 시작하지 않습니다.

## 예측 (11-30 b4e_pb_a50a2d70_20261130_1147 PASS 와 같음; 아침 PREREG_6_1_usb_pb_20261208.md 12~13 행과 같은 문구)
- 3 회 모두 chip cfg 1, seq 약 215~216, late 0, 커널 새 full-speed 장치 1209:0001 하나, 오류 줄 0, sysfs speed 12, driver usbhid, HIDRAW_REPORTS 약 2001.
- B4E_JUDGE AGREES, 1 회차 ILA: sync KJKJKJKK, EOP SE0 8~9 표본, turnaround 4.24~6.12 비트 시간, OVERLAP 0, SE1 0, ILA_USBFS AGREES.

## 멈춤
- 실행기 STOP, B4E_JUDGE 가 AGREES 가 아님, ping 손실 1 회 이상이면 CAN 으로 가지 않고 지휘에 알립니다.
- 1 회차에 VID 1209 장치가 열거되지 않으면(run_1.sysfs.txt 에 DEV 줄 없음) DIFFERS 로 적고 지휘에 "USB 재열거 필요" 를 보냅니다. 지휘 재열거 뒤 같은 실행기로 한 번 더 돌리고, 그 실행도 이 예측으로 판정합니다(아침 _hp 덧붙임과 같은 규칙).

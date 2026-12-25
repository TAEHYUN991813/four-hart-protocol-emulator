<!-- 6.1 칩 쪽 항목을 안 A 비트(45bdd3f5)로 다시 돌린 결과: 모든 항목이 아침 60158602 결과와 같음 -->
# 결과 6.1 안 A 재측정 (2026-12-08 15:06:37, sub2)
- 사전 기록: PREREG_6_1_planA_45bdd3f5_20261208.md (sha a31a3170, OTS), USB 덧붙임 b4e/PREREG_6_1_planA_usb_pb_20261208.md (sha f3315767, OTS).
- 판정: **모든 항목이 예측(아침 결과)과 같음.** 링크 감시 ping 손실 0(seq_a, seq_b 모두).

| 항목 | 결과 | 근거 |
|---|---|---|
| 수용, MBIST+bringup 3 회 | 같음 | accept.out, mbist_1..3.out |
| F446_V2 | judge.txt, f446.jsonl 아침과 바이트 일치 | regress_45bdd3f5_f446_jtag_swd_v2_20261208_1437 |
| F446_JTAGDP | f446.jsonl 바이트 일치, 판정 줄 같음 | regress_45bdd3f5_f446_jtagdp_20261208_1440 |
| F446_SWDSH | STOP 없음, 요약 줄 같음 | f446/swdsh.out |
| ETH_TX | ILA_ETH AGREES 6 (아침 6) | eth/ethtx.out |
| USB_PB(덧붙임) | B4E_JUDGE AGREES 3 runs, ILA_USBFS AGREES | b4e_pb_45bdd3f5_20261208_1454 |
| CAN 500k | CAN_JUDGE AGREES (RESULT 01:3 81:4; TEC 0 bus-off 0 REC 0 STATE 0 OVR 0; KD240 RX 4 TX 3), B AGREES | can_45bdd3f5_20261208_1501 |
| CAN 주입 | CANINJ AGREES (0 of 28 steps differ) | caninj_45bdd3f5_20261208_1505 |

- 다시 돌리지 않은 항목: ETH-K TX/RX, E065 (KD240 비트, 아침 결과 사용).
- 정리: 끝난 뒤 이 사용자의 cs_server, rdi_xsdb, xsdb 프로세스 없음(hw_server 90927 상시).

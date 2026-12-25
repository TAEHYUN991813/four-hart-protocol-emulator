<!-- 6.2 soak 결과: 2 주기째 F446 V2 에서 SWD DPIDR 재읽기 1 건이 아침 기록과 달라 사전 기록대로 멈춤(공개 대상) -->
# 결과 6.2 soak (2026-12-08 17:47:35, sub2)
- 사전 기록: PREREG_6_2_soak_45bdd3f5_20261208.md (sha ae089e48, OTS). 판정: **FAIL(예측과 다름), 31 분, 1 주기 완료 후 2 주기 F446 V2 에서 멈춤.** 사전 기록대로 다시 돌려 덮지 않고 공개합니다.
- 1 주기(17:19~17:39): MBIST+bringup PASS, F446 V2 아침과 바이트 일치(regress_45bdd3f5_f446_jtag_swd_v2_20261208_1723), ETH_TX ILA_ETH AGREES 6.
- 2 주기: MBIST+bringup PASS(17:39~17:43). F446 V2(17:43~17:47, 증거 40_BOARD_EVIDENCE_20261119/regress_45bdd3f5_f446_jtag_swd_v2_20261208_1743) 에서 다른 곳은 한 항목뿐입니다.
  - judge.txt 38~39 행: 아침 "ok swd HALF 100 nTRST 1: dpidr_again ACK 1 parity error False / 0x2BA01477" -> 이번 "WRONG ... parity error True / 0x17A01477, want 0x2BA01477".
  - f446.jsonl L4 run.dpidr_again: raw[3] 0x2B -> 0x17, raw[4] 0x01 -> 0x09, perr False -> True, value 0x2BA01477 -> 0x17A01477. ACK 는 1(OK)로 같습니다. 같은 실행의 다른 SWD/JTAG 항목은 모두 아침과 같습니다.
  - 값 모양: 상위 바이트 0b00101011 이 0b00010111 로, 데이터 후반 비트가 한 칸 밀린 모양이고 패리티 오류가 함께 났습니다. 칩 SWD 호스트의 읽기 표본이 한 클록 어긋난 것으로 보이지만 원인은 확인하지 않았습니다.
- 환경: ping 1,871 회 손실 0. AMS 온도 ps 62.8~64.8 C, pl 66.0~66.8 C(90 C 기준 아래). 이전 F446 V2 기록 전체에서 같은 WRONG 줄은 처음입니다(grep).
- 멈춘 뒤: 실행기 trap 으로 보드는 idle 로 돌아갔고, 소유자 파일은 지웠습니다.

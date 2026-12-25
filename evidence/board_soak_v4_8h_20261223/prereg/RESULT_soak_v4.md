<!-- v4 재생 비트(8ead8296)의 8 시간 보드 연속 시험 결과 (지휘, 2026-12-24 01:28:45 KST, soak_v4_result.py 가 씀) -->
# RESULT: v4 의 8 시간 보드 연속 시험

- 등록: PREREG_soak_v4.md 와 ADD1. 증거: 40_BOARD_EVIDENCE_20261119/soak_v4_20261223_1720
- 실행기의 마지막 줄: `01:28:39 SOAK_END PASS 8h cycles_ok 52 infra_retry 2 pl_reread 1 elapsed_min 488 max_vccint_mA 4875`, 종료 코드 0
- 등록 파일의 sha256: 689 개 일치, 어긋남 0
- 다시 한 주기(2): c11 v4_dummy ILA not armed window 0 ("if ; c33 v4_dummy ILA not armed window 1 ("if . 케이블이나 ILA 의 도구 오류로 등록한 규칙에 따라 같은 주기에서 한 번 더 돌린 것이고, 재생 불일치가 아닙니다.

집계(주기마다 원본 파일에서 다시 판정한 값):

```
END SOAK_END PASS 8h cycles_ok 52 infra_retry 2 pl_reread 1 elapsed_min 488 max_vccint_mA 4875
exit code 0
cycles 52, C2 PADS 52, rows {'055_jtag_idcode': 52, '000_abz': 52, 'v4_pel_host': 52, 'v4_pel_rate': 52, 'v4_dummy': 52}, negative controls 156 of 156
cycle minutes mean 9.4 min 8.0 max 14.6, first start to last end 487 min
mon lines 933, largest gap 32 s, vccint 4125 to 4875 mA, ps max 46.3, pl max 49.0, lines with an alarm 0
infra_retry 2 GATE_RETRY lines 4 pl_reread 1 STOPPED lines 52 cs_server in restore.txt 1
REPEATED c11 v4_dummy ILA not armed window 0 ("if 
REPEATED c33 v4_dummy ILA not armed window 1 ("if 
P1 PASS: True | P2 max vccint < 5500: True | P3 pl < 70: True | P4 every cycle as v2 and 0x10: True | P5 35..50 cycles: False infra 0..3: True
SOAK_V4_EVAL PASS
```

| 예측 | 내용 | 결과 |
|---|---|---|
| P1 | PASS | 맞음 |
| P2 | VCCINT 최대 5,500 mA 미만 | 맞음 |
| P3 | PL 온도 최대 70 C 미만 | 맞음 |
| P4 | 주기마다 C2 PADS 와 재생 다섯 행이 PASS, RTL_REV 0x10 | 맞음 |
| P5 | 35 ~ 50 주기, INFRA_RETRY 0 ~ 3 | 주기 틀림, INFRA_RETRY 맞음 |

볼 수 없는 것: FPGA 에뮬레이션이라 실리콘의 타이밍, 전원, 온도 변동은 보지 못합니다. 비트를 단계마다 새로 올리므로 칩 하나가 8 시간 동안 끊김 없이 켜져 있었다는 뜻이 아닙니다. SWD, CAN, 이더넷 상대 장치는 들어 있지 않습니다.

G5_VERDICT: PASS

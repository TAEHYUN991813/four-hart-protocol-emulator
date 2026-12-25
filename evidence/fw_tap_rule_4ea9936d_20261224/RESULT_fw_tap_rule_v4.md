<!-- fw_tap_rule 의 v4 판 결과 (sub3, 2026-12-23 18:1x). 기준은 PREREG_fw_tap_rule_v4.md(18:03:20 OTS, slow_T1fix 값을 보기 전) -->
# fw_tap_rule v4 결과

G5_VERDICT: PASS

이 PASS 는 모델이 v4 의 지연과 맞는다는 뜻이고, fine edge 1.0 ns 한도를 slow 에서 지킨다는 뜻이 아닙니다. slow 는 1.220 ns 로 넘습니다.

## 1. 판정 조건 (PREREG_fw_tap_rule_v4.md 2 절)
- a. 맞음. fw_tap_rule_v4/model_m1.py 와 v2 판(evidence/fw_tap_rule_a00336ae_20261223/model_m1.py)의 diff 는 8 줄(머리 주석 1 줄과 pts 의 netlist 세 줄, 각각 지운 줄과 더한 줄)입니다. v2 판 스크립트를 그대로 다시 돌린 출력은 v2 의 model_m1_out.txt 와 cmp 로 같습니다(첫 줄 "r band 0.8803..1.0424", 최선 범위 1.186~1.765 ns).
- b. 맞음. 대조군 333edc3a slow cal 16: 현 규칙 tap 3,6, M2 0.692 ns(1.0 이하).
- c. 맞음. 현 규칙의 M2 와 v4 SDF T2 결과:

| corner | cal(작은 값) | 현 규칙 tap | M2 ns | M2 <= 1.0 | v4 T2 |
|---|---|---|---|---|---|
| fast | 36 (0xa4/0xa5) | 6, 12 | 0.401 | 예 | PASS |
| typ | 24 (0x98/0x99) | 4, 8 | 0.539 | 예 | PASS |
| slow | 15 (0x8f) | 3, 5 | 1.124 | 아니오 | FAIL ((nx, pr) = (1.220, 1.040) ns) |

## 2. 입력 (v4 T1fix, sdf_v4/gl_stage/gl_sdf_v4_4ea9936d/*_test_dly_*/run.log)
- 출력선 tap 0, tap 46 (ps), P0 r/f, P1 r/f: fast 1033/25255, 1032/25944, 811/24828, 841/25468; typ 1583/37274, 1603/38585, 1278/36514, 1307/37882; slow 2505/59065, 2483/61713, 2039/57902, 2049/60612.
- 출력: fw_tap_rule_v4/model_m1_out.txt, cal 별 최선 정수 쌍 fw_tap_rule_v4/best_per_cal.txt(best_per_cal.py 가 model_m1.py 의 M1 로 계산).

## 3. 판정과 별개: v1, v2, v4 나란히

| | v1 d5e01a4c | v2 a00336ae | v4 4ea9936d |
|---|---|---|---|
| 원 등록의 채택 질문: 가족 F 에서 모든 cal 의 M1 <= 1.0 ns 인 규칙 수 | 0 | 0 | 0 |
| 현 규칙의 M1 최악값 | 2.179 ns (cal 13) | 2.170 ns (cal 13) | 2.083 ns (cal 13) |
| cal 12~45 의 가장 좋은 정수 쌍의 M1 범위 | 1.205~1.773 ns | 1.186~1.765 ns | 0.992~1.684 ns |
| r band | 0.8774..1.0424 | 0.8803..1.0424 | 0.9108..1.0424 |

- v4 에서는 cal 40, 43, 44 의 가장 좋은 정수 쌍이 1.0 ns 이하입니다(1.000, 0.992, 0.999). 다른 31 개 cal 은 넘고, 가족 F 에서 모든 cal 을 1.0 이하로 두는 규칙은 v1, v2 와 같이 없습니다.
- v1 의 model_m1_out.txt 에는 스크립트가 찍지 않는 8 줄이 있다는 점은 v2 판 summary.md 에 적혀 있습니다.

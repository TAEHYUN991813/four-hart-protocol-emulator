<!-- 공식 배치 SDF 시험 15 run 의 결과 모음과 예측 대조 (sub2, 07:37) -->
# 공식 배치 SDF: 15 run 모두 끝남 (07:37:13)

공식 배치 = 37d62929(공개 사본)의 실행 51475500121 이 만든 배치. 최종 커밋의 action 이 같은 LibreLane 판이면 같은 배치를 낸다는 것은 v2 때의 관찰(바이트까지 같음)에 근거한 예상이고, 최종 실행 뒤 md5 로 확인한다. 줄은 done.txt, 값은 linux-mini 의 run 폴더 로그.

| 묶음 | fast | typ | slow | 예측 | 맞음 |
|---|---|---|---|---|---|
| G1 (4) | 4/4 | 4/4 | 4/4 | 4/4 PASS | 예 |
| T2 (1) | 1/1 | 1/1 | 0/1 | slow 만 FAIL | 예 |
| T1fix (2) | 2/2 | 2/2 | 2/2 | 2/2 PASS | 예 |
| G9 (3) | 3/3 | 3/3 | 3/3 | 3/3 PASS (셈 제외) | 예 |
| G5 (4) | 2/2 실패 2 | 2/2 실패 2 | 2/2 실패 2 | 2 PASS / 2 FAIL (u_core AttributeError, SDF 무관, 셈 제외) | 예 |

- sdf_errors 는 15 run 모두 0.
- 세는 판정 21 개 중 FAIL 은 slow_T2 하나: 단언 `nx <= 1.0 and pr <= 1.0` 이 `(1.2183, 1.0393)` ns 로 실패(우리 배치 1.220 / 1.040; 예측 nx 1.08 ~ 1.36, pr 0.90 ~ 1.18 안).
- G5 의 두 실패는 셋 모두 `AttributeError: tb.user_project contains no child object named u_core`(예측대로, SDF 와 무관).
- G1 덧붙임: clk to P0 공식이 우리보다 +19 ~ +21 ps(예측 ±150 안), slow 최소 recovery 여유 4270 ps(예측 3.9 ~ 4.6 ns 안). RESULT_partial_0615.md 참조.
- 아직 숫자로 대조하지 않은 것: fast·typ T2 의 nx 값(통과한 run 은 로그에 값을 찍지 않음), T1fix 의 tap 지연 ±2 % / ±10 % 예측(결과 파일에서 읽어 비교할 일).
- T1fix tap 대조(07:4x, 3 corner × edge 4 = 12 쌍; 우리 = 저장소 evidence/sdf_tap_4ea9936d_20261224/measured_lines.txt, 공식 = linux-mini 의 *_test_dly_*/run.log; 사본 t1fix_ours_tap.txt, t1fix_official_tap.txt): tap 하나의 평균(tap 46 − tap 0)/46 의 차이 최대 0.05 %(예측 ±2 % 안), tap 0 최대 0.53 %, bypass 0 %(예측 ±10 % 안).

<!-- fw_tap_rule 의 v4 판 판정 기준 등록 (sub3, 2026-12-23 18:03, 기준은 지휘 결정 17:5x~18:0x) -->
# fw_tap_rule v4: 판정 기준

## 0. 쓰기 전에 본 것
- 이 기준은 v4 SDF T2 세 corner 의 결과(fast PASS, typ PASS, slow FAIL, slow 의 (nx, pr) = (1.220, 1.040) ns)를 이미 본 뒤에 정했습니다.
- v4 T1fix 의 fast, typ 값(P0, P1 출력선 tap 0, tap 46, dlyr.cal)은 이미 보고 fw_tap_rule_v4/model_m1.py 의 두 줄에 넣었습니다.
- slow_T1fix 는 이 등록을 쓰는 18:03:18 에 아직 끝나지 않았고(done.txt 에 줄 없음), 그 값은 보지 않았습니다.

## 1. 계산
- fw_tap_rule_v4/model_m1.py: evidence/fw_tap_rule_a00336ae_20261223/model_m1.py 의 사본에서 pts 의 netlist 세 줄을 v4 T1fix 값으로 바꾸고 머리 주석만 바꿉니다. cal 이 두 값으로 읽히면 작은 값을 씁니다(원 등록 3 절).
- `python3 model_m1.py` 의 출력을 model_m1_out.txt 로 남깁니다.

## 2. G5_VERDICT: PASS 의 조건(모두 만족)
- a. model_m1.py 에서 v2 판과 다른 것은 pts 의 세 줄과 머리 주석뿐이고, 같은 스크립트에 v2 값을 넣으면 v2 의 출력(1.186~1.765 ns, r 0.8803..1.0424)이 글자까지 다시 나옵니다.
- b. 대조군 333edc3a slow cal 16 의 M2 가 1.0 ns 이하입니다.
- c. fast, typ, slow 각각에서, 현 규칙의 M2 가 1.0 ns 이하인지 아닌지가 v4 SDF T2 의 결과와 같습니다(fast PASS, typ PASS, slow FAIL).
- 하나라도 어긋나면 G5_VERDICT: FAIL 이고 이유를 적습니다. 결론이 v1, v2 와 같은지는 판정에 쓰지 않습니다.

## 3. 판정과 별개로 적을 것
- 원 등록의 채택 질문에 대한 답(가족 F 에서 모든 cal 의 M1 이 1.0 ns 이하인 규칙의 수), 현 규칙의 M1 최악값, 가장 좋은 정수 조합의 범위를 v1, v2, v4 나란히 적습니다.
- 판정 줄 바로 아래에: "이 PASS 는 모델이 v4 의 지연과 맞는다는 뜻이고, fine edge 1.0 ns 한도를 slow 에서 지킨다는 뜻이 아닙니다. slow 는 1.220 ns 로 넘습니다."
- 결과: sdf_v4/RESULT_fw_tap_rule_v4.md, 판정 줄은 줄 전체가 G5_VERDICT: PASS 또는 G5_VERDICT: FAIL 입니다.

<!-- v4 SDF F(test/test.py) 의 예측 "FAIL=3" 의 출처와 판정 기준을 결과 전에 밝힌 메모 (지휘, 2026-12-23 19:54) -->
# v4 F 의 예측과 판정 (결과가 나오기 전)

- 이 메모를 쓸 때 v4 의 slow_F, fast_F, typ_F 는 모두 도는 중이고 결과가 없습니다.
- 등록문 PREREG_sdf_v4.md 4 절의 예측 "F fast·slow: TESTS=19 FAIL=3 (v1 같음)" 의 출처: v1 의 첫 실행이 세 corner 모두 TESTS=19 PASS=16 FAIL=3 이었습니다(evidence/gl_sdf_test_d5e01a4c_20261209/summary.txt 1~3 행). 실패한 셋은 그 뒤 시험마다 따로 돌려 PASS 했습니다(같은 파일의 뒤 행).
- v2 는 고친 실행기(portfix=ADD1)로 fast, slow 모두 처음부터 19/19 PASS 입니다. v4 의 실행기도 이 판입니다. 그래서 4 절의 예측은 v2 의 결과를 반영하지 못한 것이고, 틀릴 가능성이 큽니다. 등록문은 고치지 않고 예측이 틀리면 틀렸다고 적습니다.
- ADD5 와 v2 ADD5 의 "v1 typ 19/19" 는 따로 돌린 재실행까지 합친 말입니다. 첫 실행만 보면 16/19 입니다. 문서에는 이렇게 풀어 적습니다.
- 판정: 예측이 FAIL=3 이라고 해서 실패 셋을 통과로 세지 않습니다. 등록문 3 절의 run PASS 는 rc 0, FAIL 0, sdf_errors 0 이고, g5_check.py(19 행)는 v4 의 FAIL 수가 v2(0)와 다르면 불합격으로 냅니다. 세 corner 모두 19/19 여야 합니다.

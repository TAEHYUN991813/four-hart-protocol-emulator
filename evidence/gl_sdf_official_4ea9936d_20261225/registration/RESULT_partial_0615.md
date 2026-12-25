<!-- 공식 배치 SDF 시험에서 06:15 까지 끝난 run 의 판정 중간 기록 (sub2) -->
# 공식 배치 SDF: 06:15 까지 끝난 run (중간 기록, 판정은 15 개가 끝난 뒤 한 번에)

공식 배치 = 37d62929(공개 사본)의 실행 51475500121 이 만든 배치. 값은 linux-mini 의 각 run 폴더 로그(`~/jane_sim/gl/gl_sdf_offv4_4ea9936d/<corner>_test_sdf_20000_*/`)에서 읽음.

| run | 결과 | 예측 | 맞음 |
|---|---|---|---|
| fast_G1 | TESTS=4 PASS=4 FAIL=0, sdf_errors 0 (04:45:42) | 4/4 PASS | 예 |
| typ_G1 | TESTS=4 PASS=4 FAIL=0, sdf_errors 0 (06:14:10) | 4/4 PASS | 예 |
| slow_G1 | TESTS=4 PASS=4 FAIL=0, sdf_errors 0 (05:50:16) | 4/4 PASS | 예 |
| fast_G9 | TESTS=3 PASS=3 FAIL=0 (06:08:56) | 3/3 PASS (셈 제외) | 예 |
| typ_G9 | TESTS=3 PASS=3 FAIL=0 (06:12:04) | 3/3 PASS (셈 제외) | 예 |

G1 의 덧붙인 예측:
- clk to P0 (rise/fall, ps): 공식 fast 1605/1584, typ 2360/2330, slow 3614/3562; 우리 배치(등록문 31 행) fast 1585/1564, typ 2341/2311, slow 3593/3541 → 차이 +19 ~ +21 ps, 예측 ±150 ps 안.
- slow 의 최소 recovery 여유: 공식 4270 ps(우리 4274 ps) → 예측 3.9 ~ 4.6 ns 안.
- SRAM A_CLK→A_DOUT slow rise 7.241 / fall 7.111 ns (매크로 값, 우리와 같음).

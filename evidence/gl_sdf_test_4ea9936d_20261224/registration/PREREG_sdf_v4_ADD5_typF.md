<!-- v4 netlist 4ea9936d 의 test/test.py 를 typ corner SDF 로 돌리는 추가 등록 ADD5 (sub3, 2026-12-23 19:50, 실행 전) -->
# v4 SDF 추가 등록 ADD5: test/test.py, typ corner

v1 은 test/test.py 를 SDF 의 세 corner 로 돌렸습니다(evidence/gl_sdf_test_d5e01a4c_20261209). v2 는 처음에 fast 와 slow 만 돌렸고, 그 빈칸을 v2 ADD5(PREREG_sdf_v2_ADD5_typF.md, 17:17:48 시작)로 채우는 중입니다. v4 의 목록(queue_v4_*_list*.txt, schedule_v4.txt)과 본 등록(PREREG_sdf_v4.md 19 행, "F 는 fast 와 slow")은 v2 의 처음 구성을 그대로 물려받아 typ_F 가 빠졌습니다. 지휘가 19:4x 에 찾았고, v1, v2 의 SDF 증거에 있는 (corner, 시험) 짝 186 개와 v4 목록을 맞춘 결과 빠진 짝은 이 19 개뿐이었습니다(지휘 확인). 이 등록은 그 한 칸을 채우는 run 하나입니다.

## 등록 때 본 것
- v4 F 의 결과는 아직 없습니다. slow_F(13:10:43), fast_F(13:12:43)는 linux-mini 에서 도는 중이고 done.txt 에 줄이 없습니다(19:50:16 확인).
- 본 v4 결과: T1fix 세 corner, T2 세 corner, G4, G6(ADD3), G7(ADD3), G9, G10, G1 일부, G5 일부, G3 의 결과 줄. v2 의 fast_F, slow_F 는 19/19(sdf_errors 0, q7 run)입니다.

## run 과 판정
- 대상: v4 의 final netlist 4ea9936d, typ corner 의 SDF(nom_typ_1p20V_25C), test/test.py 전체(19 시험), 50 MHz(CLK_PS 20000). run 이름은 typ_test_20000, 대기열 키는 typ_F(done.txt 의 줄은 typ_F_th ... v4 ADD5). started.txt 의 17:17:48 "start typ_F taehyun ADD3 (v2typF)" 는 v2 의 run 이고 이 run 이 아닙니다.
- 판정: TESTS=19 PASS=19 FAIL=0 SKIP=0 이고 sdf_errors=0 이면 PASS 입니다. 그 밖(FAIL, SKIP, timeout, NO_SUMMARY, DEAD, sdf_errors 가 0 이 아님)은 PASS 가 아닙니다.
- 셈: 이 run 이 PASS 가 아니면 v4 의 SDF 판정은 PASS 가 아닙니다. 결과가 나오기 전에는 G5 의 SDF 표를 끝난 것으로 치지 않습니다. g5 의 F 항목(slow, fast)은 고치지 않고, 이 run 은 지휘가 G5 판정 때 따로 확인합니다.
- 예측: PASS 입니다(v2 fast_F, slow_F 19/19, v1 typ 19/19). 본 등록 4 절은 v4 F fast·slow 를 "TESTS=19 FAIL=3 (v1 같음)" 으로 예측했는데, 이는 v2 ADD5 가 적은 v1 typ 19/19 와 맞지 않습니다. 그 예측은 고치지 않고 결과와 함께 그대로 적습니다.
- 틀린 예측도 그대로 적습니다.

## 실행
- 실행기 remote_gl_tc_pf_taehyun_v4_add5.sh: remote_gl_tc_pf_taehyun_v4.sh 사본에서 63 행의 시뮬레이션 한도 5 를 8 로만 바꿈(17:48:41 에 한도 5 가 fast_G2 를 조용히 거부한 일 때문). 이름표 nl_names_4ea9936d.py, 트리 07_WT/v4_harden_20261223(9cae4381), 그 밖은 fast_F, slow_F 와 같습니다.
- 대기열 queue_add5_th.sh: 도장 확인 뒤, taehyun 의 Jane 수(돌고 있는 vvp 와 증명, 멈춘 것 제외)가 8 미만일 때 시작합니다. 거부(refused)면 시작으로 세지 않고 다시 시도하고, taehyun 에서 이 run 폴더의 vvp 프로세스를 본 뒤에만 started.txt 에 적습니다. nice 10(실행기 그대로).
- 어림: v2 F 29.7 ks 의 0.8 배, 약 6.6 시간입니다. 20 시에 시작하면 02:40 무렵 끝납니다.
- 멈춤: 이 run 은 결과가 나올 때까지 멈추지 않습니다. 다른 일로 멈추게 되면 그 사실과 시각을 결과로 적습니다(PASS 로 세지 않음).
- 싣기: 결과가 무엇이든 결과표(sdf_v4_table.py 의 typ_F 줄)와 v4 증거 폴더에 넣습니다.

<!-- v4 SDF 결과표(sdf_v4_table.py 가 done.txt 에서 만듦): 결과, 등록 예측, v2 결과, 설명 -->
# v4 SDF 결과표 (netlist 4ea9936d)

끝난 run 51 / 51. 틀린 예측도 그대로 적습니다. 설명 칸의 '셈에서 뺌' 은 v1 gl_sdf_rest_d5e01a4c/not_counted.txt 와 같은 시험입니다.

| run | 결과(sdf_errors) | 시간 s | 곳 | 등록 예측 | 예측 | v2 결과 | 설명 |
|---|---|---|---|---|---|---|---|
| fast_G3 | TESTS=5 PASS=4 FAIL=1 rc=2 (0) | 9707 | taehyun | FAIL 1 | 맞음 | TESTS=5 PASS=4 FAIL=1 rc=2 (0) | FAIL 1 = test_four_harts_wired_and(RTL 내부 이름 u_core), v1 not_counted.txt 와 v2 의 같은 시험. 셈에서 뺌 |
| slow_G3 | TESTS=5 PASS=4 FAIL=1 rc=2 (0) | 9221 | taehyun | FAIL 1 | 맞음 | TESTS=5 PASS=4 FAIL=1 rc=2 (0) | FAIL 1 = test_four_harts_wired_and(RTL 내부 이름 u_core), v1 not_counted.txt 와 v2 의 같은 시험. 셈에서 뺌 |
| slow_G4 | TESTS=3 PASS=3 FAIL=0 rc=0 (0) | 9945 | taehyun | PASS | 맞음 | TESTS=3 PASS=3 FAIL=0 rc=0 (0) |  |
| typ_G6 | TESTS=4 PASS=0 FAIL=4 rc=2 (0) | 14638 | taehyun | PASS | 틀림 | TESTS=4 PASS=4 FAIL=0 rc=0 (0) | 옛 판정 규칙(turn_judge 의 OE after SOP)의 결과. 고친 시험의 결과는 G6_add3 줄 |
| slow_G10 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 16148 | taehyun | PASS | 맞음 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) |  |
| typ_G10 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 33234 | linux-mini | PASS | 맞음 | 진행 중 |  |
| slow_G6 | 멈춤 14:15:46(옛 판정 규칙, ADD3 로 다시 돎); 멈출 때의 줄: TESTS=4 PASS=0 FAIL=4 rc=2 (0) | 11395 | linux-mini | PASS | - | TESTS=4 PASS=4 FAIL=0 rc=0 (0) | 옛 판정 규칙(turn_judge 의 OE after SOP)의 결과. 고친 시험의 결과는 G6_add3 줄 |
| fast_G10 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 35976 | linux-mini | PASS | 맞음 | 진행 중 |  |
| fast_G6 | 멈춤 15:19:47(옛 판정 규칙, 2/4 시험 FAIL 뒤 멈춤(지휘 지시, linux-mini 자리 확보; 판정은 ADD3 fast_G6, 옛 규칙의 완전한 결과는 typ_G6 4/4 FAIL). 멈추기 전 줄: 3938908.66ns test_usb_fs_turn_pb failed, 7938350.51ns test_usb_fs_other_ep_pb failed; 끝 두 시험의 FAIL 은 멈춤으로 생긴 것); 멈출 때의 줄: TESTS=4 PASS=0 FAIL=4 rc=2 (0) | 25853 | linux-mini | PASS | - | TESTS=4 PASS=4 FAIL=0 rc=0 (0) | 옛 판정 규칙(turn_judge 의 OE after SOP)의 결과. 고친 시험의 결과는 G6_add3 줄 |
| fast_G7 | TESTS=1 PASS=0 FAIL=1 rc=2 (0) | 10253 | linux-mini | PASS | 틀림 | 진행 중 | 첫 결과 FAIL: "OE after SOP"(수십 ps), 세 corner 모두. 기록 GATE/v3v4_20261222/usb_oe_skew/NOTE_first_fail.md, 원인 확인은 sub2. v2 결과는 옆 칸 |
| typ_G7 | TESTS=1 PASS=0 FAIL=1 rc=2 (0) | 11820 | linux-mini | PASS | 틀림 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 첫 결과 FAIL: "OE after SOP"(수십 ps), 세 corner 모두. 기록 GATE/v3v4_20261222/usb_oe_skew/NOTE_first_fail.md, 원인 확인은 sub2. v2 결과는 옆 칸 |
| slow_G7 | TESTS=1 PASS=0 FAIL=1 rc=2 (0) | 11760 | linux-mini | PASS | 틀림 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 첫 결과 FAIL: "OE after SOP"(수십 ps), 세 corner 모두. 기록 GATE/v3v4_20261222/usb_oe_skew/NOTE_first_fail.md, 원인 확인은 sub2. v2 결과는 옆 칸 |
| slow_G8 | 멈춤 14:15:46(옛 판정 규칙, ADD3 로 다시 돎); 멈출 때의 줄: TESTS=1 PASS=0 FAIL=1 rc=2 (0) | 15861 | linux-mini | PASS | - | TESTS=1 PASS=1 FAIL=0 rc=0 (0) |  |
| typ_G8 | 멈춤 14:15:46(옛 판정 규칙, ADD3 로 다시 돎); 멈출 때의 줄: TESTS=1 PASS=0 FAIL=1 rc=2 (0) | 15924 | linux-mini | PASS | - | TESTS=1 PASS=1 FAIL=0 rc=0 (0) |  |
| fast_G8 | 멈춤 14:15:46(옛 판정 규칙, ADD3 로 다시 돎); 멈출 때의 줄: TESTS=1 PASS=0 FAIL=1 rc=2 (0) | 19896 | linux-mini | PASS | - | TESTS=1 PASS=1 FAIL=0 rc=0 (0) |  |
| typ_G3 | TESTS=5 PASS=4 FAIL=1 rc=2 (0) | 8492 | taehyun | FAIL 1 | 맞음 | TESTS=5 PASS=4 FAIL=1 rc=2 (0) | FAIL 1 = test_four_harts_wired_and(RTL 내부 이름 u_core), v1 not_counted.txt 와 v2 의 같은 시험. 셈에서 뺌 |
| typ_G4 | TESTS=3 PASS=3 FAIL=0 rc=0 (0) | 9035 | taehyun | PASS | 맞음 | TESTS=3 PASS=3 FAIL=0 rc=0 (0) |  |
| slow_F | TESTS=19 PASS=19 FAIL=0 rc=0 (0) | 30354 | linux-mini | FAIL 3 | 틀림 | TESTS=19 PASS=19 FAIL=0 rc=0 (0) | 등록 예측 FAIL 3 은 v1 의 첫 실행(세 corner 모두 16/19)에서 온 것이고, v1 은 그 셋을 따로 다시 돌려 PASS 했습니다(gl_sdf_test_d5e01a4c_20261209/summary.txt). v2 는 고친 실행기로 처음부터 19/19. 판정은 세 corner 모두 19/19 여야 PASS 이고, 예측이 FAIL 3 이라는 이유로 실패를 통과로 세지 않음(NOTE_F_prediction.md, 지휘 도장) |
| fast_F | TESTS=19 PASS=19 FAIL=0 rc=0 (0) | 33180 | linux-mini | FAIL 3 | 틀림 | TESTS=19 PASS=19 FAIL=0 rc=0 (0) | 등록 예측 FAIL 3 은 v1 의 첫 실행(세 corner 모두 16/19)에서 온 것이고, v1 은 그 셋을 따로 다시 돌려 PASS 했습니다(gl_sdf_test_d5e01a4c_20261209/summary.txt). v2 는 고친 실행기로 처음부터 19/19. 판정은 세 corner 모두 19/19 여야 PASS 이고, 예측이 FAIL 3 이라는 이유로 실패를 통과로 세지 않음(NOTE_F_prediction.md, 지휘 도장) |
| fast_G4 | TESTS=3 PASS=3 FAIL=0 rc=0 (0) | 8551 | taehyun | PASS | 맞음 | TESTS=3 PASS=3 FAIL=0 rc=0 (0) |  |
| fast_T1 | NO_SUMMARY rc=0 (0) | 61 | taehyun | PASS | 결과 없음 | TESTS=2 PASS=2 FAIL=0 rc=0 (0) | 결과 없음: 목록의 시험 이름 test_dly_sdf 가 test_dly.py 에 없어 0 개가 돎(NO_SUMMARY, 61 s). v2 T1fix 와 같은 두 시험 이름으로 T1fix 줄에서 다시 돎 |
| typ_T1 | NO_SUMMARY rc=0 (0) | 61 | taehyun | PASS | 결과 없음 | TESTS=2 PASS=2 FAIL=0 rc=0 (0) | 결과 없음: 목록의 시험 이름 test_dly_sdf 가 test_dly.py 에 없어 0 개가 돎(NO_SUMMARY, 61 s). v2 T1fix 와 같은 두 시험 이름으로 T1fix 줄에서 다시 돎 |
| slow_T1 | NO_SUMMARY rc=0 (0) | 61 | linux-mini | PASS | 결과 없음 | TESTS=2 PASS=2 FAIL=0 rc=0 (0) | 결과 없음: 목록의 시험 이름 test_dly_sdf 가 test_dly.py 에 없어 0 개가 돎(NO_SUMMARY, 61 s). v2 T1fix 와 같은 두 시험 이름으로 T1fix 줄에서 다시 돎 |
| typ_T2 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 10600 | linux-mini | PASS | 맞음 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) |  |
| slow_T2 | TESTS=1 PASS=0 FAIL=1 rc=2 (0) | 10479 | linux-mini | FAIL 1 | 맞음 | TESTS=1 PASS=0 FAIL=1 rc=2 (0) | 단언 nx <= 1.0 and pr <= 1.0 (test_usb_fs_fw_fine_sdf_pb) 초과, (nx, pr) ns: v1 d5e01a4c (1.072, 1.146), v2 a00336ae (1.288, 1.138), v4 4ea9936d (1.220, 1.040). 세 판 같은 단언, 본 등록 예측 FAIL 1 과 같음(지휘 확인 17:4x, v2 NOTE_slow_T2_compare.md) |
| slow_G1 | TESTS=4 PASS=4 FAIL=0 rc=0 (0) | 7225 | linux-mini | PASS | 맞음 | TESTS=4 PASS=4 FAIL=0 rc=0 (0) |  |
| fast_T2 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 4998 | taehyun | PASS | 맞음 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) |  |
| typ_G5 | TESTS=4 PASS=2 FAIL=2 rc=2 (0) | 6623 | linux-mini | FAIL 2 | 맞음 | TESTS=4 PASS=2 FAIL=2 rc=2 (0) | FAIL 2 = test_reset_sync 의 두 시험(u_core), v1 not_counted.txt 와 같음. 셈에서 뺌 |
| slow_G5 | TESTS=4 PASS=2 FAIL=2 rc=2 (0) | 6562 | linux-mini | FAIL 2 | 맞음 | TESTS=4 PASS=2 FAIL=2 rc=2 (0) | FAIL 2 = test_reset_sync 의 두 시험(u_core), v1 not_counted.txt 와 같음. 셈에서 뺌 |
| typ_G1 | TESTS=4 PASS=4 FAIL=0 rc=0 (0) | 7225 | linux-mini | PASS | 맞음 | TESTS=4 PASS=4 FAIL=0 rc=0 (0) |  |
| fast_G5 | TESTS=4 PASS=2 FAIL=2 rc=2 (0) | 6741 | linux-mini | FAIL 2 | 맞음 | TESTS=4 PASS=2 FAIL=2 rc=2 (0) | FAIL 2 = test_reset_sync 의 두 시험(u_core), v1 not_counted.txt 와 같음. 셈에서 뺌 |
| fast_G1 | TESTS=4 PASS=4 FAIL=0 rc=0 (0) | 7343 | linux-mini | PASS | 맞음 | TESTS=4 PASS=4 FAIL=0 rc=0 (0) |  |
| typ_G9 | TESTS=3 PASS=3 FAIL=0 rc=0 (0) | 4515 | linux-mini | PASS | 맞음 | TESTS=3 PASS=3 FAIL=0 rc=0 (0) | 세 시험이 gate level 에서 곧바로 돌아오는 측정 없는 PASS(skip_gl), v1·v2 처럼 셈에서 뺌 |
| fast_G9 | TESTS=3 PASS=3 FAIL=0 rc=0 (0) | 2108 | taehyun | PASS | 맞음 | TESTS=3 PASS=3 FAIL=0 rc=0 (0) | 세 시험이 gate level 에서 곧바로 돌아오는 측정 없는 PASS(skip_gl), v1·v2 처럼 셈에서 뺌 |
| slow_G9 | TESTS=3 PASS=3 FAIL=0 rc=0 (0) | 2107 | taehyun | PASS | 맞음 | TESTS=3 PASS=3 FAIL=0 rc=0 (0) | 세 시험이 gate level 에서 곧바로 돌아오는 측정 없는 PASS(skip_gl), v1·v2 처럼 셈에서 뺌 |
| slow_G8_add3 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 31017 | fpga-work | PASS | 맞음 | - | ADD3: 고친 USB 시험(fixed_test 3825d7db, 4ae99db8), 세는 조건은 DECISION_oe_rule_director*.md 와 로그의 OLDRULE 줄 |
| fast_G8_add3 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 30903 | fpga-work | PASS | 맞음 | - | ADD3: 고친 USB 시험(fixed_test 3825d7db, 4ae99db8), 세는 조건은 DECISION_oe_rule_director*.md 와 로그의 OLDRULE 줄 |
| typ_G8_add3 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 30876 | fpga-work | PASS | 맞음 | - | ADD3: 고친 USB 시험(fixed_test 3825d7db, 4ae99db8), 세는 조건은 DECISION_oe_rule_director*.md 와 로그의 OLDRULE 줄 |
| slow_G7_add3 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 19518 | fpga-work | PASS | 맞음 | - | ADD3: 고친 USB 시험(fixed_test 3825d7db, 4ae99db8), 세는 조건은 DECISION_oe_rule_director*.md 와 로그의 OLDRULE 줄 |
| fast_G7_add3 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 19024 | fpga-work | PASS | 맞음 | - | ADD3: 고친 USB 시험(fixed_test 3825d7db, 4ae99db8), 세는 조건은 DECISION_oe_rule_director*.md 와 로그의 OLDRULE 줄 |
| typ_G7_add3 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 19264 | fpga-work | PASS | 맞음 | - | ADD3: 고친 USB 시험(fixed_test 3825d7db, 4ae99db8), 세는 조건은 DECISION_oe_rule_director*.md 와 로그의 OLDRULE 줄 |
| slow_G6_add3 | TESTS=4 PASS=4 FAIL=0 rc=0 (0) | 14270 | taehyun | PASS | 맞음 | - | ADD3: 고친 USB 시험(fixed_test 3825d7db, 4ae99db8), 세는 조건은 DECISION_oe_rule_director*.md 와 로그의 OLDRULE 줄 |
| fast_G6_add3 | TESTS=4 PASS=4 FAIL=0 rc=0 (0) | 13607 | taehyun | PASS | 맞음 | - | ADD3: 고친 USB 시험(fixed_test 3825d7db, 4ae99db8), 세는 조건은 DECISION_oe_rule_director*.md 와 로그의 OLDRULE 줄 |
| typ_G6_add3 | TESTS=4 PASS=4 FAIL=0 rc=0 (0) | 13726 | taehyun | PASS | 맞음 | - | ADD3: 고친 USB 시험(fixed_test 3825d7db, 4ae99db8), 세는 조건은 DECISION_oe_rule_director*.md 와 로그의 OLDRULE 줄 |
| fast_T1fix | TESTS=2 PASS=2 FAIL=0 rc=0 (0) | 5478 | taehyun | PASS | 맞음 | - | ADD3: T1 의 시험 이름을 test_dly_sdf_output_taps, test_dly_sdf_input_taps 로 고친 run |
| typ_T1fix | TESTS=2 PASS=2 FAIL=0 rc=0 (0) | 5778 | taehyun | PASS | 맞음 | - | ADD3: T1 의 시험 이름을 test_dly_sdf_output_taps, test_dly_sdf_input_taps 로 고친 run |
| slow_T1fix | TESTS=2 PASS=2 FAIL=0 rc=0 (0) | 5598 | taehyun | PASS | 맞음 | - | ADD3: T1 의 시험 이름을 test_dly_sdf_output_taps, test_dly_sdf_input_taps 로 고친 run |
| slow_G2 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 11988 | taehyun | PASS | 맞음 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) ADD2 | ADD4: test_sdf_tight_hold, tight_extra.py 에 _tight_v4(4ea9936d hold_ffs 중 probe4 에서 0 회였던 u_dly on_q[4], u_pblock1.tq0[3], smpr[3], start3[9])를 더한 판. 판정은 12 개 모두 D 변화 1 회 이상(PREREG_sdf_v4 3 절). 07:44 probe4 뒤 9 시간 빠졌던 항목 |
| typ_G2 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 12049 | taehyun | PASS | 맞음 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) ADD2 | ADD4: test_sdf_tight_hold, tight_extra.py 에 _tight_v4(4ea9936d hold_ffs 중 probe4 에서 0 회였던 u_dly on_q[4], u_pblock1.tq0[3], smpr[3], start3[9])를 더한 판. 판정은 12 개 모두 D 변화 1 회 이상(PREREG_sdf_v4 3 절). 07:44 probe4 뒤 9 시간 빠졌던 항목 |
| fast_G2 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) | 12351 | taehyun | PASS | 맞음 | TESTS=1 PASS=1 FAIL=0 rc=0 (0) ADD2 | ADD4: test_sdf_tight_hold, tight_extra.py 에 _tight_v4(4ea9936d hold_ffs 중 probe4 에서 0 회였던 u_dly on_q[4], u_pblock1.tq0[3], smpr[3], start3[9])를 더한 판. 판정은 12 개 모두 D 변화 1 회 이상(PREREG_sdf_v4 3 절). 07:44 probe4 뒤 9 시간 빠졌던 항목 |
| typ_F | TESTS=19 PASS=19 FAIL=0 rc=0 (0) | 15250 | taehyun | PASS | 맞음 | - | ADD5: v2 의 처음 구성을 물려받은 목록에서 빠졌던 run(PREREG_sdf_v4_ADD5_typF.md 19:50:20 도장). 판정 19/19, sdf_errors 0. PASS 가 아니면 v4 SDF 판정은 PASS 가 아님. 예측 PASS. F 예측의 출처는 F 줄과 NOTE_F_prediction.md |

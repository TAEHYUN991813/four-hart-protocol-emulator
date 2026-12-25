<!-- v4 SDF 추가 등록 ADD3: 고친 USB 시험으로 G6·G7·G8 세 corner, 이름을 고친 T1 세 corner (sub3, 2026-12-23 14:20, 지휘 결정의 배치. 초안은 DRAFT_PREREG_sdf_v4_ADD3.md) -->
# v4 SDF ADD3: 고친 USB 시험과 T1 이름 정정

## 1. 무엇을 돌리는가
- 고친 USB 시험: sub2 가 등록한 usb_oe_skew/fixed_test/ 의 test_usb_fs.py(sha256 3825d7dbfd30582ef6c241f52b7bfb2fb668c15ae6443ef9ad48a13993dd8c95)와 test_usb_pb_fw.py(sha256 4ae99db80e6823adc9e28e79493cbdf17e7a8d63040ac22e73dbcb77930161ae)입니다. 규칙과 세는 조건은 GATE/v3v4_20261222/usb_oe_skew/DECISION_oe_rule_director.md 와 _A1.md(OTS)를 따릅니다. 로그의 OLDRULE 줄로 옛 규칙의 결과도 함께 봅니다.
- 이 두 파일만 v4 트리(9cae4381)의 test/ 와 다릅니다. 실행기는 local_gl_tc_pf_v4_add3.sh(이 PC)와 remote_gl_tc_pf_taehyun_v4_add3.sh(taehyun)입니다. 둘 다 원래 실행기의 사본이고, 시험 사본 뒤에 두 파일을 바꿔 넣고 sha256 이 위 값과 다르면 run 을 시작하지 않습니다(run 폴더의 fixed_test.sha256). 넷리스트, SDF, 이름표(nl_names_4ea9936d.py), 판정은 ADD1·ADD2 와 같습니다.
- 대상은 turn_judge 에 닿는 여섯 시험이 든 G6(넷), G7, G8 을 세 corner 씩 돌린 9 run 입니다. 호출 그래프로 세었고, T2 와 다른 묶음은 닿지 않습니다.
- 예측: 9 run 모두 PASS 입니다. 틀린 예측도 그대로 적습니다.

## 2. T1 이름 정정
- v4 목록의 T1 세 run 은 시험 이름이 test_dly_sdf 였습니다. test_dly.py 에는 test_dly_sdf_output_taps 와 test_dly_sdf_input_taps 만 있어, 시험 0 개로 61 초 만에 NO_SUMMARY 로 끝났습니다(fast_T1 14:10:27, typ_T1 14:13:27, slow_T1 14:17:15). 결과가 없는 것이고, 표에는 그대로 남깁니다.
- v2 의 T1fix 와 같은 두 시험 이름으로 세 corner(fast_T1fix, typ_T1fix, slow_T1fix)를 다시 돌립니다. 실행기는 원래의 remote_gl_tc_pf_taehyun_v4.sh 입니다(USB 시험과 무관). 예측은 2 시험 PASS 입니다.
- 35 run 의 시험 이름을 모두 시험 파일과 맞춰 보았고(지휘), 이름이 맞지 않는 것은 T1 셋뿐이었습니다.

## 3. 배치 (지휘 결정)
- 이 PC(fpga-work, 코어 0-9): slow_G8, fast_G8, typ_G8, slow_G7, fast_G7, typ_G7 여섯을 문턱 없이 한꺼번에 띄웠습니다(start_add3_local.sh, 14:14:36~14:17:06 에 30 초 간격). 실행 폴더는 sdf_v4/local_runs/gl_sdf_v4_4ea9936d_add3/ 입니다.
- taehyun: slow_G6, typ_G6, fast_G6, 이어서 fast_T1fix, typ_T1fix, slow_T1fix, 맨 뒤에 v2 typ_F(sdf_v2/PREREG_sdf_v2_ADD5_typF.md, 그 도장이 있어야 시작)입니다. 동시 5 미만일 때 15 초 간격으로 확인해 넣습니다(queue_add3_th.sh). 지금 도는 taehyun 대기열의 turn_judge 와 무관한 run 은 그 뒤에 들어갑니다.
- linux-mini: ADD3 를 넣지 않습니다(v2 fast G7 과 sub2 의 측정이 먼저).

## 4. 멈춘 run
- 옛 판정 규칙의 run 가운데 linux-mini 의 fast_G8, typ_G8, slow_G8(13:49:32 부터 SIGSTOP)과 slow_G6 을, ADD3 가 시작된 것을 확인한 뒤 14:15:46 에 끝냈습니다(SIGTERM 뒤 SIGCONT, 제가 띄운 vvp 만, 작업 폴더로 확인). 결과표에는 "멈춤(옛 판정 규칙, ADD3 로 다시 돎)" 으로 적고, 그때의 줄을 옆에 둡니다. PASS 나 FAIL 로 세지 않습니다.
- 옛 fast_G6(linux-mini)과 typ_G6(taehyun)은 15 시 무렵 끝나므로 끝까지 둡니다.

## 5. 도장 시각
- 이 등록문은 ADD3 run 이 시작된 뒤(14:21:40)에 도장을 찍었습니다(시작 뒤에 찍음). 규칙과 고친 시험 파일은 시작 전인 14:11:58 에 sub2 의 도장(usb_oe_skew/fixed_test, SHA256SUMS_perline_sub2.txt.ots)으로 고정되었고, 이 문서는 그 배치와 T1 정정을 적은 것입니다.

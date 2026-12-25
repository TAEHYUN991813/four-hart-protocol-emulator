<!-- v4 SDF 추가 등록 ADD4: G2(test_sdf_tight_hold) 세 corner, 4ea9936d hold_ffs 열두 개를 모두 움직이는 자극을 더한 판 (sub3, 2026-12-23, 지휘 지시 16:5x) -->
# v4 SDF ADD4: G2 test_sdf_tight_hold

## 1. 빠뜨린 일
- 본 등록(PREREG_sdf_v4, 06:19:45 도장)은 G2 세 corner 를 빼고, 지연 0 probe4 결과를 본 뒤 ADD1 에서 등록한다고 적었습니다(4 행, 31 행).
- probe4 는 07:44 에 8/12 로 끝났습니다. 0 회였던 넷은 u_dly.g_pin[0].u_in.on, u_pblock1.tq0[3], u_pblock1.smpr[3], start3[9] 입니다. NOTE_progress.md 11 행에 "자극 보강 필요(G2 ADD1 전)" 라고 적은 뒤 이어진 일이 없었고, ADD1~ADD3 과 결과표에도 G2 가 없었습니다. 지휘가 16:5x 에 찾았습니다. 약 9 시간 빠졌습니다.
- 표에 없는 항목은 보이지 않았습니다. 이제 결과표(sdf_v4_table.py)에 slow_G2, typ_G2, fast_G2 를 등록 전부터 "아직" 으로 둡니다.

## 2. 고친 시험
- test/tight_extra.py 한 파일만 v4 트리(9cae4381)와 다릅니다. 원본 sha256 3d75a42a2b77a30b6eac9ce0b6654befcea1a871c52fe420df8029ca3bbef373, 고친 판(g2_add4/fixed_test/tight_extra.py) sha256 e438c928728ddca303897cd9507d437c570cc60c463b86f14ca40f2efe7c53db.
- 바뀐 것: _tight_extra 끝에 _tight_v4 를 부릅니다. 기존 자극과 단언은 그대로이고(diff 에서 지운 줄은 머리 주석 한 줄뿐), 단언 하나(_tight_v4 펌웨어의 끝 표지 0x5A)를 더했습니다. test_sdf.py 는 바꾸지 않았습니다.
- _tight_v4 의 자극(넷 각각의 원인은 자극이 없던 것입니다):
  - u_dly on_q[4](이름표 u_dly.g_pin[0].u_in.on): core 0 hart 0 이 P0 를 0 으로 둔 채 dlyw 4 에 0x85 와 0 을 번갈아 세 번 씁니다. 입력 line 은 enable, 보정 범위 안, 입력이 멈춤일 때만 켜집니다. 지연 0 에서는 보정값이 NT(46)로 범위(12~45) 밖이라 켜지지 않습니다. 이름표나 도달 불가 상태의 문제가 아니라 지연 0 모의의 성질이고, RTL(tap_ps)과 SDF 에서는 켜집니다.
  - u_pblock1.smpr[3]: core 1 hart 2 가 SMP 에 8 과 0 을 씁니다(_tight_more 는 4 와 0 만 써서 bit 3 이 늘 0).
  - u_pblock1.tq0[3]: hart 2 가 TXD 에 0x18 과 0 을 넣고 매번 CMD bit 0(TX flush)으로 쓰기 포인터를 0 으로 돌립니다. 0x18 은 어느 비트 순서에서도 bit 3 이 1 입니다.
  - start3[9]: host 의 START3 두 바이트({b1[1:0], b2})로 0x200 과 0 을 세 번 씁니다.
- 실행기: remote_gl_tc_pf_taehyun_v4_add4.sh(remote_gl_tc_pf_taehyun_v4.sh 사본). 시험 사본 뒤 고친 tight_extra.py 로 바꾸고 sha256 이 위 값과 다르면 멈춥니다. 이름표는 nl_names_4ea9936d.py(본 등록과 같음).

## 3. 등록 전 확인 (결과 판정이 아닌 자극 확인)
- RTL(이 PC, _tight_v4 만): 네 레지스터의 0/1 변화 수 on_q[4] 5, tq0[3] 5, smpr[3] 5, start3[9] 6, 끝 표지 0x5A, 12 s.
- 지연 0 netlist 4ea9936d(이 PC, _tight_v4 만, 열두 D 핀): tq0[3] 11, smpr[3] 11, start3[9] 11, u_host.tx_sr[4] 11, u_in.on 0(위 이유), 나머지 7 개 0(기존 자극이 움직이는 것들, probe4 8/12). 101 s, PASS.
- SDF 세 corner(이 PC, _tight_v4 만): 등록할 때 아직 도는 중이고 결과를 보지 않았습니다(지휘 지시 17:4x: G2 가 v4 판정의 끝 시각을 정하므로 먼저 시작). 결과는 나중에 결과 문서에 적습니다. u_dly on_q[4] 가 움직이지 않으면 그때 도는 G2 를 멈추고 그 사실을 공개한 뒤 고친 판을 새로 등록합니다.
- 이 확인들은 고친 판 e438c928 로 했습니다. 기록: GATE/_scratch_sub3_20261223/g2v4_rtl, g2v4_zd, g2v4_sdf_{slow,typ,fast} 의 run.log.

## 4. run, 판정, 예측
- run: G2 세 corner(slow_G2, typ_G2, fast_G2), test_sdf.test_sdf_tight_hold 하나씩.
- 판정: 본 등록 3 절 그대로입니다. run PASS 는 rc 0, FAIL 0, sdf_errors 0 이고, hold 판정은 표의 12 개 모두 0 과 1 사이 D 변화가 1 회 이상(시험의 단언)입니다. 그 밖의 것(SKIP, timeout, NO_SUMMARY, DEAD)은 PASS 가 아닙니다.
- 예측: 세 run 모두 PASS 입니다. 틀린 예측도 그대로 적습니다.

## 5. 배치와 끝 시각
- taehyun, nice 10, Jane 전체(돌고 있는 vvp 와 증명, 멈춘 것 제외) 8 개 이하. 대기열 queue_add4_th.sh 가 직접 셉니다. fast_G2 를 도장 직후에 넣고, typ_G2, slow_G2 는 자리가 날 때마다 하나씩 넣습니다.
- 시간: v2 의 G2 는 21,522~25,514 s(linux-mini)였습니다. _tight_v4 는 모의 시간 약 0.26 ms 를 더합니다.

## 6. 시작 조건
- 이 파일과 PREREG_sdf_v4_ADD4.sha256(이 파일, 고친 tight_extra.py, 실행기의 sha256)에 OTS 도장을 찍은 뒤에만 시작합니다.

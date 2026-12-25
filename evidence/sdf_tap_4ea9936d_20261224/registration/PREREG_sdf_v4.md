<!-- v4 netlist 4ea9936d 의 SDF gate-level 시험 38 run 사전 등록: 시험 목록과 판정은 v2(PREREG_sdf_v2 + ADD1~ADD4)와 같고, 예측은 run 마다 v2·v1 결과 (sub3, 2026-12-23) -->
# PREREG sdf_v4: v4 netlist SDF gate-level 시험

상태: 본 등록은 G2 를 뺀 35 run 입니다(지휘 12-23 06:17). G2 세 corner 는 지연 0 probe4 결과를 본 뒤 ADD1 에서 등록하고, 그 전에는 시작하지 않습니다. 도장 전에는 어떤 run 도 시작하지 않습니다.

## 1. 대상
- 트리: 07_WT/v4_harden_20261223, HEAD 9cae4381(지휘의 a637e2c4 는 문서만 다름), src 8c316b21, RTL_REV 0x10.
- netlist: runs/wokwi/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v, MD5 4ea9936daf2a317227903dccd9ae67ff. G4 통과(지휘, 12-23 05:53: HARD_GATE PASS, precheck 10/10, GL 19/19, GDS 54fab8aa).
- SDF: runs/wokwi/final/sdf 의 nom_slow_1p08V_125C, nom_typ_1p20V_25C, nom_fast_1p32V_m40C.
- 이름표: nl_names_4ea9936d.py(sha256 5444ce36d2fff77d…). `python3 nl_names_4ea9936d.py <netlist>` 가 NL_NAMES PASS(30 FF, 2 넷)이고, 대조로 a00336ae 표를 대면 FAIL 입니다. hold_ffs 는 12 개입니다: d5e01a4c 규칙의 9 개(fast hold 경로 1~6 위, 범주 u_host.tx_sr[4] 21 위, u_shm.xq[2] 128 위, u_core.crcB[8] 184 위)에, 7~9 위(u_sym.tq1[2], u_sym.tsr[2], start3[9])를 더했습니다(지휘 결정). 순위는 hold_rank_4ea9936d.txt 입니다.

## 2. 실행기
- linux-mini: remote_gl_tc_pf_v4.sh(sdf_v2/remote_gl_tc_pf.sh 사본), taehyun: remote_gl_tc_pf_taehyun_v4.sh(sdf_taehyun/remote_gl_tc_pf_taehyun.sh 사본).
- 사본과 원본의 차이는 둘뿐입니다. (1) ADD1 portfix 대신 "gate_level_netlist.v 의 assign 문이 0 개" 를 확인하고, 아니면 멈춥니다. 4ea9936d 에는 assign 이 0 개입니다(a00336ae 는 2 개였고, 그것이 sdf_errors 2 의 원인이었음). (2) STAGE_ONLY=1 이면 준비만 하고 끝납니다(지연 0 확인용).
- 대기열: queue_v4_lm.sh(linux-mini 전체 vvp 14 미만일 때 2 분 간격), queue_v4_th.sh(taehyun 동시 5 미만일 때). 목록은 queue_v4_lm_list.txt(20 개), queue_v4_th_list.txt(15 개)이고, 한 run 은 한 목록에만 있습니다. queue_v4_th.sh 는 v2 의 taehyun 대기열(queue8c 5 개)이 모두 시작한 뒤에만 넣습니다. linux-mini 의 v2 대기열(queue7c 17 개, queue9 8 개)은 모두 시작했습니다.
- REPO 는 모든 run 이 v4 트리입니다. v4 트리에는 4c3c5595(_changes01, _tight_extra)가 이미 들어 있어, v2 의 add2 처럼 따로 둘 판이 없습니다.

## 3. run 과 판정
- run: v2 와 같은 38 개 가운데 G2 세 개를 뺀 35 개입니다(sdf_v2/jobs.txt, expanded.txt). T1, T2, G1, G3~G10 은 세 corner 씩이고, F(test.py 전체)는 fast 와 slow 입니다.
- run PASS: rc 0, FAIL 0, sdf_errors 0. 그 밖의 것(SKIP, timeout, NO_SUMMARY, DEAD)은 PASS 가 아니고 결과 그대로 적습니다.
- ADD4 와 같이, G2 의 hold 판정은 표의 12 개 모두 0 과 1 사이의 변화가 1 회 이상인지로 봅니다(test_sdf_tight_hold 의 단언).
- 실행 장소를 바꾸는 일은 v2 ADD3d 처럼 이유와 목록을 적고 도장을 찍은 뒤에만 합니다.

## 4. 예측 (run 마다; v2 결과가 있으면 v2, 없으면 v1)
- FAIL 이 있을 것으로 예측하는 run:
  - slow_T2: TESTS=1 FAIL=1 (v1·v2 같음: USB 송신 지터 단언 nx ≤ 1.0 초과, sdf_v2/NOTE_slow_T2_compare.md).
  - G5 세 corner: TESTS=4 PASS=2 FAIL=2. 두 시험이 RTL 내부 이름 u_core 를 읽어 게이트에서 적용할 수 없습니다. v2 의 세 corner run.log 모두에서 같은 `AttributeError: tb.user_project contains no child object named u_core` 를 sub3 가 직접 보았습니다(slow 5272·41600 행, typ 5276·41604 행, fast 5272·41600 행; sdf_v2/SDF_RESULT_NOTES_sub3.md).
  - G3 세 corner: TESTS=5 PASS=4 FAIL=1 (v1 같음; v2 결과가 끝나면 그 원인을 비교 칸에 적음).
  - F fast·slow: TESTS=19 FAIL=3 (v1 같음; v2 F 결과는 비교 칸에 적음).
- 나머지 run: 모두 PASS 이고, 시험 수는 v2 와 같습니다.
- G2 세 corner: 이 등록에 넣지 않습니다(ADD1).
- 틀린 예측도 그대로 적습니다.

## 5. 배치와 끝 시각 (schedule_v4.py, schedule_v4.txt)
- 긴 run 을 먼저 둡니다. 시간 추정은 v2 고친 판의 실측(T1, T2, G1, G5, G9)을 쓰고, 없으면 v1 실측(linux-mini)을 씁니다. taehyun 은 linux-mini 의 0.8 배로 셉니다(v2 typ_G8: taehyun 28,082 s, v1 linux-mini 35,777 s).
- 자리: linux-mini 10(vvp 14 한도에서 v2 꼬리와 다른 일을 뺀 값), taehyun 5. 실제로는 v2 run 이 하나 끝날 때마다 하나씩 들어가므로, 시작이 늦어지는 만큼 끝도 늦어집니다.
- 계산 결과: 35 run, linux-mini 기준 시간 합 178.3 h, 모든 자리가 함께 비었다고 보면 시작 뒤 약 11.7 h 에 끝납니다. 가장 늦게 끝나는 것은 linux-mini 의 fast_G1, fast_G5, slow_T1 입니다.
- 첫 줄(시작 0 h): linux-mini 에 G8 세 개, G7 세 개, G6 slow·fast, G10 typ·fast, taehyun 에 G10 slow, G6 typ, G4 slow, G3 slow·fast.

## 6. 시작 조건
- G4 통과(충족), v2 SDF 종료 또는 지휘의 허락(두 PC 의 자리가 비고 v2 에 더 넣을 run 이 없을 때, v2 run 을 늦추지 않는 범위), 이 문서의 도장.

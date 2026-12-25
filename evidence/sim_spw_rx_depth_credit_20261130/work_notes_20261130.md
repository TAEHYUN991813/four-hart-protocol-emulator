# STEP4A B 계열 rebase 작업 노트 (sub3 의 rebase agent)

## 배경
- 2859ef8b 위 초안 B0, B1, B, B2(rxrate_split/commits)를 A2(3de51373) 위 sub3/spw_b 에 차례로 올림. 지휘 11-30 07:2x 순서 B0, B1, B, B2.
- 2859ef8b 와 3de51373 사이 firmware/spw_pb.pe 차이 없음(git diff 로 확인). 초안의 펌웨어 diff 는 그대로 적용됨. 초안 diff 는 B0 -> B1 -> B -> B2 사슬(각 diff 가 앞 것 위)이라 지휘 순서와 같음.
- 측정은 run.sh 로: spw_b/test 의 시험 파일 + SPW_PB_FW=fw/<커밋>.pe(사본, md5 를 로그 첫 줄에 남김).

## 결정
- (나) D 먼저 공백 닫기 문장은 B0 에 넣음(reset_slow 수치를 처음 고치는 커밋, A2 의 같은 줄).
- (가) NPKT 정의는 B1 에 넣음(A2 Known issue 의 'NPKT 9 instead of 8' 이 그 결함의 증상이고, 같은 줄을 B1 이 고침 문장으로 바꿈).
- A2 Transmit 줄의 'The guard comes in the next commit' 은 B0 뒤에는 틀림(가드는 세 번째 커밋 B). B0 에서 'a later commit' 으로 바꾸고 B 에서 거부 문장으로 바꿈.

## B0 사전 기록 (2026-11-30 07:38:35, 실행 전)
- 펌웨어 645 words (peasm, 적용 직후 실측).
- 예측: test_spw_pb_reset_slow PASS, 초안 B0 측정과 같게 16 cuts, 21 stops, 20 judged(D=S=1 2 개 모두 S 먼저, D 만 2, S 만 16), N/A 1, 서로 다른 stop->first fall 7 개. 근거: 초안 B0 문서 수치, 펌웨어 같음. 다만 A2 에서 시험 파일이 바뀌었으므로(판정 창은 11-28 변경) 다르면 시험 파일 차이 탓인지 확인.
- 예측: test_spw_pb_reset_slow_gaps PASS(판정 data bit 4 개 이상), D=S=1 stop 은 모두 S 먼저(D 먼저 0). stop 수는 A2(18 stops, 17 judged, 1 N/A)와 다를 수 있음(hart 1 에 명령 1 개 추가로 위상 이동) - 수치 예측은 하지 않음.
- 예측: test_spw_pb_rx_rate PASS(25 Mbit/s 에서 nerr 1, LERR 0x08).
- 예측: test_spw_pb_rx_rate_sweep(SPW_PB_SWEEP=1) PASS, 25 단계 모두 (1, 0x08).

## B0 결과 (07:39 ~)
- reset_slow PASS: 16 cuts, 21 stops, 20 judged(D=S=1 2 S 먼저, D 만 2, S 만 16), N/A 1, 7 시각. 사전 기록과 같음.
- reset_slow_gaps PASS: 18 stops, 17 judged, N/A 1, D=S=1 5 개 모두 S 먼저, D 만 9, S 만 3, 판정 data bit [2,3,4,6,7,8,9]. A2(2859ef8b 펌웨어) 기록 bits 2,5,6,8,9, D=S=1 10 개와 다름(위상 이동, 예측에서 수치는 안 적음).
- rx_rate PASS: {12.5: (0,0), 25.0: (1, 8)}.
- 문서: gaps 의 겨냥 정확도 문장('bit 5 holds 6 ...')은 지휘 지시대로 그대로 두고, 그 앞 수치를 '2859ef8b 에서 ...; 이 커밋에서 ...' 로 나눠 겨냥 문장이 2859ef8b 실행을 가리키게 함.

## B1 사전 기록 (2026-11-30 07:42:26, 실행 전; B0 커밋 전에 scratch 사본 tB1 에서 미리 돌림, 시험 파일 = B0 상태 + 초안 B1 시험)
- 펌웨어 fw_B1.pe = 초안 B1 펌웨어 + NPKT 머리 주석(동작 같음). 653 words.
- 예측: reset_slow PASS, 초안 B1 측정과 같게 16 cuts, 18 stops, 18 judged(D=S=1 4 개 모두 S 먼저, D 만 3, S 만 11), N/A 0, 6 시각.
- 예측: reset_slow_gaps PASS, D=S=1 모두 S 먼저. 수치 예측 없음.
- 예측: rx_rate PASS(25 Mbit/s 에서 (1, 0x08)).
- 예측: ring_flag_after_reset 이 fw_B1 에서 PASS, fw_B0 에서 FAIL(ring 자리 11, 재시작 뒤 256 번째 근처 N-Char 의 데이터 69 가 EOP).

## B1 결과 (07:43 ~ 07:45, scratch tB1)
- reset_slow PASS: 16 cuts, 18 stops, 18 judged(D=S=1 4 모두 S 먼저, D 만 3, S 만 11), N/A 0, 6 시각. 사전 기록과 같음.
- reset_slow_gaps PASS: 21 stops, 20 judged, N/A 1, D=S=1 9 모두 S 먼저, D 만 8, S 만 3, 판정 data bit [2,4,5,6,8,9].
- rx_rate PASS {12.5: (0,0), 25.0: (1, 8)}.
- ring_flag_after_reset: fw_B1 PASS(328/328), fw_B0 FAIL(첫 차이 index 255 = 256 번째 N-Char, ring 자리 11, data 69 -> EOP). 사전 기록과 같음.

## B 사전 기록 (2026-11-30 07:44:58, 실행 전; scratch tB = B1 시험 + 초안 B 시험)
- fw_B.pe = fw_B1 + 초안 B 펌웨어 변경. 653 words(hart 0 만 바뀜, 단어 수 = hart 1 끝).
- 예측: reset_slow PASS, 초안 B 측정과 같게 16 cuts, 16 stops, 10 judged(D=S=1 9 모두 S 먼저, D 만 1, S 만 0), N/A 6, 3 시각.
- 예측: gaps PASS, D=S=1 모두 S 먼저, 수치 예측 없음. rx_rate PASS.
- 예측: runl1_rejected 가 fw_B PASS(RUNL 1: RREJ 1, 간격 5 clock; RUNL 2: RREJ 0, 간격 2), fw_B1 FAIL(RREJ 0 또는 간격/오류).

## B 결과 (07:45 ~ 07:47, scratch tB)
- reset_slow PASS: 16 cuts, 16 stops, 10 judged(D=S=1 9 모두 S 먼저, D 만 1, S 만 0), N/A 6, 3 시각. 사전 기록과 같음.
- reset_slow_gaps PASS: 16 stops, 16 judged, N/A 0, D=S=1 7 모두 S 먼저, D 만 7, S 만 2, 판정 data bit [4,5,6,7,9].
- rx_rate PASS {12.5: (0,0), 25.0: (1, 8)}.
- runl1_rejected: fw_B PASS(RUNL 1 RREJ 1 간격 5, RUNL 2 RREJ 0 간격 2, 오류 0), fw_B1 FAIL(wait_both_run 시간 초과: state 1, nerr 5, 노드 disconnect 반복).

## B2 사전 기록 (2026-11-30 07:46:32, 실행 전; scratch tB2 = B 시험 + 초안 B2 시험을 바꾼 것)
- 지휘 결정: 버린 time-code 수를 상태로. 자리 0x10 NTDROP(data memory, DATA_R). 근거: 0x02~0x0C 상태와 공유(0x03~0x06), 0x0D~0x0F TX, 0x13 ERRQ, 0x15~0x18 hart 1 BCP 가 쓰임. 0x10~0x12, 0x14 비어 있음(펌웨어 .equ 와 절대 ld/st 전수 확인; ldx/stx 는 1:, 2: 쪽만). ledger 에 상태 주소 항목 없음. 쓰는 것은 hart 1 하나(부팅 때 0, 두 버림 자리에서 +1).
- ErrorReset 때 BCP 에 기다리던 time-code 를 지우는 것(5.5.7.2 b 1, 이전부터 있던 동작)은 세지 않음: 지휘 결정의 범위는 Run 밖에서 넣은 것. 보고에 적음.
- 시험 변경: 초안은 Ready 에서 0x2A 하나. 바꾼 시험은 Ready 에서 0x2A, 0x2B, 0x2C 셋을 넣고, NTDROP 이 Ready 에서 3, Run 에서 0x15 를 보낸 뒤에도 3 이어야 함(버린 수 = 넣은 수). 노드는 0x15 만 받아야 함.
- fw_B2.pe 665 words.
- 예측: timecode_outside_run 이 fw_B2 PASS(NTDROP 3, 3; bc [0x15]), fw_B FAIL(노드가 0x2A.. 를 받음, NTDROP 은 0x10 의 다른 값).
- 예측: reset_slow PASS. 수치는 h1_rst 가 길어져(jz 1 개 추가, 매 통과) 바뀔 수 있음; 초안 B2 수치 기록 없음 -> 수치 예측 안 함. gaps PASS(D=S=1 모두 S 먼저). rx_rate PASS.

## B2 결과 (07:48 ~ 07:50, scratch tB2)
- timecode_outside_run: fw_B2 PASS(Ready 에서 3 개 넣음, NTDROP 3 / 3, 노드 bc [0x15]), fw_B FAIL(노드 bc [0x2A, 0x2B, 0x2C, 0x15], NTDROP 0 / 0). 사전 기록과 같음.
- reset_slow PASS: 16 cuts, 16 stops, 9 judged(D=S=1 8 모두 S 먼저, D 만 1, S 만 0), N/A 7, 3 시각.
- reset_slow_gaps PASS: 16 stops, 15 judged, N/A 1, D=S=1 4 모두 S 먼저, D 만 9, S 만 2, 판정 data bit [2,3,6,8,9].
- rx_rate PASS {12.5: (0,0), 25.0: (1, 8)}.
- 07:5x sub3 요청: 보드 loop 문장(지휘 문구 그대로)을 B0 문서에 넣음(B0 커밋 전이라 amend/추가 커밋 없음, 순서 B0, B1, B, B2 그대로).
- B0 sweep PASS: 25 단계 모두 (1, 0x08), WALL 682 s. 사전 기록과 같음.

## 커밋과 마지막 관문 (07:5x ~ 08:2x)
- 커밋: 5f19f723 B0, fdc5b3c1 B1, 18a1fc04 B, fe58c912 B2 (sub3/spw_b, push 안 함). src 차이 0.
- 마지막 관문(scratch tB2, 펌웨어 fw_B2 = HEAD, 시험 파일은 HEAD 와 reset_slow docstring 두 줄만 다름): test_spw 전체 30 개 중 29 PASS, 1 SKIP(rx_rate_sweep, 기본 실행 밖). test_spw_pb_* 18 개(SPW_PB_SWEEP=1) 18 PASS. ledger_check PASS(627/1243/0), evidence_check PASS(3938, 0), struct_check PASS, generic_check 3de51373 대비 +0(ident 366, pin 12, mux 36, comment 202).
- 사후 변경 없음(모든 측정이 사전 기록의 판정과 같았고, 결과를 본 뒤 규칙이나 시험을 바꾸지 않음).

## B3 (지휘 추가 결정, sub3 경유) 사전 기록 (2026-11-30 08:20:42, 실행 전)
- 변경: h1_rst(h1_cd)에서 BCP 가 0 이 아니면 NTDROP +1(동작은 그대로, 세기만). hart 1 시작 때 BCP 도 0 으로 둠(부팅 때 data memory 의 BCP 가 0 이 아니면 h1_rst 가 헛세기 하므로). fw_B3.pe 672 words(B2 665 + 7).
- 남는 경로(세지 않음, 보고): hart 1 이 TXP 3 으로 넘겼지만 hart 0 이 아직 안 가져간 time-code, 그리고 hart 0 이 기호층 TX FIFO 에 넣었지만 선에 나가기 전 ereset 이 flush 한 time-code. 지휘 지시는 BCP 라 이 둘은 넣지 않음.
- 시험 test_spw_pb_timecode_dropped_at_reset: RUNL 16, 노드 패킷 100 바이트 echo 중, host 가 time-code 4 개(FIFO 4 칸)를 한 번에 넣고 BCP(0x16)를 읽어 0 이 아니면 바로 노드 선을 멈춤(cut). 4 라운드. 판정: 라운드마다 노드가 받은 수 + NTDROP 증가 = 4, 그리고 cut 때 BCP 가 0 이 아닌 라운드가 하나 이상.
- 예측: fw_B3 PASS. fw_B2 FAIL(BCP 를 본 라운드에서 받은 수 + 증가 = 3). 위험: cut 반응(약 1 us + ereset) 동안 BCP 의 값이 TXP 로 넘어가 기호층에서 flush 되면 B3 에서도 합이 3 이 될 수 있음 -> 그러면 위 '남는 경로' 가 실제로 생긴다는 뜻이므로 시험을 바꾸지 않고 그대로 보고.
- 덮임 표와 reset 수치: B3 펌웨어로 reset_slow, reset_slow_gaps 다시 잼. 수치 예측 없음(hart 1 의 h1_rst 길이가 바뀜). PASS, D=S=1 모두 S 먼저 예측. rx_rate PASS 예측.

## B3 1 차 결과와 시험 사후 변경 (2026-11-30 08:27:28)
- 1 차 설계(BCP 를 SPI 로 읽고 cut)는 fw_B3, fw_B2 모두 FAIL. 원인(디버그 트레이스 dbg_tcr2): host 의 DATA_R 한 번이 약 7 us 라 읽은 BCP 가 낡았고, cut 때 BCP 와 FIFO 는 비어 있었음(NTDROP 증가 0). 잃은 time-code 는 TXP 3 / 기호층(H unit) 쪽에서 flush 된 것 = 사전 기록의 '남는 경로' 가 실제로 생김.
- **사후 변경**: 시험을 바꿈. cut 을 칩 안에서 겨눔(hart 1 이 BCP 에 1 을 쓰는 clock 에 노드 선 멈춤, data memory 쓰기 감시 dm_req/dm_gnt/dm_we/dm_addr). 라운드마다 time-code 1 개, 8 라운드. 판정: BCP 가 ErrorReset 때 들고 있었는지(STATE 0 쓰기 뒤에 BCP 0 쓰기)를 쓰기 기록으로 정하고, NTDROP 증가 = 그 여부(1/0), 들고 있던 라운드 1 개 이상. 원래 '받은 수 + 증가 = 넣은 수' 는 TXP/기호층 손실 때문에 B3 에서도 성립하지 않으므로 버림.
- 새 예측(실행 전): fw_B3 PASS(들고 있던 라운드 여럿, 증가 1), fw_B2 FAIL(들고 있던 라운드에서 증가 0).

## B3 시험 2 차 사후 변경과 최종 사전 기록 (2026-11-30 08:36:05)
- 2 차 설계(BCP 1 쓰기에 cut, time-code 1 개)도 fw_B3/fw_B2 모두 BCP 를 든 라운드 0(판정 불가). 원인(dbg_tcr3): cut 부터 STATE 0 까지 3.4 ~ 5.3 us 인데 TXP 의 N-Char 는 그 전에 빠져 BCP 가 넘어감. parity 주입, RUNL 32 로 바꿔도 같음(dbg_p_*, dbg_q_*).
- **사후 변경(최종 설계)**: RUNL 32, 라운드마다 time-code 4 개를 한 번에 넣어 1 번이 기호층 H, 2 번이 TXP(H 자리 기다림), 3 번이 BCP(TXP 기다림, time-code 하나 선에 나가는 시간 약 9 us)에 서게 하고, 3 번째 BCP 1 쓰기 clock 에 노드 parity 오류를 주입. 판정: NTDROP 증가 = (ErrorReset 때 BCP 에 있던 수) + (FIFO 에 남은 수 = 4 - ErrorReset 전 BCP 1 쓰기 수), 그리고 BCP 를 든 라운드 1 개 이상. 디버그 사본(tD)에서 fw_B3 통과, fw_B2 실패를 이미 봄(dbg_r_*: B3 8 라운드 모두 BCP 1 개, 증가 1; B2 증가 0). 그래서 아래 판정 실행은 확인 실행이고, 시험 설계는 사후임을 보고에 적음.
- 판정 실행 예측: test_spw_pb_timecode_dropped_at_reset fw_B3 PASS, fw_B2 FAIL. 이어 tree 에서 마지막 관문 + 덮임 표(reset_slow, reset_slow_gaps 를 B3 펌웨어로).
- 덮임 표 정의(실행 전): 두 선 = D = S = 1 에서 멈춘 stop 수, D 먼저/S 먼저 = 그중 먼저 떨어진 선, data 도중 = gaps 의 판정 stop 중 data 문자 안, 위상 수 = 두 시험의 판정 stop 의 'stop -> first fall' 서로 다른 값 수(합집합; A2 문서의 'different clocks of the 16-clock bit' 와 같은 셈).

## B3 결과와 inventory 접기
- 판정 실행(tree): timecode_dropped_at_reset fw_B3 PASS(8 라운드 BCP 1, 증가 1), fw_B2 FAIL(증가 0). 최종 설계 기준 예측과 같음.
- 관문(tree, 접기 전 내용과 시뮬 대상 파일 같음): test_spw 31 중 30 PASS 1 SKIP(sweep), test_spw_pb_* 19/19 PASS(SPW_PB_SWEEP=1). reset_slow 16/16/9/7(8 S 먼저, 1, 0), 3 시각; gaps 16/14/2, D=S=1 6 S 먼저, D 7, S 1, data bit 3,5,6,7,9, data 안 판정 9. 덮임 합: 판정 23, 두 선 14(S 먼저 14, D 먼저 0), 한 선 9, data 안 9, 시각 7.
- 커밋 B3 3f9eefc3. 지휘(sub3) 지시로 readme_numbers inventory 를 커밋마다 다시 만들어 git rebase --exec 로 접음(백업 branch sub3/spw_b_prefold_20261130 = 3f9eefc3). 접은 뒤 d2120eef, 94b0b641, 618cc2b3, b7bf44ba, dc1a15d1. 바뀐 것은 docs/numbers/first_screen.md 뿐(커밋마다 name-only 확인). 커밋마다 readme_numbers check PASS, doc_controls 23/23 PASS. HEAD 에서 ledger, evidence, struct PASS, generic +0.
- 앞으로 관문 목록: readme_numbers check, doc_controls 추가.

## pe_spw 제거 v5 준비 (sub3 지시, 커밋 안 함)
- worktree 07_WT/rm_spw_v5(branch sub3/rm_spw_v5, dc1a15d1). v4(4a86bb93002d)를 git apply --3way: 충돌 3 개(first_screen.md, overview.md, test_spw.py), 나머지 33 개 깨끗.
- overview: fw_files 154, hand-written 140(v4), fw_largest_words 672(B3). first_screen: inventory 로 다시 만듦.
- test_spw.py: HEAD 판에 변환기(scratchpad/v5_test.py)로 옛 장치 시험 11 개와 helper(TX/RX_PROG, rx_run, spw_words, boot_node, REG, SPW_CFG)를 빼고, v4 의 test_spw_pb_tx_line, pins_after_cfg, ABI 시험 둘, 머리말, chip_reg_prog, reset_order_run PB 전용화를 옮김. A/A2/B 의 PB 시험은 모두 HEAD 판 유지.
- RTL_REV: 코드 값 0x0A 유지 + <RTL_REV TBD> 표시(pe_host_spi.v 주석, test_status_ext), 문서 5 곳과 커밋 메시지 자리표시. spacewire.md 의 4a 제목에서 번호를 빼 anchor 를 바꾸고 architecture.md 링크를 고침(doclinks).
- spacewire.md: PB 줄들을 옛 장치 Limits 에서 PB Limits 로 옮김, 지운 시험 표에 tx_line_fast 행, PB 상태 줄에 NPKT 정의/RREJ/NTDROP, 672 words, reset_slow 행과 tx_line 행 수치는 이 판 측정값.
- 관문 PASS: test_spw 22+1 SKIP, pb 20/20(sweep), reset_release 4/4, status_ext 2/2, dual_role 9/9, readme_numbers, doclinks, doc_controls 23/23, ledger, evidence, struct; generic ident -26 pin -4 mux +0 comment -11.
- 산출: port_4a/remove_pe_spw_v5.diff(md5 755040768383), remove_pe_spw_v5_commit_msg.txt. v4 파일 그대로.

## B4 판독과 사전 기록 (2026-11-30 10:09:20, 실행 전)
- 판독 1(TXP/기호층 time-code): 펌웨어가 볼 수 있는 것 = (a) TXP 3(hart 1 자기 칸, h1_rst 에서 지우기 전에 읽음), (b) 기호층 H unit(TUS 0x94 bit 5 H ready, bit 4 H assembling = pe_sym h_v, h_asm; src/pe_sym.v 456). 볼 수 없는 것 = 이미 선에 올라간 unit(ESC 가 선에 있고 data 문자가 due 인 nx_v, 또는 shift 중): TUS 에 없음. 주의: ereset 첫 동작인 CTRL 0(tx_on 0)이 H 를 비우므로(pe_sym.v 70), TUS 는 그 전에 읽어야 함.
- 설계: hart 0 이 ereset 맨 앞에서 TUS 를 읽어 (H ready | assembling) 을 TDH(0x11)에 씀(STATE 0 쓰기 전). hart 1 이 h1_cd 에서 TXP 3 이면 +1, TDH 가 0 이 아니면 +1 후 TDH 0. hart 1 시작 때 TXP, TDH 도 0(부팅 때 헛세기 방지). 선에 올라간 unit 은 세지 않고 문서에 이 칩의 동작으로 적음.
- 예측: hart 1 단어 수 672 -> 약 687. hart 0 의 ereset 이 6 명령(240 ns) 늦게 선을 멈춤 -> reset 시험 수치가 바뀔 수 있음(수치 예측 없음), reset_* 와 errors(침묵 시간 17.46 ~ 21.55 us 안) PASS 예측.
- 시험: test_spw_pb_timecode_dropped_at_reset 의 판정을 넓힘(같은 겨냥): 기대 증가 = BCP 에 있던 수 + FIFO 에 남은 수 + ErrorReset 때 TXP 3 이었는지(0x0D 마지막 쓰기가 3) + tx_on 이 꺼지기 직전 pe_sym 의 h_v|h_asm. 그리고 TXP 또는 H 에 있던 라운드가 하나 이상. 예측: fw_B3 FAIL(TXP/H 몫이 안 셈), fw_B4 PASS.
- B4 시험 결과(scratch tB4, 판정 넓힌 시험): fw_B4 PASS(8 라운드 증가 3 = BCP 1 + TXP 1 + H 1, 라운드 6 은 FIFO 1 + BCP + TXP), fw_B3 FAIL(증가 1). 매 라운드 첫 time-code 는 선에 올라가 있다가 끊겨 노드가 받지 못했고 세지도 않음(세지 않는 경로, 문서에 적음). 사전 기록과 같음.
- 판독 2(K/V): 옛 pe_spw 의 K(종류: data/control/broadcast/오류)와 V(값)는 hart 가 읽는 장치 레지스터였고 host 에는 직접 보이지 않았음(host 는 펌웨어의 data memory 상태만 봄). PB 에서는 hart 가 RXN/SNL/SNH 로 RX FIFO 항목 하나(10 bit: flag, 값/종류, repeats)를 그대로 읽고, broadcast 는 ESC + data 두 항목으로 와 spw_pb.pe 가 합치며, parity 오류는 STAT, ESC 오류는 펌웨어가 판정. 같은 정보가 hart 에 있음 -> 기능 손실 아님, 칩 수준 시험이 항목별 순서를 레지스터로 읽지 않는 시험 범위 차이(항목별 수신 순서는 test_pe_sym 의 symbol-for-symbol 판정).

## 10 Mbit/s overflow 조사 사전 기록 (2026-11-30 10:54:22, 실행 전; 디버그 사본 tD2 만 씀, spw_b 의 B4 미커밋 변경은 그대로 둠)
- 관측: test_spw_pb_concurrent_pads 기준 실행(core 1 nop)에서 fw_B4 와 fw_B3+ereset 앞 nop 6 이 LERR 0x08 로 Run 을 떠남. fw_B3, B3+hart1 nop 2/13 은 PASS.
- 판별 1(trace): overflow 직전 4000 clock 의 hart 0 label 분포와 RXN pop 시각. 예측: hart 0 이 수신 외 경로(r_idle 의 송신/FCT 일, ck_ 검사)에 머무는 구간이 길어 RXN pop 간격이 문자 시간(1 us)을 여러 번 넘는 곳이 있음.
- 판별 2(기원): A2(=2859ef8b 펌웨어), B0, B1, B, B2, B3 각각 nop 0 과 nop 6. 예측: 위상 결함이 B 계열 전부터 있었다면 A2 nop 6 도 FAIL. 어느 쪽이든 결과대로 적음.
- 판별 3(폭): B3 에 ereset 앞 nop 0..12. 예측 없음(폭을 잼).
- (2026-11-30 11:01:00) 기원 1 차: nop6 에서 A2/B0/B1 PASS, B/B2/B3 FAIL(lerr 8). 위상 우연 가능 -> A2, B3 에 nop 0..12 훑기(실행 전 예측 없음, 처음부터 있던 결함이면 A2 에 FAIL 위상이 있음).
- 판별 1 결과(dbg_cp_tr2, B3 + ereset 앞 nop 6, RX over 플래그가 선 clock 에서 trace): PB RX FIFO 는 2 항목(rqc). 넘침 직전 push(rp_v)가 3471.52, 3471.92, 3472.32 us 로 400 ns 간격(10 Mbit/s 제어 문자 4 bit = 400 ns 가 둘 연달아, 데이터 뒤 EOP 와 FCT 처럼 서로 다른 제어 문자는 repeat 압축으로 합쳐지지 않음). hart 0 은 3471.50 의 RXN 확인(빈 FIFO) 뒤 r_idle -> t0 -> t0_g(송신 쪽 idle 일, 약 18 tick = 720 ns)에 있다가 3472.34 에 RXN 으로 돌아옴: 확인 간격 약 840 ns > 2 항목 x 400 ns = 800 ns. 세 번째 push 가 pop 보다 20 ns 먼저 와서 over. 예측(수신 외 경로가 문자 시간을 넘김)과 같은 꼴, 수치는 처음 얻음.
- (2026-11-30 11:16:08) 위상 훑기 결과: ereset 앞 nop 0..12 에서 A2 13/13 PASS, B3 FAIL 위상 1, 3, 6, 8, 11 (5/13). hart 0 의 Run 안 코드는 A2 와 B3 가 같음(차이는 부팅 RREJ 0 쓰기와 run_in 의 RUNL 검사 3 명령뿐). 그래서 B 의 회귀가 아니라 Run 진입 위상 차이로 보임 -> 판별: A2 에 run_in 앞 nop 1..12(Run 진입 위상만 옮김). 예측: 기구가 A2 코드에도 있으면 A2 에도 FAIL 위상이 생김.
- 기원 확정: A2 에 run_in 앞 nop 1..12(Run 진입 위상) -> nop 1 FAIL(lerr 8), 나머지 PASS. trace(dbg_tr_A2r1): push 3336.82/3337.22/3337.62 us(400 ns 간격), hart 0 은 r_idle -> t0 -> t0_g 에 있다가 3337.64 us 에 RXN. B3 와 같은 기구 -> 2859ef8b 펌웨어부터 있던 잠재 결함, B 계열 회귀 아님. main 에 보고(기원, 기구, 시험이 못 잡은 이유).
- B4 초안을 spw_b 의 git stash 로 옮김(stash@{0}, 지우지 않음). tree 는 dc1a15d1 깨끗.

## B5(RX FIFO 예산 고침) 사전 기록 (2026-11-30 11:30:27, 실행 전)
- 펌웨어 fw_B5.pe(B3 위): hart 0 idle 단계를 나눔. r_idle 의 PH 표 6 칸(t0 확인, tn N-Char, p4 검사, tm FCT, th1/th2 time-code 두 기호), t0 는 TXP 로 jtab(p3 / cn / cm / ch: 각 class 의 자리 확인 뒤 다음 PH). 동작(보내는 순서, 검사)은 그대로, 단계만 짧게. 672 words(hart 1 그대로).
- 정적 예산(rxn_gap.py, 1 명령 = 1 tick, 정지 없음 가정): run 의 RXN 에서 다음 RXN 까지 최대 19 tick(r_ctl->r_end->r_e1, EOP/EEP 한 개). idle 단계 최대 18(th2, cn/cm/ch, p4). B3 는 30(t1->q_u->q_bc time-code), 23(q_u FCT, t0_u), 21(t0 N-Char). 남는 것: re_w(ESC 뒤 data) 의 r_data 반복 경로 23 은 반복(copy)이 있어야 하는데 re_w 가 6 tick 마다 RXN 을 읽어 한 기호 시간(10 tick) 안에 꺼내므로 반복이 모일 수 없음(문서에 적음); r_data/r_e1 의 copy 마다 8/7 tick 은 기호 시간 10 tick 보다 짧음; Connecting 의 cn_* 경로 46 tick 은 FCT(같은 기호는 압축)와 Null(버려짐)만 오는 상태라 해당 없음(N-Char 는 오류).
- 시험 test_spw_pb_rx_phase(기본: h0 ereset nop 0/1/6, h0 run_in nop 1 = 기준판에서 실제 FAIL 한 위상; SPW_PB_PHASE=1: h0_ereset, h0_run_in, h1_boot, h1_rst x nop 0..12 = 52). 자극은 concurrent_pads 기준 실행과 같음. 판정: 3 패킷 echo 일치, 노드 오류 0, chip nerr 0, Run 유지, u_su.over 0. 기록: Run 진입 시각, 그 뒤 첫 push 의 clock 차이, full 경계(rfull && rpop_e && rp_v) 수.
- 시험 test_spw_pb_eop_eep_alternate(기본): 빈 패킷 16 개 EOP/EEP 교대 + 1 바이트 패킷, Null 없이. 판정: 모두 순서대로 돌아옴, 오류 0, Run 유지.
- 예측: fw_B5 에서 둘 다 PASS. fw_B3 에서 rx_phase 기본 FAIL(적어도 ereset 1, 6), eop_eep_alternate 는 FAIL 예측(서로 다른 제어 문자 10 tick 간격, B3 idle 최대 30 tick) - 아니면 그대로 적음.
- RX 를 자주 읽게 바뀌어 TX 가 굶는지: test_spw_pb_link(390 data echo 시간), tx_classes, errors(침묵 시간), rx_rate, disconnect, reset_* 로 확인(관문에서 전부).
- 다른 PB 펌웨어 점검(같은 예산): usb_fs_pb.pe(usb4b_fwm 91ac70e4), eth_pb.pe(eth4c_on0960 b8d62230), rmii_pb.pe(rmii4d 5e65b95d) 모두 RX FIFO 를 pop 하는 읽기(RXN, RXD)가 0 개. 수신은 line mode(unit 이 바이트를 frame buffer 에 직접 씀, erxon/erxw)라 2 항목 RX FIFO 예산이 해당하지 않음. usb 의 sur 3 개는 page 2 sel 26(frame rules) 같은 상태 읽기. 이 규칙으로는 결함 없음(파일 고치지 않음).

## B5 결과 1 과 사후 변경 (2026-11-30 11:44:18)
- rx_phase 기본: fw_B5 4/4 PASS(full 경계 0), fw_B3 3/4 FAIL(ereset 1, 6, run_in 1; lerr 8), B3 nop 0 PASS 는 full 경계 1 번(rpop_e 와 push 같은 clock). 사전 기록과 같음.
- eop_eep_alternate(빈 패킷 16 개 교대): fw_B5 FAIL(lerr 8) - 사전 기록과 다름. trace(dbg_alttr): push 1.0/0.4/0.4 us 반복(D, EOP, EEP), hart 0 항목당 처리 데이터 17, 제어 19 tick -> D C C 45 tick 에 55 tick, 지속하면 넘침. 수신 처리량 한계(위상 무관): D,EOP,EEP 반복은 B5/B3 모두 FAIL, 사이 데이터 2 개 이상(m=2,3)은 PASS. main 에 보고.
- **사후 변경**: 기본 시험을 '2 바이트 패킷(EOP) + 빈 패킷(EEP)' 8 쌍으로 바꿈(서로 다른 제어 문자 둘 연속, 쌍 사이 데이터 2 개). 지속 교대는 Limits 에 실측 한계로 적음. 예측: fw_B5 PASS; fw_B3 는 이 자극의 기본 위상에서 PASS 일 수 있음(위상 FAIL 은 rx_phase 가 맡음).
- 다음: rx_phase 전체(SPW_PB_PHASE=1, 52 위상) fw_B5 예측 전부 PASS.
- (2026-11-30 11:44:33) 옛 pe_spw + spw.pe 에 같은 자극(D C C 8 번, 빈 패킷 16 교대) 실행 전 예측: 옛 장치는 8 항목 ring 이라 D C C 는 받고, 빈 패킷 16 교대는 문서대로 경계(약 16 개)에서 넘칠 수 있음.
- 옛 pe_spw + spw.pe(spw_b tree, test_dbg_old_unit_ctrl_mix, 디버그 사본): D C C 8 번 PASS(nerr 0), 빈 패킷 16 교대는 10 개 뒤 lerr 8(8 항목 ring). -> D C C 지속은 PB 가 옛 장치보다 못함(사용자 결정 대상).
- 판독(가) 펌웨어 최선: 제어 문자 fast path(SNL 의 flag 를 먼저 보고 SNH 읽기, rrc 생략) 2 tick -> 제어 17, 데이터는 bit 7 을 다시 맞추느라 +1 = 18 -> D C C 52 tick(> 45). WP 저장을 idle 로 미루면(각 -1) 49 지만 지속 수신 중 hart 1 이 WP 를 못 봄(echo 와 FCT 계획 정지). 항목당 평균 15 tick 에는 닿지 않음.
- 판독(나) RTL: pe_su RX FIFO 2 -> 4 항목. 항목당 rq(8) + rqh(2) + rr(4) = 14 FF, +2 항목 28 FF, rwp/rrp 1 -> 2 bit(+2), rqc 2 -> 3 bit(+1): 약 +31 FF. pe_su.v 의 rq0/rq1/rqh/rr/rqc 줄 28 곳과 merge(rr_t), pop(rpop_e), rspace. 깊이가 설정 비트 없이 바뀜 -> PB 를 쓰는 모든 펌웨어의 overflow 시점이 늦어짐(기능 의미는 같음). dbg_rqc 포트 폭이 바뀌고 formal 5 개(pe_su_rxn_props: 'at most two entries' 와 held 식, pe_su_rxgate_props, pe_su_props, pe_su_pdbl_props, pe_coreiso_props)가 rqc/rq 를 참조해 고쳐야 함. equiv 기준선(src 변경)도 다시. 4f(BIT1CLK, TX shift)와 4d(LM-LANES, line feeder/TX FIFO)는 같은 pe_su.v 이지만 RX FIFO 블록과는 다른 영역으로 읽힘(4d 담당자 확인 필요).
- (2026-11-30 12:21:13) rx_phase 전체 52 위상 fw_B5 PASS(2170 s), full 경계 0. 첫 push 의 Run 진입 뒤 clock: h0_ereset 1579 ~ 1583(위상 바뀜), h0_run_in/h1_boot/h1_rst 는 모두 1583(입력 대비 위상은 같고 hart 안의 위상만 바뀜). 
- eop_eep_alternate(2 바이트 + 빈 EEP, 8 쌍): fw_B5, fw_B3 모두 FAIL(0 패킷, disconnect). 계산: 한 바퀴 선 시간 2x25 + 2x10 = 70 tick, 처리 17x2 + 19x2 = 72 tick -> 지속하면 넘침(디버그의 m=2 는 4 바퀴라 버팀). **사후 변경 2**: 3 바이트(선 95, 처리 89 tick)로 바꿈. 예측 fw_B5 PASS, fw_B3 위상에 따라.
- (2026-11-30 12:45:53) B5 관문 1 차(tree, fw_B5): test_spw 34 중 32 PASS, 1 SKIP, FAIL test_spw_pb_reset_slow_gaps(판정 data bit [3, 8, 9] < 4; 리셋 규칙은 다 지킴, 16 stops 13 judged, D=S=1 5 모두 S 먼저). 원인 판독: echo 가 빨라져(link RUNL 2 1635 -> 1485 us) 겨냥한 stop 9 개가 제어 문자 안에 떨어짐. 사전 등록 규칙이라 고치지 않고 main 에 선택지 3 개로 결정 요청. B5 미커밋. pb sweep 실행 중.

## reset_slow_gaps 겨냥 사후 변경 사전 등록 (2026-11-30 12:46:50, 실행 전) — **사후 변경**
- 1 차 결과(B5, 겨냥 그대로): FAIL, 판정 data bit [3, 8, 9] (지우지 않음, logs/b5g_spw_all.log).
- 지휘 회신은 (2) '마지막으로 본 data 문자 안의 bit' 였으나, 문자의 시작을 본 순간에는 cut 에서 stop 까지 지연 C(2.5 ~ 3.4 us)가 문자 길이(3.2 us)보다 길어 그 문자 안을 겨눌 수 없음. 그래서 뜻(겨냥이 data 문자에 떨어지게 함)에 맞춘 가장 가까운 규칙으로 등록: 마지막으로 본 data 문자 셋의 시작이 정확히 10 bit 간격일 때만(칩이 data 를 빈틈없이 보내는 중일 때만) 겨냥하고, 아니면 다음 문자를 기다림. 겨냥 식(두 문자 뒤 bit n, clock p, C 는 앞 cut 의 중앙값)과 판정(data bit 4 가지 이상), cut 16 개, SLOW_GAPS 표는 그대로. 이 어긋남은 보고에 적음.
- 예측: B5 PASS(4 가지 이상), B3(dc1a15d1 펌웨어) PASS, B5 + 심은 버그 spw_pb_no_reset(v4 controls 의 정의: 'jz er_c ; D = S = 0' -> 'jmp er_c', 리셋 bit 를 내지 않음) 에서 FAIL(caught: reset_judge fault).
- (2026-11-30 12:48:39) 새 겨냥 결과: B5 PASS(판정 data bit [3,4,5,6,7,8,9], 16 stops 14 judged, D=S=1 5 모두 S 먼저), B3 PASS([2,3,4,5,6], 15 judged, D=S=1 8), B5 + spw_pb_no_reset FAIL(caught: 'reset 0 ends at (…, 1, 0)'). 예측과 같음.

## B6(RX FIFO 2 -> 4) 사전 기록 (2026-11-30 12:49:36, 실행 전) — 근거: /home/th/agent_mail/jane/in/msg_4e32a96626ca.md (Hermes), 지휘/사용자 결정 12:4x
- FCT 판독(spw_pb.pe B5, tree): hart 1 이 FCT 를 계획합니다(552-554: 'the N-Chars held in the ring plus the receive credit planned stay at most 56, one FCT whenever 8 more fit', held = WP - RP, RP 는 hart 1 이 echo 로 넘긴 칸). hart 0 은 FCT 를 보낼 때 receive credit r4 += 8(tm 441, Connecting 301), N-Char 마다 r4 -= 1(r_data 334). 그래서 FCT 는 hart 0 의 RX FIFO 소비가 아니라 ring 의 빈칸(hart 1 의 echo 진행)에 묶여 있고, 송신 측은 링크 시작 때 56 N-Char, 이후 FCT 하나당 8 개를 선 속도로 보낼 수 있음. RX FIFO 안의 항목은 credit 계산에 들어가지 않음.
- 계산(10 Mbit/s, B5 처리: data 17, EOP/EEP 19, FCT 12 tick; 선: data 25, 제어 10): D C C 한 바퀴 도착 45 tick, 처리 55 tick -> 바퀴당 backlog +3 x (1 - 45/55) = +0.55 항목. 깊이 d 이면 첫 overflow 는 약 d / 0.55 바퀴 뒤: d=2 약 3.6 바퀴, d=4 약 7.3 바퀴(노드의 FCT 가 섞이면 더 빨라짐). credit 56 은 18.7 바퀴 분이라 링크 시작 직후의 burst 를 막지 못함. FCT 하나 분(8 N-Char = 2.7 바퀴) burst 의 backlog 는 약 1.5 항목이라 credit 이 묶는 정상 상태(ring 이 차서 FCT 가 echo 속도로만 나감)에서는 4 항목이 흡수할 수 있음. 즉 '지속 무손실' 은 ring 이 차서 credit 이 유량을 묶을 때만 성립할 수 있고, 시작 burst(56)는 깊이 4 로 흡수되지 않음(약 10 항목 필요).
- 'D C C 지속 자극'(test_spw_pb_ctrl_stream_known_limit (1), 8 바퀴 = 24 N-Char)은 흐름 제어를 지키는 자극이지만(노드는 credit 안에서 보냄) 시작 credit 56 안의 burst 라 FCT 가 유량을 묶지 않는 구간임.
- 예측(가장 싼 판별, scratch src 로 4 항목을 먼저 만들어 돌림): (1) D C C 8 바퀴는 4 항목에서 경계(약 7.3 바퀴에서 첫 overflow 예상) -> FAIL 쪽 예측, (2) 빈 패킷 16 교대: 제어 둘씩 10 tick, 처리 19 -> 항목당 +0.47, 4 항목이면 약 8 ~ 9 개 뒤 overflow -> FAIL 예측(옛 장치도 10 개 뒤 잃음). 2 항목(B5 그대로)은 둘 다 FAIL.
- (2026-11-30 12:49:47, 실행 전) 지휘 식으로 다시 적음: 지속 무손실 조건 'credit 창(바퀴) x 바퀴당 부족분 <= FIFO 깊이 x 항목 처리 시간'. credit 56 = 18.7 바퀴, 부족분 10 tick/바퀴(B5: 55 - 45), 항목 처리 약 18 tick. 좌변 187 tick. 깊이 4: 우변 72 -> 넘침, 첫 overflow 는 4 x 18 / 10 = 약 7.2 바퀴째. 깊이 2: 우변 36 -> 넘침, 약 3.6 바퀴째(B5 실측과 대조할 것). 넘치지 않는 깊이 >= 187/18 = 약 10.4 -> 11 항목(노드 FCT 섞임과 시작 위상 여유를 두면 12). credit 상한 16 N-Char(5.3 바퀴) 이면 좌변 53 <= 72(깊이 4) -> 넘치지 않음 예측.
- 지휘 큐 모형 결과(깊이 2/4/8 -> 3/7/14 바퀴, credit 8 점유 2)는 위 사전 기록(13:0x 이전 시각에 적은 두 항목) 뒤에 받았음. 예측은 고치지 않음.
- (2026-11-30 12:52:47) 실측: D C C 30 바퀴(credit 56), 깊이 2 = 4 바퀴째 첫 overflow(FIFO 최대 2), 깊이 4 = 7 바퀴째(최대 4), 노드의 credit 대기 0 us. 식 예측(3.6, 7.2)과 맞음. 다음(실행 전 예측): credit 창 8/16 은 식으로 넘치지 않음(16: 5.3 바퀴 x 10 = 53 <= 깊이 4 x 18 = 72, 깊이 2 는 36 < 53 이라 넘칠 수 있음; 8: 2.7 x 10 = 27 <= 36 둘 다 안 넘침). 일반 데이터 처리율: 창 W 에서 왕복(FCT 가 나가 상대가 받고 data 가 돌아오기까지) 동안 W 개만 보낼 수 있음 -> 창 8 은 손실, 16 은 왕복 지연에 따라, 56 은 손실 없음 예측(실측으로 정함).
- (2026-11-30 12:56:10, 실행 전) 깊이 4 추가 측정 예측(식이 짧은 창에서 낙관적이었음을 반영: 깊이 2 창 8 은 식 '안 넘침' 이었으나 넘침): 창 12 -> 넘침 없음 예측이나 여유 작음(최대 점유 3 ~ 4), 창 8 -> 넘침 없음(최대 3 이하) 예측, 단 처리율 손실 큼. 창 16 x 300 바퀴 -> 30 바퀴 때처럼 최대 4 에 닿지만 넘침 없음 예측(정상 상태는 credit 이 묶음), 다만 여유 0 이라 넘칠 가능성도 있음. 처리율(400 data echo, 깊이 4): 깊이 2 와 거의 같음(창 56 약 1505 us, 16 약 1550, 12 약 1600, 8 약 1700 us).

## 깊이 x credit 창 측정 계획 (지휘 지시, 2026-11-30 12:59:45, 실행 전 기준과 예측)
- 판정 기준: '최대 점유가 깊이보다 2 항목 이상 작다(여유 >= 2)' 일 때만 무손실 근거로 씀. 여유 0, 1 은 근거로 쓰지 않음. 창은 8 의 배수(창 12 는 취소, 이미 돈 실행은 기록만).
- 측정 판: scratch 의 깊이 매개변수 RTL(pe_su RXD, mkp.py; 커밋 안 함). 깊이 2 판(pe_su_p2)은 원판과 합성 FF 가 같음(944, 아래). 각 실행에 cocotb 그림자 FIFO 검사기를 붙임: 매 clock rpush_ok/rmerge/rpop/rpop_e 로 그림자를 움직여 rqc, 머리 값, 머리 반복 수를 RTL 과 비교하고, 가득 참에서 같은 clock push+pop 수와 포인터 wrap 수를 셈(6, 12 의 wrap 과 점유 계산 확인; 불일치 0 이어야 측정을 씀).
- 조합과 예측(식이 짧은 창에서 낙관적이었음을 반영):
  1. 창 8 + 깊이 4: 넘침 없음, 최대 3(여유 1 -> 기준 미달 가능), 처리율 약 -11 %.
  2. 창 16 + 깊이 6: 최대 4 (깊이 4 창 16 과 같은 peak), 여유 2 -> 기준 충족 예측. 창 16 + 깊이 8: 최대 4, 여유 4. 처리율 -3 % 는 깊이와 무관 예측.
  3. 창 56 + 깊이 12: 식상 backlog peak 약 10 ~ 11 -> 여유 1 ~ 2, 기준 경계; 넘침은 없을 것으로 예측(식은 긴 창에서 맞았음).
- 옛 장치 8 회 자극은 같은 D C C 의 앞 8 바퀴라 30 바퀴 실행의 첫 overflow 바퀴로 판정함(8 바퀴 안 넘침 = PASS).
- 합성 기준 FF(yosys synth -flatten, pe_su 단독, stat 이 두 번 찍혀 합계를 2 로 나눔): 깊이 2 = 944(원판 944), 4 = 975(+31), 6 = 1005(+61), 8 = 1034(+90), 12 = 1092(+148). 셀 수(합성 기준, 같은 반감): 원판 4921, 2 4910, 4 5048, 6 5204, 8 5295, 12 5606.
- 정정: 셀 수는 마지막 stat 한 번의 값이라 반감하지 않음(합성 기준): 원판 9,842, 깊이 2 9,819, 4 10,095, 6 10,408, 8 10,589, 12 11,211. FF 만 두 번 찍힌 줄을 더해 2 로 나눔(944, 975, 1005, 1034, 1092).
- (2026-11-30 13:10:25, 실행 전) test_rx_depth_boundaries 예측: 깊이 4 판 PASS(가득 참 동시 push/pop >= 1, wrap >= 2, 그림자 불일치 0). 대조: 시험은 pe_su.v 의 4 를 읽고 RTL 만 -DPE_SU_RXD=2 로 컴파일하면 test_fifo_flags, test_rx_repeat_compression, test_rx_depth_boundaries 가 FAIL.

## B6 깊이 8 (사용자 결정 13:1x, 2026-11-30 13:13:03 실행 전 예측)
- RTL: `define PE_SU_RXD 8 (pe_su.v 한 곳, localparam RXD 가 그것을 받음; port 폭 때문에 define 으로 둠).
- 예측: test_su 전부 PASS(경계 시험: 가득 참 동시 push+pop >= 1, wrap >= 2), model lockstep PASS, -DPE_SU_RXD=2 대조에서 test_fifo_flags/test_rx_repeat_compression/test_rx_depth_boundaries FAIL. formal: rxn(새 assert/cover: 가득 참 push 는 pop 과 같은 clock 에만, cover 깊이 40 에서 도달), su, rxgate, pdbl PASS, 심은 버그 모두 잡힘. test_reset_release FF 5182. test_spw(B5 펌웨어) 전부 PASS(known_limit 는 창 56 이라 여전히 FAIL 기대: 깊이 8 창 56 은 14 바퀴째 넘침 예측, 30 바퀴 자극이므로 expect_fail 그대로).
- (2026-11-30 13:55:04, 실행 전) B6 만(깊이 8, 창 56 = B5 펌웨어) 지속 D C C 30 바퀴 예측: 지휘 모형 14 바퀴, 식 14.4 바퀴째 첫 overflow. 300 바퀴 실행은 안 함(첫 overflow 에서 멈춤).
- 결과: B6 만(깊이 8, 창 56) D C C 30 바퀴: 15 바퀴째 첫 overflow(43 N-Char 뒤), FIFO 최대 8, 가득 참 push+pop 1 회, 그림자 불일치 0. 예측 14.4 와 맞음.

# 교차검토 겸 재실행: 블라인드 3 과제 2 tcp_echo (sub2, 2026-12-14)

대상: 07_WT/blind3_fw_tcp_echo, 브랜치 blind3/fw-tcp_echo. 검토 시작점은 07ee49ab(펌웨어 세션 끝), 모형 기준은 c8b827a0 입니다.
이번 작업으로 더한 커밋은 두 개입니다(push 없음):
- **f56e48be:** blind3/models-sub3 c49385a4 를 cherry-pick 한 모형 정정 단독 커밋입니다. 영어 제목이고, 작성자는 TAEHYUN9999 noreply 입니다. 바뀐 것은 test/test_tcp_echo.py 307·319 행의 2 줄뿐입니다.
- **24c473ba:** heldout/failures_tcp_echo.md 1 행에 처리 결과를 덧붙였습니다. heldout/result_tcp_echo.md 에는 정정 전 partial 5/6 을 그대로 두고, 정정 뒤 결과를 나란히 적었습니다.
작업 산출물: GATE/drawday_v4_real_20261214/xreview_tcp_echo_work/ (재실행 pcap 11 개, judge_output.txt). 로그는 두 번째 PC <sim work>/trees/xr_tcp_echo/*.log 에 있습니다.

**판정: 정정 뒤 pass.** 대조군 네 개가 모두 지정 시험에서 실패했으므로, 지시에 따라 보류할 경우(대조군이 지정 시험을 통과하는 경우)는 없었습니다.

| 항목 | 결과 | 근거 |
|---|---|---|
| 금지 경로 | PASS | `git diff --name-status c8b827a0..07ee49ab`: 23 파일 모두 A 입니다(evidence, heldout, firmware/tcp_echo.pe, test/fw_controls 4 개, 새 시험 test_tcp_echo_bounds.py·test_tcp_echo_judgecap.py). src, macro, info.yaml, MD5SUMS, test/test.py, test/tcp_echo_model.py, test/test_tcp_echo.py 는 바뀌지 않았습니다. f56e48be 는 test_tcp_echo.py 2 줄만 바꿨고, 이것이 지휘가 지시한 모형 정정입니다. firmware/ 는 f54c28fc 부터 HEAD 까지 diff 0 줄입니다. |
| prereg 순서 | PASS | prereg ad3220ba 의 커밋 시각은 00:34:50 KST(15:34:50Z)입니다(파일 안 시각 15:34:27Z). 작업 트리의 test/sim_build 생성(birth) 시각은 00:48:24 KST(15:48:24Z)입니다. 펌웨어 세션의 scratch 폴더에 남은 사본 시뮬(fixunits, copy2)은 01:04 와 01:17 KST 로 더 늦습니다. 작업 트리에서 그보다 이른 vvp, results.xml, 시험 pcap 은 찾지 못했습니다. 00:28 KST 의 pcap 들은 기준 checkout 에 들어 있던 옛 보드 증거입니다. |
| 본 시험 재실행 | 6/6 PASS | `make -B NODUMP=1 ETH_PB=1 COCOTB_TEST_MODULES=eth_pb_mode,test_tcp_echo` (두 번째 PC, taskset 8-23). retransmit 은 SYN,ACK 를 2.885 ms 와 5.000 ms 뒤에, data 를 2.090 ms 와 5.000 ms 뒤에 다시 보냈고, 되풀이된 segment 에는 ACK 만 돌려줬습니다. 펌웨어 세션의 정정 사본 결과와 같습니다. |
| test_tcp_echo_bounds | 3/3 PASS | port_setting, data_with_fin, full_window_twice 가 통과했습니다. 시뮬 시간도 브랜치 로그와 같습니다(8184900, 16380620, 24875940 ns). |
| 대조군 4 개 | 4/4 지정 시험 실패 | **nodouble 은 정정된 test_tcp_echo_retransmit 에서 실패했습니다: `AssertionError: (2.88448, 2.99988)`.** 두 번째 간격이 4 ~ 8 ms 가 아니라 3 ms 이고, 이것이 이번 재실행의 핵심 확인입니다. 나머지 셋도 실패했습니다. nopseudo 는 session 에서 "no SYN,ACK", txsum 은 session 에서 "RFC 9293 3.1: TCP checksum does not verify", nowindow 는 window 에서 "RFC 9293 3.8.6 ... past the client's window edge" 입니다. 실패 시각도 브랜치 기록과 같습니다(8325460, 6595460, 7083980 ns). |
| tshark 판정 재현 | PASS | 재실행 pcap 11 개에 heldout/judge_tcp_echo_tshark.py(tshark 3.6.2)를 돌렸습니다. 깨끗한 9 개(session, window, retransmit, resets, errors, bounds 3, judgecap clean)는 JUDGE PASS 입니다. 음성 대조는 둘 다 JUDGE FAIL 입니다. 하나는 재실행 session.pcap 의 첫 칩 프레임 38 번째 바이트를 `--flip` 으로 바꾼 것(tcp checksum status 0)이고, 다른 하나는 txsum 펌웨어의 judgecap(chip frame 2 의 TCP checksum 불량)입니다. 재실행 pcap 7 개와 flip 사본은 브랜치 증거 파일과 바이트 단위로 같습니다. errors, resets, retransmit 3 개는 프레임 바이트와 순서가 같고 시각만 일정하게 밀렸습니다(errors 와 resets 는 16.99 ms 로, 정정된 retransmit 이 끝까지 돈 만큼입니다. retransmit 은 21.79 ms 로, 브랜치 쪽은 사본에서 그 시험만 시각 0 부터 돌렸기 때문입니다). |

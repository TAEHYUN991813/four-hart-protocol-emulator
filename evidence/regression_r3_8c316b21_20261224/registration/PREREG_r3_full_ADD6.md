<!-- r3_full 등록의 덧붙임 ADD6: window-mini 를 네 번째 PC 로 더함 (sub2, 2026-12-23 22:52:25 KST) -->
# ADD6: window-mini 를 네 번째 PC 로

- 지휘의 지시(22:5x): 남은 run 이 16 자리로는 07:30 무렵에 끝나므로 window-mini 를 더합니다. 대상, 기대값, 판정, 예측은 그대로입니다.
- 실행기 r3_wm.sh(새 파일). 같은 대기열 q/claim 을 mkdir 로 잡으므로 한 run 을 두 PC 가 잡지 않습니다. 도는 r3_dispatch2.sh 는 고치지 않았습니다. window-mini 의 run 은 q/run/window-mini/ 에 적히고, 끝, 사망, FAIL 은 같은 finished.tsv, died.txt, FAIL.txt 에 적힙니다.
- 사본: ~/jane_sim/trees/r3_sub2(WSL, git archive 1eecfff2). 트리 해시(src 8c316b21, test 07e5b930, firmware 50226472, tools 567e526f, spec 5848722f, macro 76c290df)가 커밋과 같음을 확인했습니다. 모듈 실행기는 window-mini 의 run_mod_remote_v4wm.sh(회귀와 같은 것)입니다.
- 조건(ADD1 에서 정한 그대로): 코어 16-23, nice 19, window-mini 의 Jane 합 8 이하(블라인드 73 과 합쳐서), 가용 메모리 8 GB 이상일 때만 시작, 08:30 까지 끝나지 않을 run 은 시작하지 않음. 블라인드 73(blind/run_blind.sh, 여섯 줄)이 끝날 때까지 r3 는 2 줄, 끝난 뒤 7 줄입니다.
- 끝 시각 어림: 회귀 시간(jobs.tsv) x 1.5. 근거: 블라인드 4 차 15 시험에서 window-mini 의 v4 시간과 공식 실행 시간의 비가 중앙값 1.26, 80 번째 백분위 1.53 이었습니다. 처음 넣는 여섯(test_spec, test_can_b500, test_i2s, test_ir2, test_hdlc, test_cec)의 회귀 시간 8,103~9,042 s 는 모두 fpga-work 의 시간입니다.
- linux-mini: newfw 넷이 끝날 때마다 r3 자리를 하나씩 올립니다(slots_changes.txt 에 적음).

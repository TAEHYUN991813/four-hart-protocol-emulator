# SPWLOOP ILA 그림(그림용 실행, 판정은 spwloop_2d74296b_20261128_0157)
- spw_link_ila_{en,ko}.png: 링크 시작. 원본은 ../spwloop_ila1_2d74296b_20261128_0211/04_capture_data/link_start.ila 입니다(running 상승 트리거, 위치 14000). 첫 시도는 started 트리거였는데, started 가 50 MHz ILA 표본보다 짧아 잡히지 않았습니다(400 s 시간 초과, link_start.csv.vivado.log).
- spw_c1_ila_{en,ko}.png: C1 data(TEST 4, 40 초 연속 송신 중 즉시 트리거). 원본은 ../spwloop_ila_2d74296b_20261128_0201/04_capture_data/c1_data.ila 입니다.
- spw_e1b_ila_{en,ko}.png: E1b 주입 칸과 재연결(주입 플래그 상승 트리거). 원본은 ../spwloop_ila_2d74296b_20261128_0201/04_capture_data/e1b_inject.ila 입니다.
- spw_peer_probe 비트: [7] din(칩 P4, D 출력), [6] sin(칩 P5, S 출력), [5] dout(칩 P6 으로), [4] sout(칩 P7 로), [3] running, [2] connecting, [1] started, [0] inject. 상대의 60 MHz 신호를 칩 clock 50 MHz 로 표본한 값이라 edge 가 ±20 ns 로 보입니다.
- 만든 법: 보드 없이 Vivado 2023.1 에서 .ila 를 다시 열고(display_hw_ila_data), spw_peer_probe 를 펼쳐 찍었습니다. docs/board/src/make_ila_overview.py(reopened)로 합쳤고 Tcl 콘솔은 흐렸습니다(compose.py, run_caps_spw.py). captures/ 에 원 화면이 있습니다.
- 확대 화면에는 이름 칸이 없습니다(기존 board/ 양식과 같음). 비트 번호는 전체 화면의 이름 칸으로 읽습니다.

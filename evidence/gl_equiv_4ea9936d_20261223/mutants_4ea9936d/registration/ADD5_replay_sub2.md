<!-- v4 netlist 변이 등록의 덧붙임 ADD5: 미결정 셋의 재생 (sub2, 2026-12-23 23:52:58 KST; identity 대조 하나를 이 문서보다 먼저 돌림, 아래에 적음) -->
# ADD5: 재생

- 근거: DECISION_undecided_director.md(2026-12-23 23:28:32, 도장 23:28:34). 판정 칸은 스크립트, 재실행, 더 깊은 BMC, 재생을 따로 둡니다.
- miter: fpga-work 에서 fw_pack_sub2/tree/formal_replay/ 의 run_equiv_gl.sh 사본으로 만듭니다(원본 c2a3755a 에서 바뀐 것 둘: write_aiger 에 -map $M.map 을 더함, AIG 를 쓴 뒤 증명 없이 exit 3). 변이 스크립트 사본은 그대로 부르고(JOBS=1 IDENTITY=1 BMC_TIME=1 KEEP=1), 대상은 identity, swap_gpo, swap_shmaddr0, and_or_shm1we, swap_shmwe 입니다(deep_bmc/build_replay_aigs_sub2.sh). 각 miter.aig 의 md5 와 netlist md5 를 aigs.txt 에 적고, 변이 netlist md5 는 처음 실행과 비교합니다.
- 입력 열: v4 1eecfff2 트리 사본(replay_stim/tree)에서 tb.v 의 $dumpvars 만 miter 입력(clk, rst_n, ena, ui_in, uio_in, SRAM 다섯의 A_DOUT)으로 좁혀 RTL 시뮬레이션 test_shm_dummy_read_no_steal 을 한 번 돌렸습니다(23:36~23:41, TESTS=1 PASS=1). 네 hart 가 ld/st 를 돌아 u_shm 과 u_shm1 을 모두 씁니다. dump 에서 u_shm, u_shm1 의 A_DOUT 은 1.225 ms 부터 각각 264,084 번, 263,455 번 바뀝니다.
- 변환: replay_stim/vcd2stim.py 가 clock 구간마다(한 step = edge 하나, miter 의 clk_r 와 같은 차례) 그 구간이 끝나기 직전의 값을 miter.map 의 입력 번호에 씁니다. 번호표에 없는 입력은 0, x/z 는 0 으로 씁니다(앞 300,000 step 에서 11,994,368 비트, 대부분 바뀌지 않는 u_capmem 과 첫 읽기 전의 SRAM). 앞 300,000 step(3 ms, 공유 SRAM 이 쓰이는 1.225 ms 뒤 177,000 step 포함), md5 81f70f91.
- 시뮬레이터: replay_stim/aigrun2.c(equiv_split_sub2/replay/aigrun.c 사본, 줄마다 찍지 않고 출력별 첫 1 의 step 과 1 의 수만 찍음).
- 셈: 변이 miter 의 bad(출력 0)가 처음 1 이 되는 step 까지 cons(출력 1)가 0 이면, 리셋부터의 반례로 "재생으로 검출" 칸에 적습니다. 대조: identity miter 는 같은 입력에서 bad 와 cons 가 끝까지 0, swap_gpo miter 는 bad 가 1 이 되어야 이 재생기가 다름을 볼 수 있다고 봅니다. 서로 다른 miter 의 입력 번호표가 다르면 그 번호표로 입력 열을 다시 만듭니다.
- 이 문서보다 먼저 돌린 것: identity miter(md5 b7f7435d)에 위 입력 열을 넣어 300,000 step 동안 bad 첫 1 없음, cons 첫 1 없음(23:5x). 나머지 대조와 변이는 이 도장 뒤에 돌립니다.

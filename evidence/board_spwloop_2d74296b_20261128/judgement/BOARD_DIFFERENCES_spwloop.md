# SPWLOOP 보드와 xsim 예측(PATH 1, fixA)의 차이: 결과를 보기 전에 적음 (sub2)
- 기록 시각(date 실제값): 2026-11-28 01:49:34. 보드 비트는 빌드 중이고, 보드 시험은 한 번도 돌리지 않았습니다.
- 예측은 PREDICTION_PATH1_fixA.md(18:10:08)와 PREDICTION_E1B_960b421b.md(17:54:08, 판정 E1b)를 그대로 씁니다. 아래 차이 때문에 판정 문구를 바꾸지 않습니다. 차이는 결과를 읽을 때 쓰는 기록입니다.

| # | 항목 | xsim(tb_spwloop.sv) | 보드(map1c_f446_b1pb_s1m9u_spwloop) | 판정에 미치는 영향 |
|---|---|---|---|---|
| 1 | clock | 칩 20 ns, 상대 16.666 ns(두 독립 always) | 칩 50 MHz 와 상대 60 MHz 가 같은 300 MHz 기준의 MMCM 출력(1200/24, 1200/20). 위상 관계는 고정 비율 5:6 | 비동기성의 꼴이 다름. 판정 문구 그대로 |
| 2 | host SPI | SPI_HALF 5 clock | pe_demo_axi 기본 half 7 clock(clk/16), PS 가 바이트마다 씀 | 부팅과 상태 읽기 시간이 다름. L1 '60.0 us' 는 보드에서 재지 않고, 'Run 도달' 만 판정 |
| 3 | 상대 RX FIFO | TEST 0/2/3: 2048 byte, TEST 1: 64 byte | 모든 시험에서 64 byte(rxfifosize_bits 6). 그 뒤에 512 깊이 XPM FIFO, PS 가 읽어 비움 | 흐름 제어(FCT)가 더 자주 걸림. C1 판정(보낸 열 = 받은 열)은 그대로 |
| 4 | C1 데이터 | $urandom(seed 1127), 8 패킷, 길이 1~64, EOP | Python random.Random(1127), 같은 구조(8 패킷, 1~64, EOP). 바이트 값은 다름 | 판정은 개수, 순서, 값, EOP 의 일치라 그대로 |
| 5 | F1 hold | tb 가 p_rxr 를 0 으로 둠 | PCTRL[4] rx hold: 상대가 rxread 를 멈춤 | 같은 뜻. F1a 는 칩 state 5, NERR 0, 상대 credit 오류 0 |
| 6 | E1(원 판정) | 6 us 뒤 D 를 100 ns 뒤집음(시뮬 시각 기준) | 다음 문자를 넘긴 뒤 360 pclk(6 us) 뒤 D 를 6 pclk(100 ns) 뒤집음 | 뒤집는 자리의 bit 위상이 시뮬과 다를 수 있음. 시뮬 결과(LERR 0x02)는 위상에 달린 값이라, 보드 E1 의 LERR 는 0x02 가 아닐 수 있음. 판정 문구(LERR 0x20)는 그대로 |
| 7 | E1b | 6 us 뒤 D 상승, edge 4 개, 다음 칸 D 와 S 반전(시뮬 시각) | 같은 규칙을 pclk 단위로(edge 와 같은 pclk 에 반전 시작, 다음 edge 에 끝) | 같음 |
| 8 | 상대 오류 칸 | tb 카운터 | PERR(xpm_cdc_pulse 로 넘겨 셈) | 기록만. 정지 선 상태는 ILA 의 spw_peer_probe 로 봄 |
| 9 | ILA | - | 상대 선을 칩 clock(50 MHz)으로 표본. 60 MHz edge 는 ±20 ns 로 보임 | 판정에 쓰지 않음, 그림과 기록용 |
| 10 | 펌웨어 | spw_pb_fixA.mem(644 words, hart1 512) | 같은 .mem(sha256 은 보드 로그에 기록) | 같음 |

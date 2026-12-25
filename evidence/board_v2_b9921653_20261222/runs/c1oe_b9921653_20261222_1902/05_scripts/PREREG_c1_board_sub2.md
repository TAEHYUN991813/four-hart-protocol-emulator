<!-- v2 C1(pelsel.oe) 보드 시험의 사전 등록 판정 기준(sub2, 2026-12-22). 보드 실행 전에 고정하고 OTS 도장을 찍음 -->
# PREREG: v2 C1 pelsel.oe 보드 시험 (ZCU104 y03, sub2, 2026-12-22)

## 무엇을 보는가
v2 칩에서 `pelsel.oe` 뒤 `plaunch` 가 출력 bit 가 아니라 output enable bit 를 예측 시각에 바꾸는지 봅니다. 대조군은 두 개입니다: (1) 모드 0(`pelsel`)은 v1 처럼 출력 bit 를 바꿉니다. (2) 발사를 걸지 않으면(`noarm`) 어느 bit 도 바뀌지 않습니다.

## 비트와 관측 경로
- 비트: 허용 목록의 v2 y03 데모 비트 `zcu104_demo_e3_strip.bit` md5 b99216530cc6ec926b704dda7b87f5f4 (02_FPGA_BUILD/zcu104_demo_v2c1c2_886ffd37_y03_20261222), ILA `ila_demo` 깊이 16384, 50 MHz(칩 clock 과 같음).
- preset 0, loop/SPI/SPIS/CAN 끔, 호스트 PADS 놓음. 이때 `pad_oe[3] = uio_oe[1]`, `pad_out[3] = uio_out[1]` 이고 그 패드(S1, J87-8)는 늘 입력이라 FPGA 핀으로 나가지 않습니다. P2 는 pad 모델(wired AND)에만 있어 칩 hart 1 의 토글이 그대로 칩 uio_in[2] 가 됩니다. 칩이 실제 핀을 모는 줄은 없습니다(P0 은 펌웨어가 건드리지 않음). J87-3, J87-7 은 쓰지 않습니다.
- ILA 열: 기준 = `uio_out[7:0]` bit 2 의 0->1, 판정 대상 = `pad_oe[7:0]` bit 3 (칩 uio_oe[1]), `uio_out[7:0]` bit 1.

## 펌웨어 (c1_images.json, build_c1_image.py 로 v2 트리 peasm 에서 조립)
- hart 1: P2 를 high/low 로 토글(ldi r1,40 / djnz), 주기 170 clock.
- oe: `pelsel.oe 2, 1`, `low 1`, `rel 1`, 반복 `plaunch 1, 1, 10` / `plaunch 1, 0, 20`.
- mode0: `pelsel 2, 1`, `low 1`(구동), 같은 plaunch.
- noarm: `pelsel.oe 2, 1`, `low 1`, `rel 1`, plaunch 없이 `jmp` 반복.

## 기대값 (시뮬레이션에서 먼저 뽑음)
cocotb(sim/test_c1_board.py, v2 작업 트리 c81b1c6d 의 RTL 무변경, tb.v WAND_BUS WAND_DLY=1, icarus)로 같은 펌웨어를 돌린 결과(sim/c1_expect.json):
- oe: uio_oe[1] 가 기준 상승 뒤 정확히 +11 clock 에 1(당김), +21 clock 에 0(놓음). uio_out[1] 변화 0. 주기 170.00.
- mode0: uio_out[1] 가 +11 에 1, +21 에 0. uio_oe[1] 변화 0.
- noarm: 두 bit 모두 변화 0.
- 잠금 뒤 기준 주기마다 한 번 발사(두 plaunch 가 두 주기를 씀): 16384 표본에 97 번.

## 판정 기준 (c1_judge.py, 변종마다 한 줄 C1_JUDGE)
- 공통: 창 안 기준 주기 169~171 clock.
- oe PASS: uio_oe[1] 변화 가운데 기준 상승 뒤 offset 이 기대(1: 11, 0: 21) ±1 clock 인 것이 80 개 이상, 벗어난 변화 0, uio_out[1] 변화 0.
- mode0 PASS: uio_out[1] 에 같은 조건(80 개 이상, 벗어남 0), uio_oe[1] 변화 0.
- noarm PASS: 두 bit 변화 0, 기준 상승 80 개 이상.
- C1 보드 PASS = 세 변종 모두 PASS. 하나라도 FAIL 또는 NOTRUN 이면 C1 보드 PASS 가 아닙니다. 기준은 실행 뒤 바꾸지 않습니다.
- 판정기 자체 시험(실행기 PRECHECK 에서 매번): 시뮬레이션 CSV 세 개는 PASS, 대조 넷(oe 판정에 mode0 자료, mode0 판정에 oe 자료, noarm 판정에 oe 자료, oe 자료를 2 clock 민 것)은 FAIL.

## 고정한 파일 (sha256)
- c1_judge.py c5eeefc116de1a1d0cf7c07471438fd09b9df6afbcbe054958eb85092dc58d7c
- c1_images.json 1e8e5d80ab9cdd37f259ced1f33bd4d5ac6aa3e125dcee1b01ec1cb7bd38d2a3
- c1_oe.py f91f44a3b661cddc0b5be00571de405a1fdfc0ec39f40542e18732f929044bf1
- run_c1_oe_y03.sh 2cb60bcb30784e6fa2ae2d10f0876b47140bbaa3b43d2b60ec497d35af43b8a8
- sim/test_c1_board.py ec63ec811c090bd04cf9e557572ac002d61f61afea22abacc99df30dcfa0ec68
- sim/c1_expect.json 7247af62748caa58f73b1afb049e5bdd2bb8c3bb94c21b9fae1ba0fe1c5b9a29

## 범위 밖
- 실제 핀에서의 open drain 전압은 이 시험이 보지 않습니다(칩 enable bit 만 봅니다). 외부 기준 신호의 위상 흔들림도 이 시험에는 없습니다(기준이 칩 자신의 hart 1).

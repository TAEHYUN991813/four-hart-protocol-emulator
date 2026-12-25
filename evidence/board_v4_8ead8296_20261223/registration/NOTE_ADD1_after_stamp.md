<!-- PREREG_board_v4_ADD1(08:05 도장) 뒤에 덧붙이는 기록: 도장한 파일은 고치지 않음 (sub3, 2026-12-23) -->
# ADD1 뒤 기록

- 값 해석기의 전송 수 70 대 69 (ADD1 2 절): 원인은 지휘가 찾았습니다. 첫 시도 캡처의 CS 하강은 70 번이고, 첫 번째는 clock -4 에서 -3 까지 1 clock 입니다. clock 0(리셋 해제) 전이라 칩은 보지 못하고 판정 범위 밖입니다. 나머지 69 번은 시뮬과 같습니다.
- linux-mini 대조(지휘 지시, 도장 뒤 다른 파일): linux-mini 의 -DSYNTHESIS 실행은 pel_rate 07:56 PASS, pel_host 08:00 FAIL(test_pel.py 492 행 cal 단언에서 멈춤, 로컬 첫 실행과 같음), dummy 도 PASS 로 끝났습니다(08:0x). linux-mini 의 VCD 로 같은 own_replay_expect_e.py 를 돌린 기대값은 로컬 rexp_r2 와 단계가 같습니다: v4_pel_rate 6,421 = 6,421, v4_dummy 9,027 = 9,027, end_clk 도 같음. 두 PC 의 도구 판은 Icarus Verilog 11.0 (stable), cocotb 2.0.1 로 같습니다. linux-mini 사본(b_v4)에는 pel_rate 의 orig 재생표가 없어(이 행은 처음에도 로컬에서 처리) 그 행의 음성 생성 단계는 돌지 않았고, dummy 는 음성 입력 재생표도 옛 것과 같았습니다(INPUT_NEG_SAME). pel_host 는 linux-mini 실행이 cal 단언에서 멈춘 판이라 대조하지 않았습니다.

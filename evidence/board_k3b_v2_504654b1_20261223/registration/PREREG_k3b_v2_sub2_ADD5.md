<!-- K3b v2 ADD5: r4 의 AUTO2_JUDGE DIFFERS 뒤, 같은 비트와 배선에서 고정 offset 펌웨어로 호스트가 창을 훑어 원인을 가르는 시험의 사전 등록(sub2, 2026-12-23, 보드 실행 전). OTS 뒤 고치지 않음 -->
# PREREG k3b_v2 ADD5: 고정 offset 으로 창을 훑는 원인 판별

## 지금까지 (그대로 남김)

- r4 (40_BOARD_EVIDENCE_20261119/k3b_v2_504654b1_20261223_1222): 배선 확인 48/48 PASS, 반복 읽기 1,000 회 두 번 모두 차이 0, G474 복원 OK, AUTO2_JUDGE DIFFERS.
  - 칩이 스스로 찾은 창: BR6 lo -24 hi +15 offset -5 (예측 -22, +21, -1). BR7 lo -46 hi +38 offset -4 (예측 -44, +43, -1).
- K3b 의 판정 DIFFERS 는 이 시험의 결과와 상관없이 바뀌지 않습니다. 이 시험은 원인을 가르기 위한 것이고, K3b 를 다시 판정하지 않습니다.
- 이 등록은 r4 결과를 본 뒤의 것입니다.

## 시험

- 비트, 배선, G474 펌웨어: r4 와 같습니다 (bit 504654b1, g474_spi_autooff2.bin sha256 06f51c29b3b08011...). G474 백업, 굽기, PA6 확인, J87-8 idle 확인, 배선 확인(offset 0, 명령 6, 48/48), 복원은 r4 실행기 그대로입니다.
- 칩 이미지: 배선 확인과 같은 pel_sweep_g474 (images_pel_sweep.json sha256 a0d77461179d1a03...). 칩은 offset 을 스스로 찾지 않고, k3b_board.py 의 off 인자로 data memory 0x00 에 적힌 고정 offset(signed clocks)을 씁니다.
- 11-23 의 G6 와 다른 점: 그때의 G474 펌웨어는 main_sweep.c (g474_spi_sweep.bin) 였습니다. 이번에는 r4 와 같은 main_autooff2.c 의 명령 6, 7 을 씁니다. 한 번에 lock read 하나, 2 ms 쉼, 그다음 48 round 의 read 5 byte 와 write 입니다. 호스트의 SCK 와 MISO 샘플 시각은 r4 의 본 측정과 같은 펌웨어에서 나옵니다.
- offset (1 clock 간격, 두 끝 둘레와 가운데 대조):
  - BR6 (명령 6, 1.125 MHz): -28 ~ -18, -10, 0, 5, +11 ~ +24 (28 개).
  - BR7 (명령 7, 562.5 kHz): -50 ~ -40, 0, +34 ~ +46 (25 개). 지휘가 SWEEP_BR7=1 과 SWEEP_DEADLINE 을 주고, BR6 가 그 시각 전에 끝났을 때만 돕니다.
- offset 마다: board_up (r4 의 판, 옛 READY 를 지움) -> VCP 로 명령 하나 -> board_down. 판정은 48 round 가 모두 00 a5 5a c3 3c 이면 그 offset 통과입니다 (배선 확인과 같은 규칙).
- 창: 0 을 포함하는 연속 통과 구간의 lo(가장 작은 offset)와 hi(가장 큰 offset)입니다. 구간 밖에서 통과하는 offset 이 있으면 GAP 으로 적습니다.

## 예측 (지휘의 가설, 판정 전에 고정)

- 가설 A (선의 지연, MISO 가 J87-8 로 옮겨지며 R2, C4, C5 가 있는 줄을 지남): 호스트가 훑은 창이 r4 에서 칩이 찾은 값과 각 끝 ±1 clock 안에서 같습니다. 곧 BR6 lo -25 ~ -23, hi +14 ~ +16, 그리고 BR7 을 돌리면 lo -47 ~ -45, hi +37 ~ +39 입니다. sweep_judge_k3b.py 의 MATCHES_R4 입니다.
- 가설 B (칩의 탐색이나 v2 쪽): 호스트가 훑은 창이 11-23 의 G6 창과 같습니다. BR6 은 -22 ~ +20 의 각 끝 ±1 입니다. BR7 은 G6 가 4 clock 간격이었으므로 -48 < lo <= -44, +40 <= hi < +44 입니다. sweep_judge_k3b.py 의 MATCHES_G6 입니다.
- 둘 다 아니면 NEITHER, 둘 다 맞으면 BOTH 로 적고, 어느 가설도 고르지 않습니다.
- 등록한 예측은 A 입니다(지휘). B 가 나오면 칩의 탐색이나 v2 쪽을 의심합니다.

## 멈춤

- r4 의 모든 멈춤 조건(배선 FAIL, PA6, J87-8 idle, chip guard, pin gate)은 그대로입니다. 배선 확인이 FAIL 이면 훑지 않습니다.
- board_up 이 60 초 안에 READY 를 못 받으면 그 BR 의 훑기를 멈추고 BOARD_NOT_READY 로 적습니다.
- 끝나거나 멈추면 r4 와 같은 restore (칩 정지, idle bit, G474 원래 이미지 복원과 HOLD 확인)를 합니다.

## 파일 (sha256)

- run_k3b_v2_sweep.sh: d39269f26da93a4bc417c09df189cc92fcf8b30e87b27cf9452e06afc1f1a95b
- sweep_judge_k3b.py: 1066b4d753c2c8137785b76dcb90ecd1b179d37a12e1ba1c1d7fcac1b3092cbe
- k3b_board.py: 7941ff47c4cff1e9d6d6ea23ab0a725e2e190e19259296da4afad770df808c80
- wiring_judge_r3.py: 9074697c80015782d35d5c32bb58e208ec18f0fc74d5bb8aae4f89636b3b9838
- images_pel_sweep.json: a0d77461179d1a03407697362b5885576ff9d71db569d569182f8c4f9bfb253c

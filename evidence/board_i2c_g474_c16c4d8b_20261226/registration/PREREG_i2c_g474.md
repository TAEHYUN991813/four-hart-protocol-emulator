<!-- G474 I2C 창 시험(판 3)의 등록문 본문: make_prereg_i2c_g474.py 가 이 본문에 파일 해시(9 절)를 붙여 PREREG_i2c_g474.md 를 만듦 -->
# 등록: 바깥 G474 의 I2C2 를 호스트로, 칩이 응답을 바꿔도 되는 시간 범위의 두 끝을 스스로 찾는가 (판 3, 비트 c16c4d8b)

## 1. 묻는 것
board_i2c_window(72 분주값, Zynq 하드 I2C 제어기, 2026-12-25 PASS)와 같은 시험을 칩 바깥의 실제 전선으로 되풀이합니다. 호스트는 NUCLEO-G474RE 의 I2C2 이고, SCL 주기와 비율은 TIMINGR 로 정합니다. 칩은 I2C 대상(주소 0x42)으로 SDA 의 바뀜을 예측한 SCL 하강 + 오프셋에 두어, 호스트가 바르게 읽는 오프셋의 두 끝을 스스로 찾습니다. 호스트는 칩의 오프셋을 직접 훑어 같은 두 끝을 따로 잽니다. 이른 끝의 뜻은 호스트마다 다릅니다. Zynq 의 제어기에서는 호스트가 SDA 를 읽는 순간이었지만, 이 호스트는 SCL 이 높은 동안 SDA 가 바뀌면 바이트를 잘못 받으므로 SCL 이 내려가기 직전이 이른 끝입니다(3절).

## 2. 배선과 설정 (CHECK_g474_pins.md 판 3)
- S0 = J87-2: 칩 P0(래퍼에 IOB 입력 FF 없음) ↔ G474 PA9 I2C2_SCL(AF4, open drain), 풀업 R18 1.5 kΩ.
- S1 = J87-8: 칩 P1(IOB 입력 FF 1 단) ↔ G474 PA8 I2C2_SDA(AF4, open drain), 풀업 R5 1.5 kΩ.
- 손 작업 없음. CAN 점퍼(S1–S2)는 꽂지 않은 상태에서 합니다.
- 비트 c16c4d8b, preset 0 + PADS bit 18(k3b_board.py, 바꾸지 않음). 핀 관문 키는 지금 것(bench_state.env).
- G474: g474_i2c_host_flash.bin 을 플래시에 굽고(run_ka.sh 와 같이 원본 f9c168c2 백업, 쓰기·검증, 끝나면 원본을 되써서 HOLD), 굽기 직후 공유 줄의 G474 핀이 모두 analog 인지 SWD 로 읽어 확인합니다.
- 칩 펌웨어: chip/i2c_target_g474.pe(board_i2c_window 의 i2c_target_pel_auto.pe 에서 SCL 핀 번호만 0, SDA 1). 대조군 C2 는 같은 파일의 `ldi r5, 4` 를 `ldi r5, 0xFF` 로(발사기를 쓰지 않는 보통 대상).

## 3. 계획과 예측
- 설정: make_plan_i2c_g474.py 가 칩 펌웨어의 sha256 을 씨로 TIMINGR 72 개를 뽑습니다(PRESC 1~7, SCL high 0.6~2.2 us, 주기 2.5~9.2 us). SCL low 는 번갈아 1.3~2.4 us(늦은 끝이 훑기 안에 옴)와 2.4~7 us(훑기 밖)입니다. 개발 설정 열둘은 빠집니다.
- 예측(칩 클록 20 ns 단위): period = (SCLL+SCLH+2)·tPRESC/20 ns + KP, lo = KLO, hi = (SCLL+1)·tPRESC/20 ns + KHI.
- KP = 15.97, KLO = -13.25, KHI = 0.36. 등록 전의 개발 측정 둘(`I2C_DEV=1 bash run_i2c_g474.sh`, 판정 없음)에서 온 평균입니다: `40_BOARD_EVIDENCE_20261119/i2c_g474_dev_c16c4d8b_20261226_0258`(설정 넷), `40_BOARD_EVIDENCE_20261119/i2c_g474_dev_c16c4d8b_20261226_0307`(설정 여덟). 설정 열둘 사이의 차이는 KP 0.05, KLO 1.00, KHI 1.24 클록입니다(dev_constants_i2c_g474.py).
- 처음 식은 틀렸습니다. board_i2c_window 와 같이 lo = −(SCL high) + 상수로 두었으나, 첫 개발 측정에서 lo 는 SCL high 가 39 클록이든 100 클록이든 −13 이었습니다. SDA 가 SCL 의 하강 14 클록 전보다 앞서(SCL 이 높은 동안) 바뀌면 이 호스트는 BERR 를 표시하고 그 바이트의 뒤쪽 비트를 잘못 받습니다. 그래서 식을 위와 같이 고치고 새 설정 여덟으로 다시 쟀습니다. 판정 규칙과 칩 펌웨어는 바꾸지 않았습니다.
- 이보다 앞선 개발 측정 하나(`i2c_g474_dev_c16c4d8b_20261226_0201`, 02:01 ~ 02:12)는 값을 하나도 얻지 못했습니다. 칩은 읽는 순간을 찾느라 SCL 이 높은 동안 SDA 를 바꾸고, G474 의 I2C 는 그때 BERR(bus error) 를 표시합니다. 호스트 프로그램이 BERR 를 실패로 처리해 첫 탐색의 첫 읽기부터 멈췄습니다. 등록 전에 호스트 프로그램을 고쳤습니다: BERR 는 세고 지운 뒤 전송을 이어 갑니다. 칩 펌웨어와 판정 규칙은 바꾸지 않았습니다.

## 4. 측정
- 설정마다 칩의 탐색 N = 40 번(각 48 회 읽고 되쓰기), 그 뒤 호스트의 훑기(오프셋 −128~126, 오프셋마다 4 번 읽기). 칩은 탐색에 답하기 전에 오프셋을 받지 않습니다.
- C1(호스트가 16~31, 44~47 번째 되쓰기에서 바이트를 망침) N1 = 20, C2(보통 대상) N2 = 10, 계획의 첫 설정에서.

## 5. 판정 (judge_i2c_g474.py, board_i2c_window 의 judge_i2c_window.py 와 같은 규칙)
- J1 호스트 훑기의 두 끝이 예측의 1.5 클록 안(위 끝은 예측이 126 아래일 때).
- J2 칩의 탐색: 모든 탐색에서 두 끝이 훑기의 2 클록 안, 그리고 100 번 중 99 번 이상 1 클록 안(위 끝이 훑기 밖이면 hi 125 이상).
- J3 모든 탐색에서 칩의 비트맵이 호스트 자신의 기록과 같음.
- J4 응답 없는 전송 0, 모든 읽기에서 바이트 0~3 맞음, 결과를 두 번 읽어 같음, 모든 설정이 한 번씩.
- 설정마다 BERR 의 수(`HOST` 줄의 berr)를 남기지만 판정에 쓰지 않습니다.
- C1 hi = −4, lo 는 훑기와 같음(1 클록 안). C2 48 회 모두 통과(끝을 찾지 않음).
- 모두 맞으면 `I2C_WINDOW_JUDGE PASS`. 판정 뒤에 규칙을 바꾸지 않습니다. 멈춤·NOTRUN 은 PASS 가 아닙니다.

## 6. 멈춤 조건과 안전
run_ka.sh 와 같습니다: 허용 목록의 비트, strip OK, 주인 표시, 핀 관문 앞뒤, 칩 guard, PADS bit 18 은 칩 펌웨어가 도는 동안만, G474 원본 복원과 HOLD. 더해서: 굽기 뒤 G474 의 공유 줄 핀이 모두 analog 가 아니면 멈춤, VCP 에 BM_STATUS 가 없으면 멈춤, PADS bit 18 을 켜기 전 J87-8 이 늘 1 이 아니면 멈춤.

## 7. 순서
1. 개발 측정 둘(등록 전) → 2. 상수를 적고 계획을 만듦 → 3. make_prereg_i2c_g474.py 로 이 등록문을 만들고 도장 → 4. `I2C_GO=1 bash run_i2c_g474.sh`.

## 8. 한계
칩은 FPGA 안의 제출 RTL 입니다. 줄은 브레드보드 위 공유 줄이라 F446(리셋 중)과 다른 G474 핀(analog)이 함께 붙어 있습니다. 예측의 상수 셋은 같은 배선의 개발 측정에서 옵니다. 늦은 끝은 SCL low 가 2.4 us 아래인 설정(계획의 절반)에서만 잽니다. 이 호스트의 이른 끝은 호스트가 비트를 읽는 순간을 말하지 않습니다.

## 9. 등록 파일

| 파일 | sha256 |
|---|---|
| i2c/images_i2c_g474.json | `016f2261f5286b3c0870d8b5484fb902f6346fde11bf6b53f6745fd16674dbc5` |
| g474/build/g474_i2c_host_flash.bin | `7cccf6b58df194f2c1c4751a7ef0c53d2f812dc36dede7b2f076b3135f8bf790` |
| i2c/plan_i2c_g474.tsv | `e6efd79a3d0dda48fbac2322196f3f6a8931a34af82d1eefe5751a4cdf588f2b` |
| chip/i2c_target_g474.pe | `e3071c39a0035236e20f6ca8d90e2d1b6cc98e01701680ca27aed5122c0b699d` |
| i2c/run_i2c_g474.sh | `637fe3b97e4a837dc35de388ab50e9c74199fd2d5dccb29d9196f18cfab54222` |
| i2c/i2c_g474_pc.py | `732265dc7039870f5b5e50ce9bdc7a323892e37b201c71a3582a0347263081cd` |
| i2c/judge_i2c_g474.py | `9edc7e8ff5aa2b53db82b1060d0a7c725657a5937ecae10081236f15cec6bc92` |
| i2c/make_plan_i2c_g474.py | `7ab6de0cd80ce2ed8e8b6ac4f726bf6efd7a2f1c29206dd1480750b3fb3484e1` |
| i2c/make_images_i2c_g474.py | `6901592e68d63dddf091e567038bc3e20ebd3171204d48b5c4826119024227b9` |
| g474/g474_i2c_host.c | `79d5962011f9a697c4b337c75c90ed3af8b4399204a45a1cce2f28c80d8c8d34` |
| g474/common.h | `96393d9252b2e3d3e3edafb88a0a13174db5d979372666829d83a70e6c919b9e` |
| k3b_board.py | `7941ff47c4cff1e9d6d6ea23ab0a725e2e190e19259296da4afad770df808c80` |
| zcu104_demo_e3_strip.bit | `5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9` |

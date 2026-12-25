<!-- I2C target 송신 도중의 START·STOP 재현 시험을 돌리기 전에 경우, 기대값, 판정 기준, 예측을 적은 등록 글 -->
# 재현 시험 사전 등록

적은 시각(date): 2026-12-24 03:09:07 KST. 이 시각까지 새 시험은 한 번도 돌리지 않았습니다.

- 대상: 커밋 88ddbe43 의 `firmware/i2c_target_gen.pe` (사본 `tree/`, git archive 로 풀었음)
- 시험: `tree/test/test_i2c_midread.py` (Icarus 11, cocotb 2.0.1, RTL)
- 판정: results.xml 만 씁니다. 시험마다 모든 경우를 돌려 로그에 적은 뒤, 하나라도 어긋나면 그 시험은 실패입니다.

## 규격이 요구하는 것과 할 수 있는 것

- UM10204 3.1.10 note 4: 장치는 START 나 반복 START 를 받으면 형식에 맞지 않는 자리라도 버스 논리를 되돌리고 주소를 기다려야 합니다. (원문 PDF 는 이 PC 에 없어 다시 읽지 못했습니다. 저장소 docs/i2c.md 109 행의 인용과 제가 아는 내용으로 적습니다.)
- START 는 SCL 이 높을 때 SDA 가 떨어지는 것입니다. target 이 1 을 보내는 비트와 ACK 자리에서는 SDA 를 놓고 있으므로 컨트롤러가 START 와 STOP 을 만들 수 있고, target 은 알아보아야 합니다.
- target 이 0 을 보내는 비트에서는 SDA 가 낮게 묶여 START 도 STOP 도 버스에 나타나지 않습니다. 나타나지 않은 신호를 알아볼 방법은 없습니다. 이때는 컨트롤러가 SDA 가 높아질 때까지 clock 을 더 냅니다(3.1.16 bus clear, 많아야 9 개). target 이 할 일은 SDA 가 처음 높아진 clock 에서 낸 START 를 알아보는 것입니다.

## 경우와 기대값

주소 0x3C(읽기 0x79 = 0111 1001), 레지스터 0 부터 FF A6 5C 93. k 는 START/STOP 앞에 온전히 읽은 비트 수입니다.
기대값의 포인터 규칙은 지금 펌웨어의 것입니다. 포인터는 레지스터를 보내려고 꺼낼 때(주소 ACK, 컨트롤러의 ACK) 하나 올라가므로, 읽다 만 바이트는 읽은 것으로 칩니다. UM10204 는 포인터를 장치 설계자에게 맡깁니다. k = 3 과 ACK 자리에서는 레지스터 주소를 새로 써서 읽는 것도 함께 봅니다(포인터 규칙과 무관한 확인).

| 시험 | 경우 | 기대값 |
|---|---|---|
| a) `test_i2c_midread_start` | Fm k 0~7 x hart phase 2, Fm+(stretching) k 0~7, Sm k 3, 7: 반복 START, 주소+R | ACK, A6 5C |
| b) `test_i2c_midread_stop` | 같은 자리에서 STOP, tBUF, START, 주소+R | ACK, A6 5C |
| c) `test_i2c_midread_ack_slot` | 8 비트를 다 읽고 ACK clock 에서 START(SDA 높음) 와 STOP(SDA 낮음), Fm, Fm+, Sm | START 뒤 A6 5C, STOP 뒤 5C 93 |
| d) `test_i2c_midread_normal` | 대조: NACK+STOP, NACK+Sr, 0x00 도중의 9 clock bus clear+STOP | ACK, 다음 레지스터 |
| e) `test_i2c_midread_held_low` | target 이 0 을 보내는 자리(0F k1, 01 k0, 55 k2, 00 k3): SDA 가 높아질 때까지 clock 을 내고 START | 기다린 clock 3, 7, 1, 5 개, ACK, A6 5C |
| f) `test_i2c_midread_other_address` | 반복 START 나 STOP 뒤 없는 장치의 주소 0x42 | ACK 없음, 9 clock 동안 칩이 SDA 를 당기지 않음 |
| g) `test_i2c_midread_fmp_setup` | Fm+ tSU;STA, tSU;STO 260~450 ns 10 ns 간격, tHD;STA 260 ns, k 3 과 ACK 자리 | 모두 a~c 와 같은 값 |

속도 시험 `test_i2c_midread_speed` 는 결함 판정에 쓰지 않습니다. 고치기 전후의 값을 재는 데 씁니다.

## 판정 기준

- 결함: d 가 통과하고, a 나 b 에서 Sm 또는 Fm 의 경우가 하나라도 기대값과 다르면 결함입니다.
- 결함 아님: a, b, c, e, f, g 와 d 가 모두 통과하면 짐작이 틀린 것이며 여기서 끝냅니다.
- d 가 실패하면 시험을 먼저 의심하고, 고친 까닭과 첫 결과를 함께 남깁니다.

## 예측 (코드에서 손으로 따라간 값)

지금 펌웨어는 START/STOP 이 든 clock 을 데이터 비트 하나로 세고, 남은 7-k 비트를 새 주소의 clock 1 부터 보낸 뒤 clock 8-k 를 ACK 자리로 읽습니다. 거기서 0 을 읽으면 A6(1010 0110) 을 이어 보냅니다.

| 시험 | 예측 |
|---|---|
| a, b | 모든 경우 실패. k 0, 3, 4, 5, 6: 새 주소 NACK. k 1: 거짓 ACK 뒤 값 9B FF. k 2: clock 8 에서 컨트롤러가 1 을 냈는데 0 (arbitration lost). k 7: clock 3 에서 같은 일 |
| c | START 는 Sm, Fm 통과, Fm+(tSU;STA 260 ns) 실패(ACK 자리에서 idle 까지 가는 명령이 약 300 ns). STOP 은 모두 실패, clock 2 에서 arbitration lost |
| d | 모두 통과 |
| e | 00 k3 의 Fm 만 통과. 0F: NACK, 01: clock 3 에서 lost, 55: clock 3 에서 lost |
| f | k 0, 2, 7 통과. k 1, 3: 없는 장치 주소에 거짓 ACK. k 4: clock 6, k 5: clock 8, k 6: clock 6 에서 lost |
| g | k 3 은 40 경우 모두 실패, ACK 자리 STOP 20 경우 모두 실패, ACK 자리 START 는 약 300~340 ns 미만에서 실패 |

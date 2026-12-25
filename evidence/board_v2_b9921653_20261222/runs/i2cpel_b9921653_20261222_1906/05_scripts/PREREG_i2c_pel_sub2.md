<!-- v2 C1 응용(I2C SDA open drain, SCL 하강 기준 pelsel.oe)과 C2(SCL push-pull 1 대 상대의 0) 보드 시험의 사전 등록 판정 기준(sub2, 2026-12-22). 실행 전에 고정하고 OTS 도장을 찍음 -->
# PREREG: v2 C1 응용 I2C + C2 보드 시험 (ZCU104 y03, sub2, 2026-12-22)

## 무엇을 보는가
1. C1 응용: hart 0 이 `pelsel.oe 2, 0`(SCL 하강 기준)으로 SDA(P1, open drain: 출력 bit 0, enable 1 = 당김)를 SCL 하강 +12 에 당기고 다음 하강 +30 에 놓습니다. I2C 규칙대로 SDA 가 SCL low 안에서만 바뀌는지 봅니다. 대조군: 기준을 SCL 상승으로 잡은 rise 는 SDA 가 SCL high 에서 바뀌는 위반이 나와야 합니다.
2. C2: SPEC_C1_C2.md 의 정의(칩이 1 을 구동하는 상태가 두 clock 넘게 이어진 구간에 선이 0 이면 sticky 플래그)에 맞는 구성만 씁니다. open drain 인 SDA 는 칩이 1 을 몰지 않으므로 규격상 플래그가 서지 않습니다. 그래서 C2 는 SCL 에 둡니다: hart 1 이 SCL(P2)을 push-pull 로 내고, 상대(호스트 PADS)가 SCL 을 0 으로 잡으면(clock stretching 꼴) CONT_R bit 2 가 서고, 정상 전송에서는 0 입니다.

## 비트와 관측 경로
- 비트: 허용 목록의 v2 y03 데모 비트 `zcu104_demo_e3_strip.bit` md5 b99216530cc6ec926b704dda7b87f5f4, ILA 깊이 16384, 50 MHz.
- preset 0, loop/SPI/SPIS/CAN 끔. `pad_oe[3]` = 칩 uio_oe[1](SDA 당김, S1 패드는 늘 입력이라 핀으로 나가지 않음), `uio_out[2]` = SCL. P2 는 pad 모델 안에만 있고(호스트 PADS 와 wired AND), 칩이 실제 핀을 모는 줄은 없습니다. J87-3, J87-7 은 쓰지 않습니다.

## 펌웨어 (i2c_images.json, build_i2c_image.py)
- hart 1: `high 2` / `low 2` 를 ldi r1,40 + djnz 로 반복(주기 170 clock).
- fall: `pelsel.oe 2, 0`, `low 1`, `rel 1`, 반복 `plaunch 1, 1, 12` / `plaunch 1, 0, 30`. rise: 같고 `pelsel.oe 2, 1`.

## 기대값 (시뮬레이션에서 먼저 뽑음: ../sim/test_i2c_board.py, v2 작업 트리 c81b1c6d RTL 무변경, tb.v WAND_BUS WAND_DLY=1)
- fall: 16384 표본에 SCL 하강 96, SDA 변화 96, 모두 SCL low 안. 당김은 SCL 하강(ILA 의 uio_out[2] 1->0) +13, 놓음 +31.
- rise: SDA 변화 96, 96 모두 SCL high 에서 바뀜(위반).
- C2(fall 실행 중, 5000 clock 간격): clear0 0x00, normal 0x00, SCL 을 0 으로 잡은 동안 pull1 0x04, pull2 0x04, 놓은 뒤 after 0x04(놓기 전 마지막 set), cleared 0x00.

## 판정 기준 (i2c_judge.py, 한 줄 I2C_JUDGE)
- 공통(fall, rise): SCL 주기 169~171, SDA 변화 80 개 이상.
- fall PASS: SDA 변화가 모두 SCL low 이고 SCL edge 에서 3 clock 넘게 떨어짐, 그리고 SCL 하강 뒤 offset 이 당김 13 ±1, 놓음 31 ±1.
- rise(대조) PASS: SCL high 에서 바뀐 SDA 변화가 80 개 이상.
- c2 PASS: 여섯 값이 위 기대와 모두 같음.
- 보드 PASS = 세 줄(fall, rise, c2) 모두 PASS. FAIL 이나 NOTRUN 이 하나라도 있으면 PASS 가 아닙니다. 기준은 실행 뒤 바꾸지 않습니다.
- 판정기 자체 시험(실행기 PRECHECK 에서 매번): 시뮬레이션 자료로 fall, rise, c2 PASS, 대조 셋(fall 판정에 rise 자료, rise 판정에 fall 자료, pull1 을 0 으로 바꾼 c2)은 FAIL.

## 고정한 파일 (sha256)
- i2c_judge.py f709c29d2821c6867edf1f362a81aa66318190497a86b811c7f6991a10bc90af
- i2c_images.json ff106168876db090c112bed3cd3945d8a128a62333ab9594bee567e66efaf746
- i2c_pel.py 250fb89ea703f55d653c7320dbe54a1cbfcb5f220a0495ca38d7a9d533c65abb
- run_i2c_pel_y03.sh d10c296b9accac0e08f132db095d16f432b720b404fe70c71a36edd5069fb4a8
- build_i2c_image.py 7184e783880ff553bd1dfb956f90b4145225bd204fe376cf8b3d9391717791c5
- ../sim/test_i2c_board.py 796c9e782ab40c96b6935d0e0553229cc2476f660d2199b73b642b9396e2ceb2
- ../sim/i2c_expect.json e17803751f40618f12ad381af3819322166deaf3287255c8cde6494aa61603fa

## 범위 밖
- 실제 I2C 장치와 실제 핀의 open drain 전압은 보지 않습니다. SDA 의 C2 는 규격상 서지 않으므로 시험하지 않습니다. 기준 SCL 은 칩 자신의 hart 1 이라 외부 위상 흔들림이 없습니다.

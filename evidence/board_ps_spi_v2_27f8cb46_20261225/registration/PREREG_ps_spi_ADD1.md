<!-- PS SPI 보드 시험 등록(PREREG_ps_spi.md)의 덧붙임 1: 등록문에 적은 시뮬레이션의 훑기 숫자가 시험대의 클록 중복 때문에 틀렸던 것을 바로잡음(지휘 12-25) -->
# 덧붙임 1: 등록문의 시뮬레이션 숫자를 바로잡음 (보드 실행 전)

작성 2026-12-25 07:50:42 KST(`date`). 원래 등록: `PREREG_ps_spi.md`(sha256 `f6a09170ef6015a9f6dba1a642f018e24ebac5c70c4cf2d75cb3d7096b8f06bf`, 도장 2026-12-25 07:19:27). **이 덧붙임을 쓰는 지금까지 SPI 보드 시험은 한 단계도 시작하지 않았습니다.** 07:19 에 걸어 둔 차례 실행기는 보드가 비기 전인 07:25 에 멈췄습니다.

## 1. 무엇이 틀렸나

- 저장소의 시험대 `test/test.py` 의 `Bench.start()` 는 부를 때마다 클록 발생기를 하나 더 켭니다. 연결 시뮬레이션 `sim/test_ps_spi.py` 는 시험 하나 안에서 설정을 많게는 일곱 번 새로 했고(125 MHz /256: 자체 탐색 한 번, 고정 offset 여섯 점; 다른 설정은 다섯 번), 그래서 뒤로 갈수록 여러 발생기가 `clk` 하나를 함께 몰았습니다. 셋 이상의 위상이 어긋나면 20 ns 안에 상승 edge 가 여러 번 생겨 칩이 50 MHz 보다 빠르게 돕니다. 그때의 "+52 clock" 은 실제로는 더 짧은 시간이라 통과해서는 안 될 점이 통과했습니다.
- 영향을 받은 숫자: 등록문 2a·2b 절의 **고정 offset 훑기 열 전부**(133.9, 125, 214 MHz). 도장 직후에 나온 125 MHz /256 의 +51·+52 통과도 같은 까닭입니다.
- 영향을 받지 않은 숫자: 칩이 스스로 찾은 lo, hi, offset 과 PEL_R, 214 MHz /128 의 실패. 이들은 저마다 자기 시험의 첫 설정(발생기 하나)에서 나왔습니다(`sim/run_043632.log` 16·67·76 행, `run_051106.log` 16·67·100·151 행, `run_061213.log` 21·72·83·134 행).

## 2. 바로 잰 값

한 점에 한 프로세스, 발생기 하나로 다시 쟀고, 점마다 칩 클록이 50.0 MHz 인 것을 함께 쟀습니다(`sim/points_add1/`, 시험 `test_ps_point.py`; 호스트 모형 `Cdns` 와 펌웨어는 등록문의 것과 같음). 214 MHz 는 보드에서 쓰지 않으므로 다시 재지 않았습니다.

| 기준 클럭, 분주 | 비트당 clock | 칩이 찾은 lo, hi | 등록문의 훑기(틀린 시험대) | 다시 잰 훑기(8 회 읽기) | 모두 맞은 창 | 훑기 - 칩 |
|---|---|---|---|---|---|---|
| 133.9 MHz /128 | 47.8 | -23, +23 | -24 실패, -23·+23 통과, +24 실패 | -24 0/8, -23 8/8, +23 8/8, +24 0/8 | -23, +23 | +0, +0 |
| 133.9 MHz /256 | 95.6 | -47, +47 | -48 실패, -47·+47·+48 통과 | -48 0/8, -47 8/8, +47 8/8, +48 0/8 | -47, +47 | +0, +0 |
| 125 MHz /128 | 51.2 | -25, +24 | -27·-26 실패, -25·+24 통과, +25·+26 실패 | -26 0/8, -25 8/8, +24 8/8, +25 0/8 | -25, +24 | +0, +0 |
| 125 MHz /256 | 102.4 | -51, +50 | -53·-52 0/8, -51 6/8, +50·+51 8/8 (도장 뒤 +52 도 8/8) | -52 0/8, -51 6/8, -50 8/8, +50 8/8, +51 0/8, +52 0/8, +53 0/8 | -50, +50 | +1, +0 |

네 설정 모두 칩이 찾은 두 끝과 훑기의 두 끝이 ± 1 clock 안에서 같습니다.

## 3. 바뀌는 것과 바뀌지 않는 것

- 바뀌는 것: 등록문 2a·2b 절의 훑기 숫자를 위 표로 읽습니다. 그뿐입니다.
- 바뀌지 않는 것: 실행기와 모든 파일(12 절의 해시), 순서, 두 속도 규칙(spi0_ref 120 ~ 144 MHz), 판정 기준(± 1 clock), 대조군, 멈춤 조건, "창의 위치와 폭에 대한 예측을 두지 않는다"(2 절). 보드에서 나온 값을 보고 바꾼 것은 없습니다.
- 07:25 와 07:31 사이에 기준 클럭을 150 MHz 로 바꾸는 판을 검토했으나 원인이 시험대로 밝혀져 만들지 않았습니다(초안은 `*_superseded*` 로 남김).

## 4. 함께 알려진 것

- 같은 보드 비트로 12-25 07:45 에 시작한 PS CAN 시험(`PREREG_ps_can.md`)은 overlay 단계에서 멈췄습니다. 부트 이미지의 전원 관리 설정에 CAN0 이 없어 커널이 `request failed for node 47: -13` 으로 거절당했습니다. SPI0 도 같은 거절을 받으면 이 시험은 7 절 2 의 확인에서 멈추고, 그대로 기록합니다.

## 5. 파일과 해시

```
9710b4e40b12535c23f40e29ed64ca1ca837cdd438f5ae2b1d6ffe919ee8b06c  sim/points_add1/test_ps_point.py
7364547755d6be0e2b550f43aa4ec235c54a94cb7e74e1d6f7410173f0d5a46f  sim/points_add1/ps_points.sh
47c4350b0d0e230db4f25ca9a4ef3744a4fd4fa94040bf241daaf75499c6fd06  sim/points_add1/ps_points2.sh
53de9926ccd2014992635c5b61cbad139292d64b22369c3537383b5688c5147c  sim/points_add1/points.txt
accc82459e9fb13a961ecb254e67d8e93d127ec1f8a51e7872746f372ff3278b  sim/points_add1/points2.txt
e3795b0cce0fc2501bdbf3781a5b755af67b02adbe95d9d7dad9b0ad3956a627  sim/points_add1/t_7468_128_-23/run.log
92402565489e57ecc8869d75af63378a1d3f5cd6528fc4fa449ba39f8531d83d  sim/points_add1/t_7468_128_-24/run.log
fd03fef57efc4af4dedc85000eec3111d6694259eaf3f3fac47de630766b2bd8  sim/points_add1/t_7468_128_23/run.log
4a55c357e1472992473b7309f19e440bdba37f8f5f7856cc9edd35436a23cb70  sim/points_add1/t_7468_128_24/run.log
c20fc2ea4f04c601a493938a385b39b590bd113383737caf1cc6e6b1e034ba6b  sim/points_add1/t_7468_256_-47/run.log
de094d8fb7c63e0d54b684c3edc6acc0e6525a0838c7d3126f0ab94adacdb17d  sim/points_add1/t_7468_256_-48/run.log
fde2b8aedc05694b41b6c76dc0a52bbf0173e690fdffaf4b5de6d3f975569f11  sim/points_add1/t_7468_256_47/run.log
0a7ef1ed328282e9f8bfa6684fa31fc7f888dcffeaf9dced2e6a9fbdd5fb1a08  sim/points_add1/t_7468_256_48/run.log
08a3207252e1969a3c9e45b3d6e27b3b0f139e9e44b95517aed2b342acd936ee  sim/points_add1/t_8000_128_-25/run.log
9dd583a261f7e8079da72fe5ece5606c5a3a7664bbcb1aeb1653cf751a3f08ec  sim/points_add1/t_8000_128_-26/run.log
40ca351c8a5a3bc59551a80fd557d4536d4fba8cd42e5535dda0d3256bee5ce4  sim/points_add1/t_8000_128_24/run.log
4291a7f257c2932d0038c19a500d7ee0899f7f28f37a0c25a96c595b50eabdf5  sim/points_add1/t_8000_128_25/run.log
7bf4e1c707b0dd8e8c45c1a3514c68319b4a31d845cf566364205d4bc77403ca  sim/points_add1/t_8000_256_-50/run.log
27174c873138f6afd81872c42550d9662ac67ce214ca5b0b21cd64946a5fdd0f  sim/points_add1/t_8000_256_-51/run.log
2bcac3a83c0d06cc71d23990de4004eda903486eb50cdae691b89d872a824fdf  sim/points_add1/t_8000_256_-52/run.log
682671b68dfb26e2868488ef0074936b54a19ec19de19077bf3941024645e788  sim/points_add1/t_8000_256_50/run.log
55890234885571f2420f541dbb8121d75d138fa9eb747d100a2ff4e95f753ed2  sim/points_add1/t_8000_256_51/run.log
01e53f202ecc0c8ff3582709eb980e9438ba1968233269aee499e4563bf80be1  sim/points_add1/t_8000_256_52/run.log
322c7d65d86ac7269f1f68e01fc8d63a35a777d5294b2d1fc5f0b3f010869c10  sim/points_add1/t_8000_256_53/run.log
```

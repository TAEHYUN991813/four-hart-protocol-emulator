<!-- K3b(칩이 host 의 sampling window 양 끝을 스스로 찾음)를 v2 RTL 비트로 다시 하는 보드 시험의 사전 등록: 예측, 판정, 충돌 방지 순서, 실패 처리 (sub2, 2026-12-23, 보드 실행 전) -->
# PREREG: K3b on v2 (2026-12-23, sub2)

결과를 보기 전에 무엇을, 어떤 순서로, 어떤 판정으로 할지 고정합니다. 이 문서와 아래에 해시를 적은 파일은 OTS 도장을 찍은 뒤 바꾸지 않습니다. 바꿔야 하면 새 추가 등록을 씁니다.

## 1. 왜 다시 하는가
- 대표 주장 K3b 의 증거(evidence/board_k3b_pel_auto2_0eeefc8d_20261123)는 bit 0eeefc8d(src 333edc3a)의 것입니다. 그 뒤 pe_pel.v 가 6033bf35 에서 바뀌었고, Protocol Block 의 핀 입력도 한 clock 더 늦어졌습니다(21645a1d, fpga/zcu104_demo/su_spi_slave/README.md:47). 그래서 제출 RTL(v2, src a3aca5e2)에서는 K3b 가 확인되지 않았습니다(r1/judge_view.md 2 번).

## 2. 무엇이 같고 무엇이 다른가
- 같음(해시가 K3b 기록과 같음을 확인함):
  - 칩 펌웨어 `fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe` 의 이미지 `images_pel_auto2.json`(274 워드, SHA-256 fd7b79cc…). 지금 어셈블러로 다시 만들어도 같습니다.
  - 판정기 `judge_auto2.py`(SHA-256 8e95ed0a…, 기본 `--min-repeat 1000`).
  - G474 host 펌웨어 `g474_spi_autooff2.bin`(SHA-256 06f51c29…, `main_autooff2.c` 92cec7c).
  - 명령 순서는 `6`, `7`, `F37` 뒤 `6`, `R` 뒤 `6`, `R` 뒤 `7` 입니다(K3b 의 drive_k3b.py 와 같음).
- 다름:
  - 칩 RTL 은 v2 입니다. 칩 tree 07_WT/v2_c1c2_20261220(c81b1c6d) 의 src Verilog 는 a3aca5e2 와 같고, 다른 것은 src/config.json(하드닝 설정, FPGA 에서 읽지 않음)뿐입니다.
  - FPGA 비트는 02_FPGA_BUILD/zcu104_demo_v2k3b_y03_20261223 의 새 비트(zcu104_demo_e3_strip.bit md5 504654b17ac76097f7aa504070a72ccd, strip 전 e3 md5 800457eb4962a7e35d5df0d7924d03ee)입니다. 허용 목록 비트 b9921653 과 다른 곳은 래퍼 한 곳(wrapper_k3b.diff)입니다. J87-8(S1)을 칩 P1(MISO)로 구동하는 것은 preset 0 이고 PADS bit 18(pads_spis)이며 칩 uio_oe[1] 이 1 일 때뿐입니다. 그 밖의 preset 과 전원 인가 직후에는 지금처럼 입력입니다.
  - ZCU104 는 Y4·Y5 손상 때문에 y03(정상 구역) 재배치 비트만 씁니다. 핀은 MOSI = S0(J87-2, pad 2), MISO = S1(J87-8, pad 3), SCK = S2(J55-8, pad 7), CS = S3(J87-4, pad 4) 입니다.
- 배선: 11-30 이후 G474 배선(PA7 MOSI-S0, PA6 MISO-S1 과 R33 220 Ω, PA5 SCK-S2, PA4 CS-S3)이 그대로라는 것은 추정입니다(근거 ZCU104_G_PINS_sub2.md 의 S0~S3 역할, fpga/zcu104_demo/su_spi_slave/README.md:51). R33 이 지금도 선에 있다는 것도 추정입니다. 아래 순서는 R33 이 없다고 가정합니다.

## 3. 보드 전 검사 (모두 PASS 여야 보드로 감)
- 새 비트: strip_bit.py --pmod OK(한도 12 그대로), OE 검사에서 j87_8 의 T 가 pads_spis 경로에서만 오는지, contention_check_k3b.py(원본에 J87-8 의 k3b 행 하나만 더한 사본) 0 violations, timing WNS·WHS ≥ 0, 배선 오류 0.
- 이 비트의 allow_md5.txt 등록은 soak r4 가 끝난 뒤에 합니다(soak 의 파일 해시 보호).
- 이미지, 판정기, host 펌웨어의 SHA-256 이 위와 같은지 실행기가 다시 확인합니다.

### 3.1 새 비트 검사 결과 (12-23 01:50, 보드 전)
- 빌드: BUILD_OK(기본 비트 26791b1f), replace_edge2, route_two(남은 미배선 14 넷을 배선), routing errors 0, WNS 4.084 ns, WHS 0.015 ns.
- strip_bit.py --pmod: OK, 띠 밖 추가 10 열(한도 12).
- OE 검사: OE_CHECK PASS, j87_8 LIVE(T 는 LUT3). 그 LUT3 은 INIT 8'hDF 이고 입력은 I0 = pad_oe[3], I1 = u_chip_i_11, I2 = pads[18](pe_host 의 pads_q_reg[18])입니다(t_trace.out). 그래서 T = 0(구동)은 pads[18] = 1, pad_oe[3] = 1, I1 = 0 일 때뿐입니다. I1 은 pads_spis 의 나머지 조건(preset 0, route_can 아님, pads_loop 아님)을 묶은 것으로 보지만, 그 식은 따로 추적하지 않았습니다. 전원 인가 직후에는 pads_q 가 0 이라 입력입니다.
- J87-8 의 출력 설정은 LVCMOS33, DRIVE 12(XDC 에 값이 없어 기본값; 다른 출력 핀은 8)입니다.
- contention_check_k3b.py: spi_master·presets 0 에서 0 violations(8 protected), 모든 G474 상태·preset 0 에서 0 violations(48 protected), 기본 전체에서 0 violations. protected 는 모두 R33 220 Ω 이 있다는 가정 위의 판정이라, 4 절 순서가 그 가정에 기대지 않게 했습니다.
- 예행: `PRECHECK_ONLY=1 DRY_VCP_MAIN=sim_v2/vcp_sim2.txt run_k3b_v2.sh` → PRECHECK_PASS, 판정기 AGREES(--min-repeat 0). 음성 대조로 시뮬레이션 출력의 BR 6 k=16 read 한 바이트(a5 → a4)를 바꾼 사본은 DIFFERS 입니다. wiring_judge.py 자체 시험 4 건이 PASS 입니다.

## 4. 보드 순서 (충돌 방지; 한 단계라도 확인이 안 되면 거기서 멈추고 보드를 idle 로 되돌림)
1. soak r4 가 끝나고 지휘가 시작을 알린 뒤에만 시작합니다. 보드에는 idle 비트(허용 목록 health_pd 또는 지금의 idle 절차)가 올라가 있어야 합니다.
2. G474 플래시 백업: STM32CubeProgrammer(ST-LINK SN <ST-LINK serial> 를 이름으로 지정)로 전체를 읽어 저장하고 SHA-256 을 적습니다. 읽기가 실패하면 멈춥니다.
3. G474 에 `g474_spi_autooff2.bin` 을 굽고 다시 읽어 같은지 확인합니다. 이 펌웨어는 PA6 을 SPI1 의 MISO(입력)로 둡니다.
4. G474 가 PA6 를 놓았는지 확인합니다. SWD 로 GPIOA_MODER(0x48000000)의 PA6 칸(bit 13:12)이 10(AF)이고, AFRL 의 PA6 이 5(SPI1)이며, SPI1_CR1(0x40013000)의 MSTR 가 1 인지 읽습니다. 셋 중 하나라도 다르면 멈춥니다.
5. FPGA 에 새 비트를 올리되 PADS bit 18 은 끈 채(preset 0, spi_slave False)로 둡니다. 이때 J87-8 은 입력입니다. ILA 로 pad_in[3] 을 1,000 표본 넘게 봅니다. 선이 한쪽 level 로 고정되어 있거나 떠 있으면 그대로 적습니다. G474 가 구동하는 신호(SPI 트래픽이 없는데 바뀌는 level)가 보이면 멈춥니다.
6. 배선 확인(본 측정 전 한 번): 칩에 고정 offset SPI device 펌웨어 `pel_sweep/spi_device_pel_g474.pe`(images_pel_sweep.json, 86 워드, offset 0)를 올리고 PADS bit 18 을 켭니다. G474 명령 `6` 을 한 번 보냅니다.
   - PASS: 32 개 read 가 모두 `00 a5 5a c3 3c` 입니다.
   - FAIL: 하나라도 다릅니다. 이때는 배선 문제로 기록하고 K3b 의 결과로 세지 않습니다. 원인을 찾기 전에 본 측정으로 가지 않습니다.
7. 본 측정: 칩에 `images_pel_auto2.json` 을 올리고 2 절의 명령 순서를 보냅니다. G474 가 출력한 것 전부를 vcp.txt 로 남깁니다.
8. 끝: PADS bit 18 을 끄고 칩을 멈추고 보드를 idle 로 되돌립니다. G474 는 백업 펌웨어로 되돌리지 않고, 굽기 기록만 남깁니다(되돌림은 지휘가 정함).

## 5. 예측 (v2 RTL 시뮬레이션에서, 보드 전에 고정)
- `run_sim2.sh`(test_pel_auto2.py, G474 모델: MISO 를 SCK rise 5 ns 전에 읽음, SCK 는 칩 clock 에 묶이지 않음)를 v2 tree(docs-wip fcfb4dfd, src a3aca5e2 의 Verilog)에서 taehyun 으로 돌렸습니다(12-23 00:4x, 3 시험 PASS, sim_v2/auto2.txt, sim_v2/vcp_sim2.txt).
  - BR 6: lo -22, hi +21, offset -1
  - BR 7: lo -44, hi +43, offset -1
  - F37 뒤 BR 6: lo -18, hi +21, offset +1
- 이 시뮬레이션의 VCP 출력(sim_v2/vcp_sim2.txt)은 K3b 때 v1 RTL 로 만든 fpga/zcu104_demo/pel_auto/vcp_sim_k3b_20261123.txt 와 바이트까지 같습니다. 그래서 예측 파일은 K3b 때 고정한 `prediction_k3b_20261123.json`(SHA-256 9f023bcf01c0aa92…, 각 값 ± 1 clock)을 바꾸지 않고 그대로 씁니다.
- 대조로, 같은 판정기를 이 시뮬레이션 출력에 `--min-repeat 0` 으로 돌리면 AGREES 가 나옵니다(1000 회 반복 읽기는 보드에서만 하므로 0 으로 둠). 보드 판정은 기본값 1000 입니다.
- 비교: K3b 의 0eeefc8d 보드 값은 BR 6 에서 -22, +20, -1, BR 7 에서 -44, +43, -1 이었습니다. v2 의 Protocol Block 입력 한 clock 지연(21645a1d)이 PEL 경로와 무관하다는 것은 이 시뮬레이션으로만 압니다.

## 6. 판정
- `AUTO2_JUDGE AGREES` 가 나와야 합니다. 판정기는 K3b 와 같은 judge_auto2.py 이고 기본 설정(--min-repeat 1000)이며, 예측 파일 prediction_k3b_20261123.json 을 넘깁니다. 칩의 48 개 판정과 G474 가 읽은 것이 round 마다 같아야 하고, lo·hi·offset 이 펌웨어의 규칙대로 그 판정에서 나와야 합니다.
- lo, hi, offset 이 5 절의 예측 ± 1 clock 안에 있는지는 판정기가 예측 파일로 봅니다.
- 음성 대조(K3b 의 round 37): `F37` 뒤 `6` 에서 round 37 의 write-back 을 한 bit 바꾸면, 칩은 그 round 를 실패로 보아야 합니다. 그 결과 lo 가 바뀌거나(K3b 에서는 -22 → -18), round 37 이 위아래 끝 바깥에 있으면 그 판정 bit 하나만 바뀌어야 합니다. 바뀌지 않으면 FAIL 입니다.
- 반복: `R` 뒤 1000 번의 결과 읽기가 모두 같아야 합니다.

## 7. 실패했을 때
- 4 절 1~5 단계에서 멈추면 보드 결과가 아니라 준비 실패로 적고, 다시 하기 전에 원인을 적은 추가 등록을 씁니다.
- 6 단계(배선)가 FAIL 이면 배선 문제로 적고, K3b 의 성패로 세지 않습니다.
- 7 단계가 `AUTO2_JUDGE` 에서 FAIL 이거나 예측 밖이면 그대로 적습니다. 다시 돌리는 것은 원인을 적은 추가 등록 뒤에 한 번만 합니다. 첫 결과는 지우지 않습니다.

## 8. pelsel.oe 를 쓰는 추가 시험 (같은 배선)
- 등록하지 않습니다. MISO 를 output enable 로 내려면(open drain) 선에 pull-up 이 있어야 합니다. 그런데 G474 의 PA6 pull-up 을 켜는 host 펌웨어가 없고(main_autooff2.c:115 는 AF 만 설정), 새 펌웨어를 만들면 K3b 와 같은 host 라는 조건이 깨집니다. 그래서 따로 정할 일로 남깁니다.

## 9. 고정한 파일
SHA-256:
- `07_WT/v2_docs_wip_20261222/fpga/zcu104_demo/pel_auto/images_pel_auto2.json` fd7b79cc6a92e1cb0c773e307977e62f22462bcb8cbf76c7a4b0791d56267d7a
- `07_WT/v2_docs_wip_20261222/fpga/zcu104_demo/pel_sweep/images_pel_sweep.json` a0d77461179d1a03407697362b5885576ff9d71db569d569182f8c4f9bfb253c
- `07_WT/v2_docs_wip_20261222/fpga/zcu104_demo/pel_auto/judge_auto2.py` 8e95ed0a1451b514fc0eb7f41df6d0736c6fa1e3b2aaa0f00625987e52148a02
- `07_WT/v2_docs_wip_20261222/fpga/zcu104_demo/pel_auto/prediction_k3b_20261123.json` 9f023bcf01c0aa927a573e21ffb01265cceeb8b2d08f71004885b6459d04a3d1
- `07_WT/v2_docs_wip_20261222/evidence/board_k3b_pel_auto2_0eeefc8d_20261123/logs/g474_spi_autooff2.bin` 06f51c29b3b08011c108f3f4fcec9da5efe91f4392831c97038a9cd5610eff3b
- `GATE/v2_20261220/k3b_v2/run_k3b_v2.sh` 91c67aef83c6761afa66f99581a170aa10e565ff800567de27e378d3a23aaa93
- `GATE/v2_20261220/k3b_v2/k3b_board.py` 7941ff47c4cff1e9d6d6ea23ab0a725e2e190e19259296da4afad770df808c80
- `GATE/v2_20261220/k3b_v2/wiring_judge.py` c10926eea0cbfc07e3e2dda68f39f18d09c767cd0fcba69eb28552e44d7f58a0
- `02_FPGA_BUILD/zcu104_demo_v2k3b_y03_20261223/contention_check_k3b.py` 64b727602aa52e1db7937a829016426812678dd710947e3efd4d6c9180e5a8c4
- `02_FPGA_BUILD/zcu104_demo_v2k3b_y03_20261223/zcu104_demo_e3_strip.bit` b82a29972c36a73b5f373aca94ecadd59aa75335c1b91a855a060b374bf48a41
- `02_FPGA_BUILD/zcu104_demo_v2k3b_y03_20261223/zcu104_demo_e3.ltx` fe8a7f750d5adcd0cdb3445a27ab459b5a17962c9bc35700a2939d95348d8ce3
- `02_FPGA_BUILD/zcu104_demo_v2k3b_y03_20261223/wrapper_k3b.diff` 6f8d2abbdc645e1f79c8bbb0e9eb1d75ddbbe6801808561de6fe47ce78b2bc9f
- `GATE/v2_20261220/k3b_v2/sim_v2/vcp_sim2.txt` f7c5c865a077ebeff5df694031f6a17c8e421951f65626f754eb8d889ce4110a
- `GATE/v2_20261220/k3b_v2/sim_v2/auto2.txt` d030b4aff4db22c95014bfb3752b909cbc120a82bf9056b749cb1056d5d59d98

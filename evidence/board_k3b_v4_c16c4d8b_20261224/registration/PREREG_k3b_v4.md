<!-- v4 RTL 비트로 K3b(호스트가 응답을 바르게 읽는 offset 범위의 두 끝을 칩이 스스로 찾음)를 다시 하는 보드 시험의 사전 등록 -->
# PREREG k3b_v4

작성 시각은 2026-12-24 10:28:06 이고, 보드 실행 전입니다. J 는 `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102`, K 는 이 폴더, E 는 `J/07_WT/v4_next_sub3_20261224/evidence/board_k3b_v2_504654b1_20261223` 입니다. offset 의 단위는 칩 clock(20 ns)입니다.

초안은 10:28:06 에 썼고, 지휘가 2026-12-24 11:04:49 에 1 절의 문구를 고치고 3 절과 9 절에 새 비트의 값을 채웠습니다. 이때도 보드 실행 전입니다. 도장 뒤에는 이 문서와 9 절의 파일을 고치지 않습니다.

## 1. 목적

제출 RTL(v4, src tree 8c316b21, RTL_REV 0x10)의 FPGA 에뮬레이션이 STM32G474 의 SPI1 을 상대로, 호스트가 응답을 바르게 읽는 offset 범위의 두 끝(lo, hi)을 스스로 찾고, 그 값이 같은 배선에서 호스트가 먼저 잰 범위와 같은지 확인합니다. 이 문서에서 "창" 은 이 통과 범위를 가리킵니다. 해석: 호스트가 읽는 시점은 통과 범위의 바깥인 실패 구간 안에 있습니다. 12-23 배선의 BR6 에서는 주기 44.4 clock 중 40 개가 통과했고 실패 구간은 약 4.4 clock 이었습니다(11-23 배선에서는 43 개 통과, 약 1.4 clock). 지금 README 17 행은 이 시험이 "it has not run on the submitted RTL" 이라고 적고 있습니다.

## 2. 방법

### 2.1 두 단계

1. **1 단계, 호스트가 잼** (`run_k3b_v4_sweep.sh`): 칩에 고정 offset 펌웨어 `pel_sweep_g474` 를 올리고 offset 을 1 clock 씩 바꿉니다. offset 마다 호스트가 48 회 읽고, 48 회가 모두 `00 a5 5a c3 3c` 이면 통과입니다. BR6(1.125 MHz) 28 개, BR7(562.5 kHz) 25 개이며, 12-23 의 ADD5 와 같은 목록입니다.
2. **예측 고정**: `make_prediction.py` 가 1 단계의 원자료에서 `prediction_k3b_v4_stage1.json` 을 만듭니다. 손으로 고치지 않습니다. 이 파일에 도장을 찍습니다.
3. **2 단계, 칩이 찾음** (`run_k3b_v4_main.sh`): 칩에 11-23 과 바이트까지 같은 이미지 `pel_auto2` 를 올립니다. 명령은 `6 7 F37 6 R 6 R 7` 입니다. 실행기는 예측 파일의 도장이 없거나, 1 단계 원자료에서 다시 만든 것과 다르면 멈춥니다.

이미지의 해시가 11-23 부터 같으므로, 칩에는 1 단계의 결과가 들어가지 않습니다. 호스트 펌웨어는 읽은 값을 되돌려 쓰기만 합니다.

### 2.2 12-23 과 같은 것

칩 펌웨어 이미지 두 개, G474 펌웨어, 명령 순서, 훑는 offset, 본 판정기 `judge_auto2.py`, 배선 판정기, 훑기 판정기, 보드 스크립트 `k3b_board.py` 는 바이트까지 같습니다(9 절의 해시). G474 백업, PA6 확인, J87-8 idle 확인, 배선 확인(offset 0, 48/48), 핀 관문, 복원의 순서도 같습니다.

### 2.3 12-23 과 다른 것

1. 비트: v2(504654b1) 대신 v4 의 새 비트입니다(3 절).
2. 순서: 12-23 은 칩의 탐색 뒤에 호스트가 훑었습니다. 이번에는 호스트가 먼저 훑고, 그 값을 예측으로 고정한 뒤 칩이 찾습니다.
3. 예측 파일: 11-23 배선의 값 대신 1 단계의 값을 씁니다. 허용 폭(각 값 ± 1 clock, coarse ± 1)은 그대로입니다. 11-23 의 예측 파일로도 판정해 `WITH_1123_PREDICTION` 한 줄로 함께 공개합니다.
4. OE 검사의 문구: 12-23 의 실행기는 `j87_8` 줄이 있는지만 보아서, MISO 를 구동하지 못하는 비트(CONST_HIZ)도 통과시켰습니다. 이번에는 `LIVE` 여야 합니다(`selftest/selftest.out` 의 마지막 두 줄).
5. 시작 조건: `/tmp/jane_zcu104.owner` 가 있거나 soak 잠금이 잡혀 있으면 멈춥니다. 12-23 에는 `wait_r4.sh` 가 이 일을 했습니다.
6. 측정이 끝난 뒤 칩의 RTL_REV 를 읽어 기록합니다.
7. 칩 host 도구는 `07_WT/v4_pelper_20261222/host/pehost` 를 씁니다. v2 의 것과 파일 내용이 같습니다.
8. 출력 폴더는 `40_BOARD_EVIDENCE_20261119/k3b_v4_sweep_*` 와 `k3b_v4_*` 이고, 해시와 도장 검사는 이 등록문을 봅니다.

## 3. 대상

- 칩 소스: `J/07_WT/v4_pelper_20261222` 의 src tree 8c316b21 입니다. `v4_next_sub3_20261224` 의 HEAD:src 와 같은 tree 입니다(`git rev-parse` 로 확인했습니다).
- **비트: 2026-12-24 10:50:09 ~ 11:01:12 에 새로 만들었습니다.** 재생기 비트 8ead8296 으로는 이 시험을 할 수 없습니다. 그 비트에서 MISO 핀 J87-8 은 입력 전용입니다(`source_scratch/zcu104_demo/rtl/zcu104_demo_top.v` 166 행 `.T(1'b1)`, `oe_check_y03.txt` 13 행 `CONST_HIZ`). 그래서 504654b1 의 래퍼에 v4 의 src 를 넣은 비트를 새로 만들었습니다(`built_from.txt`, 빌드 스크립트 `run_k3b_build.sh` 는 12-23 의 것에서 src 작업 트리와 CPU 코어 지정만 바꿨습니다).
  - 폴더: `J/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03`
  - `zcu104_demo_e3_strip.bit` md5: `c16c4d8b098dc1e285909fd7fddefe12`, sha256: `5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9`
  - WNS 4.019 ns, WHS 0.016 ns, 배선 오류 0 (`run_k3b.out`). strip: `OK: design stays out of the damaged area`, 손상 구역 밖에 남긴 열 9 개(한도 12 그대로)이고, 12-23 비트 504654b1 의 10 개에서 (4, 184) 하나가 빠진 부분집합입니다(`strip_e3.out`). OE: `OE_CHECK PASS`, `j87_8 M9 LIVE`, `oe_check_e3.txt` 는 12-23 의 것과 같습니다. 충돌 검사: 두 조건 모두 `CONTENTION_CHECK PASS: 0 violations` (`contention_k3b.txt`). 끝난 뒤 src tree 는 8c316b21, 고친 파일 0 입니다
- 발사기 `src/pe_pel.v` 는 v2 와 v4 에서 출력 `period_q` 의 폭(16 bit → 23 bit)만 다릅니다. 예측, 발사, 추정기의 식은 같습니다(diff 로 확인했습니다). 바뀐 Verilog 는 `pe_core.v`(주석), `pe_hostif.v`, `pe_pel.v`, `project.v` 네 개입니다.
- 배선(12-22 핀 표와 12-23 등록문의 값):

| 신호 | G474 | ZCU104 | 칩 |
|---|---|---|---|
| MOSI | PA7 | J87-2 (S0) | P0 |
| MISO | PA6, R33 220 Ω | J87-8 (S1) | P1 |
| SCK | PA5 | J55-8 (S2) | P2 |
| CS | PA4 | J87-4 (S3) | P3 |

- 배선을 식별하는 값: 핀 관문 키 `board1_usbfs_s1m9u` 의 `pu=ff9f pd=db9f`, J87-8 idle 16,384 표본이 모두 1, 배선 확인 48/48, G474 원본 플래시 sha256 `f9c168c2...`, ST-LINK 이름(실행기에 있음)입니다. 이 값들은 선의 지연과 상승 시간을 알려 주지 않습니다. 그것을 재는 것은 1 단계입니다.

## 4. 예측

### 4.1 1 단계 (12-23 의 같은 배선에서, 지금 고정)

| SCK | lo | hi | 허용 | 근거 |
|---|---|---|---|---|
| BR6 | -24 | +15 | ± 1 | `E/sweep_1232/judge.txt` 29 행 |
| BR7 | -46 | +38 | ± 1 | `E/sweep_1232/judge.txt` 55 행(호스트 +37), `E/attempt5_1222/run_main_judge.txt` 6 행(칩 +38) |

- 판정 줄은 `SWEEP_K3B BR6 MATCHES_R4 BR7 MATCHES_R4` 로 예측합니다. 12-23 의 ADD5 와 같은 기준입니다.
- BR7 의 위쪽 끝은 12-23 에 호스트 +37, 칩 +38 로 1 clock 갈렸습니다. 이 끝은 이번에도 1 clock 움직일 수 있습니다.

### 4.2 2 단계

- 규칙: 칩이 찾은 lo, hi, offset 은 1 단계에서 만든 예측 파일의 값과 각각 ± 1 clock 안에서 같습니다.
- 1 단계가 12-23 과 같게 나오면 숫자는 다음과 같습니다(`selftest/prediction_from_sweep_1223.json`).

| SCK | lo | hi | offset | 12-23 에 칩이 찾은 값 |
|---|---|---|---|---|
| BR6 | -24 | +15 | -5 | -24, +15, -5 (`run_main_judge.txt` 1 행) |
| BR7 | -46 | +37 | -5 | -46, +38, -4 (`run_main_judge.txt` 6 행) |

- F37 뒤의 BR6 은 lo -22, hi +15, offset -4 입니다(`run_main_judge.txt` 10 행). 판정은 기존 규칙대로 round 37 을 실패로 표시했는지로 합니다.
- 11-23 의 예측 파일로 판정하면 DIFFERS 일 것으로 예측합니다. 배선이 다르기 때문입니다.
- v4 의 결과가 v2 와 같을 것으로 보는 근거는 위의 `pe_pel.v` 비교와 v2 → v4 등가 증명(`GATE/v3v4_20261222/equiv_split_sub2/RESULT_equiv_split_sub2.md` 14, 21, 23 행)입니다. 이 증명은 pelper 를 실행하지 않고 명령 바이트 0x18, 0x1C, 0x36 을 받지 않는다는 조건에서 성립합니다. `spi_device_pel_auto2.pe` 에는 pelper 와 dlyr 이 없습니다. 이 시험의 host 명령에 세 바이트가 없다는 것은 따로 확인하지 않았습니다. v4 로 이 펌웨어를 시뮬레이션하지는 않았습니다.

## 5. 보드 전 검사

`PRECHECK_ONLY=1` 로 두 실행기를 돌려 모두 `PRECHECK_PASS` 여야 합니다. 새 비트는 WNS 와 WHS 가 0 이상, 배선 오류 0, strip OK(한도 12 그대로), OE_CHECK PASS 와 j87_8 LIVE, 충돌 0 이어야 합니다. 그 뒤 지휘가 `allow_md5.txt` 에 등록합니다.

## 6. 판정

- **본 판정은 2 단계의 `AUTO2_JUDGE AGREES` 입니다.** 12-23 등록 6 절의 기준과 같습니다. 판정기는 `judge_auto2.py`(8e95ed0a), 기본값 `--min-repeat 1000` 입니다.
  - 칩의 48 개 판정이 호스트가 읽은 것과 round 마다 같습니다.
  - lo, hi, offset 이 펌웨어의 규칙대로 나오고, 예측과 ± 1 clock 안에 있습니다. coarse 의 양 끝은 ± 1 입니다.
  - `F37` 의 round 37 이 실패로 표시됩니다.
  - BR 마다 1,000 회 반복 읽기의 차이가 0 입니다.
- 1 단계의 판정은 따로 적습니다. 1 단계가 4.1 의 예측과 달라도 두 끝이 온전히 재어졌으면 2 단계로 갑니다. 이때는 "배선 또는 비트의 창이 12-23 과 다르다" 고 적고, 1 단계의 예측이 틀렸다고 공개합니다.
- 1 단계에 틈(GAP), 읽지 못한 offset, 훑은 범위 끝에 닿은 창이 있으면 `make_prediction.py` 가 거부합니다. 이때 2 단계는 하지 않습니다.
- RTL_REV 가 0x10 으로 읽혀야 "제출 RTL 에서 돌렸다" 고 적습니다. 읽지 못했으면 비트의 해시만 근거로 적고, 읽지 못했다는 사실도 적습니다.

## 7. 실패와 재실행

- 배선 확인이 끝나기 전에 멈추면 준비 실패로 적고, 칩의 결과로 세지 않습니다.
- 2 단계가 DIFFERS 이면 그대로 공개합니다. 다시 돌리는 것은 원인을 적은 추가 등록 뒤에 한 번만 합니다. 첫 결과는 지우지 않습니다.
- 두 단계 사이에 배선, 전원, 비트를 바꾸지 않습니다. 바꾸면 1 단계부터 다시 합니다.
- 결과를 본 뒤 예측, 허용 폭, 판정기를 바꾸지 않습니다.

## 8. 숨기지 않는 것

- 11-23(v1 RTL, 옛 배선)은 예측과 맞았습니다(BR6 -22, +20, -1. BR7 -44, +43, -1).
- 12-23(v2 RTL, 지금 배선)의 등록 판정은 `AUTO2_JUDGE DIFFERS` 이고, 이 판정은 바뀌지 않습니다. 예측은 11-23 배선의 -22, +21 과 -44, +43 이었고, 칩은 -24, +15 와 -46, +38 을 찾았습니다. 그 뒤에 등록한 호스트 훑기가 칩의 값과 맞았습니다.
- 12-23 에는 완주하기 전에 네 번 멈췄습니다. 원인은 실행기, 판정기, 백업 명령이었고 칩의 측정은 없었습니다.
- 이번의 1 단계 예측은 12-23 의 결과를 본 뒤에 정했습니다. 2 단계의 예측은 새로 잰 값에서 나옵니다. 따라서 2 단계가 보이는 것은 "칩의 탐색이 호스트의 직접 측정과 같다" 이고, "배선을 모르고 창의 위치를 미리 맞혔다" 가 아닙니다.
- 1 단계의 측정도 같은 칩의 발사기가 놓은 edge 를 씁니다. 1 단계와 독립인 것은 칩의 판정, 탐색, 끝 계산입니다. 발사기의 offset 눈금 자체의 오차는 두 단계에 똑같이 들어가므로 이 시험으로 드러나지 않습니다.
- 12-23 의 본 측정 기록을 12-23 의 훑기로 만든 예측으로 판정하면 AGREES 입니다(`selftest/selftest.out`). 결과를 본 뒤의 계산이므로 판정으로 쓰지 않습니다.
- FPGA 에뮬레이션이며 실리콘이 아닙니다. G474 는 우리 펌웨어로 돌고, sampling 은 SPI1 주변장치가 합니다. 호스트 한 종류, 속도 두 개, 배선 하나의 결과입니다.

## 9. 고정할 파일 (sha256)

- `K/run_k3b_v4_sweep.sh` fdfc4af62e328cb83a947275d366be146d6ef5c39893738da4fe7a702f4bd4e7
- `K/run_k3b_v4_main.sh` d2dc072ead389b3abbd2c6fc8c7ecd07528c0f5bf11faa4f6bf19242577f5c99
- `K/make_prediction.py` 3150845393fc144ac927481b5731e70abc8d272278b0722a1e334d94122142d5
- `K/k3b_board.py` 7941ff47c4cff1e9d6d6ea23ab0a725e2e190e19259296da4afad770df808c80
- `K/wiring_judge_r3.py` 9074697c80015782d35d5c32bb58e208ec18f0fc74d5bb8aae4f89636b3b9838
- `K/sweep_judge_k3b.py` 1066b4d753c2c8137785b76dcb90ecd1b179d37a12e1ba1c1d7fcac1b3092cbe
- `K/judge_auto2.py` 8e95ed0a1451b514fc0eb7f41df6d0736c6fa1e3b2aaa0f00625987e52148a02
- `K/prediction_k3b_20261123.json` 9f023bcf01c0aa927a573e21ffb01265cceeb8b2d08f71004885b6459d04a3d1
- `07_WT/v2_docs_wip_20261222/fpga/zcu104_demo/pel_auto/images_pel_auto2.json` fd7b79cc6a92e1cb0c773e307977e62f22462bcb8cbf76c7a4b0791d56267d7a
- `07_WT/v2_docs_wip_20261222/fpga/zcu104_demo/pel_sweep/images_pel_sweep.json` a0d77461179d1a03407697362b5885576ff9d71db569d569182f8c4f9bfb253c
- `07_WT/v2_docs_wip_20261222/evidence/board_k3b_pel_auto2_0eeefc8d_20261123/logs/g474_spi_autooff2.bin` 06f51c29b3b08011c108f3f4fcec9da5efe91f4392831c97038a9cd5610eff3b
- `02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit` 5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9

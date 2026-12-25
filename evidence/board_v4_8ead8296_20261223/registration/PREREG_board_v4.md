<!-- v4 재생기 비트의 보드 시험 사전 등록: 비트, 행, 판정, 횟수, 음성 대조, 정지 조건, 예측을 보드 실행 전에 고정 (하위 에이전트, 2026-12-23) -->
# PREREG board_v4: v4 새 기능의 ZCU104 재생 시험

작성 2026-12-23, 보드 실행 전입니다. 이 문서와 `SHA256SUMS_board_v4.txt` 의 파일은 고정 뒤에 바꾸지 않습니다. 보드 실행은 지휘가 합니다. 아래에서 J 는 `<work>` 입니다.

## 1. 비트

- `J/02_FPGA_BUILD/zcu104_allproto_play256k_rep_v4_8c316b21_y03_20261223/zcu104_demo_y03_strip.bit`, md5 8ead829630165cd6dbc4a3b185615acc, 탐침 이름은 같은 폴더의 `zcu104_demo_y03.ltx` 입니다.
- 칩 소스는 커밋 a637e2c4 (src tree 8c316b21, RTL_REV 0x10)입니다. 재생기, 최상위, 핀 배치는 v2 재생 비트 278a2d1c 와 같습니다. 바뀐 파일은 `built_from.txt` 에 있습니다.

| 검사 | 결과 |
|---|---|
| 타이밍 | WNS 3.556 ns, TNS 0, WHS 0.011 ns, THS 0, 배선 오류 0 |
| 자원 구역 | 논리와 메모리는 PL 행 Y0~Y3 뿐입니다. Y4 에는 IO 셀 58 개와 입력 FF 1 개가 있고, 종류와 수가 278a2d1c 와 같습니다 |
| `strip_bit.py --pmod` (한도 12, 바꾸지 않음) | OK, 손상 구역에 닿는 frame 0. 추가 열은 12 개로 한도와 같습니다(278a2d1c 는 9 개) |
| OE 검사 | PASS (CONST_HIZ 6, ALWAYS 1, LIVE 6, INPUT 3, 6cd918b5 와 같은 핀) |
| 충돌 검사 | PASS (3 선 중 3) |

- 첫 배치(md5 ade434f6)는 strip 이 거부했습니다. ILA 추적 메모리 하나(RAMB36_X2Y48)가 Y4 에 놓여 추가 열이 18 개였습니다. 배치 구역 `pb_board1` 을 강제 구역(IS_SOFT 0)으로 바꿔 다시 배치한 것이 이 비트입니다.

## 2. 시작 조건

1. 8시간 시험(soak_v2r4)이 끝나 있어야 합니다. 실행기는 `/tmp/jane_zcu104.owner` 와 잠금 `/tmp/jane_zcu104_soak.lock` 을 보고, 남아 있으면 시작하지 않습니다.
2. 지휘가 `J/GATE/v2_20261220/zcu104_g_y03/allow_md5.txt` 끝에 다음 한 줄을 넣습니다. 이 줄이 없으면 실행기가 멈춥니다. soak 가 끝나기 전에는 넣지 않습니다.

```
8ead829630165cd6dbc4a3b185615acc <work>/02_FPGA_BUILD/zcu104_allproto_play256k_rep_v4_8c316b21_y03_20261223/zcu104_demo_y03_strip.bit v4 재생기 y03(칩 소스 a637e2c4, src 8c316b21, RTL_REV 0x10) strip OK, PREREG_board_v4 (지휘 12-23)
```

3. 배선은 278a2d1c 재생 때와 같습니다(bench_state.env 의 핀 관문 기준).

## 3. 실행

```
cd J/GATE/v3v4_20261222/board_v4
PRECHECK_ONLY=1 bash run_board_v4.sh      # 보드에 닿지 않음
bash run_board_v4.sh                      # A 단계
bash run_board_v4.sh B                    # B 단계, A 가 PASS 일 때만
```

순서는 쉼 비트와 전류 기준 읽기, 비트 수용(accept_bit_y03.sh), RTL_REV 확인, 재생기 진단, `replay/v4_rows.tsv` 재생 두 번입니다. 증거는 `J/40_BOARD_EVIDENCE_20261119/board_v4_<md5 8자>_<단계>_<시각>/` 에 남습니다.

A 단계의 한 실행은 행 8 개, 창 10 개입니다. v2 재생 때 창 하나에 33~36 초가 걸렸으므로 한 실행에 약 7 분, 비트 수용(약 3 분)과 진단(약 2 분)을 더해 전체 약 20 분으로 예상합니다.

## 4. A 단계의 행

| 행 | cocotb 시험 | 재생표 행 수 | clock 수 | ms | 창 | RTL 재생 확인 | mock 판정 |
|---|---|---|---|---|---|---|---|
| `v4_pel_host` | `test_pel_read_as_host` | 11557 | 214120 | 4.28 | 1 | SAME | PASS, 상태 779/780, 표본 11760, 불일치 0 |
| `v4_pel_rate` | `test_pel_read_tick_rate` | 9459 | 138015 | 2.76 | 1 | SAME | PASS, 상태 6421/6421, 표본 11105, 불일치 0 |
| `v4_dummy` | `test_shm_dummy_read_no_steal` | 94765 | 437317 | 8.75 | 2 | SAME | PASS, 상태 9027/9027, 표본 103816, 불일치 0 |

- kind own: 칩의 uo_out 8 bit 와 버스 8 bit 를 캡처한 모든 표본에서 시뮬 값과 비교합니다. 판정기는 v2 재생과 같은 `own_replay_judge_d.py --watch ffff --pre-start 1` 입니다. 표본 값은 앞뒤 1 clock 안의 시뮬 상태와 같아야 하고, 변화 시각은 0~2 clock 늦은 범위여야 합니다.
- 읽는 값(pelper 값, 송신 주기, steal 표시)은 `<board_v4 work>/tools/decode_v4.py` 가 캡처에서 풀어 `03_logs/<행>.values.txt` 에 적습니다. 이 값은 보고용이고 판정에는 쓰지 않습니다.

## 5. 음성 대조

| 행 | 기대값에서 바꾼 곳 | mock | 입력에서 바꾼 곳 | mock | 예측한 첫 불일치 clock |
|---|---|---|---|---|---|
| `v4_pel_host` | PEL_R #3 low byte bit 0 at clock 38669 | FAIL, 불일치 1 | last P2 rise of the 100.25 clock reference, clock 36635.250, 8 later (60 rises) | FAIL, 불일치 13 | 36643 |
| `v4_pel_rate` | P1 change #300 of run 0 at clock 27366 | FAIL, 불일치 1 | P2 rise #39 after the start of run 1, clock 43665.100, 8 later | FAIL, 불일치 1203 | 43673 |
| `v4_dummy` | steal bit of STATUS #11 (after 1,000 reads) at clock 425094 | FAIL, 불일치 1 | read #501: command 0x36 -> 0x32, MOSI bit 2 at clock 243641 | FAIL, 불일치 83 | 243736 |

- 기대값 음성은 같은 캡처를 한 곳만 바꾼 기대값으로 다시 판정하며 FAIL 이어야 합니다.
- 입력 음성은 재생표의 한 곳만 바꾼 별도 실행이며, 바꾸지 않은 기대값으로 판정해 FAIL 이어야 합니다. 첫 불일치 clock 은 시뮬 예측(`rexp/<행>__in.predict`)과 4 clock 안에서 같아야 합니다.
- 양성 대조는 v2 비트에서 PASS 한 055_jtag_idcode 와 000_abz 입니다.

## 6. 판정 (`<board_v4 work>/tools/judge_board_v4.py`)

- PASS: 한 실행에서 055, 000 이 PASS, own 3 행이 BOARD_OWN_JUDGE:PASS(불일치 0, 시뮬 상태의 98 % 이상을 캡처에서 봄), 기대값 음성 3 개 FAIL, 입력 음성 3 개 CONTROL_OK, *_INVALID 줄 0 입니다.
- 전체 PASS: 서로 이어진 두 실행이 모두 PASS 입니다. 실행마다 비트를 새로 올립니다. 첫 실행이 PASS 가 아니면 두 번째 실행을 하지 않고 멈춥니다.
- FAIL: own 행 하나라도 FAIL 입니다. 다시 돌려 PASS 가 나와도 첫 FAIL 을 결과에 남깁니다.
- INVALID: 대조가 제 역할을 하지 않은 경우입니다. 칩 결과로 쓰지 않고 원인을 찾습니다.
- INCOMPLETE: NOTRUN, NOJUDGE 가 있는 경우입니다. 이유가 ILA 무장, 케이블, cs_server 같은 도구 오류일 때만 전체를 한 번 더 돌리고, 재시도 횟수를 결과와 함께 적습니다. 두 번째도 INCOMPLETE 이면 멈춥니다.
- 기대값, 허용 clock, 판정기는 결과를 본 뒤 바꾸지 않습니다.

## 7. 정지 조건

10 초마다 보드 한 줄을 읽습니다. 규칙과 판정 프로그램은 8시간 시험과 같습니다(`soak_v2/mon_eval.py`, `soak_v2r4_lib.sh`, 읽기만 함).

- VCCINT 8,000 mA 초과, hwmon 경보, PS 또는 PL 85.0 C 이상, PL 상태가 operating 이 아님(적재 중 상태는 다시 읽음), 보드가 3 번 연속 답하지 않음: 돌던 단계를 끝내고 쉼 비트를 올립니다.
- 비트 수용 실패, RTL_REV 가 0x10 이 아님, 재생기 진단이 v1 기록과 다름: 행을 돌리지 않고 멈춥니다.
- 핀 관문이 어긋나면 기존 실행기 규칙대로 멈춥니다.
- 정지 조건에 걸리면 자동으로 다시 시작하지 않습니다.

## 8. 예측

- A 단계는 두 실행 모두 PASS 로 예측합니다. 입력 음성의 첫 불일치 clock 은 5 절 표의 값과 4 clock 안에서 같을 것으로 예측합니다.
- `v4_pel_host`: 기준 주기 8, 8.5, 100.25, 433.7, 5000, 30000 clock 에서 PEL_R 로 읽은 값이 차례로 8.0195, 8.5312, 100.2539, 433.6758, 5000.0117, 30000.0078 clock 이고, core 0, core 1, PEL_R 의 값이 서로 같습니다.
- `v4_pel_rate`: 400 주기의 평균 송신 주기가 57.3050, 57.3100, 57.0200, 57.0000 clock 입니다(기준은 57.3, 57.3, 57.0, 57.3). 마지막 값은 정수부만 쓰는 대조라서 기준보다 짧습니다.
- `v4_dummy`: 0x36 읽기 뒤에는 steal 표시가 0, 0x32 읽기 뒤에는 1 입니다.
- VCCINT 는 278a2d1c 의 실측 4.25 A 근처로 예측합니다. 이 비트로 잰 값은 아직 없습니다.

## 9. B 단계: v2 재생 벡터를 v4 비트로

- A 단계가 PASS 일 때만 돌립니다. 결과는 보고만 하고 A 단계의 판정에 넣지 않습니다.
- `replay/v4B_all_rows.tsv` 75 행과 `replay/v4B_2nd_rows.tsv` 57 행입니다(양성 대조 행 포함, 서로 다른 행은 130). v2 재생 행에서 uio_out 탐침 비트가 필요한 4 행(095_sbw, 093_rffe_s1, 093_rffe_s2, 086_psi5_s1)을 뺐습니다.
- v2 벡터는 고치지 않고 씁니다. 근거는 두 가지입니다. 첫째, 137 행을 모두 훑어 RTL_REV(STATUS byte 11)를 읽는 곳, v3·v4 에서 새로 생긴 명령 코드, `pelper` 명령이 하나도 없었습니다(양성 대조에서는 세 가지를 모두 찾았습니다). 둘째, 짧은 13 행(합계 514,525 clock)의 재생표를 v2 RTL 과 v4 RTL 에 넣은 출력이 비트까지 같았고, v4 전용 행 `v4_pel_rate` 는 달랐습니다. 나머지 행은 RTL 로 비교하지 않았습니다.
- 예상 시간은 278a2d1c 때의 실측으로 약 2 시간 50 분입니다(79 행 2 시간 12 분, 57 행 40 분).

## 10. 볼 수 없는 것

- FPGA 에뮬레이션입니다. 실리콘의 타이밍, 전원, 온도 변동은 보지 못합니다.
- 재생기는 50 MHz clock 경계에서만 입력을 바꿉니다. 기준 clock 의 소수 주기(8.5, 57.3, 100.25, 433.7)는 clock 단위로 내림한 간격의 평균으로 들어갑니다. clock 경계 사이의 위상은 시험하지 않습니다.
- 기대값은 v4 RTL 시뮬에서 나왔으므로, RTL 자체가 규격과 어긋난 부분은 이 시험으로 드러나지 않습니다. 규격과의 비교는 cocotb 시험의 assert 가 맡습니다.
- PL 행 Y4·Y5 는 쓰지 않으므로 그 구역은 시험하지 않습니다.

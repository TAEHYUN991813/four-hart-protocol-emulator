<!-- PREREG_board_clkfollow.md 의 덧붙임 3: 훑기(ADD2)에서 찾은 펌웨어 결함을 고친 판의 재시험. 지휘, 2026-12-24 22:59:28 -->
# PREREG board_clkfollow ADD3: 고친 펌웨어의 재시험

## 1. 이 문서를 쓰기 전에 본 것

ADD2 의 훑기(clkfollow_sweep_c16c4d8b_20261224_2230)가 끝났고 결과를 모두 보았습니다.

- 등록한 규칙의 결론은 **DIFFERS** 입니다: `CF_SWEEP DIFFERS periods 9973 of 9973, bursts inside 29798, outside_or_wrong 121, strict_only_outside 0, unreadable 0; ctl judged 649 exceeded 649 unreadable 0`. 이 결론은 바꾸지 않고 증거에 그대로 남깁니다.
- 한도를 벗어난 묶음 121 개는 모두 바로 앞 묶음의 주기가 8 clock 이내로 가까웠던 것입니다. 원인은 펌웨어 `clkfollow_tx.pe` 입니다. 칩의 추정기(`src/pe_pel.v`)는 기준이 멈춰도 추정값과 이득(1/16)을 그대로 두고, 새 주기가 옛 값의 -8 ~ +7 clock 안이면 새로 시작하지 않습니다. 펌웨어는 기준이 다시 오면 새로 배운다고 가정하고 40 번째 edge 에서 읽었으므로, 주기 차이의 (15/16)^39 = 8 % 가 남았습니다. 회로는 설계대로 동작했습니다.
- 회로의 정수 산술을 그대로 옮긴 모형(`sweep_diag_1224/model_check.py`)이 벗어난 121 개 가운데 121 개의 주기 오차를 0.09 clock 안에서 재현합니다. 앞 주기와 가까웠던 묶음은 151 개(잰 값과 모형의 차이는 많아야 0.0235 clock)이고, 나머지 29768 개 가운데 한도를 벗어난 것은 0 개입니다.
- 앞의 시험이 이 결함을 놓친 까닭: `test_clkfollow` 는 주기마다 프로그램을 다시 올렸고(추정기가 지워짐), ADD1 의 주기 목록은 이웃을 330 clock 이상 떨어뜨려 놓았습니다.

## 2. 고친 것

- `firmware/clkfollow_tx.pe`(45 word -> 55 word): 시작할 때 `pelsel OUT, 1` 로 기준에서 눈을 돌려 edge 하나를 건너뛰는 일을 두 번 합니다. 추정기는 두 주기 길이의 간격을 두 번 보므로 어떤 상태에서도 새로 시작합니다. 그 뒤 40 edge 를 세고 읽습니다.
- 보드 이미지는 앞과 같은 방법(핀 두 줄만 바꿈)으로 만들었습니다. 이미지 묶음에 처음 펌웨어(`cf_old`, ADD2 의 `cf_main` 과 같은 word)를 대조로 함께 넣었습니다.
- **비트, G474 프로그램, 배선, 묶음 하나의 한도와 판정 규칙은 바꾸지 않습니다.**

## 3. 재는 것 (`run_clkfollow_add3.sh`)

| 단계 | 이미지 | 내용 |
|---|---|---|
| 관문 | 메아리, 시계비 | 등록 문서와 같음 |
| MAIN | 고친 펌웨어 | ADD2 와 **같은 목록, 같은 순서**: 정수 주기 9,973 개 x 3 바퀴 |
| NEAR | 고친 펌웨어 | 바탕 주기 60 개마다 2, 5, 9, 13, 17, 20, 22, 24, 26 tick(0.7 ~ 9.0 clock) 옮겼다가 되돌아오기, 1,140 묶음(`near_lists.py`) |
| NEAROLD | 처음 펌웨어(대조) | NEAR 와 같은 목록 |
| CTL | 고친 펌웨어의 k = 0 | ADD2 와 같은 1,000 개 |

## 4. 판정 (`judge_add3.py`)

| 결론 | 조건 |
|---|---|
| AGREES | 훑기의 결론(ADD2 의 규칙 그대로)이 AGREES 이고, NEAR 의 읽힌 묶음이 모두 두 한도 안(읽지 못한 묶음 1 % 이하, 1,140 개 모두 보냄)이고, 대조 NEAROLD 에서 9, 13, 17 tick 옮긴 뒤의 묶음이 300 개 이상이며 모두 등록한 한도 밖 |
| DIFFERS | 훑기가 DIFFERS 이거나, NEAR 묶음 하나라도 한도 밖이거나, 판정 대상 대조 하나라도 한도 안 |
| TOO_FEW, NOT_JUDGED | 수가 모자람, 관문 실패 |

- 9, 13, 17 tick(3.1, 4.5, 5.9 clock)만 대조로 판정하는 까닭: 남는 오차가 주기마다 0.25 clock 이상이라 어떤 흔들림에서도 한도를 넘습니다. 2, 5 tick 은 한도 안에 머물 수 있고, 20 tick 이상은 새로 시작하는 경우와 섞입니다. 그 단계들은 수만 적습니다.
- 자체 시험 일곱 경우: 그대로 AGREES, NEAR 의 주기 오차 0.12 clock DIFFERS, edge 하나 빠짐 DIFFERS, G474 기록 하나 어긋남 AGREES(1 % 규칙), NEAR 가 중간에 끊김 TOO_FEW, 대조 하나가 고친 판처럼 답함 DIFFERS, 훑기의 주기 오차 DIFFERS.
- 다시 실패하면 그 결과도 그대로 적고, 원인을 찾기 전에는 다시 돌리지 않습니다.

## 5. 예측 (실행 전)

AGREES 입니다.

- 정수 모형(`r6_clkfollow_fix_1224/est_model.py`, 시작 상태와 주기의 조합 1,838,464 가지): 옛 순서는 281,717 가지에서 한도(1/16 + 8/256 clock)를 넘고 최대 0.77 clock, 새 순서는 0 가지이고 최대 0.081 clock 입니다. 원저자의 반박 검토(`REVIEW_sub2.md`)는 다른 270,816 가지에서 0 가지를 얻었습니다.
- 칩 RTL 에서 보드 이미지를 그대로 돌린 결과(`sim_add3/out/`): 고친 판은 주기 300 과 1144 tick 에서 9, 17, 22 tick 을 오간 묶음이 모두 한도 안이고, 처음 판은 9 와 17 tick 뒤의 묶음 여덟 개가 모두 한도 밖(마지막 edge 가 14 ~ 32 clock 어긋남)입니다. -22 tick 뒤 두 개도 한도 밖이고, +22 tick 뒤 두 개는 새로 시작해 한도 안입니다.
- 앞 주기와 멀었던 ADD2 의 묶음 29768 개와 같은 분포를 예상합니다: 한도에 대한 가장 큰 비율이 등록 규칙 0.928, 엄격한 규칙 0.954 근처이고 1 을 넘지 않으며, 주기 오차는 많아야 0.1 clock 입니다.
- 대조 NEAROLD: 판정 대상 360 개가 모두 한도 밖, 주기 오차의 평균은 9, 13, 17 tick 에서 0.25, 0.36, 0.48 clock 근처입니다.

## 6. 이 시험으로 말할 수 없는 것

- 이 시험은 `pelper` 로 읽은 주기만 다룹니다. 잠긴 발사기의 예측(`plaunch`)은 호스트가 클록을 8 clock 이내로 바꾸면 수십 edge 동안 어긋나며(변화량의 약 4 배, `pel_step_1224/`), 이 펌웨어 수정으로 달라지지 않습니다. 문서의 한계에 적습니다.
- 주기 범위는 107 ~ 10,079 tick(약 37 ~ 3,500 clock)이고, 기준 도중에 주기가 바뀌는 경우는 재지 않습니다.

## 7. 멈춤

ADD2 의 5 절과 같습니다.

## 8. 파일 (sha256)

| 파일 | sha256 |
|---|---|
| `run_clkfollow_add3.sh` | `c5bd97d66348dd7a52109683a8f77e515f94f1d14c2e0c1307584c324a4555ef` |
| `near_lists.py` | `08dfa78b7b80fe85e284619019b9eada680f4162fbd9bbba6c55114688cb79e2` |
| `judge_add3.py` | `651ee2d484e18a1b37522e28b72b1e2f47e62a7381600e9b11ed9c48e23f8a16` |
| `chip_add3/make_images_add3.py` | `3194843bae28d9627981c0786d1a69eb8c23e0e5cd2147ef3eda3bc472007f04` |
| `chip_add3/clkfollow_tx_board.pe` | `f69901bffc96d51a31b2fd91ccbc9bd5fce9a99532c542406c829526d513d87b` |
| `chip_add3/clkfollow_tx_board_ctl.pe` | `56a6c2bb9fd78bcb3c5567d753bf2b735aa07805e605ee6408a9dfcda4834d1e` |
| `chip_add3/images_board_clkfollow.json` | `edcb8e0108c481636405ea980163c9fe7d45ebc70967de61c0e60d99959d2ab7` |
| `../r6_clkfollow_fix_1224/clkfollow_tx.pe` (고친 펌웨어) | `d779f8e9b54660fce8e31f89bd8ec455c61d3c89bb3e136ceef62bfc267dcd6e` |
| `sim_add3/out/vcp_cf_main.txt` | `e936da9431bc6b0c5f916eed8a8565e7b9882ff897534d5bb3961a721d592f16` |
| `sim_add3/out/vcp_cf_old.txt` | `9537cd58477ee7ae1870b8ff4378e81267eac5b7fb0111259c8ce3afe0182c8f` |

실행: `CF_GO=1 bash run_clkfollow_add3.sh`. 그 밖의 파일은 등록 문서 9 절, ADD1 6 절, ADD2 6 절의 값과 같아야 합니다.

# 모형 판정: 블라인드 3 과제 7 hx711 의 failures_hx711.md 두 항목 (모형 작성자 sub2, 2026-12-14)

대상: 07_WT/blind3_fw_hx711/heldout/failures_hx711.md (브랜치 blind3/fw-hx711, ff258ebb). 펌웨어 파일은 열지도 고치지도 않았습니다.
원문: Avia Semiconductor HX711 데이터시트(docs/sources.tsv hx711 행, sha256 6050e88a...).
수정 커밋: blind3/models-sub2 **714e4710** (test/hx711_model.py, test/test_hx711.py 만, +16 -3).

## 판정 요약

| # | 판정 | 요지 |
|---|---|---|
| 1 | **시험 잘못(인정)**, 다만 "두 시험을 함께 통과할 펌웨어가 없다"는 부분은 동의하지 않음 | test_hx711_power_down 이 응답 직후 d.reads[n_before] 를 찾는 것이 결함입니다. 모형은 읽기를 그 변환 주기가 닫힐 때 기록하는데, test_hx711_read 와 test_hx711_gain_select 는 이를 감안해 마지막 하나를 빼고 판정하지만 power_down 만 그렇게 하지 않았습니다. |
| 2 | **모형 잘못(인정)** | 원문 Fig. 3 에 따르면 PD_SCK 가 60 us 넘게 high 이면 전원 차단이고, low 로 돌아오면 재설정입니다. 그런데 모형은 시험 시작부터 PD_SCK 가 high 인 동안에도 변환했고, 첫 하강 뒤에도 묵은 데이터와 DOUT low 를 남겼습니다. |

## 1. power_down 의 IndexError

- 원문: Serial Interface 절, "When DOUT goes to low, it indicates data is ready for retrieval. By applying 25~27 positive clock pulses ... PD_SCK clock pulses should not be less than 25 or more than 27 within one conversion period." 펄스 수는 한 변환 주기 단위로 판정하므로 모형은 주기가 닫힐 때(다음 DOUT 하강) 읽기를 기록합니다. 이 설계는 맞습니다.
- 결함: 시험 계약(test_hx711.py 머리말)은 24 비트를 읽고 바로 A0 로 답하라고 합니다. 이 계약대로 답하는 펌웨어라면 응답 시점에 그 읽기가 아직 기록되지 않았습니다. power_down 만 이를 기다리지 않았고, 이는 시험을 쓴 사람의 실수입니다.
- "두 시험을 함께 통과할 펌웨어가 없다"는 주장에 대해: 계약대로 바로 답하는 펌웨어는 wait_ready 를 통과합니다. wait_ready 의 d.t_ready 는 다음 변환(300 us 뒤)이 오기 전까지 바뀌지 않기 때문입니다. 세션의 기록에서도 wait_ready 가 실패한 것은 다음 DOUT 하강까지 기다렸다가 답한 펌웨어(run2)였습니다. 결함은 power_down 하나에 있으며, 이번 수정으로 계약대로 답하는 펌웨어가 다섯 시험을 모두 통과할 수 있습니다.
- 수정: power_down 에서 WAKE 뒤 읽기의 기록을 최대 두 변환 주기 동안 기다린 뒤 판정하도록 했습니다. failures 표가 제안한 수정과 같은 취지입니다. 판정 내용(A/128, 응답 값 = 기록 값)은 그대로입니다.

## 2. 전원 투입 때 PD_SCK high 동안의 변환

- 원문: Reset and Power-Down 절과 Fig. 3, "When PD_SCK pin changes from low to high and stays at high for longer than 60 us, HX711 enters power down mode ... When PD_SCK returns to low, chip will reset and enter normal operation mode. After a reset or power-down event, input selection is default to Channel A with a gain of 128." Serial Interface 절, "When output data is not ready for retrieval, digital output pin DOUT is high."
- 결함: 시험대의 선은 펌웨어가 구동하기 전까지 high 로 뜹니다. 모형은 이 구간에도 300 us 에서 변환을 끝내 DOUT 을 low 로 내렸고, 첫 하강에서는 변환 시각만 다시 잡고 DOUT low 와 묵은 데이터를 남겼습니다. 원문대로라면 첫 하강은 재설정입니다. 그 뒤 첫 변환이 끝날 때까지 데이터는 없고 DOUT 은 high 여야 합니다.
- 수정: 시작 때 PD_SCK 가 low 가 아니면 변환을 시작하지 않습니다. 첫 하강에서는 재설정(DOUT high, 데이터 없음, 펄스 수 0, A/128)을 한 뒤 변환을 시작합니다. 변환 번호 n 은 0 에서 시작하므로, test_hx711_read 의 첫 읽기는 이제 재설정 뒤 첫 변환(값 표의 0 번)입니다. 기대값은 바뀌지 않습니다.
- 시작부터 high 였던 구간이 60 us 이하인 경우에도 첫 하강을 재설정으로 다룹니다. 이 시험대에서는 펌웨어 적재가 60 us 보다 훨씬 길어서(세션 측정 약 414 us) 이 차이가 드러나지 않습니다.

## 검증

- 모형 selftest PASS, pyflakes 깨끗합니다.
- 판정기 검산(두 번째 PC, 칩 펌웨어 없이 파이썬 기준 host, GATE/blind3_sources_sub2/hx711_judge_check/test_hx711_judge.py): 3/3 PASS 입니다.
  - 기존 좋은 host 와 나쁜 host 5 종은 결과가 같습니다.
  - 새 사례: PD_SCK 를 처음 400 us 동안 high 로 두면 DOUT 은 high 이고 데이터가 없습니다. 하강하고 300.0 us 뒤에 첫 데이터가 나오고, 그 읽기는 A/128 의 변환 0(0x123456)입니다.
- test_hx711.py 는 펌웨어로 돌려 보지 않았습니다(지시대로 재실행은 sub3 몫).

## 결과 칸에 대한 의견

항목 1 은 시험 결함이므로 지금의 partial(4/5)은 펌웨어 잘못이 아닙니다. 714e4710 의 모형과 시험으로, 펌웨어를 바꾸지 않고 재실행해 판정을 다시 내리는 것이 맞습니다.

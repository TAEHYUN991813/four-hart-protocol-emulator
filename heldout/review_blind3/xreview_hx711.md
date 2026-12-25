# 교차검토와 재실행: 블라인드 3 과제 7 hx711

검토: Jane_sub3, 2026-12-14. 대상 작업 트리는 07_WT/blind3_fw_hx711(브랜치 blind3/fw-hx711)입니다. 펌웨어 세션의 마지막 커밋은 ff258ebb이고, 모형 기준은 a9ed10e0입니다. 이 브랜치에 커밋을 두 개 더했습니다(00a8133a, 0a660f93). push는 하지 않았습니다.

## 판정 요약

| 항목 | 판정 | 근거 |
|---|---|---|
| (1) 모형 정정 단독 커밋 | 완료 | `git cherry-pick -n 714e4710`으로 가져와 00a8133a로 커밋했습니다(2026-12-13T16:33:22Z, 작성자 TAEHYUN9999 noreply, 영어 제목).<br>바뀐 파일은 test/hx711_model.py와 test/test_hx711.py뿐입니다(+16 -3). firmware/는 바꾸지 않았습니다.<br>`git diff` 해시가 714e4710과 같습니다(67e151e7...). 따라서 내용이 그대로 옮겨졌습니다. |
| (2) 재실행 | 아래 표 | 두 번째 PC에서 `git archive 00a8133a` 사본으로 돌렸습니다. 실행마다 코어 하나, nice 19입니다.<br>로그 위치: <sim work>/runs/xr_hx711_20261214/<br>실행 스크립트: <sim work>/runner/xr_hx711.sh, xr_hx711b.sh |
| (3) 기록 문서 | 완료(0a660f93) | heldout/failures_hx711.md: 두 항목의 처리를 "Handling" 절로 덧붙였습니다.<br>heldout/result_hx711.md: "After the model correction" 절에 정정 전후 결과를 나란히 적었습니다. 정정 전 표는 그대로 두었습니다. |
| 금지 경로 | 통과 | `git diff --shortstat rtl-freeze-v1..HEAD -- src macro info.yaml`가 비어 있습니다.<br>a9ed10e0..ff258ebb(펌웨어 세션 구간)에서 test/hx711_model.py와 test/test_hx711.py는 바뀌지 않았습니다. 펌웨어 세션이 더한 파일은 test/test_hx711_bound.py(경계 시험)와 test/fw_controls/ 아래 4개뿐입니다. |
| prereg 순서 | 통과 | f450c7c6 커밋 시각은 00:51:15 +0900이고, test/sim_build 생성(birth) 시각은 00:51:50 +0900입니다. 커밋이 35초 앞섭니다.<br>이 트리 밖(/tmp 등)에서 먼저 돌린 시뮬레이션이 있는지는 볼 수 없었습니다. |
| 판정(pass, partial) | **지휘 결정** | 아래 "남은 문제" 절에 이유를 적었습니다. |

## 재실행 결과(펌웨어 그대로)

| 실행 | 정정 전(ff258ebb 기록) | 정정 뒤(00a8133a) |
|---|---|---|
| test_hx711 | 4/5 (power_down IndexError) | **5/5**<br>power_down 로그: "A0 after 96.5 us high, read after reset ('A', 128)"<br>wait_ready도 같은 실행에서 통과했습니다. |
| test_hx711_bound | 4/4 | 4/4 |
| early_sample 대조군, 지정 시험 test_hx711_read | 실패 | 실패 (['0x91a2b', '0x7aa191', '0x3fffff', '0x400000']) |
| fixed25 대조군, 지정 시험 test_hx711_gain_select | 실패 | 실패 (모두 A/128) |
| no_ready_wait 대조군, 지정 시험 test_hx711_wait_ready | 실패 | 실패 |
| no_phase_guard 대조군, 지정 시험 test_hx711_errors | 실패 (변환 경계를 넘은 21 + 4 펄스) | **통과** |

failures 1에 적힌 "두 시험을 함께 통과할 펌웨어가 없다"는 주장은 정정된 시험에서는 성립하지 않습니다. 계약대로 바로 응답하는 이 펌웨어가 wait_ready와 power_down을 같은 실행에서 모두 통과했습니다. sub2의 판정(model_review_hx711.md)과 같은 결론입니다.

## 남은 문제: no_phase_guard 대조군

judge_rules_blind3.md의 `pass` 조건에는 두 가지가 있습니다. 첫째, 시험과 경계 시험이 모두 통과해야 합니다. 이 조건은 충족했습니다. 둘째, 심은 버그 대조군 하나하나가 지정 시험에서 실패해야 합니다. no_phase_guard 하나가 이 조건을 채우지 못합니다.

- 원인
  - 정정 전에는 모형이 재설정 뒤에도 묵은 데이터와 DOUT low를 남겼습니다(failures 2). test_hx711_errors의 마지막 정상 READ는 그 데이터를 읽었고, 가드가 없으면 변환 경계를 넘었습니다.
  - 정정 뒤에는 재설정 다음 첫 변환까지 데이터가 없습니다. 그래서 그 READ가 경계 가까이 가지 않습니다.
  - 커밋된 어느 시험도 READ를 변환이 끝나기 직전에 시작하게 만들지 않습니다. 결국 대조군이 심은 결함(위상 가드 없음)을 커밋된 시험으로는 드러낼 수 없게 되었습니다.
- 대조군 자체의 문제: hx711_bug_no_phase_guard.pe는 가드 제거(`jnc go`를 `jmp go`로)와 함께 HALF를 10에서 8로 바꿨습니다. 깨끗한 펌웨어와 두 곳이 다릅니다.
- 원문의 근거: Serial Interface 절의 "PD_SCK clock pulses should not be less than 25 or more than 27 within one conversion period"입니다. 위상 가드는 이 조항을 지키려고 둔 것입니다. 따라서 결함 자체는 원문이 금지하는 동작이 맞습니다.
- 지휘가 고를 수 있는 길
  - (a) 이 대조군을 철회하고 이유를 기록합니다. 정정 뒤 지정 시험이 그 결함에 닿지 않는다는 점을 적습니다. 남은 3개는 docs/flexibility.md의 "at least two planted-bug controls"를 채웁니다.
  - (b) READ를 변환 끝 직전에 시작하게 만드는 경계 시험을 더합니다. 시험 변경이므로 failures 표 기재와 단독 커밋이 필요합니다. 그 뒤 이 대조군이 실패하는지 다시 봅니다.
  - 제 의견은 (b)입니다. 가드는 원문 조항을 지키는 펌웨어 기능입니다. 그 기능을 판정하는 시험이 없으면 이 과제의 결과 칸이 그 부분을 말하지 못합니다. (a)를 고르면 결과 칸에 "위상 가드는 시험되지 않음"을 적어야 합니다.

## 대조 실행 중 실수(기록)

첫 실행에서 대조군 2개를 두 번째 PC에 없는 코어(24, 25번)에 taskset으로 묶었습니다. 그래서 두 실행은 시험을 하나도 돌리지 않고 끝났습니다(rc=1, 결과 없음). 18번과 19번 코어로 다시 돌렸고, 위 표는 그 결과입니다.

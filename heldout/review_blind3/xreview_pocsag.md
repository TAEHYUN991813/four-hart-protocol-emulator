# 교차검토: 블라인드 3 과제 1 pocsag (결과 pass)

검토: Jane_sub3, 2026-12-14
대상: 작업 트리 07_WT/blind3_fw_pocsag, 브랜치 blind3/fw-pocsag, 0aaab1ce, 모형 기준 1c9c7d54
이 브랜치에는 커밋하지 않았습니다.

## 판정 요약

| 항목 | 판정 | 근거 |
|---|---|---|
| (1) 금지 경로와 모형 변경 0 | 통과 | `git diff --shortstat rtl-freeze-v1..0aaab1ce -- src macro info.yaml` 가 비어 있습니다.<br>1c9c7d54..0aaab1ce 에서 test/pocsag_model.py, test/test_pocsag_tx.py, test/test_pocsag_rx.py 는 바뀌지 않았습니다.<br>더해진 파일은 firmware/pocsag.pe, heldout 3 개, test/fw_controls 3 개, test/test_pocsag_bound.py 입니다. |
| (2) prereg(dded6472)가 첫 시뮬보다 앞 | 통과 | dded6472 커밋 시각은 00:22:34 +0900 입니다.<br>이 트리에서 가장 이른 sim_build 는 runs/tx/sim_build 와 runs/rx/sim_build 이고, 생성 시각이 00:28:33 +0900 로 약 6 분 뒤입니다.<br>test/sim_build 는 01:31 에 다시 만든 것입니다. 트리 밖에서 먼저 돌린 실행이 있었는지는 볼 수 없었습니다. |
| (3) 재실행 | 통과 | 아래 표를 봅니다. |
| (4) 대조군 3 개 중 2 개 이상 재실행 | 통과(3/3) | 아래 표를 봅니다. 세 대조군 모두 결과 기록과 같은 메시지로 지정 시험에서 실패했습니다. |
| (5) waitp.to 재무장 발견 | 문서와 모순은 없습니다. 다만 명령 설명에 빠져 있습니다. | 아래 절을 봅니다. |

재실행 환경과 기록 위치는 다음과 같습니다.
- 대상: 두 번째 PC, `git archive 0aaab1ce` 사본
- 실행 조건: 실행 하나에 코어 하나, nice 19, NODUMP
- 로그: `<sim work>/runs/xr_pocsag_20261214/`
- 스크립트: `<sim work>/runner/xr_pocsag.sh`

## 재실행 결과

| 실행 | 결과 | 걸린 시간(두 번째 PC, 6 개 병렬) |
|---|---|---|
| test_pocsag_tx | 5/5 (numeric, alpha_batches, two_calls, preamble_576, errors) | 3767 s |
| test_pocsag_rx | 6/6 (calls, frame_rule, long_message, errors, late_start, rate) | 4120 s |
| test_pocsag_bound | 3/3 (tx_max, rx_rate_2, rx_rate_3) | 2418 s |
| 대조군 parity -> test_pocsag_tx_numeric | 실패: "1.4: codeword 10 (02B38396) fails the BCH(31,21) or the even parity" | 312 s |
| 대조군 noframe -> test_pocsag_rx_frame_rule | 실패: frame 4 호출을 보고함 | 514 s |
| 대조군 noe6 -> test_pocsag_rx_errors | 실패: E5 와 20 문자 | 542 s |

참고로 tx 와 rx 모듈은 두 번째 PC 에서 6 개를 병렬로 돌릴 때 모듈당 예산 2,400 s 를 넘었습니다. 판정과는 무관합니다.

## (5) waitp.to 시간 초과 뒤 재무장

세션의 블랙박스 발견은 다음과 같습니다. waitp.to 가 타이머로 끝나면 주기가 다시 걸리지 않고, 뒤따르는 waitp.to 는 곧바로 포기합니다. 그래서 tsetr 로 다시 걸어야 합니다.

문서와의 관계:
- **docs/cec.md 28 행**에 같은 동작이 이미 적혀 있습니다. "after a timeout they reload the step with `tsetr B - 4` ... A `twait` there would end late (the timer already ran out)"
- 명령 설명 문서에는 이 동작이 없습니다.
  - docs/architecture.md 65 행은 twait 가 다음 주기를 다시 거는 것만 설명합니다.
  - 같은 문서 67 행과 88 행은 waitp.to 가 "gives up when the timer ends" 라고만 적고, 그 뒤 타이머 상태를 말하지 않습니다.
  - docs/isa3.md 와 docs/pblock.md 에도 없습니다.

결론: 문서와 모순되는 동작은 아닙니다. 다만 명령 정의에서 빠진 동작이고, 프로토콜 문서 한 곳(cec.md)에만 적혀 있습니다. seatalk1 failures 1 행도 같은 발견입니다. 두 펌웨어 세션이 각자 블랙박스로 다시 찾았으므로, architecture.md 88 행의 waitp 설명에 "the timer stays run out after a timeout; reload it with tset/tsetr" 한 줄을 넣기를 권고합니다. 문서 변경이므로 지휘가 결정할 일입니다.

## 그 밖에 본 것

- dded6472 의 작성자는 `Claude Code` 입니다. 뒤의 두 커밋은 TAEHYUN9999 입니다.
- 결과 기록의 "docs/su.md -> docs/pblock.md" 메모는 다른 과제와 같은 사안입니다.

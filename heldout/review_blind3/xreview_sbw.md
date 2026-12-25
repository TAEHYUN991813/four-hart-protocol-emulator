# 교차검토: 블라인드 3 과제 5 sbw (결과 pass)

검토: Jane_sub3, 2026-12-14. 대상: 작업 트리 07_WT/blind3_fw_sbw, 브랜치 blind3/fw-sbw, 6ce225bf, 모형 기준 4a797203.
이 브랜치에는 커밋하지 않았습니다.

## 판정 요약

| 항목 | 판정 | 근거 |
|---|---|---|
| (1) 4a797203..6ce225bf 에 src, macro, info.yaml, 시험 모형 변경 없음 | 통과 | `git diff --shortstat 4a797203..6ce225bf -- src macro info.yaml` 가 비어 있습니다. `test/` 아래 바뀐 파일은 새로 추가한 `test/fw_controls/sbw_bug_{tmsldh,dr20order,exit80us}.pe` 세 개뿐이고, `test/test_sbw.py` 와 `test/sbw_model.py` 는 바뀌지 않았습니다(두 파일의 마지막 커밋은 4a797203). |
| (2) 사전 등록(2c63f635)이 첫 시뮬보다 앞 | 통과 | 2c63f635 커밋 시각 2026-12-14 00:35:57 +0900. `test/sim_build` 생성 시각(birth) 00:36:28.56 +0900 로 31 초 뒤입니다. 결과 기록의 첫 실행 시작 15:36:27Z 와도 맞습니다. 그보다 앞선 sim_build 는 이 트리에 없습니다. |
| (3) test_sbw 5/5 재실행 | 통과 | 두 번째 PC, 6ce225bf 를 `git archive` 로 옮긴 사본(<sim work>/trees/xr_sbw_6ce225bf), `make -B NODUMP=1 COCOTB_TEST_MODULES=test_sbw`, taskset 1 코어, nice 19: TESTS=5 PASS=5 FAIL=0, 시뮬 11.82 ms, 253.5 s. EXIT 측정값 135.7 us 로 결과 기록과 같습니다. |
| (4) 대조군 2 개 이상 재실행, 지정 시험 실패 | 통과(3/3) | 같은 사본에서 SBW_FW 와 COCOTB_TEST_FILTER 로 지정 시험만 실행했습니다. sbw_bug_tmsldh -> test_sbw_tclk FAIL (TMSLDH, 2.2.3.5.1 메시지 동일), sbw_bug_dr20order -> test_sbw_dr_shift FAIL (['0xaaa55', '0x16825'] 동일), sbw_bug_exit80us -> test_sbw_exit_reentry FAIL (A0 after 97.7 us 동일). |
| (5) 경계 시험 2(EXIT 100 us)가 날카롭지 않다는 기록 | 기록이 맞음, 원인 하나 추가 | 아래 절 |
| 결과 기록 수치 | 일치 | 재실행 수치(5/5, 135.7 us, 대조군 메시지 3 개)가 heldout/result_sbw.md 와 같습니다. |

로그: 두 번째 PC `<sim work>/runs/xr_sbw_20261214/{clean,ctl_tmsldh,ctl_dr20order,ctl_exit80}.log`, 실행 스크립트 `<sim work>/runner/xr_sbw.sh`.

## (5) EXIT 100 us 경계가 날카롭지 않은 이유

세션 기록(result_sbw.md 경계 시험 절)이 적은 원인은 맞습니다. `test_sbw_exit_reentry` 는 SBWTCK 의 마지막 하강
에지부터 **호스트가 A0 를 읽은 시각**까지를 low 시간으로 잽니다(test_sbw.py 196~202 행). 그래서 호스트 FIFO 폴링
지연(약 18 us)이 더해지고, 펌웨어 low 가 99.6 us 인 bnd_exit2490 도 통과합니다.

원인이 하나 더 있습니다. 모형(sbw_model.py 214~231 행 `_on_rise`)은 상승 에지에서 low 길이를 봅니다. EXIT 뒤에는
SBWTCK 가 low 로 남아 있다가 다음 ENTRY 가 자기 low 를 더 붙인 뒤 처음 올라가므로, 모형이 보는 low 는 EXIT 와 ENTRY
의 low 를 합친 값입니다. 따라서 `t.exits == 1` 검사도 EXIT 자체의 low 가 100 us 를 넘었는지 가르지 못합니다.
결과적으로 이 시험이 거르는 하한은 대략 82 us(100 us 에서 폴링 지연을 뺀 값)이고, 82 ~ 100 us 의 EXIT 는 통과합니다.

이번 결과(pass)에는 영향이 없습니다. 본 펌웨어는 3000 tick(120 us)을 두어 원문 100 us 에 20 us 여유가 있습니다.

개선 권고(이번 판정과 별개, 바꾸려면 failures 표 기재 후 별도 커밋, docs/flexibility.md 4 절):
- A0 의 시각을 호스트가 읽은 때가 아니라 펌웨어가 FIFO 에 쓴 때(호스트 FIFO 쓰기 신호)로 잽니다. 또는
- EXIT 응답 직후 시험이 SBWTCK 를 바로 올리는 대신, 모형이 "EXIT 명령 뒤 첫 상승 에지 이전의 low" 를 따로 기록해
  100 us 와 비교합니다.

## 그 밖에 본 것

- 이 브랜치의 커밋 4 개(2c63f635, f7f95835, ef94e469, 6ce225bf)는 작성자가 `Claude Code <개인 메일 주소>` 입니다.
  저장소 관례의 작성자(TAEHYUN9999, noreply 주소)와 다릅니다. 제출 브랜치로 옮길 때 작성자를 맞출지 지휘가 정할 사항입니다.
- 커밋 제목이 한국어입니다(관례: 제목 영어, 본문 한국어).
- 결과 기록의 "docs/su.md 는 동결 전에 docs/pblock.md 로 이름이 바뀌었습니다" 는 PREREG 읽기 목록의 docs/su.md 부재와 같은 사안입니다.

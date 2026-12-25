<!-- MUT6-SU: 제출 src 333edc3a 의 shift unit(pe_su.v)과 d2b7a18 이후 바뀐 줄에 대한 변이 시험 결과 -->
# MUT6-SU 변이 시험 결과 (src 333edc3a, 2026-11-21)

## 대상과 방법

- 대상 src 는 333edc3a(브랜치 int8_su_tests, aefb30b)입니다. 도구 트리는 worktree 브랜치 sub3/mut6su 이고, 이 트리의 src 는 고치지 않았습니다.
- 변이는 MUT6 과 같은 생성기(seed 6)로 만들었고, 후보 전부를 썼습니다.
  - s1: pe_su.v 전체 799줄에서 1,508개
  - s2: d2b7a18 대비 aefb30b 에서 바뀐 다른 .v 줄(pe_core, pe_host_spi, project)에서 67개
  - 대조군: test/controls_su.sh 의 약화 사본 19개를 변이 꼴로 옮겼습니다. 19개 모두 잡혔습니다(모두 test_su:unit).
- 시험 묶음은 825 case 입니다(841 중 baseline 통과 825, 55.1 h). test_su, test_su_model, test_su_chip 을 포함합니다.
  - list_tests 결함(데코레이터와 def 사이 주석)을 245a9d1 로 고친 뒤 baseline 을 다시 만들었습니다.
- 단계는 MUT6 과 같습니다: quick, first(su 355, host 7, core 56 묶음), verify-timeouts, formal(equiv), weak, 짧은 case 실측(--medium 10), weak-check.
- MUT6 점수와 합치지 않았습니다.

## 단계별 결과

- quick: 잡힘 1,150, parked 418, invalid 7
- first: 잡힘 누계 1,430, 생존 138
- verify-timeouts: timeout 으로 잡힌 271개를 기준 시간의 20배 + 600 s 한도로 다시 돌렸고, 271개 모두 실패해 잡힘을 유지했습니다.
- formal: 생존 138개를 확인했습니다. pe_su 134개는 pe_su.v 를 읽도록 고친 f2d7646 으로 다시 확인했고, equivalent 45, not_proven 89 입니다. project 3개와 pe_host_spi 1개는 not_proven 입니다.
- weak: 생존 138개에 감염 감시를 넣어 825 case 를 원 설계로 한 번씩 돌렸습니다(37.8 CPU-h).
  - 형식 등가가 아닌 93개 가운데 89개는 711~805 case 에서 감염됐습니다. pe_su 는 칩 시험 대부분에서 상태가 움직이므로 weak 로 걸러지는 case 가 거의 없습니다.
  - 4개는 825 case 모두에서 미감염입니다.
- 짧은 case 실측: 형식 등가가 아닌 생존 88개에, 기준 10 s 이하인 감염 case 를 변이를 넣어 돌렸습니다. 10,005회(9.7 CPU-h)를 돌렸고 모두 통과했습니다.
- weak-check: 잡힌 변이 87개(pe_su 56, pe_core 18, project 7, pe_host_spi 6)와 그 killing case 27개로 표본을 돌렸습니다. 감시가 붙은 85쌍 모두 killing case 에서 감염으로 나와, 감염 감시가 잡힘을 놓치지 않았습니다.

## 표

### 모듈별(대조군 제외)

| | 변이 | invalid | 잡힘 | (timeout) | 등가 | 공백(gap) | 미도달 | 판정 불가 | 원점수 | 보정 점수 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| pe_su | 1508 | 7 | 1367 | 270 | 45 | 1 | 4 | 84 | 91.1 % | 93.9 % |
| pe_core | 46 | 0 | 46 | 0 | 0 | 0 | 0 | 0 | 100.0 % | 100.0 % |
| project | 12 | 0 | 9 | 1 | 0 | 0 | 0 | 3 | 75.0 % | 75.0 % |
| pe_host_spi | 9 | 0 | 8 | 0 | 0 | 0 | 0 | 1 | 88.9 % | 88.9 % |
| **합계** | 1575 | 7 | 1430 | 271 | 45 | 1 | 4 | 88 | 91.2 % | 93.9 % |

### 층별(대조군 제외)

| | 변이 | invalid | 잡힘 | (timeout) | 등가 | 공백(gap) | 미도달 | 판정 불가 | 원점수 | 보정 점수 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| s1 | 1508 | 7 | 1367 | 270 | 45 | 1 | 4 | 84 | 91.1 % | 93.9 % |
| s2 | 67 | 0 | 63 | 1 | 0 | 0 | 0 | 4 | 94.0 % | 94.0 % |
| **합계** | 1575 | 7 | 1430 | 271 | 45 | 1 | 4 | 88 | 91.2 % | 93.9 % |

대조군 19개: 이 work 상태 {'pending': 19}


대조군 19개는 별도 work(ctrl)에서 돌렸고 19개 모두 잡혔습니다. 위 표의 "pending 19" 는 본 work 에서 돌리지 않았다는 뜻입니다.

## 등가 45개

모두 formal(yosys equiv)로 증명했습니다. 읽어서 등가로 분류한 변이는 없습니다(0개). 증명된 45개를 원문과 대조해 읽었고, 모두 실제로 등가로 보입니다.

- 398행 기본값 대입(pv_* = 0): 뒤의 반복문이 모든 비트를 다시 씁니다.
- 403~405행 case 안 대입 삭제: 그 값을 쓰지 않는 분기이거나, 앞 반복에서 남은 값이 같습니다.
- 513/515/533/535행: 1비트 포인터의 `+` 를 `-` 로 바꾼 변이라 결과가 같습니다.
- 276행 ulen 식 변이 6개: ulen 은 dbg_ulen 출력(pe_su.v 71행, 773행)으로만 나가고, 이 포트를 읽는 곳이 src 와 test 어디에도 없습니다. 칩 안에서 죽은 논리이므로 등가가 맞습니다. **미사용 포트 dbg_ulen 은 보고 사항입니다.**
- MUT6 에서 거짓 등가를 만든 원인(SRAM 상수 입력 핀)은 pe_su 에 해당하지 않습니다.

## 생존 분류

- 미도달 4개
  - s1_pe_su_1008, 1187, 1258(283행 run_i 의 포화값 15): 비트 연속 계수 run 이 15 에 닿는 경우가 825 case 에 없습니다.
  - s1_pe_su_1311(284행 S_EQ 규칙의 run != 0 을 run != 15 로): 825 case 모두 미감염입니다. 원인은 판독하지 않았습니다.
- 공백 1개
  - s1_pe_su_793(623행 단위 타이머 재적재의 divi == 0 비교를 divi == 255 로): 감염 case 21개를 모두 변이를 넣어 돌렸고 모두 통과했습니다. 분주값 255 나 0 에서 단위 길이를 확인하는 case 가 없습니다.
- 판정 불가 88개(pe_su 84, project 3, pe_host_spi 1)
  - 모두 감염 case 가 많이 남았습니다. 변이마다 남은 case 기준 시간 합은 53.8~54.8 h 입니다.
  - 남은 case 를 모두 돌리면 4,818 CPU-h 이고, 60 s 이하 case 만 돌려도 190 CPU-h 입니다. 지시에 따라 수백 시간짜리 실행은 걸지 않았습니다.
  - project 000, 002, 007 은 formal 에서 163 cell 미증명입니다.

## 돌리지 못한 것

- 판정 불가 88개의 남은 감염 case(10 s 를 넘는 case 전부)
- 대조군 19개는 quick 관문만 확인했고 본 work 의 단계를 거치지 않았습니다.

## 파일

- final_tables.md, report_final.md: 표와 mutreport 출력. report_final.md 는 대조군 19개를 pe_su 에 넣어 셉니다(pending 19). 점수는 final_tables.md 를 기준으로 합니다.
- classes.json: 미도달 4, 공백 1 의 근거
- open_cases.json(6 MB 라 저장소에 넣지 않았습니다. 작업 폴더 34_MUT6SU_20261121 에 있습니다): 생존 변이별 감염 case, 남은 case, 남은 시간
- equiv_formal_ids.json: formal 등가 45개
- 도구: open_cases.py, make_classes.py, final_tables.py, make_weakcheck.py

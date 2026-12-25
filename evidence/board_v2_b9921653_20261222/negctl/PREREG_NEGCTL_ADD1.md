<!-- NEGCTL 추가 등록 1: 보드 M1 에 보조 엄격 판정 S1c·S2 를 함께 적용하는 규칙과 예측. PREREG_NEGCTL.md 의 R0~R3 은 바꾸지 않음 (sub3, 2026-12-22, 보드 본 실행 전) -->
# PREREG NEGCTL ADD1: 보조 엄격 판정 S1c·S2

PREREG_NEGCTL.md(도장 16:28)의 대상, 변형 규칙, 기대값, R0~R3 은 그대로입니다. 이 문서는 같은 보드 본 실행에 보조 판정 두 개를 함께 적용해 따로 보고하는 규칙만 더합니다. 근거와 시뮬 수치는 MISS_CAUSES_sub3.md 에 있습니다.

## 1. 판정
- S1c: 캡처(또는 변형본)의 모든 class 디코드가 시뮬의 모든 class 디코드를 하나의 연속 구간으로 포함하면 PASS(창 끝 규칙 없음).
- S2: 디코더 채널의 시뮬 전이 간격 열 전체가 캡처 안에서 일치(negctl.py align). M1 에서는 변형한 채널만 봅니다.
- 도구: negctl/strict_board.py. negctl_run.py 와 같은 행·자격·변형 cell 을 씁니다. 기존 판정기는 실행하지 않습니다.

## 2. 시뮬 값(등록 전 산출)
- M1 216 개: S1c FAIL 206(0.954), S2 FAIL 216. 기존 판정이 놓친 48 개 중 S1c 38, S2 48(miss_analysis/MISS_ANALYSIS_ALL.tsv).

## 3. 예측
- RA1(거짓 FAIL): 자격 행의 변형 없는 보드 원본에서 S1c PASS, S2 는 모든 채널 OK(NO_CELL 제외). 거짓 FAIL 은 모두 목록으로 냅니다.
- RA2: A1 을 통과한 (행, 채널) 쌍에서 보드 M1 의 S1c 판정이 시뮬 S1c 와 같은 비율 0.95 이상.
- RA3: 보드 M1 의 S2 는 모두 BAD(검출). S2 는 정의상 잡으므로 도구 검사입니다.

## 4. 이미 본 것(공개)
- 변형 없는 보드 원본 20 행의 S1c·S2(miss_analysis/STRICT_C0_board.tsv, 12-22 16:32): S1c 20/20 PASS, S2 46/46 OK. RA1 의 일부를 이미 본 셈이며, 본 실행에서는 전 행으로 다시 셉니다.
- 도구 연기 시험: PREREG_NEGCTL 6 절의 3 행(029_fram, 142_zacwire, 039_i2c_uart_bridge_s1)에 strict_board.one 을 돌려, 원본 S1c PASS·S2 OK, M1 7 개 모두 S1c FAIL·S2 BAD 를 봤습니다.

## 5. 실행
- 본 실행 직후: `python3 negctl/strict_board.py negctl/board_run_strict <증거 폴더들> --jobs 5`
- 해시: SHA256SUMS_negctl_add1.txt

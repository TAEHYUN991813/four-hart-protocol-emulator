<!-- NEGCTL 추가 등록 2: v2 보드 원본 캡처 전 행(sigrok·own)에 S1c·S2·S3·S3oe 를 적용하는 규칙과 예측 (sub3, 2026-12-22, 결과를 보기 전) -->
# PREREG NEGCTL ADD2: 보드 원본 전 행의 보조 판정과 칩 출력 대 시뮬 파형

PREREG_NEGCTL.md 와 ADD1 은 그대로입니다. 이 문서는 지휘 요청(12-22)에 따라 v2 보드 원본 캡처(변형 없음)의 모든 행에 보조 판정 네 개를 적용해 행별 표로 내는 규칙을 더합니다. 기존 판정(RESULT_lines)은 바꾸지 않습니다.

## 1. 대상
- replay/v2g_all_rows.tsv 와 v2g_2nd_rows.tsv 의 모든 행(134, sigrok 98, own 36). 행마다 40_BOARD_EVIDENCE_20261119/replay_278a2d1c_* 중 이어 붙인 캡처 04_capture_data/<job>.csv 를 가진 가장 새 폴더.
- 캡처가 없는 행(실행 안 됨, 이어 붙이기 실패)은 NA 와 이유로 적습니다.

## 2. 판정(도구 negctl/strict_all.py)
- S1c, S2: ADD1 과 같습니다(sigrok 행만). own 행은 sigrok 디코더가 없어 NA 입니다(S3 가 칩 출력을 비교합니다).
- S3: 칩 uo_out 과 선 레벨(8 핀)을 시뮬과 비교합니다. 기대값은 행의 시뮬 tb.vcd(add9g/plan 의 vcd, play.json 의 vcd_sha256 과 일치를 확인한 파일)에서 add14b/own_replay_expect_e.py 로 만들고(strict_all/exp/<job>_e.json), 판정은 add14b/own_replay_judge_d.py(clock ±1, 변화 시각 규칙, --watch ffff --pre-start 1, t0 는 실행기의 03_logs/<job>.t0.txt)입니다. own 행을 실행기가 판정하는 방식과 같습니다.
- S3oe: 칩 uo_out 과 uio_oe 를 비교합니다. 기대값은 negctl/own_replay_expect_oe.py(own_replay_expect_e.py 의 tb.bus 를 tb.uio_oe 로 바꾼 사본)로 만들고, 판정은 negctl/own_replay_judge_oe.py --low-col uio_oe 입니다. 이 판정기는 add9x/w/tools/own_replay_judge_uio.py 에서 --low-col 허용 목록에 uio_oe 를 더한 한 줄만 다른 사본이고, 판정 규칙은 같습니다(원본은 uio_in·uio_out 만 받아 연기 시험에서 AssertionError 가 났습니다).
- 출력: negctl/strict_all/run/STRICT_ALL.tsv 와 strict_all_v2.json(행 이름을 키로 하는 dict, sub2 의 make_board_result_v2.py 가 읽을 형식).

## 3. 예측
- RB1: 기록 판정이 PASS 또는 BOARD_OWN_JUDGE:PASS 인 행은 모두 S3, S3oe 가 PASS 또는 PASS_PARTIAL.
- RB2: own 행의 S3 는 기록 판정과 같은 범주(PASS 계열 / 그 밖). 기록 판정은 rexp 또는 rexp_e 를 썼고 S3 는 모두 _e 판이라, 다르면 그 차이부터 봅니다.
- RB3: SHORT 인 093_rffe_s1, 093_rffe_s2, 095_sbw 는 S3, S3oe 가 PASS(칩 출력이 시뮬과 같음). 근거: 12-22 16:22 기록 "095_sbw SHORT 는 v1 동일 구성 비트에서도 같고, v1·v2 캡처 파형 clock 단위 동일", 전수 종합표의 '칩 출력 시뮬 일치만' 범주.
- RB4: 기록 판정이 PASS 인 sigrok 행은 S1c PASS, S2 OK(ADD1 RA1 을 전 행으로).
- 다른 행은 모두 목록으로 내고 원인을 따로 적습니다. 어떤 판정도 사후에 바꾸지 않습니다.

## 4. 이미 본 것(공개)
- ADD1 4 절: 변형 없는 보드 원본 20 행의 S1c·S2(전부 PASS·OK).
- 도구 연기 시험(도장 전): 대조 행 055_jtag_idcode 한 행에 strict_all.one 을 돌려 S1c·S2·S3·S3oe 값을 봤습니다. 그 값은 5 절에 적습니다.

## 5. 연기 시험 결과
- 055_jtag_idcode(replay_278a2d1c_20261222_1610): S1c PASS, S2 OK(P2 NOCELL), S3 PASS(states 131/132, judged 1952, mismatch 0), S3oe PASS(states 46/46, judged 1952, mismatch 0). 첫 시도의 S3oe 는 위 AssertionError 로 NOJUDGE 였습니다.
- 기대값: 134 행 모두 시뮬 tb.vcd 를 찾았습니다(play.json 의 vcd_sha256 과 일치: 로컬 63, linux-mini 31, taehyun 40). 목록 strict_all/resolve.tsv, 해시 strict_all/exp_manifest.sha256.

## 6. 해시
- SHA256SUMS_negctl_add2.txt(도구, 생성기, 기대값 목록 exp_manifest.sha256)

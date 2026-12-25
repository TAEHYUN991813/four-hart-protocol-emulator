<!-- x64 ADD2·ADD2a 실행 넷의 결과 (sub2, 2026-12-24 04:47:48 KST; 등록 PREREG_x64_ADD2.md 04:30, ADD2a 그 뒤, 실행 시작 04:42:37) -->
# x64 ADD2 결과: PASS

| 실행 | 기대 | 결과 |
|---|---|---|
| count_1000@v2, DS1302_SCALED=1 DS1302_FW=../firmware/ds1302_tick10us.pe | 그 시험 pass | pass (TESTS=8 PASS=1 FAIL=0 SKIP=7). v2 트리에는 FWLOAD 줄이 없음, 준 환경은 add2_runs/note.txt |
| count_1000@v4, 같은 환경 | pass, FWLOAD tick10us b43bb6e08a37b56d | pass, FWLOAD name=firmware/ds1302_tick10us.pe sha256=b43bb6e08a37b56d |
| skip_default@v2 (사본 test/ 의 test_skip_default.py, COCOTB_TEST_MODULES 만) | TESTS=2 SKIP=2 FAIL=0 | TESTS=2 PASS=0 FAIL=0 SKIP=2 |
| skip_default@v4 | TESTS=2 SKIP=2 FAIL=0 | TESTS=2 PASS=0 FAIL=0 SKIP=2 (두 시험 모두 SKIP 줄) |

- cbm debug 두 job 의 예측(KeyError 로 FAIL)도 맞았습니다: 두 로그 모두 "running test_cbm_iec_edge.test_cbm_iec_edge_debug (1/1)" 뒤 KeyError: 'CBM_IEC_CASE'.
- 등록한 128 의 판정은 아직 끝나지 않았습니다(04:3x 에 58/128, BAD 는 예상한 넷뿐).
- 로그와 결과: add2_runs/(count_1000), add2_runs/skip_default@v*.log·xml, 사본 skipchk_sub2/.

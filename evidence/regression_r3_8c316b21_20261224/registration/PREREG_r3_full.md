<!-- 3차 고도화 커밋 하나에서 v4 시험 전부와 블라인드 73 을 다시 돌리는 실행의 등록 (sub2, 2026-12-23 21:17 KST 에 쓰기 시작, 결과 전) -->
# PREREG: 3 차 고도화 커밋에서 v4 의 시험 전부를 한 번에

## 왜
PLAN_R3_20261223.md 의 9 번입니다. 3 차 변경(tools/peasm.py 의 FWLOAD 줄, 통과 0 이면 실패, 네 시험의 단언, isa3.md)은 모든 모듈이 쓰는 적재 함수를 바꿉니다. 지금의 "v4 회귀 + 새 펌웨어 + 단언 + 블라인드" 네 묶음을 커밋 하나의 결과 하나로 바꿉니다. 결과는 증거 폴더 `evidence/regression_r3_8c316b21_20261224` 로 들어가고, 그 폴더가 들어오면 tools/sim_gap_allow.txt 의 `* until regression_r3_8c316b21_20261224` 줄을 지워야 커밋 전 검사가 통과합니다.

## 커밋과 트리
- 브랜치 v4/r3-20261224 의 커밋 1eecfff2(부모 40a4adc3). src 8c316b21, RTL 변경 없음. 이 등록 뒤에 그 브랜치의 test/, firmware/, tools/ 가 바뀌면 이 등록은 무효이고 새로 등록합니다.
- 각 PC 의 사본은 `git archive 1eecfff2`(evidence, gds 제외)로 만들고, 시작 전에 src, test, firmware, tools, spec 의 트리 해시를 1eecfff2 와 비교합니다. 다르면 시작하지 않습니다.
- 블라인드 73: 같은 사본에 blind4_on_v4/files_added.txt 의 48 파일(과제의 공식 커밋, blob 그대로)을 얹습니다. 겹치는 이름이 없는 것을 시작 전에 확인합니다.

## 대상과 기대값
- `expected_runs.tsv`: tools/ci_shards.py 의 run 208 개(make 인자 그대로), 시험 1,296, skip 38. 시험 수와 skip 수의 근거는 run 마다 적었습니다. 188 개는 v4 회귀(regression_src_8c316b21, 그곳에서 v2 와 같음을 확인), 19 개는 newfw_v4 의 expected.tsv(v2 의 기록), test_spi_device_mode 는 test_bounds 실행(v2 의 4/0 과 같음)입니다. test_can_gen 은 can_gen.pe 가 바뀐 뒤의 11 개입니다(newfw_v4 와 같음).
- `expected_tests.tsv`: run 마다 시험 이름과 기대(pass 또는 skipped). skipped 는 tools/sim_gap_allow.txt 의 38 개입니다.
- 블라인드 73: blind4_on_v4/expected.tsv 그대로(시험, 공식 v2 실행의 씨앗, 끝 시각).

## 실행
- 12-24 저녁에 시작합니다. window-mini 는 쓰지 않습니다(12-24 09:00 뒤 사용 금지).
- fpga-work(코어 0-9, nice 19, vvp 합 9 이하, 부하 평균 40 이상이면 새 모듈을 시작하지 않음), linux-mini(코어 8-23, nice 19, Jane 합 16 이하), taehyun(Jane 합 8 이하, nice 19). 각 PC 의 줄 수는 시작할 때의 다른 일을 보고 정해 덧붙임으로 적습니다.
- 모듈 run 은 claim 폴더로 겹치지 않게 나눕니다. 두 곳에서 돈 run 이 생기면 두 결과를 모두 셉니다(하나라도 기대와 다르면 FAIL).
- 블라인드는 시험마다 따로 한 번: COCOTB_TEST_MODULES=test_<과제> COCOTB_TESTCASE=<시험> COCOTB_RANDOM_SEED=<씨앗>.
- PC 가 꺼지는 등 결과 없이 끊긴 run 은 다시 돌리고 그 사실을 적습니다. FAIL 이 나온 run 은 다시 돌려 덮지 않습니다.

## 판정 (지휘)
1. run 208 개 모두: make 종료 코드 0, results.xml 의 시험 이름 집합이 expected_tests.tsv 와 같고, 기대가 pass 인 시험은 모두 통과, skipped 인 시험은 skip, FAIL 0. ci_shards.py 의 판정(통과 0 이면 실패)으로도 ok.
2. expected_runs.tsv 의 fwload 가 1 인 run 187 개는 로그에 FWLOAD 줄이 하나 이상 있고, 그 name 이 트리의 펌웨어 파일이거나 test text 입니다.
3. 블라인드 73: blind4_on_v4/judge_add1.py 와 같은 규칙(TESTS=1 PASS=1 FAIL=0 SKIP=0, 씨앗 일치).
4. 결과 폴더를 넣은 트리에서 tools/sim_gap_check.py 가 `* until` 줄 없이 SIM_GAP PASS(빈칸 0, 허용은 skipped 38 만).
- 넷 모두 맞으면 PASS 입니다. FAIL 이 하나라도 있으면 v4/docs-wip 에 합치지 않고 원인을 먼저 찾습니다(40a4adc3 의 증거는 그대로 유효).

## 예측
- 1~4 모두 PASS 입니다. 3 차 변경은 로그 한 줄, 통과 0 규칙, 측정한 최악값 바깥의 단언뿐이고 RTL 과 펌웨어는 같습니다.
- 블라인드 73 의 끝 시각은 blind4_on_v4 의 v4 실행과 모두 같습니다(씨앗이 같고 FWLOAD 줄은 시뮬레이션 시각을 바꾸지 않음). 끝 시각은 판정에 넣지 않고 그대로 적습니다.
- 가장 걸릴 만한 곳: sub3 의 단언 네 개(최악값과의 여유가 gamepad 4, pdm 2와 1, dmx 1~2 단위)와 FWLOAD 줄을 세게 되는 도구입니다. 판정 도구 가운데 로그 줄 수를 세는 것은 OLDRULE 줄만 정규식으로 읽어 FWLOAD 에 걸리지 않습니다(g5_judge/oldrule_check.py).

## 비용 어림
- v4 회귀 189 run 이 vvp 156.7 시간이었고(regression_src_8c316b21), newfw 25 모듈과 블라인드 73(가장 긴 시험 8,703 s)이 더해집니다. 세 PC 의 약 30 줄로 12-25 아침에 끝나는 것을 목표로 합니다.

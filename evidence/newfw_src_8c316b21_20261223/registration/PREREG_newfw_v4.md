<!-- v4 RTL 에서 아직 돌지 않은 시험(회귀 뒤에 들어온 펌웨어와 시험)을 돌리는 등록 (sub2, 2026-12-23, 결과 전) -->
# PREREG: 회귀 뒤의 펌웨어와 시험을 v4 RTL 에서

## 왜
v4 회귀 189 는 a637e2c4 의 시험과 펌웨어로 돌았습니다. 그 뒤에 들어온 모듈과 바뀐 펌웨어는 v4 RTL(src 8c316b21)에서 돈 적이 없습니다. 기계 확인(40a4adc3 의 모든 cocotb 시험 이름에서 회귀 results.xml 의 이름을 뺌): 108 시험이 남고, 생성 시험 17 은 놓친 것이 아님. 그 밖에 firmware/can_gen.pe 가 a637e2c4 뒤에 바뀌어(blob 93c42fe9 -> b465ef88), 그것을 쓰는 test_can_gen, test_can_b500, test_can_fc, test_can_j7, test_can_dist, test_inject_can 의 회귀 결과는 옛 펌웨어의 것입니다.

## 대상 (25 모듈, 142 시험)
expected.tsv 의 25 행: 블라인드 3 차 15 모듈, test_dmx512, test_modbus256, test_spi_master_mcs, can_gen 을 쓰는 여섯, test_core1(docstring 두 줄만 바뀜). test_spi_device_mode 는 0d52a6f3 의 실행(넷 모두, evidence/test_bounds_8c316b21_20261223)으로 갈음합니다. make 인자는 tools/ci_shards.py 의 RUNS 그대로(jobs_all.tsv).

## 커밋과 사본
- 커밋 40a4adc3 (src 8c316b21, test/ 동결 뒤). 사본은 `git archive 40a4adc3` 을 풀어 `git init; add -A -f; commit` 한 것이고, 시작 전에 사본의 src, test, firmware, tools 트리 해시가 40a4adc3 과 같은지 봅니다.
- 실행기: 각 PC 의 run_mod_remote 계열(모듈마다 test/ 를 복사, summary.tsv 한 줄). claims A 의 사본(runA_40a4adc3)은 쓰지 않습니다.

## 판정
- 모듈마다 make rc 0, 시험 수와 SKIP 수가 expected.tsv(v2 의 같은 모듈 실행)와 같고 FAIL 0 이면 PASS 입니다. SKIP 은 v2 와 같을 때만 인정합니다.
- 실패나 다른 수가 나오면 그대로 적고 원인을 찾습니다. 다시 돌려 덮지 않습니다.
- 예측: 25 모듈 모두 PASS (v4 는 새 기능을 쓰지 않을 때 v2 와 등가임이 증명됨, evidence/equiv_rtl_v2v4_8c316b21_20261223).

## 자리
linux-mini 세 줄(코어 8-23, nice 19; jobs_linuxmini.tsv, 17 모듈), taehyun 두 줄(nice 19; jobs_taehyun.tsv, 8 모듈), 긴 것부터. claims A 의 두 줄과 SDF 가 우선입니다.

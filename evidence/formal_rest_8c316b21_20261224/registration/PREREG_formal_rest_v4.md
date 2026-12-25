<!-- v4 의 src 에서 아직 돌리지 않은 증명 스크립트 20 개의 사전 등록 (지휘, 2026-12-24 04:55:14 KST, 결과 전) -->
# 남은 증명 20 개를 v4 의 src 에서

- 대상: 커밋 446a7aa7547b1c7756600b19d263f03927a60404 의 src(8c316b21ae05f4262fd10074bb8f46d7e16cbb9e), formal(aa4c38bfb8af03cacab11b374d635e4bbed5fbe6)의 사본. RTL, 속성, 스크립트를 고치지 않음.
- 고른 방법: formal/run_formal*.sh 30 개 가운데 evidence/formal_src_8c316b21_20261223 과 formal_iso_pel_v4_20261224 에 v4 의 기록이 있는 10 개를 뺀 전부(jobs.txt). pelper 는 v4 에서 새로 더한 스크립트이며 통과 기록을 찾지 못함.
- 실행: linux-mini 코어 8-23, 여섯 개씩, nice 10, 모든 스크립트를 기본 인자로. Yosys 0.55, z3 4.15.4, oss-cad-suite 의 yosys-abc.
- 판정(judge.py): 스크립트마다 종료 코드 0, 자기 표지 "<이름>_ALL PASS"(fifo 는 FIFO_MUTANTS PASS), 나쁜 낱말(FAIL, SURVIVED, NOT_APPLIED, SED_ERROR, YOSYS_ERR, MISSING, ERROR) 0 줄. UNDECIDED 는 스크립트가 허용한 것만 있고, 있는 대로 모두 적음.
- 예측: 20 개 모두 PASS. shm 은 예전처럼 IND, PDR, 변이 4 가 UNDECIDED(증명이 아니라 깊이가 정해진 검사). pe_pblock 의 11 개는 이 파일(b7affe23)에서 돌린 기록이 없으므로 확신이 낮음.
- 시간 제한에 걸린 FAIL 은 첫 결과로 남기고, 제한만 늘린 재실행은 따로 등록함. 속성이 깨진 FAIL(반례)은 재실행으로 덮지 않고 원인을 봄.
- 결과는 모두 문서에 적음. v4 합치기의 조건은 아님. 다만 반례가 나오면 합치기를 멈추고 봄.

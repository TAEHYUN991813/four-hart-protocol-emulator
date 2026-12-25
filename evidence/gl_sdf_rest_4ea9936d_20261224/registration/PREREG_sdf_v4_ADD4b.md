<!-- v4 SDF ADD4 덧붙임 ADD4b (sub3, 2026-12-23 17:51) -->
# v4 SDF ADD4b: 실행기 한도 정정
- 17:48:41 fast_G2 가 시작되지 않았습니다: remote_gl_tc_pf_taehyun_v4_add4.sh 63 행의 taehyun 시뮬레이션 한도 5 로 거부(rc 5, "refused: taehyun already runs 5 (limit 5)"). 시험은 돌지 않았고 결과가 아닙니다. started.txt 17:48:40 의 시작 줄은 거부 전에 적힌 것입니다. typ_G2, slow_G2 는 시도 전에 대기열을 멈췄습니다(TaskStop).
- 바뀐 두 파일만 다릅니다. 실행 내용(명령, 시험, SDF, 고친 tight_extra.py e438c928, 판정, 예측)은 ADD4 그대로입니다. remote_gl_tc_pf_taehyun_v4_add4b.sh sha256 c0cb0f684d85d83e427fe7d22d9b4a276fd414dc4636e0042133db0d125c7722(한도 5 를 8 로만 바꿈, 합 8 은 대기열이 셈), queue_add4b_th.sh sha256 1ca71df7dec850e19dada1a1c66ad6dd68598ee6f74129fcaaf438de915ac63c(거부면 시작으로 세지 않고 1 분 뒤 다시 시도, 원격 시작 줄을 본 뒤에만 started 에 적음).

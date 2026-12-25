<!-- NEGCTL 추가 등록 3: S3·S3oe 기대값을 재생 구간(play.json 의 t_rst_ns·end_clk_chip)으로 자르는 규칙을 134 행 전체에 적용 (sub3, 2026-12-22, 지휘 승인) -->
# PREREG NEGCTL ADD3: 구간을 자른 칩 출력 기대값

## 1. 왜, 언제
- ADD2 의 1 차 재생 78 행 결과(strict_all/run_1st, 12-22 18:5x)를 본 뒤에 정했습니다. own 행 071_nmea_segA·segB 가 기록 판정 PASS 인데 S3 FAIL 이었습니다.
- 원인: 기대값 구간 오류. ADD2 의 생성기(own_replay_expect_e.py, _oe.py)는 tb.vcd 의 처음 tb.rst_n 상승을 clock 0 으로, VCD 끝을 end_clk 로 잡습니다. 071 두 행의 재생 표는 한 tb.vcd 안의 구간이라(segA: end_clk 3,588,860, segB: t_rst 71,777,400 ns) 등록 판정은 구간 전용 기대값(add9n/w/rexp)을 썼습니다. 134 행 중 play.json 의 구간과 ADD2 기대값이 어긋난 것은 이 두 행뿐입니다(끝 clock 의 정의 차이 약 5 clock 은 제외).
- ADD2 의 결과와 FAIL 기록(run_1st, 이후 run)은 지우지 않고 그대로 둡니다. ADD3 는 그 옆에 새 열로 냅니다.

## 2. 규칙
- 생성기: own_replay_expect_e3.py, own_replay_expect_oe3.py(각각 e/oe 판의 사본). clock 0 = play.json 의 t_rst_ns 에 있는 tb.rst_n 상승(±1 ns; 없으면 ADD3_ERROR), end_clk = play.json 의 end_clk_chip(없으면 end_clk), 그 뒤 단계는 버림. 시각 규칙은 같습니다.
- 134 행 전체에 똑같이 적용합니다(strict_all/exp3/). 판정기는 strict_all3.py(strict_all.py 에서 기대값 폴더만 exp3 로 바꾼 사본). S1c·S2 는 ADD2 와 같습니다.
- 생성기 검증(도장 전): 071_nmea_segB 를 이 생성기로 만든 단계 목록이 등록 기대값 add9n/w/rexp/071_nmea_segB.json 과 5,626 단계 모두 같습니다.

## 3. 예측과 보고
- 071 두 행: S3·S3oe 가 기록 판정과 같은 PASS 계열.
- 나머지 행: ADD2 와 같은 결과. 달라지는 행은 모두 목록으로 냅니다(구간 차이 약 5 clock 이 결과를 바꾸는지도 이로써 보입니다).

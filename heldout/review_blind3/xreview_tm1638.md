# 교차검토: 블라인드 3 과제 6 tm1638 (sub2, 2026-12-14)

대상: 07_WT/blind3_fw_tm1638, 브랜치 blind3/fw-tm1638, a3a5a9f1 (모형 기준 06619d5f). 이 브랜치에는 커밋하지 않았습니다.
작업 산출물: GATE/drawday_v4_real_20261214/xreview_tm1638_work/ (재실행 FST 3 개, 핀 VCD, 판정기 출력). 재실행 로그는 두 번째 PC <sim work>/trees/xr_tm1638/{clean,bound,msb,twait}.log 에 있습니다.

**판정: PASS (다섯 항목과 추가 두 항목 모두 확인). 첫 통과 시각은 15:58:42Z ~ 15:58:49Z 로 좁혀지며, 결과 표의 "16:00:56Z" 한 값은 파일 근거와 9 초 어긋납니다(아래 6).**

| 항목 | 결과 | 근거 |
|---|---|---|
| (1) 금지 경로 변경 없음 | PASS | `git diff --name-status 06619d5f..a3a5a9f1`: 40 파일 모두 A(추가), 수정·삭제 0. src, macro, gds, lef, gl, .github, info.yaml, MD5SUMS, test/test.py, test/tb.v, test/Makefile, test/test_tm1638.py, test/tm1638_model.py 는 바뀌지 않았습니다. |
| (2) 사전 등록이 첫 시뮬보다 앞섬 | PASS | prereg 70d42a2d 의 author·commit 시각은 2026-12-14T00:56:48+09:00 (15:56:48Z). run1.start 는 15:57:40Z, run1_clean.log 생성(birth) 15:57:40.19Z, test/sim_build 생성(birth) 15:57:41.03Z 입니다. 기준 checkout(00:54:25 KST) 뒤부터 run1 전까지 작업 트리에서 바뀐 파일은 heldout/prereg_tm1638.md 와 firmware/tm1638.pe 뿐이고, 그 사이 tm1638 관련 vvp 도 없었습니다. |
| (3) 시험 재실행 | PASS | 두 번째 PC (taskset 8-23, 동시 make 1 개): test_tm1638 6/6, test_tm1638_bound 2/2. 시험마다의 시뮬 시간이 브랜치 로그와 같습니다(2515400, 1431420, 1416620, 895820, 955600; 2328400, 895820 ns). |
| (4) 대조군 2 개 이상 재실행 | PASS (2/3) | write_msb_first: display·fixed_and_control·stb_idle FAIL, keys·slow_dio PASS. twait_1200ns: keys·slow_dio·stb_idle FAIL. 두 개 모두 실패 시험과 실패 시뮬 시간(1221780, 862800, 931000 / 1382400, 861600, 921400 ns)이 브랜치 로그와 같습니다. 세 대조군 파일은 test/fw_controls/tm1638.json 의 old/new 치환을 firmware/tm1638.pe 에 적용한 결과와 정확히 같습니다(old 문자열은 각각 한 번만 나옴). |
| (5) sigrok 판정과 음성 대조 | PASS | 재실행 FST 에서 `fst2vcd \| vcd_pins.py` 로 만든 핀 VCD 세 개(clean, bound, write_msb_first)가 브랜치 증거의 .vcd.gz 와 바이트 단위로 같습니다. judge.py: clean MATCH (36 구간, 100 바이트), bound MATCH (10 구간, 38 바이트), 브랜치와 같은 반전(줄 142131, 1038.28 us DIO 1 을 0) DIFF (00h, 40h 기대), write_msb_first DIFF (02h, 40h 기대). 네 verdict 파일이 브랜치 것과 같습니다. 독립 반전 하나를 더 했습니다: 1637.72 us 의 DIO 상승(CLK 하강과 상승 사이의 비트 칸)을 지우면 STB 구간 7 에서 5Bh 가 1Bh 로 읽혀 DIFF 입니다. |
| (6) 첫 통과 시각 확정 | 범위로 확정 | results.xml 과 로그에는 벽시계 시각이 없고, 시험마다의 실행 시간만 있습니다(display 61.10 s, 그 뒤 네 시험 합 118.58 s). 파일 시각과 합치면 하한은 sim_build 생성 15:57:41Z + 모델 0.01 s + display 61.10 s = 15:58:42Z, 상한은 run1_clean.log 마지막 수정 16:00:47Z − 118.58 s = 15:58:48Z (마지막 줄 기록까지의 지연을 1 s 로 두면 15:58:49Z) 입니다. 따라서 첫 통과(test_tm1638_display)는 15:58:42Z ~ 15:58:49Z 이고, 결과 표의 "15:59:13Z or earlier" 와 모순은 없습니다. 같은 칸의 "whole module 6/6 at 16:00:56Z" 는 로그 마지막 수정 16:00:47Z 와 9 초 다릅니다(run1_clean_results.xml 사본 시각은 16:01:09Z). 원래 test/results.xml 은 이후 실행이 덮어써 대조할 수 없습니다. 판정에 영향은 없고, 표기만 "16:00:47Z 무렵" 으로 고칠 수 있습니다. |
| (7) 경계 시험이 추가만 했는지 | PASS | test/test_tm1638_bound.py 는 새 파일(A)이고, test_tm1638.py·tm1638_model.py 의 diff 는 0 줄입니다. 경계 시험은 test_tm1638 의 E_ARG, OK, ask, start 와 tm1638_model 의 key_bytes 를 가져다 쓰고, Device 의 기존 인자(tplz)와 속성(state, transfers, pressed, judge)만 씁니다. |

## 참고

- 처음 만든 독립 반전(1640.08 us 의 DIO 상승)은 MATCH 였습니다. 확인해 보니 마지막 CLK 상승(1639.48 us) 뒤, STB 가 오르기 전에 DIO 를 놓는 순간이라 데이터 비트가 아니었습니다. 판정기가 맞고 제 대조군이 부적합했으므로, 비트 칸 안으로 옮겨 위 (5) 의 DIFF 를 얻었습니다.

<!-- r3_full 등록의 덧붙임 ADD4: 블라인드 4 차의 경계·모델 시험 64 개를 더함 (sub2, 2026-12-23 21:29:37 KST, 이 시험들의 결과 전) -->
# ADD4: 48 파일의 나머지 64 시험

- 지휘의 결정: 48 파일은 v4 문서 가지에 들어갑니다. 그래서 동결 73 개 외에, 같은 파일이 담은 과제 세션의 시험 64 개도 v4 에서 돌립니다.
- 64 개는 모듈 일곱 개에 모여 있고, 동결 시험이 섞인 모듈은 없습니다(eb4ff994 트리에서 cocotb 와 같은 방법으로 모아, 73 개의 이름을 뺀 것). 모듈마다 한 run 입니다(COCOTB_TEST_MODULES=<모듈>, test/Makefile).
- 기대값(expected_extra64.tsv): 각 과제 세션이 v2 에서 낸 결과(2defe61f 의 heldout/r4/<과제>/result_r4_<과제>.md). 시험 64, 그 가운데 63 은 pass, test_cbm_iec_edge_debug 하나는 skip(환경 변수 CBM_IEC_CASE 가 없으면 skip 하는 디버그용, 소스 325 행). v2 결과를 찾지 못한 시험은 없습니다.
- 트리: eb4ff994(v4/r3-blind-20261224, 1eecfff2 + 48 파일)의 archive 를 세 PC 에 둡니다. 순서는 208 run 다음이고, fpga-work, taehyun, linux-mini 에 같은 분배기로 나눕니다.
- 판정: 판정 1 과 같은 규칙(rc 0, 시험 이름 집합이 같음, pass 기대는 통과, skip 기대는 skip, FAIL 0). 판정 2' 도 이 일곱 run 에 적용합니다.
- 예측: 64 개 모두 기대대로(63 pass, 1 skip)입니다.

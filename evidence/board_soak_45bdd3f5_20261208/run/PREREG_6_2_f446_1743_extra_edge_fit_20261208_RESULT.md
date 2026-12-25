# RESULT: 1743 dpidr_again 여분 edge 적합 (PREREG OTS 71ee9f3a)

판정: EXPLAINED.
- k=1: 맞는 집합 1 개, S=(26,), 자리 26 은 대상 출력 bit 25(1) -> bit 26(0), 1->0 변경 자리. 33 bit(data 32 + parity) 모두 일치.
- 대조: 단일 자리 32 곳 중 맞는 곳은 이 1 곳뿐이다(무작위 자리는 맞지 않음).
- k=2: (26, 32) 한 집합이 더 맞지만, 자리 32 는 parity 뒤 칸이라 결과를 바꾸지 않는 중복 해이다(k=1 해에 종속).
- 정답과 다른 bit: 26, 27, 28, 29, parity.
- 예측과 차이: PREREG 는 자리를 "bit 27->28" 로 적었으나 실제 자리는 bit 25->26 이다. 판정(EXPLAINED, k=1, 상위 바이트 안의 1->0)은 예측과 같다.
- 도구: edge_fit_1743.py, 출력 edge_fit_1743.txt (기존 extra_edge_fit 은 파일로 남아 있지 않아 같은 모형으로 새로 작성).
- 함의: 칩 RTL 이 아니라 위키 concepts/swd-target-extra-swclk-edge-on-swdio-fall.md 의 벤치 현상과 같은 꼴이다. 원인 위치(배선/접촉)는 여전히 열려 있다.

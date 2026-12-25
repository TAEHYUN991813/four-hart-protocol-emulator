# PREREG: 6.2 soak 1743 F446 SWD dpidr_again 값의 여분 edge 모형 적합 (2026-12-08, sub2)

대상: 40_BOARD_EVIDENCE_20261119/regress_45bdd3f5_f446_jtag_swd_v2_20261208_1743, swd HALF 100 의 dpidr_again.
받은 값: raw [0x77,0x14,0xA0,0x17,0x09] = data 0x17A01477, ACK 1, parity 오류. 정답 0x2BA01477.
모형(위키 concepts/swd-target-extra-swclk-edge-on-swdio-fall.md): 대상이 자기 SWDIO 를 1->0 으로 바꾸는 자리에서
SWCLK edge 를 하나 더 세어 그 뒤 bit 가 한 칸씩 앞당겨진다.

방법(결과 보기 전에 고정):
- 정답 33 bit(data 32 LSB 먼저 + parity 1, parity=popcount 홀짝)을 만든다. 대상 출력열 t[0..32].
- 여분 edge 를 k 자리(k=1,2)에 넣는다: 자리 i 에서 여분 edge 가 나면 host 가 i 번째 이후 표본에서 t[j+1] 을 받는다
  (자리가 여럿이면 누적). 대상 출력이 끝난 뒤 칸은 대상이 놓은 선(풀업=1)으로 본다.
- 받은 33 bit(0x17A01477 + parity 비트: raw[4] bit3 은 perr 표식이므로 parity 비트 자체는
  "계산 parity 와 다름" 으로 복원)와 모두 같은 삽입 자리 집합을 찾는다.
- 판정: EXPLAINED = 모두 같은 집합이 있고 그 자리들이 모두 대상의 1->0 변경 자리이다.
  EXPLAINED_NONFALL = 같지만 1->0 자리가 아닌 곳을 포함한다. UNEXPLAINED = k<=2 에서 맞는 집합이 없다.
- 대조: 정밀도 확인으로 1->0 이 아닌 무작위 단일 자리 삽입이 몇 개나 맞는지도 함께 적는다.

예측: 바뀐 bit 는 data bit 26..29 부근(0x2B -> 0x17 은 상위 바이트 0b00101011 -> 0b00010111).
0x2BA01477 에서 bit 27 이 1, bit 28 이 0 이므로 bit 27->28 사이가 1->0 자리이고, 거기서 edge 하나가 더해지면
bit 28 칸부터 한 칸 앞선다. 예측 판정은 EXPLAINED(k=1, 자리 1 개, 상위 바이트 안의 1->0)이다.
결과가 무엇이든 ADDENDUM 과 지휘에 그대로 보고한다.

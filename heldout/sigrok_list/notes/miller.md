<!-- sigrok 목록 41 행 miller: ISO/IEC 14443 A 리더 수정 밀러 송신 펌웨어의 출처·디코더가 보지 않는 것·결과 메모 (묶음 B, 2026-12-26) -->
# miller (ISO/IEC 14443 A 리더, 수정 밀러 106 kbit/s)

## 칩의 역할과 출처
- 칩은 **리더(PCD)** 입니다. P0 은 13.56 MHz 필드의 포락선(high = 필드 켬, low = 100 % ASK 멈춤)입니다.
- 출처: ISO/IEC 14443-2(Type A, PCD→PICC 106 kbit/s: 비트 128/fc, X = 비트 가운데 멈춤, Y = 멈춤 없음, Z = 비트 시작 멈춤; 1 = X, 0 = Y 단 0 뒤와 첫 비트는 Z; 통신 시작 = Z, 끝 = 논리 0 + Y; 멈춤 t1 28/fc~40.5/fc)와 ISO/IEC 14443-3(짧은 프레임 7 비트 LSB 먼저 패리티 없음, 표준 프레임 바이트 LSB 먼저 + 홀수 패리티, CRC_A). **규격 문서를 이번에 열어 보지 못했고 기억한 값으로 썼습니다**(공개 PDF 를 찾지 못함). REQA = 0x26, ANTICOLLISION = 93 20, SELECT = 93 70 + UID + BCC + CRC_A 도 기억한 값입니다.
- 시험 모델(`heldout/sigrok_list/test/test_miller.py`)은 위 규칙으로 썼습니다: 멈춤 길이가 t1 범위 안인지, 모든 멈춤이 통신 시작 Z 에서 세는 반비트(64/fc) 격자 위인지(2 클록 안), X·Y·Z 차례가 규칙대로인지(Z 가 1 뒤에 오면 실패), 끝이 논리 0 + Y 인지, 비트와 홀수 패리티가 보낸 프레임과 같은지.

## 디코더가 보지 않는 것
- 디코더(sigrok miller, 기본 baudrate 106000, 하강 edge)는 하강 edge 사이 간격을 반 단위로 반올림만 하므로 멈춤 길이, 격자 정확도(±25 %까지 받아들임), 패리티, CRC 를 보지 않습니다. 0 뒤의 Y 를 끝으로 보는 것은 규격과 같습니다. 오류 처리: 맞지 않는 간격이면 ERROR 를 내고 그 프레임을 버립니다.
- expect 는 디코더의 `bitstring` 주석(통신 시작 0 + 프레임 비트 + 끝 0, 네 비트마다 빈칸)입니다. 글자 꼴(빈칸 위치)은 디코더 소스의 형식을 따랐습니다.

## 시간
- 분수 tick 생성기로 반비트 = 235 + 335/339 클록(64/fc, 평균 오차 0)을 냅니다. 디코더 기본 106000 bit/s(9.434 us)와 규격 128/fc(9.4395 us)는 0.06 % 다르고 디코더의 반올림 안에 듭니다. 멈춤은 59 tick = 118 클록 = 2.36 us = 32/fc.

## 심은 오류
- `fw/miller_bug.pe`: 표준 프레임의 패리티를 짝수로 만듦. 시험의 비트 비교(모델의 홀수 패리티)에서 잡힙니다.

## 크기·속도
- 단어 수(peasm): 78 단어.
- 속도: 규격(128/fc 를 분수 tick 으로 정확히).

## 결과 (2026-12-26 01:15)
- `run_row.sh miller`: PASS(`TESTS=1 PASS=1 FAIL=0`, 칩 시간 2.29 ms, 벽시계 1027 s). 프레임 7·18·81 비트.
- 판정: `ROW_JUDGE miller AGREES (decoded 3 of 3 expected, match True, flipped record differs True)` — 단 **judge_row.py 그대로는 DIFFERS(decoded 0)** 였고, 까닭은 판정기의 VCD timescale 버그(`10.0 ns`, notes/batch_B.md)입니다. timescale 을 `10 ns` 로 쓰게 그 자리에서 바꿔 끼운 판정으로 AGREES 를 얻었습니다(판정 논리·기대값은 그대로).
- `FW=miller_bug.pe run_row.sh miller`: FAIL(`TESTS=1 PASS=0 FAIL=1`, 비트 비교에서 짝수 패리티가 잡힘).
- 01:36 에 고쳐진 judge_row.py 로 다시 돌린 결과: `ROW_JUDGE miller AGREES (decoded 3 of 3 expected, match True, flipped record differs True, via vcd)`.
- 처음 실패와 까닭: 펌웨어·시험 쪽 실패는 없었습니다. 위 판정기 버그 하나뿐입니다.

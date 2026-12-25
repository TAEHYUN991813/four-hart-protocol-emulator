2026. 12. 14. (월) 00:40:08 KST

# 사전 등록: 블라인드 3 과제 4 psx_pad (첫 시뮬레이션 전)

- 시작 시각(UTC): 2026-12-13T15:37:19Z (작업 폴더에서 첫 `date -u`)
- 브랜치 blind3/fw-psx_pad, 기준 0f110fed. 펌웨어 firmware/psx_host.pe(칩=콘솔), firmware/psx_pad.pe(칩=패드).
- 읽은 것: docs/sources.tsv psx_pad 행, docs/pblock.md(첫 절, External clock mode, Protocols and speeds 표; 사전 등록 목록의 docs/su.md 가 동결 전에 이 이름으로 바뀜), docs/architecture.md, docs/isa3.md, tools/peasm.py 머리말, test/README.md, test/Makefile, test/test.py Bench, test/tb.v, test/test_su_chip.py 의 WS2812·UART 부분, test/psx_pad_model.py, test/test_psx_pad.py, heldout/judge_rules_blind3.md. test/fw_host.py 는 `def load(b, text, harts, defines=None, data=None)` 한 줄만 grep 으로 봄(시험이 hart 0 하나만 돌린다는 것을 확인하려고).
- 문서에서 본 행: 없음. pblock.md 의 Protocols and speeds 표와 아키텍처 문서에 PlayStation 패드 행은 없습니다. 가장 가까운 행은 SPI device(펌웨어 2.5 MHz 쓰기, 2.27 MHz 읽기)와 SPI master(펌웨어 3.125 MHz)입니다.

## 예상

| 쪽 | 될 것 | 일부 | 안 될 것 | 확률 |
|---|---|---|---|---|
| 콘솔(psx_host) | 250 kHz CLK(반주기 50 tick = 2 us 정확), /SEL 뒤 20 us, LSB first, /ACK 대기 100 us 시간 제한, E1/E2, 디지털·아날로그 길이 | /ACK 95 us·105 us 경계가 tick 몇 개 차이로 걸릴 수 있음 | 없음 | 통과 90 %, 일부 8 %, 실패 2 % |
| 패드(psx_pad) | DAT 를 CLK 하강 뒤 약 160 ns 안에 바꿈, CMD 를 상승에서 읽음, /ACK 3 us, 마지막 바이트 뒤 /ACK 없음, 81h 무응답, 호스트 명령 53h/41h/4Dh | 호스트 명령을 받는 중(파라미터 바이트 대기)에 /SEL 이 내려오면 그 접근을 놓침(시험은 겹치지 않음) | 없음 | 통과 85 %, 일부 12 %, 실패 3 % |

- 클럭 속도 한계 예상: 콘솔 쪽은 tick 타이머라 250 kHz 는 여유가 매우 큽니다(한 비트 루프 약 6 instruction, 반주기 최소 약 4 tick = 160 ns, 약 3 MHz 까지 가능). 패드 쪽은 CLK 하강에서 DAT 변경까지 동기기 2 clock + waitp2 + shout 로 약 120~200 ns, 상승에서 CMD 읽기까지 비슷하므로 반주기 약 0.4 us(약 1 MHz)까지 될 것으로 봅니다. 시험 경계 1.6 us 는 충분히 안쪽입니다.
- /ACK 시간 한계 예상: 콘솔은 8 번째 상승 뒤 약 0.3 us 에 `tset 2500`(100 us) + `waitp.to` 를 시작하므로 /ACK 시간 제한이 실제로 약 100.3 us 입니다. 95 us 는 읽고, 105 us 는 그 전에 /SEL 을 놓아 패드 모형이 /ACK 를 내지 않습니다. 패드는 /ACK 를 8 번째 상승 뒤 약 0.3~0.6 us 에 내려 3.0 us(75 tick) 유지합니다.

## 안

- 안 A(쓸 안): Protocol Block 없이 hart 0 하나의 소프트웨어 비트 처리. 콘솔은 `tset 50`/`twait` 격자에 `low CLK`, `shout.lsb CMD`, `high CLK`, `shin.lsb DAT`. 패드는 `waitp2 CLK,0,SEL,1`(C=1 이면 접근 끝), `shout.lsb.od DAT`, `waitp CLK,1`, `shin.lsb CMD`, /ACK 는 `low`+`tset 75`+`twait`+`rel`. 대기 중에는 `shin SEL` 과 `rxb.nb` 를 번갈아 봅니다.
- 안 B(안 A 가 막히면): Protocol Block 의 External clock mode(device, `sel_en`, LSB first)로 패드의 DAT 시프트를 맡기고 hart 는 /ACK 와 바이트 처리만 합니다. 250 kHz 라 필요할 것 같지 않습니다.

## 쓸 설정 레지스터

없음(안 A). Protocol Block 레지스터(PINS, CLKC, DIVI 등)와 LINE_W, 지연선은 쓰지 않습니다. Setting bytes 0 으로 예상합니다.

## 펌웨어 word 수 예상

psx_host.pe 약 75 word, psx_pad.pe 약 90 word, 합계 약 165 word.

# 블라인드 3 차 과제 배정표 (2026-12-14 00:2x KST, 지휘)

추첨: GATE/drawday_v4_real_20261214/record.json, round 6723326, randomness 9e65dd74d28c447a, DRAWDAY PASS(beacon_verify PASS, verify PASS), drawday.sh md5 ced38505.
실행 시각: 2026-12-13T15:08Z. 12-12 10:01 ~ 12-14 00:05 지휘 세션 정지로 round(03:00Z) 뒤 12 시간에 실행했습니다. round 값은 고정이라 picks 는 바뀌지 않습니다.

규칙(PREREG 2 절): 과제마다 모형 세션과 펌웨어 세션을 나눕니다. 같은 세션이 한 과제의 둘을 맡지 않습니다.
펌웨어 세션은 과제마다 새 세션이고, 읽어도 되는 것만 읽습니다(PREREG 2 절 목록). 시간 상자는 과제당 8 작업 시간입니다.

| Pick | id | 시험 모형(원문 규격에서) | 펌웨어(새 세션) | 외부 판정기 |
|---|---|---|---|---|
| 1 | pocsag | Jane_sub2 | 지휘가 띄우는 새 세션 fw-pocsag | none |
| 2 | tcp_echo | Jane_sub3 | 새 세션 fw-tcp_echo | tshark |
| 3 | seatalk1 | Jane_sub2 | 새 세션 fw-seatalk1 | sigrok uart(9 bit) |
| 4 | psx_pad | Jane_sub3 | 새 세션 fw-psx_pad | sigrok spi |
| 5 | sbw | Jane_sub2 | 새 세션 fw-sbw | none |
| 6 | tm1638 | Jane_sub3 | 새 세션 fw-tm1638 | sigrok spi |
| 7 | hx711 | Jane_sub2 | 새 세션 fw-hx711 | none |
| 8 | rcmm | Jane_sub3 | 새 세션 fw-rcmm | ir_irmp(조건부) |

순서: 과제마다 원문 등록(tools/sources.py add) -> 사전 예상 heldout/prereg_<id>.md(첫 시뮬 전, 펌웨어 세션) -> 모형 -> 펌웨어 -> 경계 시험 -> 심은 버그 대조군 2 개 이상 -> register_protocol.py.
record.json, round·chain 응답, 이 배정표의 저장소 커밋과 OTS 는 sub3 가 합니다(push 하지 않음).

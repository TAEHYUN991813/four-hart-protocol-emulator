# 결과: 블라인드 3 과제 4 psx_pad

사전 등록: heldout/prereg_psx_pad.md (커밋 59156da5, 첫 시뮬레이션 전). 펌웨어 커밋 474ee0cc. 근거 파일: heldout/psx_pad_judge/ (판정기 judge.py, 각 판정의 psx.vcd·sigrok.txt·verdict.txt, 시험 요약 test_runs.txt).

| 열 | 값 |
|---|---|
| Started (UTC) | 2026-12-13T15:37:19Z |
| first passing test (UTC) | 2026-12-13T15:42Z 무렵(첫 실행 run1 은 15:41:17Z 에 시작, 펌웨어 시험 test_psx_host_digital 통과를 15:42:30Z 전후에 로그에서 확인; 같은 실행에서 8 개 모두 통과, 15:44Z 끝) |
| ended (UTC) | 2026-12-13T15:54:51Z (결과 커밋 52a2f304) |
| Time taken | 17 분 32 초(시간 상자 8 시간) |
| Firmware words | 198: psx_host.pe 97 word, psx_pad.pe 101 word(사전 등록 예상 약 75 + 90 = 165) |
| Setting bytes | 0 (Protocol Block, LINE_W, 지연선, tick 생성기 모두 쓰지 않음; hart 0 하나, `tset`/`twait`, `waitp`, `waitp2`, `shout.lsb`, `shout.lsb.od`, `shin.lsb`) |
| External judge | sigrok-cli 0.7.2 + libsigrokdecode 71f45144 `spi`(cs active low, CPOL 1, CPHA 1, LSB first; MOSI=CMD, MISO=DAT). 통과 실행의 FST 에서 P0..P4 를 뽑은 VCD: 16 개 접근 모두 CMD·DAT 바이트가 시험 기대값과 같음, `JUDGE AGREES` (clean/verdict.txt) |
| Negative control of the judge | 1. 깨끗한 입력: 16/16 일치(AGREES). 2. 비트 하나 바꾼 입력: 접근 0 바이트 3 비트 3 의 DAT 반전 -> MISO F6h 가 FEh 로 읽힘(DIFFERS, flip_dat); 접근 8 바이트 3 비트 0 의 CMD 반전 -> 12h 가 13h(DIFFERS, flip_cmd). 3. 심은 버그 펌웨어 VCD: psx_host_msb.pe 의 test_psx_host_digital 실행에서 CMD 가 80h 로 읽히고 패드가 답하지 않음(기대 01 42 00 00 FF, DIFFERS, bug_host_msb). 세 가지 모두 규칙대로 나와 판정기로 받아들임. 참고: psx_pad_ack_last.pe(마지막 바이트 뒤 /ACK) VCD 는 바이트가 같아 판정기가 AGREES 를 냄(bug_pad_ack_last) - /ACK 는 바이트 판정기의 범위 밖이고 시험 모형이 잡음 |
| Tests / firmware controls | test_psx_pad 8/8 통과(모형 selftest 1, 콘솔 4: digital, analog, ack_boundary(95 us 읽음, 105 us·무응답 E1, 5Bh E2), no_pad; 패드 3: digital(81h 무응답 포함), analog, boundary(CLK 반주기 1.6/2.4/2.0 us, /SEL 뒤 4 us, /ACK 뒤 1 us)). 심은 버그 대조군 4 개(test/fw_controls/) 모두 지정 시험 실패: psx_host_msb.pe(CMD MSB first) -> test_psx_host_digital 실패; psx_host_ack50.pe(/ACK 제한 50 us) -> test_psx_host_ack_boundary 실패(95 us /ACK 를 놓침); psx_pad_ack1us.pe(/ACK 1.48 us) -> test_psx_pad_digital 실패("/ACK of byte 0 low 1.56 us, want > 2 us"); psx_pad_ack_last.pe -> test_psx_pad_digital 실패("5 /ACK pulses, want 4"). 깨끗한 사본은 같은 시험을 통과(run1) |
| 측정값 | 콘솔: 첫 CLK 가 /SEL 뒤 22.3 us, CLK 반주기 2.00 us, /ACK 가 없으면 바이트 뒤 100.6 us 에 /SEL 해제. 패드: /ACK 폭 3.08 us, 바이트 0 의 8 번째 상승 뒤 0.62 us 에 /ACK |
| What the chip could not do | 시험 범위 안에서 못 한 것은 없음. 펌웨어의 한계(칩의 한계 아님): 패드 펌웨어는 hart 하나라 호스트 명령의 파라미터 바이트(53h, 41h 뒤)를 기다리는 동안 /SEL 이 내려오면 그 접근을 놓침; 4 halfword 넘는 ID 는 adc3 뒤의 바이트를 데이터 메모리 0x17.. 에서 그대로 보냄; 두 번째 바이트가 42h 인지 보지 않음(43h config 등 다른 명령 미구현, 과제 범위 밖); 콘솔은 메모리 카드(81h) 접근을 하지 않음 |
| Outcome | pass |

## 기록

- 사전 등록 목록의 docs/su.md 는 동결 전에 docs/pblock.md 로 이름이 바뀌었고, 이 세션은 docs/pblock.md 를 읽었습니다.
- test/fw_host.py 는 `def load(b, text, harts, ...)` 한 줄만 보았습니다(시험이 hart 0 하나만 돌리는지 확인).
- 시험 모형과 원문의 차이는 찾지 못해 heldout/failures_psx_pad.md 는 만들지 않았습니다.
- 판정기 스크립트의 고친 점 두 가지(판정 결과를 본 뒤가 아니라 판정기 자체의 결함): VCD 끝에 마지막 /SEL 해제 뒤 표본이 없어 마지막 전송이 빠지던 것(끝에 100 us 표본 추가), 비트 반전 함수가 비트 안의 에지를 잘못 다루어 DAT 반전이 효과 없던 것(창 전체를 읽힌 값의 반대로). 둘 다 깨끗한 입력은 다시 AGREES 였습니다.
- 사전 등록 예상과 비교: 콘솔·패드 모두 통과(예상 90 %, 85 %), word 수는 예상보다 33 word 많았습니다(데이터 메모리 초기화와 응답 표 복사).

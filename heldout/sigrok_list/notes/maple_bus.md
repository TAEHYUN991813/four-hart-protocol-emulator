<!-- sigrok 행 maple_bus: 칩이 SEGA Dreamcast Maple 버스 호스트(명령 프레임 송신)인 행의 출처·판정·한계 -->
# maple_bus (묶음 D, 50 번)

- 칩의 역할: Maple 버스 호스트(Dreamcast 본체 쪽)의 송신. hart 0 이 동기 패턴, phase 1/2 비트(두 선이 번갈아 클록·데이터), XOR 체크섬, 종료 패턴으로 명령 프레임 두 개를 보냅니다: 컨트롤러(주소 0x20)에 get condition(명령 9, 기능 코드 1), 같은 장치에 device info request(명령 1). P0 SDCKA(pin 1), P1 SDCKB(pin 5).
- 펌웨어: `fw/maple_bus.pe`, 64 단어. 심은 오류: `fw/maple_bus_bug.pe`(체크섬에 첫 바이트(size)를 넣지 않음, 67 단어).
- 시험: `heldout/sigrok_list/test/test_maple_bus.py`. 응답(장치 → 호스트)과 버스 방향 바꾸기는 하지 않았습니다(송신만).

## 출처
- 공식 규격(SEGA)은 공개되어 있지 않습니다. Marcus Comstedt 의 Dreamcast 문서 두 쪽을 웹으로 읽었습니다: "Maple bus wire protocol"(mc.pp.se/dc/maplewire.html: 쉼 = 두 선 high; 동기 = pin 1 low, pin 5 를 네 번 low/high, pin 1 high, pin 5 low; phase 1 은 pin 1 이 클록·pin 5 가 데이터(시작에 pin 1 high, pin 5 low; 데이터가 선 뒤 pin 1 low; 그다음 pin 5 high), phase 2 는 선을 바꿈; MSB 먼저; 4 바이트 묶음은 바이트 순서를 뒤집어 보냄; 체크섬 = 바이트 XOR; 종료 = phase 2, 1, 1(비트 1 0 0); phase 0.5 µs, 2 Mbit/s)와 "Maple bus"(mc.pp.se/dc/maplebus.html: 프레임 머리 낱말 = 명령(31-24), 받는 주소(23-16), 보내는 주소(15-8), 추가 낱말 수(7-0), big endian; 본체 포트 A = 0x00, 포트 A 주장치 = 0x20; 명령 1 device info, 명령 9 get condition 과 기능 코드 1(컨트롤러)).
- 시험 모델은 이 두 쪽으로 썼습니다. 데이터선이 클록 하강 앞뒤로 가만히 있어야 하는 시간은 원문의 숫자가 글자 깨짐("at least ��s")이라 읽을 수 없어, 시험은 200 ns 를 스스로 정했습니다.

## 판정
| 확인 | 결과 |
|---|---|
| `run_row.sh maple_bus` | PASS (44 s) |
| `judge_row.py maple_bus` | AGREES (decoded 18 of 18: Start pattern, Size, SrcAP, DstAP, Cmd, Data x4, Cksum, End pattern; 두 번째 프레임도; 뒤집은 기록은 다름) |
| `FW=maple_bus_bug.pe run_row.sh maple_bus` | FAIL (모델이 읽은 첫 프레임 체크섬이 XOR 과 다름) |
| late flag | 0 |

- 시험은 동기의 SDCKB 하강 4 번, phase 1/2 가 엄격히 번갈아 오는지, 각 phase 시작의 두 선 수준, 데이터선 200 ns 고정, 종료 패턴(phase 2 에 1, phase 1 두 번에 0, 두 선 high), 바이트 수 = 4 x (size + 1) + 1, 체크섬을 봅니다.
- expect: 디코더 주석 start, end, size, source, dest, command, data, checksum. 뒤집기: 첫 프레임 받는 주소 바이트(0x20)의 LSB 가 표본되는 클록 하강 앞뒤 100 ns 의 데이터선.
- 속도: 느리게(규격 2 Mbit/s). 한 phase 를 세 걸음(데이터, 클록 하강, 다른 선 복귀) x 7 tick = 840 ns, 1.19 Mbit/s. 바이트 끝에서 다음 바이트를 읽는 명령 6 개가 한 걸음에 들어가야 해서 걸음이 7 tick 입니다. 다음 바이트를 앞 걸음에서 미리 읽으면 걸음 4 tick(480 ns/phase, 2.08 Mbit/s)도 가능해 보이나 해 보지 않았습니다.

## 디코더가 보지 않는 것
- 시간 전부(phase 길이, 데이터 고정 시간), phase 1/2 시작 수준, 바이트 순서의 뜻(디코더는 첫 네 바이트를 차례로 Size, SrcAP, DstAP, Cmd 로 이름만 붙임: 낱말 안 바이트를 뒤집어 보내는 규칙은 보지 않음), 명령의 뜻과 응답 시간, 버스 차지(호스트·장치 방향 바꾸기). 체크섬이 틀리면 주석으로 알리지만 판정 글자에는 넣지 않았습니다(시험이 직접 봄).

## 처음 실패와 까닭
- 첫 판은 칩·디코더 모두 통과했지만, maplebus.html 을 읽고 보니 데이터 낱말(기능 코드 0x00000001)을 big endian 그대로 00 00 00 01 로 보냈습니다. 원문은 4 바이트 묶음을 뒤집어 보낸다고 하므로(머리 낱말이 size 부터 나가는 것과 같은 규칙) 01 00 00 00 으로 고치고 세 확인을 다시 돌렸습니다(위 표는 고친 뒤). 디코더는 바이트 순서를 보지 않아 두 판 모두 AGREES 였습니다.

<!-- sigrok 행 flexray: 칩이 FlexRay 노드 송신기(호스트가 준 헤더 CRC, 펌웨어가 계산한 프레임 CRC)인 행의 출처·판정·한계 -->
# flexray (묶음 D, 51 번)

- 칩의 역할: FlexRay 노드의 송신 쪽(통신 제어기가 버스 드라이버의 TxD 로 내는 논리 신호). hart 0 이 호스트가 준 헤더 필드와 헤더 CRC 로 헤더 5 바이트를 꾸리고, 프레임 CRC 24 비트를 소프트웨어로 계산한 뒤 TSS(5 비트), FSS, 바이트마다 BSS, FES 를 붙여 보냅니다. P0 = TxD(쉼 HIGH).
- 펌웨어: `fw/flexray.pe`, 79 단어. 심은 오류: `fw/flexray_bug.pe`(프레임 CRC 초기값 0xFEDCBA 대신 0xFEDCBB, 79 단어).
- 시험: `heldout/sigrok_list/test/test_flexray.py`. 정적 데이터 프레임 하나(ID 348, sync·startup 1, payload 3 낱말 = 6 바이트, cycle 37). 호스트(시험)가 시작 전에 지시 비트·ID·길이·cycle·payload 와, 규격대로 미리 계산한 헤더 CRC 를 data memory 에 씁니다.

## 출처
- FlexRay Communications System Protocol Specification Version 2.1 Revision A(2005-12-15)를 웹으로 읽었습니다(대학 웹에 올라 있는 등록본; 내용만 읽고 저장소에는 두지 않음). 쓴 곳: 3.2.1.1 Frame encoding(TSS 는 gdTSSTransmitter 동안 LOW, FSS 는 HIGH 한 비트, BSS 는 HIGH 다음 LOW, 바이트는 BSS + 8 비트, FES 는 LOW 다음 HIGH), 4 장 프레임 형식(헤더 필드 순서, payload length 는 2 바이트 낱말 수), 4.2.8(헤더 CRC 는 sync, startup, frame ID, payload length 에 대해 x^11+x^9+x^8+x^7+x^2+1, 초기값 0x01A; "The CC shall not calculate the header CRC for a transmitted frame", 오프라인으로 계산해 설정으로 줌), 4.5.1 CRC 알고리즘, 4.5.3(프레임 CRC 다항식 0x5D6DCB, 채널 A 초기값 0xFEDCBA, 헤더와 payload 를 비트 순서대로), 부록 B(2.5 Mbit/s 에서 gdTSSTransmitter 3~5 비트).
- 시험 모델은 이 절들로 썼습니다. CRC 는 생성 다항식의 지수 목록에서 비트 단위로 계산합니다(디코더 코드를 옮기지 않음).

## 판정
| 확인 | 결과 |
|---|---|
| `run_row.sh flexray` | PASS |
| `judge_row.py flexray` | AGREES (decoded 11 of 11: Frame ID, Payload length, Header CRC 0x4F7 (OK), Cycle, data byte 6, Frame CRC 0x404E5E (OK); 뒤집은 기록은 다름) |
| `FW=flexray_bug.pe run_row.sh flexray` | FAIL (frame CRC 가 규격 값과 다름) |
| late flag | 0 |

- 시험은 모든 edge 가 TSS 시작에서 400 ns 격자 위에 있는지(송신기가 클록에 맞으므로 허용 오차 0), TSS 3~5 비트, FSS, BSS(HIGH, LOW) 14 번, FES(LOW, HIGH), FES 뒤 edge 없음, 헤더 필드, 헤더 CRC(호스트가 준 값이 선에 그대로 실렸는지와 규격 값), payload, 프레임 CRC 를 봅니다.
- expect: `flexray:channel_type=A:bitrate=2500000`, 주석 id, length, header-crc, cycle, data-byte, frame-crc. 뒤집기: payload 첫 바이트 MSB 비트 가운데 200 ns(데이터와 프레임 CRC 가 달라짐).
- 속도: 느리게(규격 10 Mbit/s). 2.5 Mbit/s 는 비트 10 tick 입니다. 바이트 끝에서 한 비트 사이 명령이 5 개라 5 Mbit/s(5 tick)는 한 tick 이 모자라고, 10 Mbit/s(2.5 tick)는 hart 의 tick 단위로 맞지 않아 Protocol Block 이 필요합니다(해 보지 않음).

## 디코더가 보지 않는 것
- 비트 시간(디코더는 비트 폭을 옵션으로 정하고 하강 edge 로만 맞춤), TSS 길이 범위, FES 의 값(위치만 보고 주석), payload preamble 과 null frame 의 관계, 헤더 CRC 를 누가 계산했는지, 동적 구간·CAS·심볼 창, 채널 B, 버스 드라이버 쪽(TxEN, 차동 신호), 수신·시동·클록 동기 전체. 이 행은 송신 프레임 한 개만입니다.

## 처음 실패와 까닭
1. 송신 루프에서 핀 쓰기가 twait 뒤 1, 2, 4 번째 명령에 섞여 edge 가 격자에서 벗어났습니다(시험의 "edge off the bit grid" 가 잡음). 모든 핀 쓰기를 twait 바로 뒤로 옮기고 다음 바이트 준비를 앞 바이트의 마지막 비트 동안 하게 고쳤습니다.
2. 길이 필드를 한 번 더 왼쪽으로 밀어 길이 6 으로 나갔습니다(시험이 (348, 6, 37) 로 잡음). `shl` 하나를 지웠습니다.
3. 처음 판은 직접 주소 0xA0 을 썼다가 peasm 이 거부했습니다(`ld rd, addr` 는 0..127). 프레임을 data memory 8 번부터로 옮겼습니다.
4. 첫 통과 판은 헤더 CRC 를 칩의 CRC 장치로 계산했습니다(0x385<<5, 0x01A<<5 로 왼쪽 정렬; 값 0x4F7 이 규격 모델·디코더와 같았음). 규격 4.2.8 을 읽은 뒤 송신 제어기는 헤더 CRC 를 계산하지 않는다는 규정에 맞추어, 호스트가 오프라인으로 계산해 주는 값을 쓰게 바꾸고(심은 오류도 헤더 CRC 초기값에서 프레임 CRC 초기값으로 옮김), TSS 범위 확인을 3~15 에서 2.5 Mbit/s 의 3~5 로 좁혀 다시 돌렸습니다.

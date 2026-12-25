2026. 12. 14. (월) 00:35:33 KST (date 실제값; UTC 2026-12-13T15:35:33Z)

# 사전 등록: 블라인드 3 차 과제 5, sbw (TI Spy-Bi-Wire master 펌웨어)

- 시작 시각(UTC): 2026-12-13T15:32:49Z (세션 첫 `date -u`)
- 원문: SLAU320AJ (docs/sources.tsv 의 sbw 행), 2.2.3 Spy-Bi-Wire, 2.3.1.1 진입·종료.
- 읽은 문서: docs/architecture.md(명령어·타이밍·Host SPI), docs/isa3.md, tools/peasm.py 머리말,
  test/README.md, test/Makefile, test/test.py 의 Bench, test/tb.v, test/test_su_chip.py 의 WS2812·UART 부분,
  test/sbw_model.py, test/test_sbw.py, heldout/judge_rules_blind3.md.
- docs/pblock.md: 사전 등록 목록의 docs/su.md 가 동결 전에 docs/pblock.md 로 이름이 바뀌었다(이 브랜치에 docs/su.md 없음).
  이 과제에는 Protocol Block 을 쓰지 않을 계획이라 절 제목만 훑었다.
- 문서에서 본 행(SBW 관련): 없음. docs/ 에 sbw 페이지가 없고 architecture.md 에 SBW 언급 없음.
- 외부 판정: none (judge_rules_blind3.md, "no decoder" 행).

## 안

- 안 A (채택 예정): hart 0 하나가 `low`/`high`/`rel`/`shout.lsb`/`shin` 으로 두 핀을 소프트웨어로 흔든다.
  slot 세 개(TMS, TDI, TDO)를 한 서브루틴 `trip` 으로 만들고, IR/DR16/DR20 은 24 bit 왼쪽 정렬
  시프트 체인(shl/rlc)과 비트 카운터로 같은 루프를 쓴다. 진입·종료의 100 us 이상 low 는 `tset 3000; twait`(120 us).
  명령 사이 대기 중에는 SBWTCK 를 high 로 둬서 7 us low 규칙과 무관하게 한다.
  TMS slot 의 low 구간에서 SBWTDIO 를 항상 high 로 올린다(TMSLDH 를 모든 경우에 만족).
- 안 B (대안): Protocol Block 의 clocked mode 로 SBWTCK·SBWTDIO 를 내보내는 방식. 양방향 slot 전환(TDO slot 에서
  master 가 놓는 것)을 PB 로 표현하기 어렵다고 보고 쓰지 않는다. 안 A 가 막힐 때만 검토.

## 기능별 예상

| 기능 | 예상 | 확률 |
|---|---|---|
| ENTRY: 100 us 초과 low, SBWTDIO high 로 첫 clock, TAP reset(TMS 1 x6, 0), RTI, TCLK=1 | 될 것 | 90 % |
| TMS/TDI slot: 하강 에지 1 clock 이상 전에 안정 | 될 것 | 95 % |
| TDO slot: master 가 low 구간에 안 몰고, 동기화기 2 FF 뒤에 shin 으로 읽음 | 될 것 | 85 % (읽는 시점을 1 회 조정할 수 있음) |
| TMSLDH (TCLK=1 RTI TMS slot 끝 rising 에서 SBWTDIO high) | 될 것 | 90 % |
| IR_SHIFT 8 bit LSB first, ID 0x91 회신 | 될 것 | 85 % |
| DR_SHIFT16 / DR_SHIFT20 (TDO 15..0 다음 19..16 재배열) | 될 것 | 80 % (비트 순서 실수 1 회 예상) |
| SetTCLK/ClrTCLK, shift 중 TCLK 불변 | 될 것 | 90 % |
| 7 us low 규칙(40 shift 세션) | 될 것 | 95 % (low 구간 수백 ns) |
| EXIT 후 재진입 | 될 것 | 90 % |
| 알 수 없는 명령 E0 | 될 것 | 98 % |
| 전체 5 시험 통과 | 될 것 | 75 % |

일부만 될 것/안 될 것: 없음으로 예상. 칩이 못 할 것으로 예상하는 기능 없음.

## 타이밍 한계 예상

- 한 slot triplet 약 20 tick(0.8 us), SBWTCK low 구간 최장은 TDO slot 약 6 tick(240 ns): 7 us 의 1/30.
- TDO 표본: target 이 하강 후 2 clock(40 ns)에 몰고, 칩 입력 동기화 2 FF + 출력 레지스터 지연을 더해
  하강 명령 뒤 4~5 tick 에서 shin. 하한은 대략 3 tick 으로 예상.
- 비트율은 약 1.2 Mbit/s(triplet 당). 원문 SBW 최대 클록(약 20 MHz 급)보다 느리지만 시험·원문 규칙 안.

## 설정 레지스터

없음(Protocol Block·tick generator·delay line 안 씀). 타이머 `tset`/`twait` 만. 데이터 메모리 0x00~0x03 에 폭과 결과 바이트.

## 펌웨어 word 수 예상

130~180 word.

<!-- sigrok 행 lpc: 칩이 LPC 호스트인 행. 칩과 규격 모델은 맞으나 sigrok lpc 디코더(0.5.3)가 규격의 START 위치를 한 클록 늦게 읽어 판정이 다름 -->
# lpc (묶음 D, 52 번) — 디코더 결함으로 판정 다름(DIFFERS)

- 칩의 역할: LPC 호스트. hart 0 이 LCLK 를 내며 메모리 쓰기 한 번(주소 0xFED40A3C, 데이터 0xC5)과 I/O 읽기 한 번(주소 0x0F2E)을 하고, 읽은 바이트를 data memory 7 번에 둡니다. 주변장치는 시험(cocotb)이 맡아 LAD 를 몰고(쓰기에 short wait 한 번, 읽기에 long wait 두 번, 데이터 0x96) 호스트 필드를 규격대로 해석합니다. P0 LFRAME#, P1 LCLK, P2..P5 LAD[0]..LAD[3](아무도 몰지 않으면 끌어올림).
- 펌웨어: `fw/lpc.pe`, 113 단어. 심은 오류: `fw/lpc_bug.pe`(쓰기 데이터를 높은 니블 먼저, 113 단어).

## 출처
- Intel Low Pin Count Interface Specification Revision 1.1(문서 251289-001, 2002-08, intel.com 웹 문서를 읽음): 4.2.1.1 START("The START field is valid on the last clock that LFRAME# is asserted"), 4.2.1.2 CYCTYPE+DIR(00/0 I/O Read, 01/1 Memory Write, bit 0 은 0), 4.2.1.4 TAR(첫 클록 1111 을 몰고 둘째 클록에 놓음), 4.2.1.5 ADDR(I/O 4 클록, 메모리 8 클록, 높은 니블 먼저), 4.2.1.7 DATA(낮은 니블 먼저), 4.2.1.8 SYNC(0000 ready, 0101 short wait, 0110 long wait), 4.2.1.12 Start of Cycle(LFRAME# 이 여러 클록이면 마지막 START 값).
- 시험의 주변장치 모델은 이 절들로 썼습니다.

## 판정
| 확인 | 결과 |
|---|---|
| `run_row.sh lpc` | PASS (48 s; 규격 모델이 두 사이클을 읽고 응답, 호스트가 0x96 을 저장) |
| `judge_row.py lpc` | **DIFFERS** (decoded 2 of 8; 뒤집은 기록은 다름) |
| `FW=lpc_bug.pe run_row.sh lpc` | FAIL (모델이 읽은 쓰기 데이터 0x5c, 기대 0xc5) |
| late flag | 0 |

## 왜 다른가 (디코더 결함, 칩이 아님)
- `/usr/share/libsigrokdecode/decoders/lpc/pd.py`(0.5.3)의 상태기는 LFRAME# low 인 rising LCLK 에서 IDLE → GET START 로만 넘어가고 그 클록의 LAD 를 쓰지 않습니다. 그다음 LFRAME# 이 high 인 첫 클록의 LAD 를 START 로 읽고(`handle_get_start`), 그 다음 클록을 CYCTYPE 로 읽습니다. 규격은 START 가 LFRAME# 이 low 인 마지막 클록이고 LFRAME# 이 올라간 첫 클록이 CYCTYPE+DIR 입니다. 그래서 디코더는 늘 한 클록 늦게 읽습니다.
- 이 행의 기록에서 디코더 출력: `Reserved`(CYCTYPE 0110 을 START 로 읽음), `Invalid cycle type (1111)` / `Cycle type: Reserved / unknown`(주소 첫 니블 F 를 CYCTYPE 로 읽음), 그리고 `ValueError: negative shift count` 로 디코더가 멈춤(`handle_get_addr`, 주소 니블 수 0 에서 음수 shift).
- 칩 기록 없이 손으로 만든 규격 꼴 파형(START 한 클록, 메모리 읽기, 출력은 LCLK low 동안 바뀜)으로도 같은 출력과 같은 예외가 납니다(/dev/shm 에서 확인). 출력이 rising edge 직후(LCLK high 동안)에 바뀌는 실제 PCI 시간 꼴로 넣으면, 디코더가 `oldlclk` 를 rising 에서 갱신하지 않아 high 동안의 모든 핀 변화를 또 하나의 rising 으로 처리하므로 필드가 두 번씩 읽혀 다른 방식으로 틀립니다.
- 그 밖에 디코더는 필드 순서를 읽기 사이클(ADDR → TAR → SYNC → DATA)로만 갖고 있어 쓰기 사이클(ADDR → DATA → TAR → SYNC)은 START 가 맞아도 틀리게 읽습니다(소스 주석 "Only memory read/write is currently supported/tested").
- 디코더에 맞추려면 호스트가 LFRAME# 을 올린 뒤 CYCTYPE 앞에 START 를 한 클록 더 내야 하는데, 이는 규격에 어긋나고 시험 모델이 거부합니다. 판정 뒤 규칙을 바꾸지 않는다는 계획 3 절에 따라 그렇게 하지 않았습니다.

## 디코더가 보지 않는 것 (참고)
- 시간 조건 전부, TAR 의 1111 은 경고만, SYNC 가 여러 클록이면 첫 클록만 보고 바로 DATA 로 넘어감(wait state 를 데이터로 읽음).

## 속도
- 느리게: LCLK 781 kHz(반주기 16 tick). 규격은 33 MHz PCI 클록입니다. 호스트 출력은 LCLK 하강에서 바꾸어 rising 에 대한 set-up/hold 를 크게 남기지만, PCI 의 Tval(rising 뒤 11 ns 안)은 느린 클록에서 뜻이 없어 따르지 않았습니다(시험은 rising 앞뒤 20 ns 안 변화 없음만 확인).

## 처음 실패와 까닭
- 칩·시험은 처음 판에서 통과했습니다. 판정이 다른 것은 위 디코더 결함 때문이며, 펌웨어를 짜기 전에 손으로 만든 규격 꼴 파형으로 예측했던 결과입니다.

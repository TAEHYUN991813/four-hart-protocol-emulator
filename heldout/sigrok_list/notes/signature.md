<!-- sigrok 행 signature: 칩 안에 서명 분석기(hart 0 자극, hart 1 분석)를 만든 행의 출처·판정·한계 -->
# signature (묶음 A, 36 번)

- 칩의 역할: 계측기. hart 0 이 START(P0), STOP(P1), CLOCK(P2, 하강에서 표본), DATA(P3) 를 내고, hart 1 이 같은 핀을 `rdp` 로 읽어 문(gate)과 16단 레지스터를 돌려 문이 닫힐 때 서명 16 비트(bit 15 = 단 1, bit 0 = 단 16)를 호스트로 보냅니다. 칩이 핀을 구동하므로 조건 1(선로에서 장치·호스트 역할)을 채웁니다.
- 펌웨어: `fw/signature.pe`, 76 단어(peasm, hart 1 은 35 번 단어부터). 심은 오류: `fw/signature_bug.pe`(분석 hart 의 되먹임에서 단 12 가 빠짐, 0x81). 이 오류는 핀 파형을 바꾸지 않으므로 sigrok 은 못 보고 시험만 잡습니다.
- 시험: `heldout/sigrok_list/test/test_signature.py`. 프레임 6 개(0x00×3, 0xFF×2, 0x5A, "HP5004A", 난수 20 바이트, 0x80).

## 출처
- Hewlett-Packard 의 서명 분석: HP Journal 1977-05 "Signature Analysis: A New Digital Field Service Method" 와 HP 5004A. 16단 레지스터, 단 1 = DATA xor 단 7, 9, 12, 16 (x^16 + x^12 + x^9 + x^7 + 1), START/STOP 을 고른 CLOCK 에지에서 표본하여 문을 엶/닫음, 글자 0123456789ACFHPU. 원문은 이번에 열지 못했고 기억에 기댄 서술입니다.
- 서명 16 비트를 네 글자로 묶는 방법(어느 단이 첫 글자인지)은 손에 있는 문서로 확인하지 못했습니다. 시험은 "단 16..13 이 첫 글자, 단 16 이 최상위" 로 정했고, 이것은 디코더와 같습니다. 칩이 내는 것은 글자가 아니라 16 비트이고, 시험의 주 판정은 16 비트 비교입니다.

## 판정
| 확인 | 결과 |
|---|---|
| `run_row.sh signature` | PASS (709 s; 다른 하위 에이전트와 CPU 를 나눔) |
| `judge_row.py signature` | AGREES (decoded 6 of 6, 뒤집은 기록은 다름) |
| `FW=signature_bug.pe run_row.sh signature` | FAIL (`chip 0000 3E7F 5A00 D4B2 086E 8100 model 0000 CE7F 5A00 CEFC 49F8 8100`: 탭이 영향을 주는 프레임만 다름) |
| late flag | 0 (두 hart) |

- 시험 모델: 서명을 두 번 셈합니다. (1) 호스트가 준 비트 열로, (2) 기록된 핀에서 CLOCK 하강마다 START/STOP/DATA 를 읽어 HP 의 문 규칙으로. 둘이 같아야 하고, 칩이 보낸 16 비트가 그것과 같아야 합니다. START/STOP/DATA 가 CLOCK 하강 앞뒤 2 클록 안에서 바뀌지 않는지도 봅니다.
- 결과 서명: 0000 UP73 005A 3U73 1U92 0081 (칩 = 모델 = sigrok).
- expect: `signature=sig` 주석 6 개. 뒤집기: 첫 프레임(모두 0, 서명 0000)의 셋째 비트 DATA.
- 속도: 규격(서명 분석은 클록 속도를 정하지 않음). CLOCK 주기 40 tick(1.6 us, 625 kHz); 호스트 바이트가 늦으면 CLOCK low 만 길어짐. 분석 hart 의 한 비트 처리가 약 26 tick 이라 이보다 빠르게는 못 갑니다(HP 5004A 상한 10 MHz 보다 훨씬 느림).

## 디코더가 보지 않는 것
- 신호의 시간(set-up/hold), 문이 열린 동안 START 가 다시 오르는 경우의 오류 표시. 디코더는 표본한 값만 셉니다. 칩 쪽 오류(되먹임 탭)는 핀을 바꾸지 않으므로 sigrok 판정과 무관하고, 시험이 칩 서명과 모델을 견주어 잡습니다.

## 처음 실패와 까닭
- 첫 실행 FAIL: 시험이 "STOP moves at the CLOCK edge 19014" 로 멈춤. 펌웨어 시작의 `low STOP` 과 `low CLK` 가 1 tick(2 클록) 차이라, 프레임 전의 첫 CLOCK 하강(풀업 1 에서 내림)이 STOP 변화와 붙어 있었습니다. 시작 순서를 START, STOP, DATA 를 내린 뒤 nop 두 개, 그 다음 CLOCK 으로 고쳤습니다(오류 사본에도 같은 수정).

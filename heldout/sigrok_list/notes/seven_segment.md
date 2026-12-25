<!-- sigrok 행 seven_segment: 칩이 공통 음극 7-세그먼트 표시기 하나를 직접 구동하는 행의 출처·판정·한계 -->
# seven_segment (묶음 A, 34 번)

- 칩의 역할: 표시 구동기. hart 0 이 호스트 바이트(16진 숫자, bit 4 빈칸, bit 7 소수점)를 글꼴 표로 세그먼트 a~g, dp 값으로 바꿔 P0~P7 에 `wrp` 한 번으로 냅니다(여덟 핀이 같은 클록에 바뀜). 글자마다 최소 HOLD(시험 1000 tick = 40 us) 유지.
- 펌웨어: `fw/seven_segment.pe`, 77 단어(peasm). 심은 오류: `fw/seven_segment_bug.pe`(7 의 글꼴에 세그먼트 f 가 더 켜짐, 0x27).
- 시험: `heldout/sigrok_list/test/test_seven_segment.py`.

## 출처
- 세그먼트 이름과 배치(a 위, b 오른쪽 위, c 오른쪽 아래, d 아래, e 왼쪽 아래, f 왼쪽 위, g 가운데)와 공통 음극(양극 high = 켜짐): 7-세그먼트 LED 데이터시트의 일반 배치.
- 글꼴: 0-9 와 E 는 Maxim MAX7219 데이터시트(19-4452 Rev 6) Table 5 Code B 글꼴, A b C d F 는 흔히 쓰는 16진 글꼴(b, d 소문자). 16진 글자 모양은 표준 문서를 이 자리에서 대조하지 못했습니다. 디코더 표와 같은 모양입니다.
- 원문 PDF 를 이번에 다시 열지는 않았고, MAX7219 Code B 표는 저장소 `docs/display.md` 가 이미 인용한 같은 판입니다.

## 판정
| 확인 | 결과 |
|---|---|
| `run_row.sh seven_segment` | PASS (70 s) |
| `judge_row.py seven_segment` | AGREES (decoded 21 of 21, 뒤집은 기록은 다름) |
| `FW=seven_segment_bug.pe run_row.sh seven_segment` | FAIL (`pattern 27 is not a character of the font`) |
| late flag | 0 (`@no_late_at_end` 와 시험 안의 `late()`) |

- 시험 모델이 보는 것: 여덟 핀의 모든 변화가 한 클록에 모이는지(이웃한 변화가 2 클록 넘게 떨어짐), 글자마다 HOLD 이상인지, 핀 무늬를 글꼴로 읽은 글자 열이 호스트 바이트 열과 같은지(같은 글자가 이어지면 한 구간).
- expect: 시작 뒤 빈칸 ' ' 부터 마지막 글자 바로 앞까지 21 개(디코더는 끝이 없는 마지막 구간을 내지 않음). `t_from_ns` 로 적재 전의 풀업 구간(모든 핀 1 = '8.')을 뺍니다.
- 뒤집기: '3.' 구간 가운데에서 세그먼트 b(p1)를 1 us 뒤집음(글꼴에 없는 무늬가 끼어 '3.' 이 둘로 갈림).
- 속도: 규격(정적 표시라 속도 규격이 없음).

## 디코더가 보지 않는 것
- 세그먼트들이 같은 순간에 바뀌는지(따로 바뀌면 중간 무늬가 글자로 찍히거나 사라짐)와 글자마다 보이는 시간. 글꼴에 없는 무늬는 아무것도 내지 않고 넘어갑니다(오류 표시 없음). 자리(digit) 선택선이 없어 여러 자리 다중화 표시는 판정하지 못합니다.

## 처음 실패와 까닭
- 없음(첫 실행에서 세 확인 모두 기대대로).

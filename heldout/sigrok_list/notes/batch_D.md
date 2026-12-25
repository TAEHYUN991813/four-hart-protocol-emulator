<!-- 묶음 D(tdm_audio, aud, maple_bus, flexray, lpc, ac97) 의 행별 결과 요약과 공용 도구·디코더에서 찾은 문제 -->
# 묶음 D: 결과와 찾은 문제

## 행별 결과 (하위 에이전트 스스로 확인; 마지막 판정은 sub3 의 judge_all.py)
| 행 | 칩 역할 | 단어 | 속도 | run_row | judge_row | 심은 오류 | late | 출처 |
|---|---|---|---|---|---|---|---|---|
| tdm_audio | TDM 송신(코덱 DIN 쪽) | 41 | 느리게(BCK 1.5625 MHz, 규격 12.288 MHz) | PASS | AGREES | FAIL(잡힘) | 0 | TI PCM3168A SBAS452A Fig. 52, 8.10 |
| aud | AUD 분기 추적 출력 | 90 | 느리게(AUDCK 893 kHz, 규격 φ/2) | PASS | AGREES | FAIL(잡힘) | 0 | Renesas SH7055S 하드웨어 매뉴얼 19.3, 표 26.17 |
| maple_bus | Maple 호스트 송신 | 64 | 느리게(1.19 Mbit/s, 규격 2 Mbit/s) | PASS | AGREES | FAIL(잡힘) | 0 | M. Comstedt maplewire.html, maplebus.html(공식 규격 없음) |
| flexray | 노드 송신(TxD) | 79 | 느리게(2.5 Mbit/s, 규격 10 Mbit/s) | PASS | AGREES | FAIL(잡힘) | 0 | FlexRay Protocol Spec 2.1 Rev A 3.2.1.1, 4.2.8, 4.5 |
| lpc | 호스트(주변장치는 시험) | 113 | 느리게(LCLK 781 kHz, 규격 33 MHz) | PASS | **DIFFERS(디코더 결함)** | FAIL(잡힘) | 0 | Intel LPC 1.1 (251289-001) 4.2.1 |
| ac97 | 컨트롤러 SDATA_OUT(BIT_CLK 는 시험이 코덱처럼 줌) | 60 | 느리게(BIT_CLK 1 MHz, 규격 12.288 MHz) | PASS | AGREES | FAIL(잡힘) | 0 | National LM4550 데이터시트(AC'97 2.1 코덱) |

- 예측(계획 5 절)과 비교: lpc 는 "된다" 로 보았으나 디코더가 규격 파형을 잘못 읽어 판정이 다릅니다. ac97 은 "안 될 것" 으로 보았으나 느린 BIT_CLK 에서는 됩니다(규격 속도는 안 됨). maple_bus, flexray 는 "아마" 였고 둘 다 느리게 됩니다.

## 디코더에서 찾은 문제
1. **lpc (0.5.3) 는 규격의 START 를 한 클록 늦게 읽습니다.** LFRAME# low 인 클록을 IDLE → GET START 로만 쓰고, LFRAME# 이 올라간 첫 클록(규격의 CYCTYPE+DIR)을 START 로 읽습니다. 규격 4.2.1.1 은 "The START field is valid on the last clock that LFRAME# is asserted" 입니다. 그 결과 CYCTYPE 이 START('Reserved'), 첫 주소 니블이 CYCTYPE 이 되고 `handle_get_addr` 에서 `ValueError: negative shift count` 로 멈춥니다. 손으로 만든 규격 꼴 파형으로도 같습니다. 또 rising LCLK 에서 `oldlclk` 를 갱신하지 않아 LCLK high 동안의 핀 변화를 또 하나의 rising 으로 처리하고, 필드 순서가 읽기 사이클 하나뿐입니다. 자세히는 notes/lpc.md.
2. **tdm_audio 의 `channels` 옵션은 읽히지 않습니다**(`start()` 가 `bps`, `edge` 만 읽음). 늘 8 채널로 세어 8 번째 슬롯이 주석 줄 0 에 놓입니다. 글자는 맞으므로 판정에는 영향이 없습니다.
3. maple_bus 는 낱말 안 바이트 순서를 보지 않고 첫 네 바이트에 이름만 붙입니다. 데이터 낱말을 잘못된 바이트 순서로 보내도 AGREES 가 나왔고(처음 판), 시험이 원문 규칙으로 잡도록 고쳤습니다.

## 공용 도구
- `run_row.sh`, `judge_row.py` 에서 막힌 곳은 없었습니다. 01:25 고친 판(정수 timescale) 이후 flexray(표본율로 비트를 자르는 디코더)도 바로 맞았습니다.
- 참고: load/store 의 data memory 는 0x00..0x1F 와 0xA0..0xFF 뿐이라(docs/architecture.md), 호스트가 `load(..., data=)` 로 0x20..0x9F 에 쓴 바이트는 버려집니다. tdm_audio 첫 판이 여기에 걸렸습니다(묶음 공통 함정).
- ac97 시험에는 속도 확인용 환경 변수 `AC97_HALF_NS`(기본 500 ns)가 있습니다. judge_all 은 기본값으로 돌므로 결과가 바뀌지 않습니다.

<!-- sigrok 행 tdm_audio: 칩이 TDM 오디오 송신기(PCM3168A 의 24 비트 I2S 모드 TDM 형식)인 행의 출처·판정·한계 -->
# tdm_audio (묶음 D, 48 번)

- 칩의 역할: TDM 직렬 오디오 송신기(코덱 DAC 입력 쪽으로 데이터를 내는 컨트롤러). hart 0 이 BCK, 프레임 동기(LRCK), DIN 을 냅니다. P0 BCK(쉼 low), P1 LRCK, P2 DIN.
- 펌웨어: `fw/tdm_audio.pe`, 41 단어(peasm). 심은 오류: `fw/tdm_audio_bug.pe`(데이터 바이트를 LSB 먼저, 41 단어).
- 시험: `heldout/sigrok_list/test/test_tdm_audio.py`. 2 프레임 x 8 슬롯 x 32 BCK, 슬롯마다 24 비트 낱말(0x000000, 0xFFFFFF, 0x800001 등 섞음). 데이터는 시작 전에 호스트가 data memory 0xA0..0xCF 에 씁니다.

## 출처
- TI PCM3168A 데이터시트 SBAS452A(ti.com 웹 문서를 읽음). Figure 52 "24-Bit TDM Format": 프레임 1/fS = 256 BCK(single rate), 슬롯 8 개 x 32 BCK, 슬롯 앞쪽 24 비트에 MSB 먼저, I2S 모드는 LRCK 상승 뒤 한 BCK 늦게 Ch 1 의 MSB. 8.10 표(slave mode): BCKDA 주기 40 ns 이상, high/low 15 ns 이상, LRCK high 폭은 TDM 에서 tBCY 이상 1/fS - tBCY 이하, LRCK·DIN 의 rising BCK 에 대한 set-up/hold 각 10 ns.
- 시험 모델은 이 그림과 표로 썼습니다(rising BCK 에서 표본, LRCK 가 처음 high 로 보인 BCK 다음 BCK 가 Ch 1 의 MSB, 32 BCK 슬롯의 위 24 비트). 슬롯 뒤 8 비트는 코덱이 보지 않지만 이 송신기는 0 을 내고 시험이 그것을 요구합니다. BCK 주기가 일정한지는 시험이 스스로 더한 확인입니다.

## 판정
| 확인 | 결과 |
|---|---|
| `run_row.sh tdm_audio` | PASS (46 s, 모의 1.0 ms) |
| `judge_row.py tdm_audio` | AGREES (decoded 16 of 16, 뒤집은 기록은 다름) |
| `FW=tdm_audio_bug.pe run_row.sh tdm_audio` | FAIL (모델이 읽은 첫 낱말 0x482c6a, 기대 0x123456) |
| late flag | 0 |

- expect: 디코더 옵션 `bps=32`, `edge=rising`. 디코더 글자 꼴 `Channel n: %08x` 로 낱말 << 8 (슬롯 32 비트 전부). 디코더의 `channels` 옵션은 `start()` 에서 읽히지 않아 늘 8 이고, 8 번째 슬롯은 주석 줄 0 에 놓이지만 글자는 "Channel 8" 입니다(판정은 글자만 봄).
- 뒤집기: 1 프레임 슬롯 1 의 MSB 가 표본되는 rising BCK 앞뒤 100 ns 의 DIN.
- 속도: 느리게. BCK 1.5625 MHz(반주기 8 tick = 320 ns), 프레임 6.1 kHz. 규격 예는 48 kHz x 256 = 12.288 MHz 입니다. 한 비트 안의 명령 수(슬롯 끝에서 5 개)로 보아 반주기 6 tick(약 2.1 MHz)까지는 줄일 수 있으나 12.288 MHz 는 hart 한 비트 = 최소 2 tick(80 ns) 이라 안 됩니다(Protocol Block 의 I2S 펌웨어처럼 하면 더 빠를 수 있으나 해 보지 않음).

## 디코더가 보지 않는 것
- 시간 조건 전부(set-up/hold, BCK 폭, LRCK 폭), 슬롯 수(늘 8 로 셈), 슬롯 뒤 패딩 비트의 값. LRCK 상승을 표본 edge 에서만 보므로 LRCK 폭이 한 BCK 보다 짧아도 모릅니다. 시험은 LRCK high 640 ns(한 BCK) 이상을 확인합니다.

## 처음 실패와 까닭
1. 첫 판(4 슬롯 x 16 비트, 데이터시트 없이 디코더 꼴로 만든 것)이 late flag 1 로 실패: 첫 슬롯 앞에 `ldi` 두 개가 더 들어가 twait 사이 명령이 8 개가 되었습니다(`tools/petime.py` 가 line 29 를 LATE 로 지목). `ldi` 를 `tset` 앞으로 옮겨 고쳤습니다.
2. 데이터시트(PCM3168A)를 읽은 뒤 그 TDM 형식(8 x 32 BCK, 24 비트)으로 바꾸었습니다. 이때 LRCK 를 프레임 사이에서 15 tick 만 high 로 두어 tLRW >= tBCY 를 어겼으므로 LRCK 상승을 twait 뒤 세 번째 명령으로 맞추어 640 ns 로 고쳤습니다(시험이 잡도록 확인을 넣은 뒤).
3. 48 바이트를 data memory 0x00..0x2F 에 두었다가 두 번째 프레임 뒤쪽이 0 으로 나왔습니다: load/store 의 data memory 는 0x00..0x1F 와 0xA0..0xFF 뿐이고(docs/architecture.md, Load/store address space), 0x20..0x9F 의 DATA_W 는 버려집니다. 0xA0 부터로 옮겼습니다.

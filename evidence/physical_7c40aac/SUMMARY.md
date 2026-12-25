# SRAM 매크로 핀 경로 STA (2026-11-11, mem512 + slew 수리 설정의 final netlist/spef/sdc, OpenSTA in librelane 3.1.0.dev3)

| 코너 | SRAM 입력 setup 최소 여유 | SRAM 입력 hold 최소 여유 | SRAM 출력 setup 최소 여유 | SRAM 출력 hold 최소 여유 | SRAM 입력 최대 slew (한계) | 설계 전체 WNS / WHS |
|---|---|---|---|---|---|---|
| slow 1.08 V 125 C | 7.367 ns (A_ADDR[4]) | 0.890 ns (A_DIN[14]) | 9.659 ns | 5.38 ns | 0.408 ns (0.595) | 2.939 / 0.602 |
| typ 1.20 V 25 C | 11.877 ns | 0.492 ns | 13.656 ns | 3.08 ns | 0.263 ns (0.476) | 3.951 / 0.284 |
| fast 1.32 V -40 C (매크로 lib -55 C) | 14.555 ns | 0.249 ns (A_DIN[14]) | 15.938 ns | 1.77 ns | 0.172 ns (0.380) | 4.539 / 0.094 |

- 설계 전체 WNS/WHS 가 흐름의 보고와 같아(slow 2.939, fast 0.094) 같은 조건으로 다시 계산했음을 확인했습니다.
- SRAM 경로는 주기를 결정하지 않습니다. 최악 setup 경로(2.939 ns)는 SRAM 밖에 있습니다.
- fast 코너 매크로 lib 는 -55 C 판만 있어 stdcell -40 C 와 섞어 썼습니다.
- 스크립트: sram_paths.tcl, 로그: slow.log typ.log fast.log

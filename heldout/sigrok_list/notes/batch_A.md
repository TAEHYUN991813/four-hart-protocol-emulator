<!-- 묶음 A(stepper_motor, seven_segment, tlc5620, signature, st7735) 작업 중 공용 도구에서 찾은 문제와 피해 간 방법 -->
# 묶음 A: 공용 도구에서 찾은 문제

## judge_row.py 가 쓰는 VCD 의 timescale 을 sigrok-cli 가 읽지 못합니다

- 증상: stepper_motor 디코더가 속도(`... steps/s`) 주석을 하나도 내지 않았습니다(첫 판정 DIFFERS, 23 of 46).
- 원인: `judge_row.py` 의 `vcd()` 가 `scale = float(e.get("samplerate_scale", 1))` 로 실수를 만들어 `unit_ns=unit * scale` 로 넘기므로, VCD 머리가 `$timescale 10.0 ns $end` 가 됩니다. sigrok-cli 0.7.2 는 `sr: input/vcd: Parsing timescale failed.` 를 내고 표본율을 모른 채 디코딩합니다(같은 기록을 `$timescale 10 ns` 로 쓴 VCD 에서는 속도 주석이 나옴, /dev/shm 에서 직접 확인).
- 영향: 표본율을 쓰는 디코더(stepper_motor 의 속도, 그리고 시간으로 비트를 가르는 디코더 전부)가 이 판정기에서는 다르게 동작합니다. 시간축을 줄이는 행(`samplerate_scale`)도 같은 길을 지나므로 확인이 필요합니다.
- 고치는 법(제안, 고치지 않았음): `scale` 이 정수이면 `int` 로 넘기거나 `write_vcd` 에서 `f"{unit_ns:g}"` 로 씁니다.
- 묶음 A 의 피해 가기: stepper_motor 는 expect.json 의 `ann` 을 `stepper_motor=position` 으로 좁혀, 판정기가 고쳐지든 아니든 같은 결과가 나오게 했습니다. 속도는 cocotb 시험이 주기(정확히 P tick)로 판정하고, 디코더 꼴의 속도 글자는 sim.log 에만 남깁니다. 나머지 네 행의 디코더는 표본율을 쓰지 않습니다.

## st7735 디코더는 표에 없는 명령에서 멈춥니다

- `put_desc` 가 `META[cmd]` 를 바로 읽어 표에 없는 명령 바이트(예 0x2D)에서 KeyError 가 납니다. 그래서 뒤집기 대조군은 명령 바이트가 아니라 RAMWR 의 첫 화소 바이트의 한 비트를 뒤집습니다(명령 바이트를 뒤집으면 판정기가 "다름" 대신 예외로 끝날 수 있음).

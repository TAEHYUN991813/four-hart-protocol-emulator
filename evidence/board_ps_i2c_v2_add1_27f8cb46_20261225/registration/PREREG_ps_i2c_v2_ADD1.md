<!-- 도장된 PS I2C v2(PREREG_ps_i2c_v2.md)를 자료 생성기를 고친 판으로 다시 하는 추가 등록 ADD1: 첫 실행 결과와 결함을 그대로 남기고, 고친 생성기·자료 검사·C1 의 덮어쓰기 확인을 더함(sub2 12-25) -->
# 추가 등록 ADD1: PS I2C v2 를 고친 자료 생성기로 다시 하기

상태: 최종본입니다(도장 전). 작성 시각 2026-12-25 10:02:00 KST(`date`). 도장 전에는 보드 실행이 없습니다.
약칭: J = `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102`, P = `J/GATE/v3v4_20261222/board_ps_hosts_sub2`, 본 등록 = `P/PREREG_ps_i2c_v2.md`(도장됨, sha256 989fa029aae36609af3f95f632535dadbbec7ce53644aed04ec4de06afbb5b9a, `.ots` 있음), 첫 실행 = `J/40_BOARD_EVIDENCE_20261119/ps_i2c_v2_20261225_0947/`(아래 F, 저장소 커밋 c6c5cd58 "evidence: the PS I2C controller with its vendor driver reads and writes the chip's EEPROM").

## 0. 첫 실행의 결함과 그 때문에 보이지 못한 것

- **결함:** 칩 배열과 쓰기 자료를 만든 `fill(seed)` 가 `[random.Random(seed).randrange(256) for _ in range(256)]` 입니다(`P/board/ps_i2c_board.py` 45-46 행, 도장된 파일, 고치지 않음). byte 마다 같은 seed 로 새 발생기를 만들므로 **256 byte 가 모두 같은 값**입니다. 첫 실행의 자료는 100 kHz 의 채움 0x44 와 쓰기 0x1e, 400 kHz 의 채움 0x1c 와 쓰기 0xd7, C1 의 칩 배열 0x79 와 16 byte 블록 0x39 였습니다(같은 식을 이 PC 에서 다시 계산한 값; 서로 다른 값 1 개).
- **첫 실행 결과(그대로 공개):** `I2C_JUDGE PASS`(F/judge.txt, F/RESULT_lines.txt 22 행). 두 속도 모두 0x50 ~ 0x57 응답, 첫 읽기 = 채움, 다시 읽기 = 쓴 값, 칩 배열 = 쓴 값(6-21 행), C2 는 SDA 를 붙잡은 동안 검출이 BM_TIMEOUT 으로 끝나고 읽기 실패(13 행), C1 은 8 byte 감김 예측과 같고 감김 없는 쓰기와 8 byte 다름(14 행), clk_summary 같음과 리셋 복원(23-24 행).
- **보이지 못한 것:** 자료가 한 값뿐이라 "읽은 256 byte = 쓴 256 byte" 는 **주소가 틀려도 참**입니다. 그래서 첫 실행은 주소가 섞이는 오류(주소 비트 고정·반전, page 경계 밀림, 엉뚱한 위치에 쓰기)를 가려내지 못했습니다. 보인 것은 장치가 응답하고 그 한 값이 버스로 오가며 칩 메모리에 들어갔다는 것, 쓰기 주기 NACK polling, C2 의 버스 붙잡기입니다. C1 은 블록이 한 값이라 "16 byte 중 어느 byte 가 어디에 남았는가"를 보이지 못했고, 0x18 ~ 0x1F 가 바뀌지 않았다는 것만 보였습니다.

## 1. 고친 것 (도장된 파일은 그대로, 새 이름 사본)

- `P/board/i2c_pattern.py`(새 파일): `fill(seed)` 는 `random.Random(seed)` 를 **한 번** 만들어 256 값을 뽑습니다. 옛 식은 `old_fill` 로 자체 시험에만 둡니다.
- **자료 검사** `pattern_problems`: 서로 다른 값이 100 개 이상이고, 주소 비트 8 개 각각에 대해 그 비트가 0 으로 고정·1 로 고정·반전된 주소로 읽은 그림, 그리고 한 page(8 byte) 밀려 읽은 그림이 모두 원래 그림과 달라야 합니다(25 가지).
  - 이 실행이 쓰는 seed 1, 1001, 2, 1002, 3 은 모두 통과합니다(서로 다른 값 164, 155, 157, 158, 157). C1 블록 `fill(2003)[:16]` 은 16 값이 모두 다르고 앞 8 byte 와 뒤 8 byte 가 모든 자리에서 다릅니다.
  - 옛 생성기의 자료는 모든 seed 에서 실패합니다(서로 다른 값 1).
- `P/board/ps_i2c_board_v2_add1.py`(`ps_i2c_board_v2.py` 의 사본): `up` 과 `down` 을 갖고(`ps_i2c_board.py up` 과 같은 순서에 `i2c_pattern.fill`), `test` 는 채움과 쓰기 자료를 `I2C_PATTERN` 줄(hex 512 자)로 기록에 남기며, `pg16` 은 `I2C_PG16_ROLL` 줄을 더합니다.
- `P/judge_i2c_v2_add1.py`: v2 기준 그대로에 더해, 기록의 `I2C_PATTERN` 이 `i2c_pattern.fill(seed)`·`fill(seed + 1000)` 과 같고 자료 검사를 통과해야 합니다. 자체 시험 `I2C_ADD1_SELFTEST PASS`(정상 PASS; 옛 생성기 자료, 다시 읽기 다름, 자료 줄 없음, C1 덮어쓰기 아님, C2 응답은 FAIL; 옛 생성기의 다섯 seed 자료가 모두 자료 검사에서 거절됨). 첫 실행의 기록에 이 판정기를 돌리면 자료 줄이 없어 FAIL 입니다(새 기준이 옛 실행을 통과시키지 않음).
- `P/run_ps_i2c_v2_add1.sh`: PRECHECK 에 `judge_i2c_v2_add1.py --pattern`(이 실행의 seed 전부)과 `i2c_pattern.py` 자체 시험(옛 생성기는 실패해야 함)을 더했습니다. 보드 명령은 모두 `timeout -k 10 120` 아래, PC 쪽은 `ZT=300` 으로 CAN ADD1 과 같이 잠금이 남지 않게 했습니다.

## 2. 순서와 기준 (v2 와 같음)

본 등록 4 절의 순서와 6 절의 기준을 그대로 씁니다: 100 kHz(seed 1, 쓰기 seed 1001) → C2(100 kHz, SDA 붙잡기) → C1(seed 3, 0x10 에 16 byte 한 메시지) → 400 kHz(seed 2, 쓰기 1002). 정리, 리셋 비트, 안전 조건(`P/ps_common.sh`)도 같고 클럭 쓰기는 없습니다.

- **더한 기준(두 속도):** 기록의 채움·쓰기 자료가 고친 생성기의 값이고 자료 검사를 통과함.
- **C1:** v2 기준(8 byte 감김 예측과 같고 감김 없는 16 byte 쓰기와 다름)에 더해 **"뒤 8 byte 가 앞 8 byte 를 덮어씀"**: 칩 배열 0x10 ~ 0x17 = 블록[8:16] 이고 블록[0:8] 과 다르며, 0x18 ~ 0x1F 는 바뀌지 않음.
- 마지막 줄 `I2C_ADD1_JUDGE PASS` 가 판정입니다. FAIL 은 그대로 공개하고 결과를 본 뒤 기준을 바꾸지 않습니다. 첫 실행의 결과와 결함은 지우지 않습니다.

## 3. 예측

- 본 등록 5 절과 0 절의 128 clock 시뮬레이션이 무작위 자료로 돌았습니다(`P/sim/test_ps_i2c_at24.py`, `random.Random(khz)` 한 번에서 32 byte; `P/sim/run_073259.log` 18-22 행, `P/sim/run_090130c19_i2c128.log` 19-24 행): 다시 읽은 값과 칩 메모리가 같았습니다. **예측:** 두 속도 모두 256/256 같음, 자료 검사 통과, C1 덮어쓰기 yes, C2 실패.
- 보드 없이 한 시험: 가짜 칩과 EEPROM 흉내 `ps_iic_bm`(page 안에서 하위 3 비트가 감기는 모형)으로 `up`, `test`, `pg16`, `hold`, `down` 을 돌려 READ1·READ2·CHIP 같음, `I2C_PG16_ROLL … yes`, C2 실패를 확인했습니다. 새 시뮬레이션은 돌리지 않았습니다(linux-mini 코어가 모두 사용 중).

## 4. 말할 수 있는 것과 없는 것

본 등록 7 절과 같습니다. 더해, 이 실행이 통과하면 "읽고 쓴 자료가 주소마다 다른 무작위 값이었고 주소 비트 고정·반전·page 밀림이 있었다면 드러났을 것" 이라고 말할 수 있습니다.

## 5. 파일과 해시

```
f8ca094a7ac55368afe2d49013596da77d6314d0c6db47b2a8a5479bdebdf7ce  run_ps_i2c_v2_add1.sh
c8c1b9fc2505bb77a0614d7d7d7d137035c4f98cd37aeb0eaf98953f847e55c0  ps_common.sh
0ca6a37c1877a84047bc94babc5def1f43d4e56b160e5147e39f6370f2eddf54  judge_i2c_v2_add1.py
486a15cbb28ea657c0e48fda7e3d9b4877a5ac6a3063d1fa416f44d5aa009ce7  board/i2c_pattern.py
7c14c7d6dff53ccad95fefd758ae8943a7f72a8c81d823811ac78c2723231069  board/ps_i2c_board_v2_add1.py
bc51aae41e4a3ea1f21fc3cc08008cdcd2967652037dc95d28cf526a512f0061  board/ps_i2c_board.py
8846e415b3399c3bb0739da7ae69c5562b3a2b7c054be91f83ed04a66af6ec85  board/ps_regs_i2c_can.py
1fffa19d108dd0893e2fc3526dd1fb7310528804d0839e3fc4ed0593a12fc070  board/images_i2c_can.json
d347a6e302127f03ea34f55e37df96003ea5ad2094708bbbb04e03197b98ca46  bm/build/ps_iic_bm
de0f2245bf796cd692e0d7c8796efbc1ce5bdc8b0a343dd68bb546e5ebf77655  bm/ps_iic_bm.c
1f109986a8d498d64177342a0393ad51707715e9a3e981e20266d04062555f5e  bm/ps_bm_io.c
8530d4790cb6a5625787d0d7bd263d68b7b338eedfac903db5414a0b5c4c725f  bm/ps_bm_io.h
e7fad285b5bddcfcca1ebe0aeb52ac4d5aae3e39adbbeafcc714faca2de6ea4e  bm/shim/xil_io.h
e26875a089292d34e7fc5a4265e6f800227744e7f120140d34ce4e6b336f8e42  bm/shim/xil_types.h
d4a9c71c2c4b3d5a5d376f5bc8096da93b0da9b6549abba378f677d082cf7238  bm/shim/xil_assert.h
43d50d11bd36ae58e62bc9e56701d9f1f5ae29297a6256d28fd3e35b5b167429  bm/shim/xstatus.h
c726b46faf0ce7bd4241186851787c53ff0782b3b284068ef9f9b8700cce5c40  bm/shim/xil_clocking.h
5febbfafbbed17fb331737ac2a4462417eaadec72599f6187486f19a6ea12a0d  bm/shim/sleep.h
7374a152f9f6ad3e9c0e2b3f5c50404db115fa846787918aa7a3b42e14d0eaec  bm/shim/xplatform_info.h
62d5095421eda0c95ee7fd58cc64727f191869d4bbc23d45a0fcd7f81c31dda3  zcu104_demo_ps/rtl/zcu104_demo_top.v
4660d4716038c8ffc2dd11acc812671f2ac2cfdb64aa44bec0494a3c9bf0688e  zcu104_demo_ps/rtl/ps_emio_glue.v
8c8db62e4b7aa121b497b92955eff66e4d0beca2eb6063e6ad66aed1cba41c17  build/zcu104_demo_strip.bit
a741f031a008e73b8efaa3e04e7c30503bc203e4c84cc3afcd0e1db62f0a927c  build/zcu104_demo.ltx
989fa029aae36609af3f95f632535dadbbec7ce53644aed04ec4de06afbb5b9a  PREREG_ps_i2c_v2.md
```


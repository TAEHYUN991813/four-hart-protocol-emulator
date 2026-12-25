<!-- ZCU104 PS 하드 I2C0(at24, i2cdetect)를 v4 칩의 호스트로 써서 eeprom24.pe 를 바꾸지 않고 읽고 쓰는 보드 시험의 사전 등록(sub2 12-25) -->
# 사전 등록: PS I2C0 + at24 를 호스트로 한 24LC02B 흉내 (v4, src 8c316b21)

상태: 최종본입니다(도장 전). 도장 전에는 보드 실행이 없습니다. 작성 2026-12-25 07:0x KST, 보드 실행 전입니다.
약칭: J = `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102`, P = 이 폴더(`J/GATE/v3v4_20261222/board_ps_hosts_sub2`), 비트·래퍼·등가 검사·안전 조건은 SPI 등록 `P/PREREG_ps_spi.md` 3, 4, 6, 6a 절과 같습니다(같은 비트 27f8cb46).

## 1. 무엇을 보이는가

제출 RTL(v4, src 8c316b21)의 ZCU104 FPGA 에뮬레이션이 **같은 장치 안의 PS 하드 I2C 컨트롤러(I2C0, Cadence IP)와 표준 리눅스 드라이버(i2c-cadence, at24) 및 i2c-tools 의 i2cdetect** 를 상대로, 바꾸지 않은 `firmware/eeprom24.pe`(Microchip 24LC02B 흉내)로서 읽히고 쓰이는지 봅니다. 신호는 PL 안(EMIO, 열린 드레인은 wired AND 로 흉내)에서만 오가고 칩 밖으로 나가지 않습니다. 외부 장치, 배선, 풀업, 상승 시간은 시험되지 않습니다.

## 2. 칩 펌웨어와 이미지

- 펌웨어: 01_DESIGN_REPO `d5b7c23a`(지휘의 현재 가지 끝, src tree 8c316b21)의 `firmware/eeprom24.pe`(sha256 앞 16 자 6e5cedada3afc527, 109 word). 12-24 의 "송신 중 START/STOP 을 놓침" 고침(6f83a6c3, e201f5b6)이 들어간 판입니다. W(v4_pelper_20261222)의 옛 판(32476a30)이 아닙니다.
- 이미지: `P/board/images_i2c_can.json`, `P/board/make_images_i2c_can.py` 가 그 트리의 `tools/peasm.py` 로 어셈블했습니다.

## 3. 시험 전 확인: 송신 중 START/STOP

- 12-24 기록은 eeprom24 를 "데이터 비트를 SCL 만 보고 보내고 SDA 를 보지 않는" I2C target 목록에 넣었습니다(코드를 읽어 분류, `J/07_WT/official_ci_sub2/evidence/i2c_midread_start_8c316b21_20261224/README.md` 21 행). 지휘에 따르면 그 목록의 열두 개는 6f83a6c3, e201f5b6 에서 고쳐졌고 위 이미지는 고친 판입니다.
- at24(리눅스 5.4)의 읽기는 i2c_transfer 의 두 메시지(주소 쓰기, 반복 START, 읽기)이고 마지막 byte 에 NACK 를 준 뒤 STOP 으로 끝납니다. 그래서 칩이 보내는 도중에 START/STOP 이 오지 않습니다. 연결 시뮬레이션의 controller 모형도 그렇게 읽습니다(5 절).

## 4. 순서 (`P/run_ps_i2c.sh`, 쓰기만 함, 실행 안 함)

1. SPI 실행기와 같은 안전 조건: 파일 sha 대조(12 절), 소유 표시, 3.3 V 전류 감시(1,100 mA 두 번 → 멈춤), boot_id 감시(바뀌면 아무것도 하지 않고 멈춤, VADJ 를 건드리지 않음), 핀 관문 앞뒤, 모든 보드 명령은 zcu_exec 만(`P/ps_common.sh`).
2. 비트 `loadon`, 칩 가드.
3. RST_LPD_IOU2 의 I2C0 비트(bit 9, 0x200)가 1 이면 `ps_regs_i2c_can.py release-i2c0`(SPI 의 `ps_regs.py` 를 바꾸지 않은 새 이름 사본)(그 비트만 0, 쓴 뒤 읽어 확인, 다르면 되돌림). 정리 때 `restore V0`.
4. 100 kHz: 칩에 eeprom24 를 올리고 배열 256 byte 를 seed 1 의 무작위로 채움 → preset 8 → overlay `ps_i2c0`(at24, 24c02, pagesize 8, 100 kHz; at24 가 붙을 때 장치를 읽으므로 칩을 먼저 올림) → `i2cdetect -y <bus>` → eeprom 파일 256 byte 읽기(= 채운 값) → seed 1001 의 무작위 256 byte 쓰기 → 다시 읽기 → 칩 배열(DATA_R, CAP_R) 대조 → dmesg 오류 줄 수.
5. 대조군 C2(100 kHz 그대로): AXI 호스트가 P7(SDA)을 낮게 붙잡고 i2cdetect 와 16 byte 읽기, 그 뒤 놓음.
6. 대조군 C1: 칩 다시 올림(seed 3) → overlay `ps_i2c0_pg16`(at24 에 틀린 pagesize 16) → 0x10 에 16 byte 한 번 쓰기 → 칩 배열을 데이터시트 6.2 의 8 byte page 감김 예측과 대조.
7. 400 kHz: 칩 다시 올림(seed 2) → overlay `ps_i2c0_400k` → 4 와 같은 시험.
8. overlay 제거, 리셋 비트 복원, idle 비트, 소유 표시 제거, 핀 관문.

overlay 를 붙일 때마다 그 앞뒤로 clk_summary 전체를 남기고, i2c0 줄 밖의 클럭 rate 가 바뀌면 멈춥니다.

## 5. 예측 (연결 시뮬레이션에서 나온 것만)

- 연결 시뮬레이션: `P/sim/test_ps_i2c_at24.py`, tb_ps(preset 8), eeprom24.pe(d5b7c23a). PS 쪽은 EMIO 핀의 열린 드레인 controller 모형으로, 리눅스 5.4 at24 의 순서(1 byte probe 읽기, 주소 쓰기 + 반복 START + 읽기 + 마지막 NACK + STOP, 8 byte page 쓰기, 쓰기 주기 동안 NACK 되면 1 ms 뒤 다시)를 따릅니다. Cadence 컨트롤러 고유의 타이밍(FIFO 가 찰 때의 클럭 늘이기, 메시지 사이 HOLD)은 넣지 않았습니다. 시험마다 Bench.start() 는 한 번입니다.
  - 100 kHz: probe 00, 16 byte 를 0xA0 에 2 page 로 쓰고 다시 읽어 같음, 칩 메모리(DATA_R)도 같음, 쓰기 주기 NACK 6 번(`P/sim/run_073259.log` 18-19 행).
  - 400 kHz: 32 byte 4 page, 다시 읽기와 칩 메모리 같음, 쓰기 주기 NACK 12 번(같은 로그 21-22 행).
  - 첫 실행(`P/sim/run_071825.log` 18, 43-45, 47, 72-74 행)은 모형이 쓰기 직후의 읽기에서 NACK 된 control byte 를 다시 시도하지 않아 실패했습니다. 모형은 at24 가 읽기도 쓰기처럼 25 ms 동안 1 ms 간격으로 다시 시도한다고 보고 고쳤습니다. 이 부분은 5.4 소스를 이 폴더에서 열어 확인하지 않은 가정입니다. 보드에서 at24 가 읽기를 다시 시도하지 않으면 쓰기 직후의 다시 읽기(I2C_READ2)가 실패할 수 있고, 그때는 FAIL 로 그대로 적습니다.
- **예측:** 보드에서 두 속도 모두 i2cdetect 0x50 줄 `UU` + 51 ~ 57, 첫 읽기·다시 읽기·칩 배열 모두 256/256 같음, 이 시험 동안의 dmesg 오류 0 입니다. 대조군 C1·C2 는 시뮬레이션하지 않았습니다.

## 6. 판정 (`P/judge_i2c.py`, 자체 시험 `I2C_SELFTEST PASS 4`)

- 두 속도 모두: i2cdetect 의 0x50 줄에 `UU`(at24 가 잡음)와 51 ~ 57 응답(블록 비트 무시, 24LC02B 5.0), 첫 읽기 = 채운 값, 쓰기 뒤 읽기 = 쓴 값, 칩 배열 = 쓴 값(모두 256/256), dmesg 오류 줄 0.
- C1: 칩 배열이 8 byte page 감김 예측과 같고, 감김 없는 16 byte 쓰기와는 다름.
- C2: SDA 를 붙잡은 동안 51 ~ 57 이 응답하지 않고 읽기가 실패함(0x50 은 at24 가 잡고 있어 i2cdetect 가 묻지 않으므로 `UU` 로 남는 것이 정상).
- 마지막 줄 `I2C_JUDGE PASS` 가 본 판정입니다. FAIL 은 그대로 공개하고, 다시 하는 것은 원인을 적은 추가 등록 뒤 한 번만입니다. 결과를 본 뒤 기준을 바꾸지 않습니다.

## 7. 말할 수 있는 것과 없는 것

- 말할 수 있음: "같은 장치 안의 PS 하드 I2C 컨트롤러와 표준 리눅스 드라이버(at24)가, 바꾸지 않은 eeprom24.pe 를 24c02 로 읽고 썼다(100·400 kHz)."
- 말할 수 없음: 외부 장치, 보드 배선, 풀업·상승 시간, 클럭 늘이기의 전기적 동작, 실리콘.

## 8. 파일과 해시 (07:5x 계산)

```
0b3ae6385114ad9d1c57f6843ded7d6697e534e763d3004288943d726bfc7ff7  run_ps_i2c.sh
c8c1b9fc2505bb77a0614d7d7d7d137035c4f98cd37aeb0eaf98953f847e55c0  ps_common.sh
9f97f4987cbcd5569b760f2a08c9b203379af224667e12fd3a11ef3a8913073c  judge_i2c.py
bc51aae41e4a3ea1f21fc3cc08008cdcd2967652037dc95d28cf526a512f0061  board/ps_i2c_board.py
8846e415b3399c3bb0739da7ae69c5562b3a2b7c054be91f83ed04a66af6ec85  board/ps_regs_i2c_can.py
61c5aa8ac2380990b0599a38d0ad17b1f4b2ba16dd06fae3ad6a993cb14242dd  board/ps_overlay_i2c_can.sh
1fffa19d108dd0893e2fc3526dd1fb7310528804d0839e3fc4ed0593a12fc070  board/images_i2c_can.json
804f4ad199a8474fc6f4f3186849a30df1821dc36ed0cb78a533da254d22218c  board/make_images_i2c_can.py
40e3b4106b733a299a475359ae9dc06c72d1f0e28b1eb7c2345bb8776032f007  overlay/ps_i2c0.dts
5bae83f7664b95dcd6a8e578be7f744505344d8cae22515d091721ba8a7bf3f5  overlay/ps_i2c0.dtbo
2504677b1b1e95e8313b64927d66b1f061fc4c229a09c2a0dee8cdd58416d7e2  overlay/ps_i2c0_400k.dts
2cb30b8d2ae4703a80b417f248acfba948efe993fe6780aa338f6fc5d7b4e158  overlay/ps_i2c0_400k.dtbo
51f47552e20dbafda15eb14c28805021f8bb70ce5be3d77d70d02e9db84eed37  overlay/ps_i2c0_pg16.dts
66dc8d5713c41eb0e27a28926b98d6828c885165378953eedde7f9648e15b55f  overlay/ps_i2c0_pg16.dtbo
efe90859f7cbcc2d96110da98b41278f8ef563bad79408590eb02d47fdfeef73  sim/test_ps_i2c_at24.py
62d5095421eda0c95ee7fd58cc64727f191869d4bbc23d45a0fcd7f81c31dda3  zcu104_demo_ps/rtl/zcu104_demo_top.v
4660d4716038c8ffc2dd11acc812671f2ac2cfdb64aa44bec0494a3c9bf0688e  zcu104_demo_ps/rtl/ps_emio_glue.v
8c8db62e4b7aa121b497b92955eff66e4d0beca2eb6063e6ad66aed1cba41c17  build/zcu104_demo_strip.bit
a741f031a008e73b8efaa3e04e7c30503bc203e4c84cc3afcd0e1db62f0a927c  build/zcu104_demo.ltx
```

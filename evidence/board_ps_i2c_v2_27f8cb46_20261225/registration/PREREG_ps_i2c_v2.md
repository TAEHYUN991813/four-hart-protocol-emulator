<!-- ZCU104 PS 하드 I2C 컨트롤러(I2C0)를 업체 드라이버(embeddedsw iicps_v3_17, 수정 없음)로 모는 호스트로 v4 칩의 eeprom24.pe 를 바꾸지 않고 읽고 쓰는 보드 시험의 사전 등록 v2(sub2 12-25) -->
# 사전 등록 v2: PS I2C0 + 업체 드라이버(embeddedsw iicps)를 호스트로 한 24LC02B 흉내 (v4, src 8c316b21)

상태: 최종본입니다(도장 전). 도장 전에는 보드 실행이 없습니다. 작성 시각 2026-12-25 08:15:18 KST(`date`), 개발 측정과 128 clock 시뮬레이션을 넣은 시각 2026-12-25 09:45:38 KST(`date`), 보드 실행 전입니다.
약칭: J = `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102`, P = 이 폴더(`J/GATE/v3v4_20261222/board_ps_hosts_sub2`), 앞판 = `P/PREREG_ps_i2c.md`(최종본, 도장되지 않음, sha256 f5bf2786…). 비트·래퍼·등가 검사·안전 조건은 SPI 첫 등록 3, 6, 6a 절과 같습니다(같은 비트 27f8cb46).

## 0. 앞판을 대신하는 이유

- 앞판은 리눅스 드라이버(i2c-cadence, at24)와 overlay 로 I2C0 을 켜는 판이었습니다. 같은 보드에서 07:46 CAN0(node 47)과 07:53 SPI0(node 35)이 부트 이미지의 PMU 펌웨어 설정에 없어 `-13`(XST_PM_NO_ACCESS)으로 거절당했고(`P/PREREG_ps_can_v2.md` 0 절, `P/PREREG_ps_spi_v2.md` 0 절), I2C0(node 37)도 같은 이유로 거절될 것이어서 지휘가 앞판에 도장을 찍지 않았습니다. 그때 읽은 RST_LPD_IOU2 = 0x00010280 으로 i2c0_reset 은 1 이었습니다.
- 그래서 v2 는 **리눅스 드라이버와 overlay 를 쓰지 않습니다.** 업체의 bare-metal 드라이버 `iicps_v3_17`(수정 없음)을 짧은 shim 과 함께 정적 aarch64 프로그램 `ps_iic_bm` 으로 묶어 polled master 함수만 씁니다. **클럭 레지스터는 쓰지 않습니다.**

- **도장 전 개발 측정**(판정 없음; 칩을 멈춘 채 응답 장치 없음, `P/run_ps_i2c_devmeas.sh`, `P/board/ps_i2c_devmeas.py`): 08:56:05 ~ 08:59:33 에 지휘가 실행했고 rc 0 입니다(`J/40_BOARD_EVIDENCE_20261119/ps_i2c_devmeas_20261225_0856/RESULT_lines.txt`, 실행기 출력 `P/runs/i2c_devmeas_stdout.txt`).
  - I2C0_REF_CTRL 0x01000500 clkact 1, i2c0_ref 299,999,997 Hz(RESULT_lines.txt 3, 5 행). I2C0 리셋 0x00010280 → 0x00010080 해제, 끝에 0x00010280 으로 복원하고 다시 읽어 같음(6, 13 행).
  - 첫 접근(자식 프로세스, 5 s 제한) rc 0, `BM_INIT OK … scl asked 100000 got 100267`(7 행).
  - 칩 정지, preset 8, 칩 출력 uio_oe 0x00, 칩이 읽는 SCL 1 SDA 1(8 행).
  - 응답 장치 없는 버스에서 0x50 읽기와 쓰기 모두 `BM_R fail 1` / `BM_W fail 1`(XST_FAILURE, NACK 로 예상한 결과), 두 설정 모두(9, 10 행).
  - 칩 capture(20 ns 단위, 첫 START 에서 시작)로 잰 SCL 상승 간격: **100 kHz 요청 → 중앙 499 clock(100,200 Hz), 최소 498**, **400 kHz 요청 → 중앙 128 clock(390,625 Hz), 최소 128**. 최대값 2130, 1249 clock 은 읽기와 쓰기 사이의 간격입니다(9, 10 행). 드라이버가 계산한 값(100,267 Hz, 389,610 Hz)과 같은 범위입니다(50 MHz 칩 클럭 기준 환산).
  - 각 설정 뒤 SCL 1 SDA 1, uio_oe 0x00(9, 10 행). clk_summary 처음과 끝 197 줄 같음(CLK_SAME, 12 행). 핀 관문 앞뒤 GATE_OK(실행기 출력 6, 22 행).
  - 이 측정은 칩 펌웨어를 쓰지 않으므로 판정의 근거가 아니고, 드라이버·shim 이 이 보드의 I2C0 에서 돌고 SCL 이 요청대로 나온다는 확인입니다.
- **400 kHz 의 SCL 주기와 칩 펌웨어의 응답 시간**: 보드에서 잰 400 kHz 설정의 SCL 주기는 128 clock(2,560 ns, 칩 클럭 50 MHz 기준)입니다. 앞판 5 절의 400 kHz 연결 시뮬레이션은 이와 다른 주기였습니다: UM10204 최소값으로 저 구간 1,300 ns, 고 구간 600 ns, 주기 1,900 ns(95 clock)(`P/sim/test_ps_i2c_at24.py` 36 행, `P/sim/run_073259.log` 20-22 행). 주기는 보드보다 짧지만 저·고 구간 비율이 보드와 다를 수 있으므로(capture 는 상승 간격만 남겼고 Cadence 컨트롤러의 비율은 재지 않았음), 같은 시험의 새 이름 사본 `P/sim/test_ps_i2c_at24_128.py` 로 **주기 128 clock** 을 두 비율에서 다시 돌렸습니다(linux-mini 코어 19, 커밋 트리 d5b7c23a, 로그 `P/sim/run_090130c19_i2c128.log`): 저 1,280 ns / 고 1,280 ns(50 %) 에서 probe 00, 32 byte 를 4 page 로 쓰고 쓰기 주기 NACK polling 12 번, 다시 읽은 값과 칩 메모리 모두 같음, `passed`(19, 20 행); 저 960 ns(48 clock) / 고 1,600 ns(37.5 %) 에서도 같은 결과, `passed`(23, 24 행); `TESTS=2 PASS=2 FAIL=0`(31 행). 따라서 시뮬레이션 범위에서 eeprom24.pe 는 128 clock 주기, 저 구간 48 clock 까지 응답이 늦지 않습니다. 실제 저·고 비율과 Cadence 의 클럭 늘이기(FIFO)는 시뮬레이션에 없습니다.

## 1. 무엇을 보이는가

제출 RTL(v4, src 8c316b21)의 ZCU104 FPGA 에뮬레이션이 **같은 장치 안의 PS 하드 I2C 컨트롤러(I2C0)와 업체의 드라이버(embeddedsw iicps)** 를 상대로, 바꾸지 않은 `firmware/eeprom24.pe`(24LC02B 흉내, d5b7c23a)로서 at24 와 같은 순서(page 쓰기, 쓰기 주기 동안의 NACK polling, 반복 START 임의 읽기)로 읽히고 쓰이는지 봅니다. 신호는 PL 안(EMIO, 열린 드레인은 wired AND)에서만 오갑니다. 외부 장치, 배선, 풀업, 상승 시간은 시험되지 않습니다.

## 2. 칩 펌웨어, PS 쪽 프로그램

- 칩: 앞판 2 절과 같습니다(d5b7c23a 의 eeprom24.pe, 12-24 의 START/STOP 고침이 들어간 판, `P/board/images_i2c_can.json`).
- PS 쪽: `P/bm/ps_iic_bm.c` → `P/bm/build/ps_iic_bm`(이 PC 의 Vitis 2023.1 aarch64-linux-gnu-gcc 12.2.0, 정적, 빌드 `P/bm/build_iic.sh`).
  - 드라이버: `/tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/iicps_v3_17/src/` 의 `xiicps.c`, `xiicps_master.c`, `xiicps_options.c`, `xiicps_xfer.c`, `xiicps_hw.c`(수정 없음). shim: SPI·CAN 과 같은 `xil_types.h`, `xil_assert.h`, `xil_io.h`, `xstatus.h`(vendor 복사), `ps_bm_io.c` 에 `xil_clocking.h`(빈 것), `sleep.h`(리눅스 usleep), `xplatform_info.h`(XPLAT_ZYNQ_ULTRA_MP), 그리고 standalone `xil_io.h` 와 같은 `INLINE=inline`(명령줄).
  - **주소 제한:** /dev/mem 에서 I2C0 의 한 page(0xFF020000 ~ 0xFF020FFF)만 엽니다(드라이버에 물리 주소, shim 이 옮김, 밖은 거부).
  - 시작할 때 `XIicPs_CfgInitialize`(리셋) → `XIicPs_SetSClk`. 명령: `write`(`XIicPs_MasterSendPolled`, START·주소·byte·STOP), `read`(`XIicPs_MasterRecvPolled`), `wr_rd`(`XIicPs_SetOptions(REP_START)` 로 주소 쓰기 뒤 반복 START 읽기, at24 임의 읽기 순서), `quit`(`XIicPs_Reset`). **명령마다 2 s 감시**: 드라이버가 돌아오지 않으면(버스가 붙잡힘) 프로그램이 BM_TIMEOUT 을 찍고 끝납니다.
  - 보드 쪽 순서: `P/board/ps_i2c_board_v2.py`(앞판의 `ps_i2c_board.py` 를 바꾸지 않고 불러 칩 올리기·배열 채우기·SDA 붙잡기·칩 배열 읽기를 씀). 읽기는 128 byte 조각(at24 의 io_limit), NACK 되면 1 ms 뒤 다시(25 ms 까지).
- 이 보드의 i2c0_ref 는 299,999,997 Hz 입니다(0745 증거 clk_summary). 같은 C 코드의 x86 모형판으로 계산한 SCL: 100 kHz 요청 → 100,267 Hz, 400 kHz 요청 → 389,610 Hz(`XIicPs_GetSClk`). 실행기 PRECHECK 가 이 값을 다시 계산해 요청의 90 ~ 101 % 안일 때만 통과합니다.

## 3. 시험 전 확인: 송신 중 START/STOP

앞판 3 절과 같습니다(고친 판의 eeprom24, 읽기는 마지막 byte 에 NACK 뒤 STOP). `wr_rd` 의 읽기도 `XIicPs_MasterRecvPolled` 가 마지막 byte 에 NACK 를 주고 STOP 으로 끝냅니다.

## 4. 순서 (`P/run_ps_i2c_v2.sh`, 쓰기만 함, 실행 안 함)

1. 앞판과 같은 안전 조건(`P/ps_common.sh`: 파일 sha 대조, 소유 표시, 3.3 V 감시, boot_id 감시와 재부팅 시 손대지 않음, 핀 관문 앞뒤, zcu_exec 만).
2. 비트 `loadon`, 칩 가드. device tree 의 i2c@ff020000 이 `disabled` 가 아니면 멈춤.
3. clk_summary 와 I2C0_REF_CTRL 을 남기고 i2c0_ref 실제값을 읽음. clkact 가 0 이면 멈춤.
4. RST_LPD_IOU2 의 I2C0 비트(bit 9, 0x200)가 1 이면 `ps_regs_i2c_can.py release-i2c0`, 정리 때 `restore V0`.
5. 100 kHz: 칩 eeprom24, 배열을 seed 1 로 채움, preset 8 → 0x50 ~ 0x57 한 byte 읽기(검출) → 256 byte 읽기(= 채운 값) → seed 1001 의 256 byte 를 8 byte page 32 번으로 쓰기(NACK polling) → 다시 읽기 → 칩 배열 대조.
6. 대조군 C2(100 kHz): AXI 호스트가 P7(SDA)을 낮게 붙잡은 채 검출과 16 byte 읽기, 그 뒤 놓음.
7. 대조군 C1: 칩 다시(seed 3), 0x10 에 16 byte 를 한 메시지로 쓰기 → 칩 배열을 8 byte page 감김 예측과 대조.
8. 400 kHz: 칩 다시(seed 2), 5 와 같은 시험.
9. clk_summary 처음과 대조, preset 0, 칩 정지, 리셋 비트 복원, idle 비트, 소유 표시 제거, 핀 관문.

## 5. 예측 (연결 시뮬레이션에서 나온 것만)

- 앞판 5 절의 연결 시뮬레이션과 같습니다: at24 순서의 controller 모형으로 100 kHz 16 byte(2 page), 400 kHz 32 byte(4 page)를 쓰고 다시 읽은 값과 칩 메모리가 같았고, 쓰기 주기 NACK polling 이 6, 12 번 있었습니다(`P/sim/run_073259.log` 18-22 행). 모형은 쓰기 직후의 읽기도 NACK 되면 다시 시도합니다(v2 의 `ps_i2c_board_v2.py` 도 그렇게 함).
- **예측:** 두 속도 모두 0x50 ~ 0x57 이 응답, 첫 읽기·다시 읽기·칩 배열 모두 256/256 같음. Cadence 컨트롤러 고유의 타이밍(FIFO 클럭 늘이기, HOLD)은 모형에 없습니다. 대조군은 시뮬레이션하지 않았습니다.

## 6. 판정 (`P/judge_i2c_v2.py`, 자체 시험 `I2C_SELFTEST PASS 4`)

- 두 속도 모두: 검출 줄에 50 ~ 57 이 모두 있음(리눅스 드라이버가 없으므로 UU 가 없음), 첫 읽기 = 채운 값, 다시 읽기 = 쓴 값, 칩 배열 = 쓴 값, 쓰기 줄 있음.
- C1: 칩 배열이 8 byte page 감김 예측과 같고 감김 없는 16 byte 쓰기와는 다름. C2: SDA 를 붙잡은 동안 50 ~ 57 중 어느 것도 응답하지 않고 읽기가 실패함.
- 마지막 줄 `I2C_JUDGE PASS` 가 본 판정입니다. FAIL 은 그대로 공개하고, 결과를 본 뒤 기준을 바꾸지 않습니다.

## 7. 말할 수 있는 것과 없는 것

- 말할 수 있음: "같은 장치 안의 PS 하드 I2C 컨트롤러와 업체의 드라이버(embeddedsw iicps)가, 바꾸지 않은 eeprom24.pe 를 at24 와 같은 순서로 읽고 썼다(100·400 kHz)."
- 말할 수 없음: 리눅스 드라이버(at24, i2cdetect), 외부 장치, 보드 배선, 풀업·상승 시간, 실리콘.

## 8. 파일과 해시

```
47225d75bfa03857409dfa97c901bf799764f569646bfd36c863ec3ab0f9e525  run_ps_i2c_v2.sh
c8c1b9fc2505bb77a0614d7d7d7d137035c4f98cd37aeb0eaf98953f847e55c0  ps_common.sh
969074df9382377c3eba410c9d268663c63778982010d8e45b33f0c461f038d8  judge_i2c_v2.py
36e4d7b772ac47432e4f669cdb61f5eadb6fe5a055302d0ddf279f334f9c7220  board/ps_i2c_board_v2.py
bc51aae41e4a3ea1f21fc3cc08008cdcd2967652037dc95d28cf526a512f0061  board/ps_i2c_board.py
8846e415b3399c3bb0739da7ae69c5562b3a2b7c054be91f83ed04a66af6ec85  board/ps_regs_i2c_can.py
1fffa19d108dd0893e2fc3526dd1fb7310528804d0839e3fc4ed0593a12fc070  board/images_i2c_can.json
804f4ad199a8474fc6f4f3186849a30df1821dc36ed0cb78a533da254d22218c  board/make_images_i2c_can.py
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
3b97b6cc60254a06dc3198f29c2ccf901a61c3eff96a885a99ec664841ce3595  bm/build_iic.sh
33ac6ff8d0f463a8296cf339f3ecb0fab02e42eb9cf2c37d401ee6c1efe0f702  bm/fake_iic.c
341d0d2878f80f4d084010bd31d03745c998e744a8a255dc4d23c61621317a29  run_ps_i2c_devmeas.sh
26058ce79e491443d2c6d5649b5c29aaaa0aba39ce6cd53aa449bf4618154313  board/ps_i2c_devmeas.py
efe90859f7cbcc2d96110da98b41278f8ef563bad79408590eb02d47fdfeef73  sim/test_ps_i2c_at24.py
680f3f4377af66d6beb7b3d0e276bed3c334fbb0cc9617c9216c8aef1133012d  sim/test_ps_i2c_at24_128.py
bc4fa7307a432c89d7961b49725b0e17f0dd521a94777f9f24a842384b3b5c6a  sim/run_073259.log
5afff8e991951609d1709f9a9fcbc00819fa8e07e7fb232a47c830c46dd6d7e1  sim/run_090130c19_i2c128.log
62d5095421eda0c95ee7fd58cc64727f191869d4bbc23d45a0fcd7f81c31dda3  zcu104_demo_ps/rtl/zcu104_demo_top.v
4660d4716038c8ffc2dd11acc812671f2ac2cfdb64aa44bec0494a3c9bf0688e  zcu104_demo_ps/rtl/ps_emio_glue.v
8c8db62e4b7aa121b497b92955eff66e4d0beca2eb6063e6ad66aed1cba41c17  build/zcu104_demo_strip.bit
a741f031a008e73b8efaa3e04e7c30503bc203e4c84cc3afcd0e1db62f0a927c  build/zcu104_demo.ltx
```

업체 드라이버(바꾸지 않고 빌드에 넣은 것):

```
9263c65ff7356e2b886d3fa0b448e1180df7eb6eaeab8c86f2f9ae104eda68be  /tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/iicps_v3_17/src/xiicps.c
d7e1484e0d54aab3bf247928f91cb560637626be4959bfaecae4235d196d96ed  /tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/iicps_v3_17/src/xiicps_master.c
690428084a3da64f9a9d3ebb28b245964f357fb5926245144a24168deb3c3ab7  /tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/iicps_v3_17/src/xiicps_options.c
647ec546e963da916a0c3ead62d9119c0617a86ba8744db5618c533682dcc43d  /tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/iicps_v3_17/src/xiicps_xfer.c
66906d4200952fa553cc8a664e4e8bf9ecc95e5d255901109a2b4665724088e3  /tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/iicps_v3_17/src/xiicps_hw.c
```

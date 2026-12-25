<!-- ZCU104 PS 하드 SPI 컨트롤러(SPI0)를 업체 드라이버(embeddedsw spips_v3_8, 수정 없음)로 모는 호스트로 v4 칩의 K3b 자체 탐색을 하는 보드 시험의 사전 등록 v2(sub2 12-25) -->
# 사전 등록 v2: PS SPI0 + 업체 드라이버(embeddedsw spips)를 호스트로 한 K3b (v4, src 8c316b21)

상태: 최종본입니다(도장 전). 도장 전에는 보드 실행이 없습니다. 고친 시각 2026-12-25 08:08:13 KST(`date`), 보드 실행 전입니다.
약칭: J = `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102`, P = 이 폴더(`J/GATE/v3v4_20261222/board_ps_hosts_sub2`), K = `J/GATE/v3v4_20261222/board_k3b_v4_20261224`, 첫 등록 = `P/PREREG_ps_spi.md`.

## 0. 앞선 등록과 멈춤

1. **첫 등록** `PREREG_ps_spi.md`(sha256 f6a09170ef6015a9f6dba1a642f018e24ebac5c70c4cf2d75cb3d7096b8f06bf, 2026-12-25 07:19:27 도장): PS SPI0 를 리눅스 드라이버(spi-cadence + spidev)와 device-tree overlay 로 켜는 판이었습니다.
2. **덧붙임 1** `PREREG_ps_spi_ADD1.md`(지휘 작성, sha256 43b56bcbe69110d156bd4d633f5d5ddfe70aec4d1f6bfff6bd813ea6bb8ac7fe, 07:51 도장): 첫 등록 2a·2b 절의 시뮬레이션 훑기 숫자가 시험대의 클록 발생기 중복 때문에 틀렸던 것을 바로잡았습니다. 다시 잰 네 설정 모두 칩이 찾은 두 끝과 훑기의 두 끝이 ± 1 clock 안에서 같았습니다(그 문서 2 절 표). 그중 이 v2 에 쓰는 두 줄: **비트당 51.2 clock: 칩 -25, +24 = 훑기 -25, +24. 비트당 102.4 clock: 칩 -51, +50, 훑기 -50, +50**(그 문서 2 절).
3. **07:53 멈춤**: 첫 등록대로 overlay 를 붙이자 커널이 `request failed for node 35: -13`, `set divider failed for spi0_ref_div1, ret = -13` 로 거절당해 SPI 시험이 시작되지 않았습니다. 부트 이미지의 PMU 펌웨어 설정에 SPI0 노드(35)가 없어 PMU 펌웨어가 요청을 XST_PM_NO_ACCESS 로 거절한 것입니다(같은 원인으로 07:46 의 CAN 시험도 node 47 에서 멈춤, 지휘 증거 폴더 `ps_can_20261225_0745/03_logs/overlay_ps_can0.txt`). 칩의 결함이 아니며, 보드는 정리됐고 클럭은 멈춤 앞뒤로 같았습니다(지휘: CLK_SAME, 197 줄).
4. **도장 전 개발 측정**(창 측정 없음, 판정 없음; offset 0 의 읽기만, 지휘가 08:04 에 `P/run_ps_spi_devmeas.sh` 로 실행, `J/40_BOARD_EVIDENCE_20261119/ps_spi_devmeas_20261225_0804/RESULT_lines.txt`, 상세 `03_logs/devmeas.txt`):
   - 칩에 `pel_sweep_g474`(offset 0), preset 7. 두 분주 × shim 대기 0·40 us 마다 5 byte 읽기 200 번.
   - 시작 → TXOW: /64 최소 41.6, 중앙 41.9, 최대 53.5 us(5 byte = 41.0 us), /128 최소 82.6, 중앙 82.7, 최대 93.2 us(81.9 us). 곧 **TXOW 는 다섯 byte 가 다 나간 뒤에 왔습니다**(7-10 행).
   - 네 조건 모두 200/200 읽기가 `00 a5 5a c3 3c`, 다섯째 byte 는 800 번 모두 `3c`, SR 은 TXOW 때와 대기 뒤 모두 0x14(7-10 행).
   - 전송 사이 가장 긴 간격 228 us(100 us 쉼 포함), 닫은 뒤 레지스터 = 처음 값(7-10 행), 앞뒤 클럭 같음(12 행), MOD_ID 0x00090108(6 행), SPI0_REF 62.5 MHz(5 행), RST_LPD_IOU2 0x00010280(4 행), 3.3 V 750 mA(1-2 행).
   - **배선 확인과 같은 읽기(offset 0, 모두 맞는지 보는 것)에 해당하는 800 번을 도장 전에 이미 보았다는 것을 밝혀 둡니다.** 창 측정(1 단계)과 칩 탐색(2 단계)은 하지 않았습니다.
   - 그래서 shim 대기는 **0** 으로 둡니다(실행기가 `PS_SPI_WAIT_US=0` 을 명시). 측정에 쓴 라이브러리를 다시 빌드하지 않고 그대로 씁니다(sha256 d6f199ba…, 11 절).
- 그래서 v2 는 **리눅스 드라이버와 overlay 를 쓰지 않습니다.** 업체의 bare-metal 드라이버 `spips_v3_8`(수정 없음)을 짧은 shim 과 함께 공유 라이브러리로 묶어, 사용자 프로그램이 ctypes 로 `XSpiPs_PolledTransfer` 를 부릅니다. **클럭 레지스터는 쓰지 않습니다.** 바뀌는 것은 전송 함수와 기준 클럭뿐이고, 순서·판정기·대조군·안전 조건은 첫 등록과 같습니다.

## 1. 무엇을 보이는가

제출 RTL(v4, src tree 8c316b21, RTL_REV 0x10)의 ZCU104 FPGA 에뮬레이션이 **같은 장치 안의 PS 하드 SPI 컨트롤러(SPI0)와 업체의 드라이버(embeddedsw spips_v3_8)** 를 상대로, 읽은 것을 그대로 되쓰는 평범한 사용자 프로그램과 함께, 1 단계: 호스트가 직접 잰 창과 2 단계: 칩이 `spi_device_pel_auto2.pe`(바꾸지 않음)로 스스로 찾은 lo, hi, offset 이 같은지만 판정합니다. 신호는 PL 안(EMIO)에서만 오가고 칩 밖으로 나가지 않습니다. 외부 장치, 배선, 레벨, 상승 시간은 시험되지 않습니다.

## 2. 예측을 두지 않는다

첫 등록 2 절과 같습니다(창의 위치·폭에 대한 사전 예측 없음, K3b 와 같은 구조: 1 단계 측정에서 `K/make_prediction.py` 가 만든 파일을 `K/judge_auto2.py` 가 씀).

## 2a. 기준 클럭과 두 속도

- 보드의 SPI0_REF 는 지금 **62.5 MHz(1500/24, clkact 1)** 입니다(지휘가 읽음). 이 시험은 그 값을 쓰고 **어떤 클럭 레지스터도 쓰지 않습니다.**
- 두 속도: **BR6 = /64**(976.6 kHz, 비트당 51.2 clock), **BR7 = /128**(488.3 kHz, 102.4 clock). 덧붙임 1 의 125 MHz 두 줄(/128 = 51.2, /256 = 102.4 clock)과 비트 길이가 같으므로 새 시뮬레이션은 하지 않습니다. 이름 BR6/BR7 은 판정기가 읽는 꼬리표입니다.
- **규칙:** 실행기가 시작할 때 clk_summary 의 spi0_ref 를 읽어 **61.875 ~ 63.125 MHz(62.5 MHz ± 1 %) 이면 두 속도**를 하고, **그 밖이면 SPI 시험을 하지 않고 멈춥니다**(다른 속도로 대신하지 않음, `P/run_ps_spi_v2.sh` 6 절).
- 칩 자체 탐색의 한계(첫 등록 2a): 214 MHz /128(비트당 29.9 clock)에서 모든 읽기가 한 비트 늦었습니다(시뮬레이션, 단일 발생기). 이 v2 의 두 속도는 그보다 깁니다.

## 3. 비트, 래퍼, 적재 전 관문

첫 등록 3 절과 같습니다(비트 27f8cb46, 래퍼, 등가 검사, 허용 목록 다섯 파일, 최종 배선 WNS 3.976).

## 3a. 업체 드라이버와 shim (`P/bm/`)

- 드라이버: `/tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/spips_v3_8/src/` 의 `xspips.c`, `xspips_options.c`(수정 없음, 빌드에 그대로 넣음).
- shim: `bm/shim/xil_types.h`, `xil_assert.h`, `xil_io.h`(짧게 씀), `xstatus.h`(standalone_v8_1 의 것을 바꾸지 않고 복사, `bm/shim/VENDOR_COPIES.txt`), `bm/ps_bm_io.c`(입출력).
- **주소 제한:** `ps_bm_io.c` 는 /dev/mem 에서 SPI0 의 한 page(0xFF040000 ~ 0xFF040FFF)만 엽니다. 드라이버에는 물리 주소 0xFF040000 을 주고(spips 는 주소를 u32 로 보관), 모든 Xil_In32/Xil_Out32 를 그 page 로 옮기며 page 밖이면 끝냅니다. SPI0·CAN0·I2C0 의 세 주소 밖은 아예 열지 않습니다.
- 라이브러리: `bm/ps_spi_bm.c` → `bm/build/libps_spi_bm.so`(이 PC 의 `/tools/Xilinx/Vitis/2023.1/gnu/aarch64/lin/aarch64-linux/bin/aarch64-linux-gnu-gcc` 12.2.0, 필요한 glibc 기호는 GLIBC_2.17 뿐).
  - `ps_spi_open(prescaler)`: 쓰기 전에 CR, IMR, ER, DR, SICR, TXWR, RXWR, MOD_ID 를 읽어 남기고, `XSpiPs_CfgInitialize`(컨트롤러 리셋), `XSpiPs_SetOptions(MASTER | FORCE_SSELECT)`(mode 0, 수동 CS), `XSpiPs_SetClkPrescaler`, `XSpiPs_SetSlaveSelect(0)`.
  - `ps_spi_xfer`: `XSpiPs_PolledTransfer` 한 번(드라이버가 전송마다 컨트롤러를 켜고 끔). 인터럽트는 켜지 않습니다.
  - `ps_spi_close`: 컨트롤러를 끄고(ER 0), CR, DR, SICR, TXWR, RXWR 를 읽은 값으로, 인터럽트 mask 를 IDR(전부)·IER(남긴 값)로 되돌립니다. MOD_ID 는 읽기만 합니다(읽기 전용). 남긴 값과 닫은 뒤 값은 raw 기록에 남습니다.
- 사용자 프로그램: `board/ps_board_v2.py`(첫 등록의 `ps_board.py` 사본에서 전송 함수만 ctypes 로 바꿈; K3b 순서, 기록 형식, HOST_GAP 규칙은 같음).
- 시험(보드 없이): 호스트 gcc 와 SPI0 레지스터 모형(`bm/fake_spi.c`)으로 ctypes 호출을 돌려, 열기 → 수동 CS 로 slave 0 선택(SSCTRL 14) → 5 byte 전송 → CS 해제(15) → 닫기(ER 0, CR 되돌림)의 순서를 확인했습니다(prescaler 필드 5 = /64). aarch64 라이브러리 자체는 보드의 python 에서 처음 불립니다(이 PC 에서는 aarch64 python 이 없어 실행 시험을 하지 않음).
- **TXOW 와 마지막 byte(측정함):** 코드로는 `XSpiPs_PolledTransfer` 가 TX FIFO 가 비면(TXOW) 곧 RX FIFO 를 읽고 수동 CS 를 올리므로 마지막 byte 가 잘릴 수 있다고 보았습니다(xspips.c 451-640 행). 도장 전 개발 측정(0 절 4)에서 TXOW 는 다섯 byte 가 다 나간 뒤에 왔고(/64 중앙 41.9 us 대 41.0 us, /128 82.7 us 대 81.9 us), 대기 0 과 40 us 모두 800 번의 다섯째 byte 가 맞았습니다. 그래서 shim 의 대기(`bm/ps_bm_io.c`, TXD 를 처음 쓴 뒤 TXOW 를 처음 보는 SR 읽기에서 기다림)는 이 시험에서 **0 us** 입니다(실행기가 `PS_SPI_WAIT_US=0`). 더미 byte 는 쓰지 않습니다(지휘 결정).

## 4. 보드 0 단계: 읽기만

첫 등록 4 절과 같은 읽기 묶음(`r_readonly.sh`, zcu_exec mmio)입니다. v2 는 리눅스 드라이버를 쓰지 않으므로 R1(커널 설정)·R2(overlay 폴더)는 기록만 하고 멈춤 조건에서 뺐습니다. 대신 **device tree 의 spi@ff040000 이 `disabled` 가 아니면 멈춥니다**(리눅스가 SPI0 를 쓰지 않아야 함).

## 5. 리셋

SPI0 리셋(bit 3)은 지휘가 이미 풀어 두었습니다(07:53 이전 기록 RST_LPD_IOU2 = 0x00010280, spi0_reset 0). 실행기는 첫 등록 5 절대로 읽고, 묶여 있을 때만 `ps_regs.py release-spi0` 을 쓰며 정리 때 되돌립니다(`ps_regs.py` 는 첫 등록과 같은 파일).

## 6. 재부팅 감시, VADJ, 보드 소유, 전류, 핀 관문, 파일 대조

첫 등록 6·6a 절과 같습니다(boot_id 가 바뀌면 아무것도 하지 않고 멈춤, VADJ 를 건드리지 않음, 소유 표시, 3.3 V 1,100 mA 두 번 → 멈춤, 핀 관문 앞뒤, 12 절 해시와 실제 파일 대조).

## 7. 보드 2 단계: 순서 (`P/run_ps_spi_v2.sh`)

1. zcu_exec `loadon` 으로 비트 적재, 칩 가드.
2. 리셋 확인(5 절). overlay 는 없습니다.
3. clk_summary 와 SPI0_REF_CTRL 을 읽어 남기고 spi0_ref 규칙(2a) 확인.
4. 배선 확인(첫 등록 7 절 3): `pel_sweep_g474`, offset 0, preset 7, 한 명령(BR6), `K/wiring_judge_r3.py`. 같은 단계의 ILA SCK 하강 간격 기록도 같음(정보).
5. 1 단계 훑기: offset -64 ~ +60, 두 속도, `K/sweep_judge_k3b.py`, `K/make_prediction.py`. 거부면 2 단계 없음.
6. 2 단계: `pel_auto2`, `6 7 F37 6 R 6 R 7`, `K/judge_auto2.py`(± 1 clock, FLIP, REPEAT n ≥ 1000 diff 0).
7. 대조군 C2(G474 의 창으로 판정 → DIFFERS 기대), C3(preset 0 → WIRING FAIL 기대). 정보: 속도마다 50 번 더 탐색, PEL_R 기록.
8. 정리: 시작과 끝의 clk_summary 대조(이 실행은 클럭을 쓰지 않으므로 같아야 함, 다르면 결과에 적음), 리셋 비트(썼다면) 되돌림, idle 비트, 소유 표시 제거, 핀 관문.

HOST_GAP 규칙(첫 등록 7.2 절, 300 us)은 그대로입니다.

## 8. 판정

첫 등록 8 절과 같습니다: 본 판정은 2 단계의 `AUTO2_JUDGE AGREES`. FAIL·DIFFERS 는 그대로 공개하고, 결과를 본 뒤 기준을 바꾸지 않습니다. 결과 문장에 붙이는 한계 한 줄: "시뮬레이션에서 이 자체 탐색 펌웨어는 비트당 29.9 clock 에서 모든 읽기를 한 비트 늦게 돌려주었고, 이 시험의 두 속도(51.2, 102.4 clock)는 그보다 깁니다."

## 9. 대조군

첫 등록 9 절과 같습니다(C1 FLIP, C2 다른 호스트의 예측, C3 경로 끊음).

## 10. 말할 수 있는 것과 없는 것

- 말할 수 있음: "같은 장치 안의 PS 하드 SPI 컨트롤러와 업체의 드라이버(embeddedsw spips)를 쓰는 평범한 사용자 프로그램을 상대로, 칩이 찾은 창이 호스트가 잰 창과 같았다(또는 달랐다)."
- 말할 수 없음: 리눅스 드라이버, 외부 장치, 보드 배선, 레벨·상승 시간, 실리콘. 창의 위치 숫자는 이 호스트(EMIO 경로)의 것입니다.

## 11. 파일과 해시

(2026-12-25 08:08:13 계산)

```
a567709df2f0c4f3e426f5eff497fa110e5de7ec7e2921e0fa26c7a7c6aa1c4d  run_ps_spi_v2.sh
91645b8a73404f3eb948357d9bd34f1c56cc084592500f97df76b90c2df766a8  board/ps_board_v2.py
679803b92c7468f259f289fbf449b69b2f51fc32290d6c2f00bbf9b038b6f0ee  board/ps_regs.py
147e56974554d5cc72899043cd541828b35452fabf0580db6e5d82da75c8c297  board/r_readonly.sh
d6f199bac3bd3e426c515eb1b4f2ba08006d5003a7017d531408844df72a0cbb  bm/build/libps_spi_bm.so
590f3deb850325099a7de26716e2daee092233412ed39b1a548a384647db92ee  bm/ps_spi_bm.c
1f109986a8d498d64177342a0393ad51707715e9a3e981e20266d04062555f5e  bm/ps_bm_io.c
8530d4790cb6a5625787d0d7bd263d68b7b338eedfac903db5414a0b5c4c725f  bm/ps_bm_io.h
e7fad285b5bddcfcca1ebe0aeb52ac4d5aae3e39adbbeafcc714faca2de6ea4e  bm/shim/xil_io.h
e26875a089292d34e7fc5a4265e6f800227744e7f120140d34ce4e6b336f8e42  bm/shim/xil_types.h
d4a9c71c2c4b3d5a5d376f5bc8096da93b0da9b6549abba378f677d082cf7238  bm/shim/xil_assert.h
43d50d11bd36ae58e62bc9e56701d9f1f5ae29297a6256d28fd3e35b5b167429  bm/shim/xstatus.h
1f7a82913be86d939a9b19992440fa53c4d1b8efd97fdf06c6c59ed56f1d85d9  bm/shim/xparameters.h
1596921ab28d5adee31a656785574b76031c351dd68f0923e4cfb5d94b35d0f5  bm/build_spi.sh
419cae0d00b4478183432e264a1bed3c01d5c9ff7d0e7a15d44f20691b920898  bm/fake_spi.c
0b5b94fa9bbdf11457848aade429a2e62db5ff006497de93e567a2f9a307c29f  run_ps_spi_devmeas.sh
078c99482a9a4d258f33e2bf79692d0adcf7e2c0479b0f0a9288cd643b108b9d  board/ps_spi_devmeas.py
62d5095421eda0c95ee7fd58cc64727f191869d4bbc23d45a0fcd7f81c31dda3  zcu104_demo_ps/rtl/zcu104_demo_top.v
4660d4716038c8ffc2dd11acc812671f2ac2cfdb64aa44bec0494a3c9bf0688e  zcu104_demo_ps/rtl/ps_emio_glue.v
8c8db62e4b7aa121b497b92955eff66e4d0beca2eb6063e6ad66aed1cba41c17  build/zcu104_demo_strip.bit
a741f031a008e73b8efaa3e04e7c30503bc203e4c84cc3afcd0e1db62f0a927c  build/zcu104_demo.ltx
```

업체 드라이버(바꾸지 않고 빌드에 넣은 것):

```
fcc95c9c74e39b5be0cdeee7e9a517d82c6dd05e5d3dddf24b676ec5ec1c2398  /tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/spips_v3_8/src/xspips.c
bb1a0c127a50f75710bbee3439688b00d9df18a50d454505508994bfcd3bb69c  /tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/spips_v3_8/src/xspips_options.c
```

바꾸지 않고 쓰는 것: `K/judge_auto2.py`(8e95ed0a...), `K/sweep_judge_k3b.py`, `K/make_prediction.py`, `K/wiring_judge_r3.py`, `K/prediction_k3b_v4_stage1.json`(C2), K3b 의 이미지 파일 두 개(첫 등록 12 절과 같음).

<!-- ZCU104 PS 하드 CAN 컨트롤러(CAN0)를 업체 드라이버(embeddedsw canps_v3_6, 수정 없음)로 모는 상대로 v4 칩의 can_gen.pe 와 양방향 프레임을 주고받는 보드 시험의 사전 등록 v2(sub2 12-25) -->
# 사전 등록 v2: PS CAN0 + 업체 드라이버(embeddedsw canps)와 칩 can_gen.pe 의 두 노드 버스 (v4, src 8c316b21)

상태: 최종본입니다(도장 전). 도장 전에는 보드 실행이 없습니다. 작성 시각 2026-12-25 08:05:42 KST(`date`), 125 kbit/s 로 고친 시각 2026-12-25 08:21:11 KST(`date`), 보드 실행 전입니다.
약칭: J = `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102`, P = 이 폴더(`J/GATE/v3v4_20261222/board_ps_hosts_sub2`), 첫 등록 = `P/PREREG_ps_can.md`(sha256 e1a47bcfc7d9448b51286a2c0cead37a058353a3bd06ac1d09d8ac4451917cc1, 07:43 도장). 비트·래퍼·등가 검사·안전 조건은 SPI 첫 등록 3, 6, 6a 절과 같습니다(같은 비트 27f8cb46).

## 0. 첫 등록의 멈춤

- 첫 등록대로 07:45 에 시작한 PS CAN 보드 실행은 overlay 단계에서 규칙대로 멈췄습니다(07:46). 원인은 부트 이미지입니다: 커널 로그 `zynqmp_gpd_attach_dev() domain13 request failed for node 47: -13`, `xilinx_can: probe of ff060000.can failed with error -13`(지휘 증거 폴더 `ps_can_20261225_0745/03_logs/overlay_ps_can0.txt`). node 47 = NODE_CAN_0(pmufw pm_defs.h:218)이고, PMU 펌웨어는 부트 설정에 없는 노드의 요청을 XST_PM_NO_ACCESS 로 거절합니다(pm_core.c:597-602). 그때 읽은 RST_LPD_IOU2 = 0x00010280(spi0_reset 0, can0_reset 1, i2c0_reset 1). 프레임은 오가지 않았고 칩의 결함이 아니며, 정리는 정상이었습니다(리셋 비트 복원, 3.3 V 750 mA, 재부팅 없음).
- 그래서 v2 는 **리눅스 드라이버(xilinx_can)와 overlay 를 쓰지 않습니다.** 업체의 bare-metal 드라이버 `canps_v3_6`(수정 없음)을 짧은 shim 과 함께 정적 aarch64 사용자 프로그램 `ps_can_bm` 으로 묶어 polling 으로만 씁니다(인터럽트 없음). **클럭 레지스터는 쓰지 않습니다.** 순서·대조군·안전 조건은 첫 등록과 같고, 바뀌는 것은 PS 쪽을 모는 방법과 속도입니다(아래 0a).

- **도장 전 개발 측정**(칩·버스 없음, 판정 없음; CAN0 내부 loopback 으로 125·250 kbit/s 프레임 10 개씩, `P/run_ps_can_devmeas.sh`): 08:15 ~ 08:19 에 지휘가 실행함(`J/40_BOARD_EVIDENCE_20261119/ps_can_devmeas_20261225_0815/RESULT_lines.txt`, 실행기 출력 `P/runs/can_devmeas_stdout.txt`). 첫 접근 rc 0(7 행); can0_ref 46,875,000 Hz, CAN0_REF_CTRL 0x01012000 clkact 1(3, 5 행); RST_LPD_IOU2 0x00010280 → 0x00010200 해제, 끝에 0x00010280 으로 복원하고 다시 읽어 같음(4, 6, 12 행); 125 kbit/s: 15 tq, 레지스터 brp 24(= BRP 25), 오차 0, 샘플점 0.733, 보냄 10/10, 맞게 받음 10/10, SR 0x92, ERROR-ACTIVE, TEC 0 REC 0(8 행); 250 kbit/s: 17 tq, brp 10(= 11), +0.267 %, 0.765, 10/10, 10/10, 같은 상태(9 행); clk_summary 처음과 끝 197 줄 같음(CLK_SAME, 11 행). 3.3 V 750 mA(1, 2 행). 이 측정은 칩과 버스를 쓰지 않으므로 등록 판정의 근거가 아니고, 드라이버·shim·타이밍 계산이 이 보드의 CAN0 에서 돈다는 확인일 뿐입니다.

## 0a. 속도를 125·250 kbit/s 로 하는 이유

- 이 보드의 can0_ref 는 **46.875 MHz(1500/32)** 입니다(CAN0_REF_CTRL 0x01012000; clk_summary `J/40_BOARD_EVIDENCE_20261119/ps_can_20261225_0745/03_logs/clk_before_ps_can0.txt`, `ps_spi_devmeas_20261225_0804/03_logs/clk_before.txt`). 클럭은 바꾸지 않습니다.
- tq/bit 8 ~ 25, BRP 1 ~ 256 에서: 125 kbit/s = 375 = 15 tq × BRP 25, 오차 0(샘플점 0.733), 250 kbit/s = 187 = 17 tq × BRP 11, +0.27 %(0.765), **500 kbit/s 는 가장 가까운 것이 -1.32 % 로 ± 0.5 % 안의 타이밍이 없습니다**(지휘 계산, `ps_can_bm` 의 같은 계산으로 확인). 그래서 첫 등록의 500 대신 **부트 클럭에서 오차 0 으로 만들어지는 표준 속도 125 kbit/s** 와 250 kbit/s 로 합니다.
- 실행기의 PRECHECK 는 0745 증거의 can0_ref 로 두 속도의 타이밍을 미리 계산해 둘 다 ± 0.5 % 안일 때만 통과합니다(잘못 가정한 기준 클럭이 통과하지 못하게). 판정기는 속도 이름만 바꾼 새 이름 사본 `judge_can_v2.py`(자체 시험 `CAN_SELFTEST PASS 5`)입니다.

## 1. 무엇을 보이는가

제출 RTL(v4, src 8c316b21)의 ZCU104 FPGA 에뮬레이션이 바꾸지 않은 `firmware/can_gen.pe` 로, **같은 장치 안의 PS 하드 CAN 컨트롤러(CAN0)와 업체의 드라이버(embeddedsw canps)** 와 125·250 kbit/s 에서 표준·확장 ID 프레임을 양방향으로 주고받고 오류 계수가 0 으로 남는지 봅니다. 버스는 PL 안의 두 노드 wired AND(칩 TXD 와 PS phy_tx)이고 트랜시버도 전파 지연도 없습니다. 외부 장치, 배선, 트랜시버는 시험되지 않습니다.

## 2. 칩 펌웨어, PS 쪽 프로그램

- 칩: 첫 등록 2 절과 같습니다(d5b7c23a 의 can_gen.pe, `P/board/images_i2c_can.json`, 칩 쪽 비트 타이밍 settings()).
- PS 쪽: `P/bm/ps_can_bm.c` → `P/bm/build/ps_can_bm`(이 PC 의 `/tools/Xilinx/Vitis/2023.1/gnu/aarch64/lin/aarch64-linux/bin/aarch64-linux-gnu-gcc` 12.2.0, 정적 링크, 빌드 `P/bm/build_can.sh`).
  - 드라이버: `/tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/canps_v3_6/src/` 의 `xcanps.c`, `xcanps_intr.c`(수정 없음). shim: `P/bm/shim/xil_types.h`, `xil_assert.h`, `xil_io.h`(짧게 씀), `xstatus.h`(standalone_v8_1 에서 바꾸지 않고 복사), `P/bm/ps_bm_io.c`.
  - **주소 제한:** /dev/mem 에서 CAN0 의 한 page(0xFF060000 ~ 0xFF060FFF)만 엽니다. 드라이버에는 물리 주소를 주고 shim 이 그 page 로 옮기며, page 밖 접근과 SPI0·CAN0·I2C0 밖의 주소는 거부하고 끝냅니다.
  - 시작할 때 `XCanPs_CfgInitialize`(컨트롤러 리셋, 그래서 실행마다 오류 계수 0) → 구성 모드에서 `XCanPs_SetBaudRatePrescaler`, `XCanPs_SetBitTiming` → normal 모드. 비트 타이밍은 can0_ref 실제값에서 tq/bit 8 ~ 25 와 BRP 로 요청 bit rate 의 ± 0.5 % 안, 오차가 가장 작고 샘플점이 75 % 에 가까운 것을 고릅니다(실제 bit rate 와 샘플점을 `BM_INIT` 줄에 남김). 명령: `send`(`XCanPs_Send` 뒤 ISR TXOK 를 200 ms 까지 기다림), `recv`(`XCanPs_Recv` polling), `status`(SR 의 ESTAT·ERRWRN, ECR 의 TEC·REC, ESR), `quit`(구성 모드로 멈춤).
  - 보드 쪽 순서: `P/board/ps_can_board_v2.py`(첫 등록의 `ps_can_board.py` 를 바꾸지 않고 불러 칩 올리기·프레임·기록 함수를 씀; 줄 형식과 CAN_SUMMARY 형식은 첫 등록과 같아 `judge_can_v2.py` 가 읽음). 상태는 SR ESTAT(active → ERROR-ACTIVE, passive → ERROR-PASSIVE, busoff → BUS-OFF), 계수는 ECR.
- 보드 없이 한 시험: x86 과 aarch64(Vitis 의 user-mode qemu) 두 판을 CAN0 레지스터 모형(`P/bm/fake_can.c`)에 붙여, 표준 ID 0x123 이 IDR 0x24600000, 확장 ID 0x1ABCDEF5 가 IDR 0xD5F9BDEA(xcanps_hw.h 의 ID1/SRR/IDE/ID2 배치), 데이터 01 02 03 04 가 DW1 0x01020304(첫 byte 가 위 8 bit)로 쓰이고, 모형이 낸 확장 프레임이 ID·데이터 그대로 읽히는 것을 확인했습니다(`P/bm/build/build_can.out`). 46.875 MHz 기준에서 125 kbit/s 는 15 tq, BRP 25, 샘플점 0.733, 250 kbit/s 는 17 tq, BRP 11, +0.267 %, 0.765(내부 loopback 모드 포함, `P/bm/build/build_can.out`). 실제 하드웨어의 동작은 보드에서 처음 봅니다.

## 3. 순서 (`P/run_ps_can_v2.sh`, 쓰기만 함, 실행 안 함)

1. 첫 등록과 같은 안전 조건(파일 sha 대조, 소유 표시, 3.3 V 감시, boot_id 감시와 재부팅 시 손대지 않음, 핀 관문 앞뒤, zcu_exec 만; `P/ps_common.sh`).
2. 비트 `loadon`, 칩 가드. device tree 의 can@ff060000 이 `disabled` 가 아니면 멈춤(리눅스가 CAN0 를 쓰지 않아야 함).
3. clk_summary 와 CAN0_REF_CTRL 을 남기고 can0_ref 실제값을 읽음. CAN0_REF_CTRL 의 clkact 가 0 이면 멈춤(클럭은 쓰지 않음).
4. RST_LPD_IOU2 의 CAN0 비트(bit 7)가 1 이면 `ps_regs_i2c_can.py release-can0`(그 비트만 0, 확인, 다르면 되돌림). 정리 때 `restore V0`.
5. 125, 250 kbit/s 각각: 칩을 그 속도 설정으로 올림(preset 9) → `ps_can_bm` 을 그 속도로 시작 → 20 프레임씩 양방향(첫 등록 3 절 4 와 같은 프레임) → 끝에 SR·ECR. `ps_can_bm` 이 시작하지 못하면(bit rate ± 0.5 % 안의 타이밍 없음 등) 멈춤.
6. 대조군 C1: 칩 125 kbit/s, PS 250 kbit/s, 4 프레임. C2: 칩을 올리되 hart 를 멈춘 채, 새 `ps_can_bm`(계수 0)으로 한 프레임, 1 s 뒤 계수.
7. 끝: clk_summary 를 처음과 대조(이 시험은 클럭을 쓰지 않으므로 같아야 함, 다르면 결과에 적음), preset 0, 칩 정지, 리셋 비트 복원, idle 비트, 소유 표시 제거, 핀 관문.

## 4. 예측

- 칩 쪽 연결 시뮬레이션(PS 쪽은 규격 모형 노드): 250 kbit/s 는 첫 등록 4 절(`P/sim/run_071825.log` 79-83 행), 125 kbit/s 는 같은 시험에 125 를 더한 `test_ps_can_gen_125k`(linux-mini 코어 19, 커밋 트리 git archive): 칩→PS 표준 0xf0·확장 0x1abcdef5 모두 CRC 맞음, PS→칩 두 프레임 모두 ACK, `passed`(`P/sim/run_081038c19_can125.log` 21-25 행).
- **예측:** 두 속도 모두 40 프레임이 맞고(칩 → PS: PS 가 ID·데이터를 그대로 받고 칩 기록 0x81, PS → 칩: TXOK 이고 칩 기록 0x01), SR ESTAT active, TEC 0, REC 0 입니다. Xilinx CAN IP 고유의 동작은 이 예측에 들어 있지 않습니다(첫 등록 4 절의 KD240 메모와 같음). 대조군은 시뮬레이션하지 않았습니다.

## 5. 판정 (`P/judge_can_v2.py`, 자체 시험 `CAN_SELFTEST PASS 5`)

첫 등록 5 절과 같고 속도만 125·250 입니다: 각 속도 40 프레임 모두 맞음 + ERROR-ACTIVE + TEC 0 REC 0; C1 은 맞은 프레임이 전부가 아니거나 계수가 0 이 아님; C2 는 TEC > 0. 마지막 줄 `CAN_JUDGE PASS` 가 본 판정입니다. FAIL 은 그대로 공개하고, 결과를 본 뒤 기준을 바꾸지 않습니다.

## 6. 말할 수 있는 것과 없는 것

- 말할 수 있음: "같은 장치 안의 PS 하드 CAN 컨트롤러와 업체의 드라이버(embeddedsw canps)가, 바꾸지 않은 can_gen.pe 와 125·250 kbit/s 에서 표준·확장 프레임을 양방향으로 주고받았고 오류 계수는 0 이었다(두 노드, PL 안 버스)."
- 말할 수 없음: 리눅스 드라이버, 트랜시버, 버스 배선, 전파 지연·동기화 여유가 있는 실제 버스, 외부 장치, 실리콘.

## 7. 파일과 해시

```
8a899b4677f73fed02ece078dddf2ecbd2abd5881ed6e377cd541398e3cad2b5  run_ps_can_v2.sh
c8c1b9fc2505bb77a0614d7d7d7d137035c4f98cd37aeb0eaf98953f847e55c0  ps_common.sh
d4bf509da93084426f085410e313589d6eebaa7b06fb32612846024a44f06f7f  judge_can_v2.py
3f2d98c130dcb25a9efb2c67090a49cd77e3cfaea79aecb049130391f73a8d7b  board/ps_can_board_v2.py
bc8c9715441dfb8dd187be942be73bfa7628ab1f04fd6657e3f77ce1026dd375  board/ps_can_board.py
8846e415b3399c3bb0739da7ae69c5562b3a2b7c054be91f83ed04a66af6ec85  board/ps_regs_i2c_can.py
1fffa19d108dd0893e2fc3526dd1fb7310528804d0839e3fc4ed0593a12fc070  board/images_i2c_can.json
804f4ad199a8474fc6f4f3186849a30df1821dc36ed0cb78a533da254d22218c  board/make_images_i2c_can.py
213d09d814cfead431865cc7dc24ca1fc43d6ccc9237286ad6eae79487c72a57  bm/build/ps_can_bm
b80ec131142229c8c93a34cf80696258ca2e31511e334023f32376a7b6b4c8d0  bm/ps_can_bm.c
1f109986a8d498d64177342a0393ad51707715e9a3e981e20266d04062555f5e  bm/ps_bm_io.c
8530d4790cb6a5625787d0d7bd263d68b7b338eedfac903db5414a0b5c4c725f  bm/ps_bm_io.h
e7fad285b5bddcfcca1ebe0aeb52ac4d5aae3e39adbbeafcc714faca2de6ea4e  bm/shim/xil_io.h
e26875a089292d34e7fc5a4265e6f800227744e7f120140d34ce4e6b336f8e42  bm/shim/xil_types.h
d4a9c71c2c4b3d5a5d376f5bc8096da93b0da9b6549abba378f677d082cf7238  bm/shim/xil_assert.h
43d50d11bd36ae58e62bc9e56701d9f1f5ae29297a6256d28fd3e35b5b167429  bm/shim/xstatus.h
1f7a82913be86d939a9b19992440fa53c4d1b8efd97fdf06c6c59ed56f1d85d9  bm/shim/xparameters.h
f054a186a478f4fe43eab591ba13cc45f334e7b8e674037540159a1300df33ad  bm/build_can.sh
2747a2f171a0d5027b3aade94c1371d2cc690db7f0d4f027a5b8ea71a867845b  bm/fake_can.c
6a1f66ed28e8110cd9485e0267c836819fc1bba68c79e855daab38828f3d1286  bm/build/build_can.out
60e91a0ba91bc5e68d7bb51f5c32e68dc9740a75c4cd72bdea2dbc65e44c1be4  run_ps_can_devmeas.sh
89162b2dd7bfcd886675fb6d1891545d50f9e1cbbba82491e36623d311206da3  board/ps_can_devmeas.py
10bca39ba75d005dbe6a2aa361b410727b5fa463a53ea18333fe89751f6579c7  sim/test_ps_can_gen.py
d3c029cab39e51516eb2c2af836ca61bdb4b25c1ad351bfb6b5ebf65262a1351  sim/run_sim_tip_core.sh
fd2b6bc3b3b5d16fdfd49257c199ae97849feb97a8d0bb64f0cb665c07e89df3  sim/run_081038c19_can125.log
62d5095421eda0c95ee7fd58cc64727f191869d4bbc23d45a0fcd7f81c31dda3  zcu104_demo_ps/rtl/zcu104_demo_top.v
4660d4716038c8ffc2dd11acc812671f2ac2cfdb64aa44bec0494a3c9bf0688e  zcu104_demo_ps/rtl/ps_emio_glue.v
8c8db62e4b7aa121b497b92955eff66e4d0beca2eb6063e6ad66aed1cba41c17  build/zcu104_demo_strip.bit
a741f031a008e73b8efaa3e04e7c30503bc203e4c84cc3afcd0e1db62f0a927c  build/zcu104_demo.ltx
```

업체 드라이버(바꾸지 않고 빌드에 넣은 것):

```
6f847140843d3f338b9cb3fb73e26f9bf95a74779f62f885ad7b1839a8c6916b  /tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/canps_v3_6/src/xcanps.c
fea657c174f3e636eb2e272f853af167af217352cf2da74263d6a4deaccb1a48  /tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/canps_v3_6/src/xcanps_intr.c
```

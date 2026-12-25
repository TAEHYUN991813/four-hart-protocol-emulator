<!-- ZCU104 PS 하드 SPI0(spidev)를 v4 칩의 호스트로 써서 K3b 자체 탐색을 다시 하는 보드 시험의 사전 등록(sub2 12-25) -->
# 사전 등록: PS SPI0 + spidev 를 호스트로 한 K3b (v4, src 8c316b21)

상태: 지휘 검토를 거친 최종본입니다(도장 전). 도장을 찍기 전에는 보드 실행이 없습니다. 작성 시작 2026-12-25 03:47 KST(`date`), 보드 실행 전입니다.
약칭: J = `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102`, P = 이 폴더(`J/GATE/v3v4_20261222/board_ps_hosts_sub2`), K = `J/GATE/v3v4_20261222/board_k3b_v4_20261224`(K3b v4 의 판정기·도구), W = `J/07_WT/v4_pelper_20261222`(v4 src 8c316b21 트리). 배경 검토: `P/REVIEW_ps_hosts.md`.

## 1. 무엇을 보이는가

제출 RTL(v4, src tree 8c316b21, RTL_REV 0x10)의 ZCU104 FPGA 에뮬레이션이, 우리가 만들지 않은 호스트, 곧 Zynq UltraScale+ PS 의 하드 SPI 컨트롤러(SPI0, Cadence IP)와 표준 리눅스 드라이버(spi-cadence + spidev)와 **읽은 것을 그대로 되쓰는 평범한 사용자 프로그램**을 상대로:

- 1 단계: 호스트가 직접 잰 통과 범위(창, offset 단위 칩 clock 20 ns)와
- 2 단계: 칩이 `spi_device_pel_auto2.pe`(바꾸지 않음)로 스스로 찾은 lo, hi, offset 이

**같은지**만 판정합니다. 신호는 PL 안(EMIO)에서만 오가고 칩 밖으로 나가지 않습니다.

## 2. 예측을 두지 않는다

- Cadence SPI 가 MISO 를 읽는 순간(SCK edge 대비)에 대한 문서 근거를 이 PC 에서 찾지 못했습니다(UG1085 원문, 리눅스 spi-cadence 소스 모두 로컬에 없음). 그래서 **창의 위치나 폭에 대한 사전 예측을 등록하지 않습니다.** 추정치를 예측으로 등록하지 않습니다.
- 판정은 K3b 와 같은 구조입니다: 1 단계의 측정에서 `K/make_prediction.py`(바꾸지 않음)가 만든 파일을 2 단계 판정기 `K/judge_auto2.py`(8e95ed0a, 바꾸지 않음)가 씁니다. 그 파일은 같은 배선에서 잰 값이지 추정이 아닙니다(K3b v4 등록 `K/PREREG_k3b_v4.md` 16, 70, 88 행과 같은 방식).
- 1 단계와 2 단계에 공통으로 들어가는 칩 발사기의 offset 눈금 오차는 이 시험으로 드러나지 않습니다(K/PREREG_k3b_v4.md 110 행과 같음).

## 2a. 칩 자체 탐색의 한계와 기준 클럭 (시뮬레이션에서 본 것, 예측이 아님)

- **214 MHz 에서 /128 은 비트당 29.9 clock 입니다. 시뮬레이션에서 칩은 모든 읽기를 한 비트 늦게 돌려주었고 맞은 회차가 하나도 없었습니다. 이 속도는 이 펌웨어(`spi_device_pel_auto2.pe`)가 다루는 범위 밖이므로, 느린 두 분주비가 모두 범위 안에 들도록 기준 클럭을 낮춥니다.**
  - 근거: `P/sim/run_043632.log` 94 행(offset -16 ~ +12 의 읽기 `00 52 ad 61 9e`, 바이트 흐름 전체가 한 비트 늦음), 126 행(결과 `00 00 00 00 00 00 00 02 7e 00`, bitmap 0), 153-154 행(시험 실패).
  - 같은 실행에서 214 MHz /256(0.836 MHz, 비트당 59.8 clock)은 통과했습니다: 칩이 찾은 lo -29, hi +29, offset 0 이 고정 offset 훑기(-30 실패, -29·+29 통과, +30 실패)와 같았고, PEL_R 59.828 clock, 모형 SCK 59.814 clock 이었습니다(같은 로그 67, 69, 74, 75 행). 시뮬레이션 결과로 둡니다.
  - 시뮬레이션에서 본 상한은 비트당 29.9 clock 과 48 clock 사이입니다(48 clock 근처는 134 MHz 실행 결과로 채움). 관찰일 뿐 예측이 아닙니다. 이전 G474 보드 시험의 가장 빠른 속도는 1.125 MHz(44.4 clock)였습니다.
  - 다른 시뮬레이션의 예비 값(지휘 전달, 다른 세션의 폴더, 확정 전): 같은 펌웨어를 G474 꼴 호스트 모형으로 비트를 줄여 가며 세 번씩 돌리면, **비트가 35.8 clock(103 tick, 1.40 MHz)보다 짧으면 창의 끝을 틀리게 찾습니다.** 103 tick 은 두 끝이 맞고 102 tick 부터 틀립니다(`J/GATE/v3v4_20261222/board_nolauncher_20261225/sim/out/speed_1.txt` 10, 11 행, `speed_2.txt`, `speed_3.txt`, 표 `sim/table_speed.py`). 29.9 clock 의 실패는 이 한계와 맞습니다. 134 MHz /128 의 약 48 clock 은 그보다 약 12 clock 위입니다.
- overlay 가 SPI0_REF 를 134 MHz 로 요청합니다(`P/overlay/ps_spi0.dts`: `assigned-clocks = <&zynqmp_clk 58>`, `assigned-clock-rates = <134000000>`; clock id 58 은 `/tools/Xilinx/Vitis/2023.1/data/system-device-tree-xlnx/device_tree/data/kernel_dtsi/2022.2/include/dt-bindings/clock/xlnx-zynqmp-clk.h` 70 행). 그러면 BR6 = /128 ≈ 1.05 MHz(약 48 clock), BR7 = /256 ≈ 0.52 MHz(약 96 clock)입니다.
- **미리 정한 대체 규칙:** overlay 뒤 읽은 spi0_ref 가 **120 ~ 144 MHz 이면 두 속도**(/128 = 비트당 44.4 ~ 53.3 clock, /256 = 88.9 ~ 106.7 clock)를 하고, **그 밖이면 /256 한 속도(BR7)만** 합니다. (리눅스 5.4 의 zynqmp 분주기는 두 분주를 따로 반올림하므로 134 MHz 요청이 125 MHz(1500/6/2)에 떨어질 수 있다는 것이 지휘의 코드 읽기 추정입니다. 실측 아님.) 이때 명령은 `7 F37 7 R 7`, 훑기와 분포도 BR7 만이고, 예측 파일은 `P/make_prediction_one.py`(K 의 `make_prediction.py` 함수를 바꾸지 않고 불러 BR7 만 씀)로 만듭니다. 보드 결과를 본 뒤 속도를 고르지 않습니다.
- **SPI0 만 바뀌었음을 기록:** overlay 앞, overlay 뒤, overlay 를 뗀 뒤에 SPI0_REF_CTRL(`ps_regs.py read`)과 clk_summary 전체를 남깁니다. spi0 줄(spi0_ref, 그리고 spi0 에 딸린 것) 밖의 어느 클럭이라도 rate 가 바뀌었으면 멈춥니다(비교 스크립트가 다른 줄을 이름과 rate 로 대조).

## 2b. 연결 시뮬레이션 결과 (SPI0_REF 133.9 MHz, 판정 기준은 8 절과 같은 ± 1 clock)

| 속도 | 비트당 clock(모형 SCK / 칩 PEL_R) | 칩이 찾은 lo, hi, offset | 고정 offset 훑기(8 회 읽기) | 근거 |
|---|---|---|---|---|
| /128 (BR6) | 47.795 / 47.785 | -23, +23, 0 | -24 실패, -23 통과, +23 통과, +24 실패: 두 끝이 정확히 같음 | `P/sim/run_051106.log` 151, 153-159 행 |
| /256 (BR7) | 95.590 / 95.609 | -47, +47, 0 | -49 실패, -48 실패, -47 통과, +47 통과, +48 통과, +49 실패: 훑기의 창 -47 ~ +48, 칩과 아래 끝 같음, 위 끝 1 clock 차이(± 1 안) | 같은 로그 67, 69-73 행; -49·+49 는 `P/sim/run_061213.log`(PS SWEEP ... edges run 두 줄) |

- 두 속도 모두 칩의 48 회 판정이 호스트가 읽은 것과 같았습니다(시험 안의 첫 assert, 같은 로그). /256 의 위쪽 끝은 훑기에서 +48 이 통과해 칩의 +47 과 적어도 1 clock 다릅니다. 시뮬레이션 시험은 처음에 두 끝이 정확히 같기를 요구해 실패로 적혔고(98-99 행), 등록 판정과 같은 ± 1 clock 규칙으로 보려고 -49, +49 를 따로 훑었고 둘 다 실패했습니다. 그래서 훑기의 창은 -47 ~ +48 이고 칩의 -47 ~ +47 과 ± 1 clock 안에서 같습니다.
- 같은 실행의 FLIP, preset 0 대조군, I2C·CAN smoke 는 시간 때문에 멈췄고(161-166 행의 failed 는 중단된 것) 결과가 없습니다.
- 125 MHz(지휘 추정 반올림 값, linux-mini `~/jane_sim/ps_hosts_sub2/061213/run.log`, 끝나면 `P/sim/run_061213.log`):
  - /128(51.2 clock, PEL_R 51.207): 칩 lo -25, hi +24, offset -1, 훑기 -27·-26 실패, -25·+24 통과, +25·+26 실패로 두 끝이 정확히 같음(시험 통과).
  - /256(102.4 clock, PEL_R 102.406): 칩 lo -51, hi +50, offset -1 로 창이 탐색 범위 -64 ~ +60 안에 듭니다. 훑기(8 회 읽기): -53·-52 0/8, **-51 6/8**(끝에서 일부만 통과), +50·+51 8/8. 도장 시각에 +52 는 아직 돌고 있었고 결과는 RESULT 에 적습니다. 보드의 1 단계는 48 회 모두 맞아야 통과이므로 -51 같은 끝은 실패로 셀 수 있고, 그만큼 칩과 1 clock 갈릴 수 있습니다(등록 판정의 ± 1 clock 안). 두 속도 규칙(120 ~ 144 MHz)은 이 결과와 상관없이 고정입니다.

## 3. 비트와 적재 전 관문

- 래퍼: `P/zcu104_demo_ps/rtl/zcu104_demo_top.v`(K3b 비트 래퍼의 사본 `P/wrapper_base/` 에 preset 7 = PS SPI0, 8 = PS I2C0, 9 = PS CAN0 추가)와 `P/zcu104_demo_ps/rtl/ps_emio_glue.v`. src/ 와 저장소는 바꾸지 않습니다.
- PL 안 선 모형: 칩 핀은 지금 래퍼의 모형 패드처럼 wired AND 이고 놓인 선은 1(pull-up) 입니다. 다만 **컨트롤러가 SCK 를 놓는 동안 SCK 는 0 으로 읽힙니다(pull-down 이 달린 선처럼). 드라이버는 고치지 않습니다.** 이것이 없으면 리눅스가 메시지마다 컨트롤러를 켜고 끌 때 메시지마다 SCK 오름·내림 한 쌍이 더 생기고, 첫 연결 시뮬레이션이 그렇게 실패했습니다(`P/sim/run_040016.log` 93-94 행: 칩 판정과 호스트 읽기가 다름). 이 선 모형도 원래 핀 구동을 바꾸지 않습니다(아래 등가 검사).
- preset 0 ~ 6 이 지금과 같다는 증명: `P/equiv/make_equiv.sh`(yosys 0.9, PS·칩·ILA·Xilinx 원시 셀을 블랙박스 경계로 펼쳐 비교, 플립플롭도 D/Q 로), 결과는 아래 줄. 선 모형을 고친 뒤의 RTL 로 다시 돌린 결과입니다.
- 비트: `P/build/zcu104_demo_strip.bit` md5 `27f8cb46d04fdf56971295d73a0d15ff`, sha256 `8c8db62e4b7aa121b497b92955eff66e4d0beca2eb6063e6ad66aed1cba41c17`(`P/build/bit_md5.txt`), ltx `P/build/zcu104_demo.ltx`(ILA probe `ila_oe_or_ps` 있음). 빌드 2026-12-25 05:36 ~ 05:57, 이 PC 코어 8·9, -jobs 2, MemoryMax 24G(`P/build/built_from.txt`, 빌드 폴더 `J/02_FPGA_BUILD/zcu104_demo_v4ps_8c316b21_y03`).
- 적재 허용 목록용 한 줄 증거(원본 다섯 파일과 그 밖):
  - `P/build/bank_ports.txt:1` `BANK67 0 BANK68 0`
  - `P/build/bitgen_props.txt:1` `BITSTREAM.CONFIG.UNUSEDPIN Pullnone`
  - `P/build/strip.out:2` `OK: design stays out of the damaged area`
  - `P/build/contention.txt:33` `CONTENTION_CHECK PASS: 0 violations, 23 protected pairs, 4 USB turnaround pairs (fw idle,g5b, presets [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], bits map1c,k3b,health_input,idle, limit 100 ohm)`
  - `P/build/emio_rows.txt:1` `EMIO_ROWS_GE240 0`
  - `P/build/emio_rows.txt:3` `UNROUTED 0`
  - `P/build/route_two.out:161` `TIMING WNS=3.976 WHS=0.014` (최종 배선), 보고서 `P/build/timing_summary_e3.rpt` 141 행(WNS 3.976, WHS 0.014, 실패 끝점 0). `P/build/timing_summary.rpt` 는 첫 배치(WNS 5.379 / WHS 0.006)의 것이라 판정에 쓰지 않습니다.
  - `P/build/oe_check_e3.txt:17` `OE_CHECK PASS ports CONST_HIZ 5 ALWAYS 1 LIVE 7 INPUT 3 driven {{j55_io[6]} {j55_io[7]} j87_3 j87_4 j87_6 j87_8 j87_cantx j87_rd} outside allowed {}`
  - `P/equiv/equiv_result.txt:2` `EQUIV preset<7 SUCCESS!`
  - `P/equiv/equiv_result.txt:4` `EQUIV preset<8 FAIL!`
  - `P/equiv/equiv_result.txt:6` `EQUIV header pins, every preset 0..15: SUCCESS!`
- 위 한 줄이 하나라도 없으면 보드 실행을 하지 않습니다.

## 4. 보드 0 단계: 읽기만 (쓰기 없음)

- **모든 보드 명령은 기존 단일 경로 zcu_exec 로만 보냅니다**(`J/GATE/v2_20261220/zcu104_g_y03/zcu_exec_y03.sh`: `loadon <원격 비트> chip <지도>`, `mmio <원격 폴더> <명령>`). `mmio` 는 보드 쪽 `board_side.sh` 가 root 로, 보드 잠금 아래에서, 상태가 "이번 부팅에 이 경로로 올린 칩" 일 때만 실행합니다(`J/BOARD_STAGE_PIPELINE/zcu_exec/board_side.sh` 50-62 행). 따로 ssh 로 `sudo`·`devmem` 을 치지 않습니다.
- 그래서 0 단계는 **새 비트를 올리기 전, 그때 올라가 있는 칩 비트 상태에서** `mmio` 로 읽습니다. 상태가 칩이 아니면(`BS_MMIO_REFUSE`) 지휘가 허용 목록의 칩 비트를 `loadon` 한 뒤 읽습니다.
- 레지스터 접근은 `P/board/ps_regs.py` 한 파일로만 합니다(표준 라이브러리, /dev/mem mmap). 허용 주소를 파일 안에 고정합니다: 읽기 `0xFF5E0238`(RST_LPD_IOU2), `0xFF5E007C`(SPI0_REF_CTRL), `0xFF5E0084`(CAN0_REF_CTRL), `0xFF5E0120`(I2C0_REF_CTRL). 쓰기는 `0xFF5E0238` 하나뿐이고 다른 주소는 거부합니다. 하위 명령: `read`, `release-spi0`, `restore <V0>`.
- 읽기 묶음 `P/board/r_readonly.sh`(R0 ~ R7, 아래)를 `mmio ps_hosts bash r_readonly.sh` 로 한 번 돌리고 출력을 `03_logs/r_readonly.txt` 에 남깁니다.

```
R0  boot_id, uptime                                      # 시작 boot_id 기록
R1  uname -a; /proc/config.gz 에서 SPI_CADENCE SPI_SPIDEV I2C_CADENCE EEPROM_AT24 CAN_XILINXCAN CAN_DEV OF_OVERLAY OF_CONFIGFS ZYNQMP_FIRMWARE_DEBUG RESET_ZYNQMP
    lsmod; /lib/modules/$(uname -r)/kernel/drivers/{spi,i2c/busses,net/can,misc/eeprom}
R2  /proc/device-tree/__symbols__ 의 spi0 i2c0 can0; /sys/kernel/config/device-tree/overlays 유무
R3  /proc/device-tree/amba/{spi@ff040000,i2c@ff020000,can@ff060000}/status; /sys/bus/platform/devices 의 ff040000 ff020000 ff060000
R4  python3 ps_regs.py read        # RST_LPD_IOU2(SPI0 bit 3 = 0x8, CAN0 bit 7 = 0x80, I2C0 bit 9 = 0x200; 1 = 리셋 중), 세 REF_CTRL(CLKACT bit 24)
R5  /sys/kernel/debug/clk/clk_summary 의 spi0 i2c0 can0 lsbus 줄; /sys/kernel/debug/zynqmp-firmware 유무
R6  python3 -c "import pynq; print(pynq.__version__)"
R7  dmesg 의 cdns spi i2c can zynqmp 줄 마지막 50 개
```

- 레지스터 주소와 비트의 근거: `/tools/Xilinx/Vitis/2023.1/data/embeddedsw/lib/sw_apps/zynqmp_pmufw/src/crl_apb.h` 17 행(CRL_APB 0xFF5E0000), 558(SPI0_REF_CTRL +0x7C), 562(CLKACT 0x01000000), 600(CAN0_REF_CTRL +0x84), 1058(I2C0_REF_CTRL +0x120), 2142(RST_LPD_IOU2 +0x238), 2190(I2C0 0x200), 2198(CAN0 0x80), 2214(SPI0 0x8).
- **멈춤 조건(0 단계):** `CONFIG_SPI_CADENCE` 와 `CONFIG_SPI_SPIDEV` 가 y/m 이 아님, configfs overlay 폴더 없음, spi@ff040000 노드 없음, `ps_regs.py read` 실패 중 하나라도 해당하면 멈추고 보고합니다.

## 5. 보드 1 단계: 리셋 해제 (R4 에서 SPI0 리셋이 걸려 있을 때만)

이 시험(SPI)은 SPI0 비트만 다룹니다. I2C0, CAN0 비트는 그 시험의 등록에서 다룹니다. 새 비트를 `loadon` 한 뒤, overlay 앞에서 합니다.

```
zcu_exec_y03.sh mmio ps_hosts python3 ps_regs.py read            # V0 = RST_LPD_IOU2, 03_logs/reset.txt
zcu_exec_y03.sh mmio ps_hosts python3 ps_regs.py release-spi0    # 쓰는 값 = V0 & ~0x00000008 하나, 쓴 뒤 다시 읽어 확인
# 되돌리기(시험 뒤, overlay 를 뗀 다음에만)
zcu_exec_y03.sh mmio ps_hosts python3 ps_regs.py restore <V0>    # 다른 비트가 지금 값과 같을 때만 V0 을 씀(bit 3 만 다를 수 있음)
```

- `release-spi0` 은 bit 3 만 0 으로 만듭니다. 쓴 뒤 읽은 값이 `V0 & ~0x8` 이 아니면 즉시 `V0` 을 다시 쓰고 실패로 끝납니다.
- `restore` 는 인자 V0 이 지금 값과 bit 3 외에 같을 때만 씁니다. 다르면 거부합니다.
- SPI0_REF_CTRL 의 CLKACT 는 직접 쓰지 않습니다. 드라이버가 CCF 로 켭니다(검토서 a-4). 프로브 뒤 R4·R5 를 다시 읽어 기록하고, 꺼져 있으면 멈춥니다.

## 6. 재부팅 감시와 VADJ

- 각 단계 앞뒤로 `boot_id` 를 읽어 R0 과 비교합니다. **바뀌었으면(커널 패닉 뒤 재부팅 등) 그 자리에서 모든 시험을 멈추고 지휘에게 보고합니다.** 이유: 재부팅하면 FSBL 이 VADJ 를 1.2 V 로 켭니다. 카메라 세션에 VADJ 를 끈 채로 두기로 약속했습니다. **이 시험은 VADJ 를 어떤 방법으로도 건드리지 않습니다**(PMBus 쓰기 없음).
- 패닉이면 `kernel.panic=10` 으로 약 43 s 뒤 재부팅됩니다(`~/llm-wiki/wiki/concepts/zynq-linux-board-debug-traps.md` 28 행). ssh 가 끊기면 같은 처리입니다.

- 지휘 확인(12-25 06:10): 보드의 `/boot/boot.py` 는 꺼져 있어 재부팅해도 손상 구역을 쓰는 비트를 올리지 않습니다. 남는 위험은 VADJ 가 1.2 V 로 켜지는 것이고 위 멈춤 규칙이 그것을 다룹니다(`~/llm-wiki/raw/jane/director_20261225/zcu104_bootpy_0610.txt`).
- **재부팅으로 멈출 때는 아무것도 하지 않습니다:** 실행기는 overlay 제거, 리셋 비트 복원, idle 비트 적재를 하지 않고 그대로 끝나며, 보드 소유 표시(`/tmp/jane_zcu104.owner`)도 남깁니다(`P/run_ps_spi.sh` 의 `NOCLEAN`).

## 6a. 보드 소유, 전류, 핀 관문, 파일 대조 (`J/GATE/v3v4_20261222/board_launcher_compare_20261225/run_cmp.sh` 를 따름)

- 시작할 때 `/tmp/jane_zcu104.owner` 를 만들고 정리할 때 지웁니다(run_cmp.sh 52, 68 행과 같음). 다른 실행기가 끼어들지 못합니다.
- 3.3 V 전류(hwmon1 curr2)와 VCCINT(hwmon0 curr2), PL 온도를 60 초마다 `03_logs/current.tsv` 에 남깁니다(run_cmp.sh 54 행과 같은 명령). 비트 적재 앞뒤에 한 줄씩 `RESULT_lines.txt` 에 적습니다. **3.3 V 가 1,100 mA 를 두 번 잇달아 넘으면 다음 단계 경계에서 멈춥니다**(카메라 세션에서 보드를 넘겨받은 조건).
- 핀 관문 `pin_gate_y03.sh gate` 를 비트 적재 전과 정리 뒤에 돌립니다(run_cmp.sh 71, 129 행). 앞의 관문이 실패하면 멈춥니다.
- 실행 전에 12 절 해시 표의 sha256 과 실제 파일(실행기, 보드 스크립트, overlay, RTL, 비트, ltx)을 대조하고, 하나라도 다르면 멈춥니다(run_cmp.sh 34-37 행과 같은 방식).

## 7. 보드 2 단계: 비트, overlay, 시험

순서와 파일은 `P/run_ps_spi.sh`(쓰기만 함, 실행 안 함)가 정합니다.

1. zcu_exec 경로로 새 비트 적재(K3b 와 같은 `loadon`). 칩 가드.
2. overlay 적용(mmio 로 `ps_overlay.sh apply ps_spi0`: `mkdir /sys/kernel/config/device-tree/overlays/ps_spi0` 후 dtbo 를 씀). 확인: `ls /dev/spidev*`, `dmesg | tail`(cdns-spi 프로브, mode fault 없음).
3. 배선 확인(K3b 4.6 과 같음): `pel_sweep_g474` 이미지, offset 0, preset 7, 한 명령. 48 회 모두 `00 a5 5a c3 3c` 이면 WIRING PASS(`K/wiring_judge_r3.py`, 바꾸지 않음). 실패면 배선 문제로 기록하고 멈춥니다(K3b 결과가 아님).
   - 같은 단계에서 정보로 한 번: ILA(래퍼의 probe0 이 preset 7 ~ 9 에서 칩 P0 ~ P7 을 봄)를 CS 하강에 걸어 5 byte 전송 하나의 SCK 하강 40 개 사이 간격(clock 단위)을 `04_capture_data/sck_edges.csv` 와 `03_logs/sck_intervals.txt` 에 남깁니다. Cadence SPI 가 byte 사이에 SCK 를 늘이는지(지휘 추정, 미확인) 보는 기록이고 판정 기준은 바꾸지 않습니다.
4. 1 단계 훑기: 같은 이미지로 offset -64 ~ +60 을 1 clock 씩(125 개), 두 속도(아래). offset 마다 한 명령(48 회 읽기). `K/sweep_judge_k3b.py`, `K/make_prediction.py`(바꾸지 않음)로 창과 예측 파일. 거부(틈, 범위 끝, 읽지 못한 offset)면 2 단계를 하지 않고 그대로 보고합니다.
5. 2 단계: `pel_auto2` 이미지, 명령 순서 `6 7 F37 6 R 6 R 7`(K3b 와 같음). 판정 `K/judge_auto2.py <log> <4 의 예측 파일>`, 기본 `--min-repeat 1000`.
6. 대조군(아래 9 절).
6a. 정보(판정 뒤, 판정과 별개): 속도마다 2 단계 탐색을 50 번 더 하고(`6` 또는 `7` 만, FLIP·R 없음) lo, hi, offset 의 분포를 `03_logs/spread.txt` 에 남깁니다.
7. 정리: preset 0, 칩 정지, `rmdir .../overlays/ps_spi0`, (5 절에서 썼다면) `ps_regs.py restore <V0>`, boot_id 확인, idle 비트.

### 7.1 속도

- overlay 가 SPI0_REF 를 134 MHz 로 요청하고(2a 절), 그 뒤 clk_summary 의 spi0_ref 실제값을 읽습니다. 120 ~ 144 MHz 밖이면 2a 절의 대체 규칙(BR7 한 속도)입니다(`P/run_ps_spi.sh` 156-157 행).
- 판정기와 예측 도구가 `BR6`, `BR7` 두 이름만 읽으므로(K/sweep_judge_k3b.py 18 행 `AUTO2 BR%d`, K/make_prediction.py 20 행) 두 속도를 씁니다. `BR6` = spidev `speed_hz` = (R5 의 spi0_ref 실제값) / 128, `BR7` = / 256. G474 의 BR6:BR7 = 2:1 과 같은 비입니다. 이름은 꼬리표일 뿐이고 실제 SCK 는 `03_logs/sck.txt` 에 따로 적습니다(R5 값 / 분주비).
- 칩이 잰 SCK 주기도 정보로 남깁니다: 명령이 끝날 때마다 칩의 PEL_R(0x34, 발사기 주기 추정, 정수 clock mod 256 과 /256 소수; `W/docs/architecture.md` 204 행)을 읽어 `03_logs/pel_period.txt` 에 적습니다. 판정에 쓰지 않습니다.

### 7.2 호스트 프로그램

- `P/host/ps_spi_k3b.py`(보드에서 실행, 표준 라이브러리만, spidev ioctl): `main_autooff2.c`(W/fpga/zcu104_demo/g474_spi_master/main_autooff2.c)의 순서를 그대로 합니다. 잠금 읽기 5 byte, 약 2 ms, 48 회의 (읽기 5 byte `80 00 00 00 00`, 약 100 us, 읽은 4 byte 를 되쓰기 `00 xx xx xx xx`, 약 100 us), 결과 읽기 10 byte, `R` 이면 같은 결과 읽기 1000 회, `F kk` 면 그 회차 되쓰기의 첫 byte 비트 0 을 뒤집음. 출력 줄은 G474 와 같은 형식(`AUTO2 BR<b> k=.. R: .. W: ..`, `RESULT:`, `REPEAT n=1000 diff=..`)이라 판정기를 바꾸지 않습니다.
- 칩은 CS 가 491 us 이상 높으면 탐색을 처음부터 다시 합니다(W/fpga/zcu104_demo/pel_auto/README.md 16, 84 행). 사용자 프로그램이라 전송 사이 간격이 길어질 수 있으므로, 프로그램이 매 전송 사이의 간격(앞 ioctl 끝 ~ 다음 ioctl 시작, `time.monotonic_ns`)을 재서 명령마다 `GAPMAX_US` 를 찍습니다.
- 사용자 공간에서 잰 간격에는 ioctl 안의 커널 시간(CS 를 내리기 전과 올린 뒤)이 들어가지 않으므로 실제 CS high 는 그보다 깁니다. 그 몫으로 약 190 us 를 남겨 문턱을 300 us 로 둡니다.
- **규칙(등록):** 한 명령 안에 300 us 이상의 간격이 하나라도 있으면 그 명령은 `HOST_GAP` 으로 표시하고 판정 기록에서 빼며, 같은 명령을 다시 합니다(명령마다 최대 3 회). 원 기록은 모두 남깁니다. 3 회 모두 `HOST_GAP` 이면 "호스트 간격 조건 불충족" 으로 보고하고 칩 결과로 쓰지 않습니다. 이 규칙은 칩이 아니라 호스트의 조건이므로 판정을 바꾸지 않습니다.

## 8. 판정

- 본 판정은 2 단계의 `AUTO2_JUDGE AGREES` 입니다(K3b 와 같은 판정기와 기준: lo, hi, offset 이 1 단계에서 만든 파일과 ± 1 clock, FLIP 라운드를 칩이 실패로 표시, REPEAT n ≥ 1000 이고 diff 0).
- 1 단계가 거부되면 결과는 "1 단계 거부(이유)" 이고 2 단계 판정은 없습니다.
- DIFFERS 는 그대로 공개합니다. 다시 하는 것은 원인을 적은 추가 등록 뒤 한 번만입니다. 첫 결과는 지우지 않습니다.

- 결과를 적는 문장에는 다음 한계 한 줄을 늘 붙입니다: "시뮬레이션에서 이 자체 탐색 펌웨어는 비트당 29.9 clock(214 MHz /128)에서 모든 읽기를 한 비트 늦게 돌려주었고, 그래서 기준 클럭을 약 134 MHz 로 낮춰 두 속도를 그 범위 안에 두었습니다."

## 9. 일부러 틀린 대조군

| 대조군 | 하는 일 | 기대 |
|---|---|---|
| C1 FLIP | 2 단계의 `F37` | 칩이 round 37 을 실패로 표시(판정기의 기존 검사) |
| C2 다른 호스트의 예측 | 2 단계 기록을 G474 의 창(K/PREREG_k3b_v4.md 62-63 행: BR6 -24/+15, BR7 -46/+38)으로 만든 파일로 판정 | DIFFERS. AGREES 면 "이 대조군은 두 호스트를 가르지 못함" 으로 적음(판정에는 쓰지 않음) |
| C3 경로 끊음 | preset 0 으로 둔 채 배선 확인 한 명령 | MISO 가 1 고정, WIRING FAIL |

## 10. 범위 밖 (이 등록이 말하지 않는 것)

- 신호는 칩(FPGA) 밖으로 나가지 않습니다: 패드, 보드 배선, 레벨, 상승 시간은 시험되지 않습니다. PS 와 PL 은 한 장치입니다.
- 비트는 K3b(G474) 의 비트와 다릅니다. preset 0 ~ 6 의 논리 동일성은 등가 검사로만 말합니다.
- 창의 위치 숫자는 이 호스트(EMIO 경로)의 것입니다.

## 11. I2C 시험에 관한 기록 (이 등록의 범위 밖)

- `eeprom24.pe` 는 12-24 에 "송신 중 START/STOP 을 놓침" 목록(`J/07_WT/official_ci_sub2/evidence/i2c_midread_start_8c316b21_20261224/README.md` 21 행)에 있던 I2C target 열두 개와 함께 6f83a6c3, e201f5b6 에서 고쳐졌고, 그 고침은 지금 트리(69b0d820 뒤)에 있습니다(지휘 확인). W(v4_pelper_20261222)의 펌웨어는 고치기 전 판입니다.
- 그래서 I2C 시험의 칩 이미지는 W 가 아니라 지휘의 현재 가지 끝(6974dfd6 / 4e5b9fa3 을 포함하는 스택)에서 `git show`/`git archive` 로 읽어 만듭니다. src 는 8c316b21 그대로이고 바뀌는 것은 펌웨어뿐입니다. I2C 등록에서 그 커밋과 이미지 해시를 고정합니다.

## 12. 파일과 해시 (07:18 계산)

- 06:48 판과 다른 것은 `run_ps_spi.sh` 하나이고 바뀐 줄은 등록 파일 이름(`PREREG_ps_spi_DRAFT.md` → `PREREG_ps_spi.md`, 37·76 행)뿐입니다. `board/ps_regs.py`, `board/ps_overlay.sh` 는 I2C·CAN 추가를 새 이름 사본(`board/ps_regs_i2c_can.py`, `board/ps_overlay_i2c_can.sh`)으로 옮기고 SPI 판 내용으로 되돌려 06:48 판의 해시와 바이트까지 같습니다. SPI 동작은 바뀌지 않았습니다.

```
39b528cae663aad01edbd2e0b559bd7add79473aa68c17c2600d2148ba6f268c  run_ps_spi.sh
838c4e0b9dded7f3f16ed1007282dc725f243b61f3243c08396105466c9a8137  make_prediction_one.py
d5568865fed092658428038d95628314f4ac79391c803acd79525addae9b9ac5  board/ps_board.py
679803b92c7468f259f289fbf449b69b2f51fc32290d6c2f00bbf9b038b6f0ee  board/ps_regs.py
147e56974554d5cc72899043cd541828b35452fabf0580db6e5d82da75c8c297  board/r_readonly.sh
d5fcd668410677b1998e89a4fcd02ce34b4d7169fd7ebc5371f3325d93fa889d  board/ps_overlay.sh
daefd3f7c9c531ab5a8b8c6691c56303ad449f7a8c728fa03a7bc8d79352ae4f  overlay/ps_spi0.dts
cb3736518e81b47968d8816ff8000275cc8ad709e706e7bc7bac005a497b32c0  overlay/ps_spi0.dtbo
62d5095421eda0c95ee7fd58cc64727f191869d4bbc23d45a0fcd7f81c31dda3  zcu104_demo_ps/rtl/zcu104_demo_top.v
4660d4716038c8ffc2dd11acc812671f2ac2cfdb64aa44bec0494a3c9bf0688e  zcu104_demo_ps/rtl/ps_emio_glue.v
4bc89f905039a54466d2541febbcb384fc0a7183e9d80c2e48cc4d83604a8651  zcu104_demo_ps/scripts/build.tcl
085814dd3dfc7f60fe79356170e43a64747818dd0f00aa88c36ecd1e0b5c2bc7  build/run_ps_build.sh
710a3d9ef921ae9e281ab1d7d49f496c2691546e6c66317111106c62917c6522  build/post_checks.tcl
df052a1bce1967cbeda0c4b81846bd0644683974c9149c36b66cd79022c38680  equiv/make_equiv.sh
8c8db62e4b7aa121b497b92955eff66e4d0beca2eb6063e6ad66aed1cba41c17  build/zcu104_demo_strip.bit
a741f031a008e73b8efaa3e04e7c30503bc203e4c84cc3afcd0e1db62f0a927c  build/zcu104_demo.ltx
```

- 등가 검사 결과: `P/equiv/equiv_result.txt` — `EQUIV preset<7 SUCCESS!`(preset 0 ~ 6 에서 비교 출력 107 개 모두 같음), 대조군 `EQUIV preset<8 FAIL!`(다른 것은 칩 uio_in, BD 의 uio_in_i, ILA probe1 뿐: `P/equiv/fail8.txt`), `EQUIV header pins, every preset 0..15: SUCCESS!`(모든 IOBUF/IBUF 입력과 CAN TXD 가 어떤 preset 에서도 지금 비트와 같음, 그래서 충돌 검사 표가 바뀌지 않음)
- 바꾸지 않고 쓰는 것: `K/judge_auto2.py`(8e95ed0a...), `K/sweep_judge_k3b.py`, `K/make_prediction.py`, `K/wiring_judge_r3.py`, `J/07_WT/v2_docs_wip_20261222/fpga/zcu104_demo/pel_auto/images_pel_auto2.json`(fd7b79cc...), 같은 곳 `pel_sweep/images_pel_sweep.json`(K3b v4 와 같은 파일), C2 대조군용 `K/prediction_k3b_v4_stage1.json`(G474 의 1 단계 창)

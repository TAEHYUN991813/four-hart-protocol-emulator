<!-- ZCU104 PS 의 하드 SPI·I2C·CAN 컨트롤러를 EMIO 로 PL 안 v4 칩 핀에 잇는 보드 시험의 가능성 검토(읽기 전용 조사, sub2 12-25) -->
# PS 하드 컨트롤러(SPI, I2C, CAN)를 v4 칩의 호스트로 쓰는 보드 시험: 가능성 검토

작성: sub2, 2026-12-25 03:25 ~ 03:42 KST. 보드, JTAG, UART, hw_server 는 건드리지 않았습니다. 빌드와 저장소 편집도 하지 않았습니다.
Vivado 는 장치 조회 네 번만 돌렸습니다(`link_design -part`, 설계 없음, `taskset -c 7 nice -n 19`, 각 20 초 안쪽). 스크립트와 출력은 이 폴더의 `ps8pins{,2,3,4}.{tcl,out}` 입니다.

약칭: J = `<work>`, B = `J/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03`, S = `B/source_scratch/zcu104_demo`, W = `J/07_WT/v4_pelper_20261222`(v4 src 8c316b21 의 트리), X = B 의 `zcu104_demo.xsa` 를 푼 사본(`hwh`, `psu_init.c`), V = `/tools/Xilinx/Vitis/2023.1/data/system-device-tree-xlnx/device_tree/data/kernel_dtsi/2022.2`, WK = `~/llm-wiki/wiki/concepts`.

## 0. 결론

- **안 되는 확정 이유는 찾지 못했습니다.** 다만 보드에서 먼저 읽어야 할 것이 셋 있고, 그중 하나(컨트롤러 리셋)는 결과에 따라 방법이 바뀝니다.
- 쓸 컨트롤러는 **SPI0, I2C0, CAN0** 입니다(지금 비어 있음). I2C1 과 CAN1 은 MIO 에 묶여 있어 쓰지 않습니다.
- 칩 쪽은 **펌웨어를 새로 만들 필요가 없습니다.** SPI 는 `spi_device_pel_auto2.pe`(K3b 의 것), I2C 는 `firmware/eeprom24.pe`(24LC02B, at24 순서를 시뮬레이션으로 확인), CAN 은 `firmware/can_gen.pe` 가 이미 있습니다.
- **가장 큰 위험 둘:** (1) PYNQ 부팅이 SPI0·I2C0·CAN0 의 리셋을 풀지 않았을 가능성(이 빌드의 psu_init 기준으로는 풀지 않음). 리셋 중인 주변장치를 드라이버가 건드리면 커널이 멈출 수 있습니다. (2) PS8 의 EMIO SPI/I2C/CAN 핀이 PL 쪽에서 **INT 행 Y232 ~ Y238** 에 닿습니다. 손상 띠(Y240 부터)의 바로 아래입니다. strip_bit 이 마지막 관문으로 막아 주지만, 배선이 띠를 쓰면 비트가 거부됩니다.

## a. 쓸 수 있는 컨트롤러, 드라이버, 클럭·리셋, overlay, 위험

### a-1. 비어 있는 컨트롤러 (이 빌드의 PS 설정)

| 컨트롤러 | 이 빌드의 설정 | 근거 |
|---|---|---|
| SPI0, SPI1 | 꺼짐 | X/zcu104_demo_ps.hwh:1127-1128, 1135-1136 |
| I2C0 | 꺼짐 | hwh:862-863 |
| I2C1 | 켜짐, MIO 16..17(보드 I2C 스위치, ZCU104 표준 DT 가 씀) | hwh:866-867, V/BOARD/zcu104-revc.dtsi:64-70 |
| CAN0 | 꺼짐 | hwh:812-813 |
| CAN1 | 켜짐, MIO 24..25(표준 DT 가 씀) | hwh:816-817, zcu104-revc.dtsi:46-49 |
| UART0, UART1 | 켜짐, MIO 18..21 | hwh:1323-1327 |

- 이 설정은 빌드가 ZCU104 보드 프리셋을 그대로 적용한 결과입니다(S/scripts/build.tcl:31-37, `apply_board_preset "1"`).
- **주의:** 보드에서 실제로 PS 를 설정한 것은 이 빌드의 psu_init 이 아니라 PYNQ 2.6 SD 카드의 FSBL 입니다. 비트는 `pynq.Bitstream(...).download()` 로만 올립니다(J/BOARD_STAGE_PIPELINE/zcu_exec/board_side.sh:35). 이 비트 적재는 PS 설정을 바꾸지 않습니다. 그래서 위 표는 "PYNQ 도 같은 보드 프리셋일 것" 이라는 가정 위의 표입니다. 보드 확인 항목 R3, R4 로 확정합니다.
- 보드 OS 는 PYNQ 2.6, Linux 5.4 입니다(WK/zcu104-empty-usb-overcurrent-ps-less-bit.md:9). 커널 패닉 뒤 스스로 재부팅하도록 `kernel.panic=10` 이 걸려 있습니다(WK/zynq-linux-board-debug-traps.md:28).

### a-2. EMIO 로 나가는가, PL 의 어디에 닿는가 (이번에 잰 것)

- PS8 사이트는 `PS8_X0Y0`(clock region X0Y1)입니다(ps8pins.out:13).
- PL 쪽 경계 타일(실측, ps8pins3.out:20-22, 26-28):
  - SPI0(14 핀), I2C0(6 핀): `INT_INTF_LEFT_TERM_PSS_X27Y232/Y233`, clock region X1Y3
  - CAN0(2 핀): `INT_INTF_LEFT_TERM_PSS_X27Y238`, X1Y3
  - X1Y3 의 INT 행은 Y180 ~ Y239, X1Y4 는 Y240 ~ Y299 입니다.
- 비교: PS 의 AXI 포트들은 Y66 ~ Y198 에 닿습니다(ps8pins4.out). 예: `AXI_PL_PORT0_AWVALID` 는 Y100(ps8pins4.out:25). EMIO 주변장치 핀이 PS 경계에서 가장 위쪽에 있습니다.
- 뜻: 손상 띠는 clock region Y4·Y5(INT 행 Y240 이상)입니다(WK/zcu104-pl-config-board-poweroff-20261221.md:13-15). EMIO 핀은 그 바로 아래 Y3 안이라 **원칙적으로 정상 구역**입니다. 그러나 y03 설계는 접지 배선이 Y240 을 쓰지 않게 Y3 맨 위 다섯 행(SLICE Y235 이상)을 비웠습니다(S/scripts/pblock_dbg_hub.tcl:8-10). CAN0 의 Y238 은 그 비운 띠 안입니다. 타일에 닿는 배선은 놓을 수 있지만, 라우터가 Y240 을 지나는 긴 선을 쓰면 strip_bit 이 거부합니다(아래 d).

### a-3. 드라이버가 커널에 있는가

- **저장된 보드 기록에는 판정할 자료가 없습니다.** 찾은 곳: J/40_BOARD_EVIDENCE_20261119 의 파일 이름 검색, J/BOARD_STAGE_PIPELINE/board_snapshot.sh(가동 시간, 온도, fpga_manager 만 기록, 1-29 행), `~/llm-wiki/raw/jane` 전체. dmesg 파일은 USB 시험용 한 줄짜리뿐입니다(예: J/REG_v2_0dd65f7d_20261220/tree/evidence/board_retest_submitted_0eeefc8d_20261123/usb/dmesg_before.txt, 1 행). `/proc/config.gz`, lsmod, DT 덤프는 없습니다.
- 추정(확인 안 됨): Xilinx 의 zynqmp 기본 설정은 spi-cadence, i2c-cadence, xilinx_can, at24, spidev 를 대개 켭니다. PYNQ 2.6 이 그대로인지는 R1 로 봅니다.
- 같은 계열 PS CAN 을 KD240(Linux 5.15.0-1027-xilinx-zynqmp)에서 `xilinx_can` 으로 칩과 붙여 본 적은 있습니다(WK/kd240-ps-can-reference-receiver-behaviour.md:8, 41). ZCU104 의 커널은 다릅니다.

### a-4. 클럭과 리셋은 누가 켜는가

- psu_init(FSBL)은 **켠 주변장치의 것만** 클럭을 설정하고 리셋을 풉니다. 이 빌드에서는 I2C1 과 CAN1 만 그렇게 합니다:
  - 클럭: `I2C1_REF_CTRL` CLKACT 1(X/psu_init.c:1064-1083), `CAN1_REF_CTRL` CLKACT 1(1088-1107). SPI0/1, I2C0, CAN0 의 REF_CTRL 쓰기는 없습니다.
  - 리셋: `RST_LPD_IOU2`(0xFF5E0238)에서 CAN1 비트(마스크 0x100)와 I2C1 비트(0x400)만 0 으로 씁니다(psu_init.c:15365-15389).
  - 같은 레지스터의 다른 비트 쓰기로 비트 위치를 맞추면(QSPI 0x1, UART0/1 0x6, SDIO1 0x40, TTC 0x7800, SWDT 0x8000; psu_init.c:15211, 15455, 15263, 15435, 15406), SPI0 = 비트 3, SPI1 = 4, CAN0 = 7, I2C0 = 9 입니다(추론, UG1087 원문은 이 폴더에서 열지 않았습니다).
- 리눅스 쪽: DT 노드는 `power-domains = <&zynqmp_firmware PD_SPI_0>` 등으로 PMU 펌웨어에 노드를 요청하고(V/zynqmp/zynqmp.dtsi:532, 544, 888, 899, 1125, 1137), 클럭은 `SPI0_REF`, `I2C0_REF`, `CAN0_REF` 를 CCF 로 켭니다(V/zynqmp/zynqmp-clk-ccf.dtsi:91-92, 203-204, 249-250). 그래서 **클럭은 드라이버가 켤 수 있습니다.** 이 dtsi 는 2022.2 판이고 PYNQ 2.6 은 그보다 옛 트리입니다.
- **리셋은 미확정입니다.** Linux 5.4 의 cadence SPI·I2C, xilinx_can 드라이버가 리셋 제어를 직접 푸는지, PMU 펌웨어가 노드 요청 때 리셋을 푸는지 이 폴더에서 확인하지 못했습니다(원문 없음). R4 의 읽기 값으로 갈립니다:
  - 비트 3, 7, 9 가 이미 0 이면: overlay 만으로 됩니다.
  - 1 이면: 리셋을 푸는 쓰기가 한 번 필요합니다. 후보는 (가) zynqmp 펌웨어 debugfs 의 reset 명령(있다면, R5), (나) `devmem` 으로 0xFF5E0238 의 해당 비트만 0 쓰기, (다) PYNQ SD 의 BOOT.BIN 을 다시 만드는 것(SD 변경이라 이번 범위 밖으로 둡니다). (가)와 (나)는 되돌리기가 쉽습니다(비트를 다시 1).

### a-5. 켜고 되돌리는 방법 (device-tree overlay)

- 형태(제안, 쓰지 않았음): 조각 셋.
  - `&spi0 { status = "okay"; num-cs = <1>; spidev@0 { compatible = "rohm,dh2228fv"; reg = <0>; spi-max-frequency = <...>; }; };` — spidev 는 제 compatible 목록에 있는 이름으로만 붙습니다. KD240 overlay 가 같은 이유로 이 이름을 썼습니다(J/02_FPGA_BUILD/kd240_host/pe_host.dts:59-60).
  - `&i2c0 { status = "okay"; clock-frequency = <100000>; eeprom@50 { compatible = "atmel,24c02"; reg = <0x50>; pagesize = <8>; }; };`
  - `&can0 { status = "okay"; };`
  - pinctrl 은 넣지 않습니다(EMIO 는 MIO 핀 설정이 없음). 보드 DT 가 can1·i2c1 에만 pinctrl 을 둡니다(zcu104-revc.dtsi:46-49, 64-70).
- 적용: configfs(`/sys/kernel/config/device-tree/overlays/<이름>/dtbo` 에 dtbo 를 씀), 되돌림: 그 폴더 `rmdir`. PYNQ 2.6 Overlay 의 dtbo 인자를 써도 되지만 zcu_exec 는 Bitstream 만 씁니다(board_side.sh:35). 라벨(`&spi0`)을 쓰려면 기본 DTB 에 `__symbols__` 가 있어야 합니다(R2). 없으면 `target-path = "/amba/spi@ff040000"` 처럼 경로로 겨눕니다(주소: zynqmp.dtsi:523, 880, 1116).
- 순서(제안): ① zcu_exec 로 EMIO 비트 적재 ② (필요하면) 리셋 해제 ③ overlay 적용 ④ 시험 ⑤ `ip link set can0 down`, overlay `rmdir` ⑥ 다른 비트 적재. 다른 세션이 비트를 바꾸기 전에 ⑤가 끝나 있어야 합니다.

### a-6. 커널이 멈추거나 오동작할 위험

| 경우 | 일어나는 일(추정 포함) | 막는 법 |
|---|---|---|
| 리셋이 걸린 주변장치에 드라이버가 레지스터 접근 | APB 오류 응답이 SError 로 올라와 커널 패닉 가능(추정). 패닉이면 `kernel.panic=10` 으로 약 43 s 뒤 재부팅(traps.md:28) | R4 로 리셋 비트를 먼저 읽고, 1 이면 해제 뒤 overlay |
| 클럭이 꺼진 채 | 레지스터 접근은 LPD_LSBUS(pclk)로 되고 전송만 끝나지 않아 timeout(추정) | R6 clk_summary 로 rate·enable 확인 |
| overlay 가 남은 채 다른 비트를 적재 | PS8 이 있는 비트는 쓰지 않는 EMIO 입력을 상수로 묶습니다(USB over-current 입력은 1'b0, WK/zcu104-empty-usb-overcurrent-ps-less-bit.md:23). I2C SDA/SCL 이 0 이면 버스가 계속 낮음, CAN RX 0 이면 버스 dominant 로 오류 frame·bus-off, SPI 의 SS 입력 0 이면 mode fault(추정). PS8 이 없는 비트는 그 입력을 아무도 몰지 않아 USB 처럼 엉뚱한 값을 읽을 수 있음(같은 문서 24 행, 가설) | 적재 경로(zcu_exec)에 "pshost overlay 가 있으면 적재 거부" 검사를 넣음. 시험 끝에 ⑤를 반드시 |
| PL 재구성 중 CAN 이 up | 구성 중 EMIO 값이 정의되지 않아 오류 계수가 오름 | 적재 전 can0 down |
| SPI 의 SS 입력(`emio_spi0_ss_i_n`)을 0 으로 묶음 | 마스터 모드에서 mode fault(Zynq 계열에서 알려진 동작, 이 폴더에서 원문 확인 안 함) | PL 에서 1 로 묶음 |

### a-7. 나중에 지휘가 보드에서 읽을 것 (읽기만, 쓰기 없음)

보드가 K3b 에서 풀린 뒤(07:20 이후), 보드 소유 절차를 따라 ssh 로 읽습니다.

```
R1  uname -a; zcat /proc/config.gz | grep -E "SPI_CADENCE|SPI_SPIDEV|I2C_CADENCE|EEPROM_AT24|CAN_XILINXCAN|CAN_DEV|OF_OVERLAY|OF_CONFIGFS|ZYNQMP_FIRMWARE_DEBUG|RESET_ZYNQMP"
    lsmod; ls /lib/modules/$(uname -r)/kernel/drivers/{spi,i2c/busses,net/can,misc/eeprom} 2>/dev/null
R2  ls /proc/device-tree/__symbols__ | grep -E "^(spi0|spi1|i2c0|can0)$"; ls -d /sys/kernel/config/device-tree/overlays
R3  for n in spi@ff040000 spi@ff050000 i2c@ff020000 can@ff060000 i2c@ff030000 can@ff070000; do echo $n $(cat /proc/device-tree/amba/$n/status 2>/dev/null | tr -d '\0'); done
    ls /sys/bus/platform/devices | grep -E "ff0[2-7]0000"
R4  devmem 0xFF5E0238 32      # RST_LPD_IOU2: 비트 3 SPI0, 4 SPI1, 7 CAN0, 9 I2C0 가 1 이면 리셋 중
    devmem 0xFF5E007C 32; devmem 0xFF5E0084 32; devmem 0xFF5E0120 32   # SPI0, CAN0, I2C0 REF_CTRL (12-25 정정: SPI0 은 +0x7C)
    for i in $(seq 0 77); do devmem $((0xFF180000 + 4*i)) 32; done   # MIO_PIN_n: SPI0/I2C0/CAN0 로 고른 MIO 가 없는지
R5  ls /sys/kernel/debug/zynqmp-firmware/ 2>/dev/null; cat /sys/kernel/debug/clk/clk_summary | grep -iE "spi|i2c|can|lsbus"
R6  python3 -c "import pynq,inspect; print(pynq.__version__); print(inspect.signature(pynq.Overlay.__init__))"
R7  dmesg | grep -iE "cdns|spi|i2c|can|zynqmp-pinctrl|xilinx_can" | head -50
```

- `devmem` 읽기는 쓰기가 아니지만 /dev/mem 접근입니다. 주소와 비트는 `/tools/Xilinx/Vitis/2023.1/data/embeddedsw/lib/sw_apps/zynqmp_pmufw/src/crl_apb.h` 558(SPI0_REF_CTRL +0x7C), 600(CAN0 +0x84), 1058(I2C0 +0x120), 2142(RST_LPD_IOU2 +0x238), 2190/2198/2214(I2C0 0x200, CAN0 0x80, SPI0 0x8) 행으로 확인했습니다(12-25 정정: 처음 적은 0xFF5E0068 은 틀림). 실제 보드 실행은 devmem 이 아니라 zcu_exec mmio 의 `board/ps_regs.py` 로 합니다(등록 초안 4 절).

## b. 래퍼 설계

### b-1. "아무것도 고르지 않으면 지금과 같음"

- **새 preset 셋**으로 합니다: 7 = PS SPI0, 8 = PS I2C0, 9 = PS CAN0. preset 은 PADS[23:20] 의 4 비트이고(S/rtl/zcu104_demo_top.v:83-85, S/rtl/pe_demo_axi.v:18), 지금 쓰는 값은 0 ~ 6 입니다(zcu104_demo_top.v:89-127, 201). 7 이상은 `default` 로 모든 pad_oe 가 0 입니다(126 행).
- 새 preset 의 논리는 `uio_in` 선택과 PS 입력에만 들어갑니다. **헤더 핀(J55, J87)을 모는 식은 한 줄도 바꾸지 않습니다.** 그래서 정적 충돌 검사의 FPGA 표에 새 행이 생기지 않습니다(새 preset 에서 모든 pad_oe 0).
- 확인 방법(빌드 전): 옛 래퍼와 새 래퍼를 PS 블록을 블랙박스로 두고 비교합니다. `preset < 7` 이면 모든 IOBUF 의 I/T, `j87_cantx`, 칩 입력(`ui_in`, `uio_in`)이 같다는 등가 검사(yosys `equiv` 또는 무작위 시뮬레이션). 넷리스트·배치는 달라지므로 "비트가 같다" 는 말은 할 수 없습니다(e 절).
- PS 쪽은 build.tcl 의 PS 설정에 `PSU__SPI0__PERIPHERAL__ENABLE 1`, `PSU__SPI0__PERIPHERAL__IO EMIO`, I2C0·CAN0 도 같은 식으로 더합니다(지금 설정 자리: build.tcl:33-37). 이것은 hwh 와 psu_init 만 바꾸고, 보드에서는 적재 경로가 psu_init 을 돌리지 않습니다(board_side.sh:35). PS8 셀의 EMIO 핀이 넷리스트에 드러나는 것이 유일한 효과입니다.

### b-2. PS8 EMIO 신호 (Vivado 2023.1 zynq_ultra_ps_e v3.5)

- 이름(`component.xml`, /tools/Xilinx/Vivado/2023.1/data/ip/xilinx/zynq_ultra_ps_e_v3_5/component.xml):
  - SPI0: `emio_spi0_sclk_o/_t/_i`(7420-7436), `emio_spi0_m_o`, `_mo_t`, `_m_i`(7444-7460), `emio_spi0_ss_o_n`, `_ss_n_t`, `_ss_i_n`(7492-7524), 디바이스용 `_s_i/_s_o/_so_t`(7468-7484)
  - I2C0: `emio_i2c0_scl_o/_t/_i`, `emio_i2c0_sda_o/_t/_i`(6898-6938)
  - CAN0: `emio_can0_phy_tx`, `emio_can0_phy_rx`(5053-5061)
- `_t` 는 1 이면 놓음(트라이스테이트)입니다. 그래서 PS 가 "줄을 낮게 끈다" 는 `~t & ~o`, PS 가 줄에 보태는 값은 `t | o` 입니다.

### b-3. preset 별 연결 (칩 핀은 기존 펌웨어의 핀 그대로)

| preset | 칩 핀 | 연결(모두 PL 안) | 근거 |
|---|---|---|---|
| 7 SPI | P0 MOSI, P1 MISO, P2 SCK, P3 CS | `uio_in[0] = m_o`(mo_t 가 1 이면 1), `uio_in[2] = sclk_o`(sclk_t 1 이면 0), `uio_in[3] = ss_o_n`(ss_n_t 1 이면 1), `emio_spi0_m_i = uio_oe[1] ? uio_out[1] : 1`, `uio_in[1]` 은 지금의 모형값, `ss_i_n = 1`, `sclk_i = 0`, `s_i = 0` | K3b 배선 P0..P3(W/fpga/zcu104_demo/pel_auto/README.md:11), pel_auto2 가 그 핀을 씀 |
| 8 I2C | P6 SCL, P7 SDA | `scl = ps_scl & model[6]`, `sda = ps_sda & (~uio_oe[7] \| uio_out[7]) & host[7]`, `ps_x = t_x \| o_x`, `emio_i2c0_scl_i = scl`, `sda_i = sda`, `uio_in[6] = scl`, `uio_in[7] = sda` | eeprom24.pe 의 핀(W/firmware/eeprom24.pe:3-4, W/docs/eeprom24.md:15-16) |
| 9 CAN | P0 TXD, P1 RXD | `chip_tx = uio_oe[0] ? uio_out[0] : 1`(지금의 `can_tx` 와 같은 식, top.v:136), `bus = chip_tx & emio_can0_phy_tx`, `uio_in[1] = bus`, `emio_can0_phy_rx = bus` | can.pe·can_gen.pe 의 핀(W/firmware/can.pe:2, W/docs/can.md:39) |

- 기존의 "모형 패드" 는 이미 열린 드레인을 흉내 냅니다: `pad_model = (~uio_oe | uio_out) & (~pads[15:8] | pads[7:0])`(top.v:187). PS 항은 이 AND 에 하나를 더하는 것입니다. 그래서 AXI 호스트가 PADS[15:8] 로 같은 줄을 낮출 수도 있고, 이것이 아래 c 절의 "일부러 틀린 대조군" 이 됩니다.
- I2C 에서 칩은 SCL 을 몰지 않습니다(입력만, eeprom24.pe:3). 그래도 SCL 을 AND 로 두면 클럭 늘이기 자리가 지금 모양 그대로 남습니다.
- CAN 은 두 노드(칩, PS)만의 버스이고 지연이 0 입니다. 두 노드가 서로 ACK 하므로 frame 이 성립합니다.
- 다른 preset 에서는 PS 입력을 놓은 값(SCL·SDA 1, CAN RX 1, MISO 1, SS 입력 1)으로 둡니다. 그러면 overlay 가 켜진 채 preset 만 바뀌어도 버스가 "비어 있음" 으로 보입니다.

### b-4. 클럭 도메인

- 칩은 300 MHz 보드 클럭에서 만든 50 MHz 로 돕니다(top.v:15, 39-53). PS 의 SPI 기준 클럭은 이 빌드 기준 200 MHz 요청, 실제 214 MHz 표시, I2C·CAN 은 100 MHz 입니다(hwh:2166-2171, 2227-2232). 보드의 실제 값은 R5 로 봅니다.
- 그래서 EMIO 신호는 칩 클럭과 비동기입니다. 이것은 지금의 G474·KD240 배선과 같은 처지입니다. 지금도 헤더 입력이 플립플롭 없이 칩으로 들어갑니다(S0 은 top.v:146, S1 만 IOB 플립플롭, 155-162). 래퍼에 동기화 플립플롭을 더하지 않습니다(더하면 G474 판과 입력 지연이 달라짐).
- 타이밍 제약: EMIO 핀은 Vivado 에서 클럭이 없는 경로입니다. `set_max_delay -datapath_only` 로 경로 길이(따라서 SCK 와 MOSI 의 어긋남)를 몇 ns 안으로 묶을 것을 제안합니다. 이 값은 칩 클럭 20 ns 보다 훨씬 작게 잡습니다.
- 배치: 새 LUT 몇 개는 기존 hook 이 pb_board1(X1Y0:X3Y3, CONTAIN_ROUTING)에 넣습니다(pblock_dbg_hub.tcl:4-6, S/xdc/pblock_board1.xdc:5-7). PS8 은 pblock 밖입니다(B/replace_edge2.out:65).

## c. 시험과 통과 기준 초안

모두 v4 src 8c316b21, 펌웨어는 저장소의 것 그대로입니다. 새로 쓰는 것은 보드 쪽 호스트 스크립트(spidev 순서, i2c 읽기·쓰기, cansend/candump 기록)와 판정 스크립트뿐이고, 증거 폴더에 둡니다. 사전 등록과 해시·도장은 K3b 와 같은 방식으로 합니다(GATE/v3v4_20261222/board_k3b_v4_20261224/PREREG_k3b_v4.md:4, 24, 88).

### c-1. SPI (preset 7, spidev)

- K3b 의 방법(PREREG_k3b_v4.md:16, 70, 88):
  - 1 단계 "호스트가 잼": 칩에 고정 offset 펌웨어 `pel_sweep` 을 올리고 offset 을 1 clock 씩 바꿉니다. offset 마다 호스트가 48 회 읽고 48 회 모두 `00 a5 5a c3 3c` 이면 통과입니다. 틈이나 범위 끝에 닿은 창이 있으면 `make_prediction.py` 가 거부합니다(94 행).
  - 2 단계 "칩이 찾음": `spi_device_pel_auto2.pe`. 48 라운드 읽기·되쓰기로 lo, hi, offset 을 칩이 정합니다(pel_auto/README.md:79-84). 판정은 `judge_auto2.py`(8e95ed0a), 기본 `--min-repeat 1000`(PREREG_k3b_v4.md:88).
- 이번 판: 호스트를 G474 대신 PS SPI0 + spidev 로 바꿉니다. 호스트 스크립트는 `main_autooff2.c` 의 순서(잠금 읽기, 48 라운드의 5 byte 읽기와 같은 4 byte 되쓰기, 10 byte 결과, `R` 의 1000 회 반복, `F` 의 한 비트 바꿈)를 그대로 흉내 내고 **G474 와 같은 형식의 줄을 찍어** 동결된 판정기를 바꾸지 않고 씁니다.
- 주의 한 가지: pel_auto 는 CS 가 491 us 이상 높으면 처음부터 다시 찾습니다(pel_auto/README.md:16, 84). 사용자 공간에서 ioctl 을 따로 부르면 그 사이가 491 us 를 넘을 수 있습니다. 한 명령 전체를 `SPI_IOC_MESSAGE(N)` 하나로 묶고(전송마다 `cs_change=1`, 사이 지연 100 us) 보내는 것을 제안합니다.
- 속도: Cadence SPI 는 기준 클럭을 4 ~ 256 으로 나눕니다(2 의 거듭제곱, 추정: UG1085 원문 미확인). 기준 214 MHz 라면 /256 0.84 MHz, /128 1.67 MHz, /64 3.3 MHz 입니다. pel_auto2 의 탐색 범위는 -64 ~ +60 clock 으로 고정입니다(README.md:13, 81). 0.84 MHz(주기 약 60 clock)와 1.67 MHz(약 30 clock)는 창이 범위 안에 들어올 것으로 봅니다. 3.3 MHz 는 창이 약 15 clock 이라 4 clock 격자에 세 칸 정도이고, 1 단계에서 범위 끝 거부가 없을 때만 2 단계를 합니다.
- 통과: 속도마다 1 단계가 틈 없이 예측 파일을 만들고, 2 단계가 `AUTO2_JUDGE AGREES`(lo, hi, offset 이 예측과 ± 1 clock, FLIP 라운드를 칩이 실패로 표시, REPEAT n ≥ 1000 diff 0).
- 일부러 틀린 대조군: (가) 기존 `F` 한 비트 바꿈(칩이 그 라운드를 실패로 표시해야 함). (나) G474 12-23 배선에서 만든 예측 파일로 같은 기록을 판정 → DIFFERS 여야 함(창 위치가 호스트마다 다르므로). (다) preset 0 으로 둔 채 spidev 전송 → MISO 가 1 고정, 판정기가 DIFFERS 여야 함.

### c-2. I2C (preset 8, at24 와 i2c-tools)

- 칩 펌웨어 `firmware/eeprom24.pe` 를 바꾸지 않고 씁니다. 24LC02B 흉내: 256 byte, 8 byte page 와 page 안 감김, STOP 뒤 2.5 ms 동안 NACK(ACK polling), 현재·임의·연속 읽기, 0x50 ~ 0x57 응답(eeprom24.pe:1, 17-27, docs/eeprom24.md:5, 18). 문서에 "Linux at24 의 순서를 확인, 시뮬레이션만" 이라고 적혀 있습니다(eeprom24.md:7). 시뮬레이션에 400 kHz 시험과 at24 순서 100 kHz 시험이 있습니다(W/test/test_eeprom24.py:177, 228).
- 그래서 **새 펌웨어가 필요 없고**, claims 지문이 걸린 firmware/ 를 건드리지 않습니다.
- 절차: 배열을 AXI 호스트로 무작위 바이트로 채움(DATA_W, FRAME_W; eeprom24.pe:7-10) → overlay(eeprom@50, pagesize 8) → `i2cdetect -y <버스>` → `/sys/bus/i2c/devices/<버스>-0050/eeprom` 을 dd 로 256 byte 읽기, 무작위 256 byte 쓰기, 다시 읽기 → AXI 호스트로 칩 메모리(DATA_R, CAP_R)를 읽어 대조. 100 kHz 와 400 kHz.
- 통과: 첫 읽기 = 채운 값, 쓰기 뒤 읽기 = 쓴 값, 칩 메모리 = 쓴 값, 모두 256/256. i2cdetect 는 0x50 이 UU(at24 가 잡음), 0x51 ~ 0x57 이 응답(블록 비트 무시). dmesg 에 i2c 오류 0. 쓰기 시간이 page 마다 2.5 ms 이상(ACK polling 이 실제로 돌았다는 표시).
- 일부러 틀린 대조군: (가) `pagesize = <16>` 로 overlay 를 다시 걸고 16 byte 단위로 쓰면 8 byte page 감김 때문에 앞 8 byte 가 덮입니다. 덮일 주소는 데이터시트 6.2 로 미리 계산되고, 판정기가 그 차이를 "다르다" 로 잡아야 합니다. (나) AXI 호스트가 PADS[15]·[7] 로 SDA 를 낮게 붙잡으면 i2cdetect 가 비거나 버스 오류가 나야 합니다.
- 알려진 한계 하나: 경쟁 분석은 제출 판 I2C target 이 송신 중 START/STOP 을 놓친다고 적었습니다(J/34_COMPETITORS_20261224/SYNTHESIS_20261224.md:90, 6 절 8 행). 그 기록이 `i2c_target` 계열인지 eeprom24 도 해당하는지는 이 폴더에서 확인하지 않았습니다. at24 의 연속 읽기는 마지막 byte 에 NACK 뒤 STOP 이므로, 송신 중 STOP 을 놓치면 c-2 에서 드러날 수 있습니다. 시험 전에 그 기록의 원문을 봅니다.

### c-3. CAN (preset 9, xilinx_can)

- 칩 펌웨어 `can_gen.pe`(2.0A/2.0B, 두 hart, 비트 타이밍과 필터를 데이터 메모리에서 읽음; docs/can.md:3-19). 이전 RTL 의 비트로 KD240 CAN 과 250, 500 kbit/s 에서 만난 적이 있습니다(W/README.md:44).
- 절차: `ip link set can0 type can bitrate 250000 sample-point 0.75 restart-ms 100; ip link set can0 up`(KD240 때의 설정 모양, kd240-ps-can-reference-receiver-behaviour.md:41). PS → 칩: `cansend` 로 표준·확장 ID 각각 N 개, 칩 기록을 AXI 호스트로 읽음. 칩 → PS: 호스트 FIFO 로 frame 요청, `candump -L` 로 기록.
- 통과: 보낸 frame 과 받은 frame 이 비트까지 같음(양방향), `ip -details -statistics link show can0` 의 berr-counter tx 0 rx 0, 상태 ERROR-ACTIVE, bus-error 0, 칩의 OVR(데이터 메모리 23) 0. 250 kbit/s 와 500 kbit/s. 판정은 REC/TEC 숫자로 하고 Linux 상태 문자열은 정보 줄로만 둡니다(같은 문서 25-29 행: 상태는 인터럽트 순간의 값).
- 주의: 500 kbit/s 에서 frame 이 연달아 오면 호스트가 읽기 전에 다음 기록이 버려질 수 있습니다(docs/can.md:132-139). cansend 사이에 간격을 둡니다.
- 일부러 틀린 대조군: (가) 칩의 비트 타이밍을 125 kbit/s 로, PS 는 250 kbit/s 로 → 오류 frame 과 계수 증가를 판정기가 잡아야 함. (나) 칩을 멈춘 채 cansend → ACK 오류로 TEC 증가.

## d. 보드 조건과 이 계획이 지키는 법

| 조건 | 이 계획에서 | 근거 |
|---|---|---|
| 손상 구역: Y0 ~ Y3 만 | 새 논리는 기존 hook 이 pb_board1 로 넣음. EMIO 핀 자체는 X1Y3 의 Y232 ~ Y238 이라 손상 띠 밖. 배선 뒤 EMIO 넷의 PIP 중 INT Y240 이상이 0 인지 따로 확인하는 검사를 route 단계에 더함 | ps8pins3.out:20-22, 27-28; pblock_dbg_hub.tcl:4-13 |
| strip_bit OK 만 적재 | 지금 흐름 그대로 `strip_bit.py ... --pmod`. 행 4·5 의 손상 단어를 건드리는 프레임이 있으면 REFUSED 로 끝나므로 위험한 비트는 만들어지지 않음 | J/ZCU_GUARD_20261127/pmbus_fix_20261222/strip_bit.py:14-18; 지금 비트 B/strip_e3.out:2 |
| 모든 preset 충돌 0 | 새 preset 7 ~ 9 는 헤더 핀을 몰지 않음. 검사기의 FPGA 표에 행이 늘지 않고, 기존 판정 `CONTENTION_CHECK PASS: 0 violations ... presets [0..6]` 를 7 ~ 9 를 더해 다시 돌림 | B/contention_k3b.txt:45; B/contention_check_k3b.py 머리말 |
| 뱅크 67/68 포트 0, UNUSEDPIN Pullnone | 포트를 하나도 더하지 않음(EMIO 는 패키지 핀이 아님). 지금의 포트는 J55(G6 ~ J7), J87(J9 ~ M10), 클럭(AH17/18)뿐이고 Pullnone·비압축 설정이 그대로 | S/xdc/zcu104_demo.xdc:2-15, 20-48, 65, 68-78 |
| VADJ 꺼짐 | 계획에 VADJ·PMBus 쓰기가 없음. 새 신호가 헤더로 나가지 않으므로 전원 조건과 무관 | 같은 xdc(LVCMOS33 PMOD 뱅크만) |
| 옛 비트 금지(VCCINT 과전류) | 새 비트도 strip_bit OK 일 때만 적재. 옛 비트·PS 없는 비트는 쓰지 않음 | WK/zcu104-pl-config-board-poweroff-20261221.md:15; WK/zcu104-empty-usb-overcurrent-ps-less-bit.md:32 |

- 남는 위험: CAN0 의 경계 타일 Y238 은 y03 이 비운 다섯 행(Y235 ~ Y239) 안입니다. 이 행을 비운 이유는 접지 배선이 Y240 을 쓰지 않게 하려는 것입니다(pblock_dbg_hub.tcl:8). 거기 닿는 신호 배선이 Y240 을 쓰면 strip_bit 이 거부하고, 그때는 SPI1/I2C1 처럼 다른 컨트롤러로 바꿔도 같은 경계(X27, Y232 근처)라 크게 낫지 않습니다(ps8pins2.out:26-28). 그 경우의 우회는 지난 12-24 FL0214 작업의 FIXED_ROUTE 방식이 있습니다(메모리 project_fl0214_zcu104_damaged_rows_20261224.md:16).

## e. README 문장

### 이 시험이 통과하면 쓸 수 있는 문장 (초안)

- "On the ZCU104, the FPGA emulation of the submitted RTL (`src/` 8c316b21) met three controllers that we did not write: the Zynq UltraScale+ PS's SPI, I2C and CAN controllers, driven by the stock Linux drivers (`spidev`, `at24`, `xilinx_can`) through EMIO."
- "As an SPI device, the chip found the PS SPI master's sampling window by itself (K3b method), within one clock of the window the host measured, at <N> SCK rates."
- "As a 24LC02B EEPROM (`firmware/eeprom24.pe`, unchanged), it was read and written by Linux's `at24` driver and `i2cdetect`, including the write-cycle NACK."
- "With the PS CAN controller at 250 and 500 kbit/s, frames went both ways with error counters at 0."
- README 의 "The submitted version has met only the STM32G474 of the measurement above"(J/07_WT/v4_demo_readme_director_20261225/README.md:55)를 "... the STM32G474 and the ZCU104's own PS controllers (inside the same device)" 처럼 고칠 수 있습니다.

### 쓸 수 없는 문장

- "real external devices" 또는 "board-level" 이라는 뜻의 문장. 신호가 칩(FPGA) 밖으로 나가지 않습니다. 패드, 보드 배선, 전압 레벨, 상승 시간, 풀업, 노이즈, 트랜시버(CAN 의 SN65HVD230 같은 것)는 시험되지 않습니다. PS 와 PL 은 한 장치를 공유합니다.
- "on silicon", "the IHP chip" — FPGA 에뮬레이션입니다.
- "I2C open-drain behaviour verified" — 열린 드레인은 PL 안 AND 로 흉내 낸 것입니다. 클럭 늘이기, 상승 시간에 따른 표본 위치는 시험되지 않습니다.
- "CAN bus timing verified" — 두 노드, 전파 지연 0, 트랜시버 없음입니다. 실제 버스의 위상 오차·동기화 여유는 이전 KD240 배선 시험의 몫입니다.
- "the same bitstream as the K3b / G474 runs" — 래퍼가 바뀌어 배치·배선이 다릅니다. preset 0 ~ 6 의 논리가 같다는 것은 등가 검사로만 말합니다.
- "independent host hardware on a separate board" — 같은 ZCU104 안입니다. 남이 만든 것은 PS 의 하드 IP 와 리눅스 드라이버이고, 시험 순서 스크립트와 판정기는 우리가 썼습니다.
- SPI 창의 "absolute timing" — EMIO 경로 지연은 G474 배선과 다르므로 창의 위치 숫자는 이 호스트의 것입니다.

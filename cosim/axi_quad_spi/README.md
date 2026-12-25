# AXI Quad SPI co-simulation and the `spi-xilinx` driver fault (English summary)

**Setup.** Unmodified Xilinx AXI Quad SPI v3.2 (the Vivado 2023.1 precompiled library `axi_quad_spi_v3_2_27`) with the generics of the KD240 host design, taken as is from the Vivado-generated wrapper `kd240_host_bd_axi_quad_spi_0_0.vhd` (an AMD file, not in the repository: `./regen_amd.sh` makes it and `glbl.v` with Vivado 2023.1 from `fpga/kd240/build_host.tcl` and checks them against `amd_files.md5`; standard mode, `C_SCK_RATIO` 16, `C_FIFO_DEPTH` 16, `Async_Clk` 1, 8 bits, one SS), runs in xsim against the chip RTL (`src/*.v`, the final RTL of commit `02469ed2`) and `fpga/common/pe_fpga_host.v` (mode 2 loads `spi_device.pe`, mode 3 `spi_device_pel.pe`).

- Clocks: `s_axi_aclk` 100 MHz, `ext_spi_clk` 9.375 MHz (SCK = /16 = 585.9 kHz), the chip at 50 MHz on its own (`+PHASE_PS`, `+PPM`).
- Pads as in the KD240 top level: when tristated, SCK = 0, MOSI = 0, CS = 1; MISO released by the chip reads `+MISO_FLOAT` (default 0).
- Driver model: the order of register accesses of Linux `drivers/spi/spi-xilinx.c` (linux-xlnx, `xlnx_rebase_v5.15_LTS`): probe and init, prepare, chip select, start of transfer, the TX_EMPTY interrupt handler (read and clear IISR, read DRR 5 times, DGIER = 0), deselect, unprepare; the SPI core order checked against Linux 5.15.125 `drivers/spi/spi.c`.
- Transfer: as `fpga/board/pe_xfer.py`, a write `[00 d0 d1 d2 d3]` then a read `[80 00 00 00 00]`, with `+XFER_GAP` (default 30 us) between the calls.
- Fault injection: `+STALE_AT`/`+STALE_N` (the handler leaves bytes in the RX FIFO), `+LATE_AT`/`+LATE_NS` (the interrupt is served too late, inside the next message).
- Board IO delays: `+SCK_DLY_PS` (host pad to chip input), `+MISO_DLY_PS` (chip MISO to the host's input register).
- Run: `./regen_amd.sh` once (Vivado 2023.1, KD240 board files in `KD240_BOARDS` if Vivado does not have them); `./run.sh build`; `./run.sh sim t0 +MODE=2 +N=0 +REPS=2`; `python3 -I sweep.py --tag m2 --mode 2 --reps 2 --jobs 24`. Outputs (`sweep_<tag>.csv`, logs) are not committed.

**Three driver fixes compared** (`+FIX`, the same faults `STALE_AT=3`, `LATE_AT=4`; MODE 2, N 8):

| `+FIX` | Change | No fault | `STALE_N=1` | `STALE_N=5` | Late interrupt, 3 us |
|---|---|---|---|---|---|
| 0 | the original driver | pass | 1 of 4, every later reply shifted | 1 of 4, then `00000000` | 2 of 5, then timeouts |
| 1 | at the start of a transfer, read DRR until RX_EMPTY and clear IISR | 3 of 3 | 3 of 4 | 3 of 4 | 5 of 5 |
| 2 | reset both TX and RX FIFOs and clear IISR (the first proposal) | 0 of 3 | 0 of 4 | 0 of 4 | 0 of 5 |
| 3 | reset the RX FIFO only and clear IISR | 3 of 3 | 3 of 4 | 3 of 4 | 5 of 5 |

- The failures of fixes 1 and 3 are the faulted transfer itself; they recover from the next one. The launcher device (MODE 3, N 16) also passes with fix 1.
- Fix 2 fails even without a fault: in the `Async_Clk` configuration the first byte written to DTR after the TX FIFO reset is lost, so SCK runs 32 times instead of 40. Had the first proposal gone onto the board, every transfer would have broken.
- [`spi-xilinx-rx-drain.patch`](spi-xilinx-rx-drain.patch) is fix 1 for `xspi_start_transfer` of linux-xlnx `xlnx_rebase_v5.15_LTS`.

**On the board** (KD240 host, kernel 5.15.0-1027-xilinx-zynqmp). The installed `spi-xilinx.ko` is fix 1 (`spi-xilinx-rx-drain.patch`, srcversion `F33634D3`); the original module is kept beside it as `spi-xilinx.ko.orig`, and reinstalling the kernel modules package puts the original back. Checked on the board: with the original driver every pair after the first timeout reads shifted data, with the patch only the timed-out pair fails and the next pairs pass. Not found: the cause of the occasional timeouts themselves (the IP raises its interrupt and the CPU does not serve it within about 200 ms); the patch removes what such a timeout leaves behind, whatever its cause. The measurements are in [`evidence/board_qspi_drvfix_kd240_20261105/board_log.md`](../../evidence/board_qspi_drvfix_kd240_20261105/board_log.md).

Paths in the Korean notes below such as `02_FPGA_BUILD/...` and `ref/` are the author's work folders, not in this repository.

The notes below are the original, in Korean.

# AXI Quad SPI 공동 시뮬레이션 (V2)

수정하지 않은 Xilinx AXI Quad SPI v3.2(Vivado 2023.1 사전 컴파일 라이브러리 axi_quad_spi_v3_2_27)를 KD240 host 와 같은 generic
(02_FPGA_BUILD/kd240_host 의 Vivado 생성 sim wrapper `kd240_host_bd_axi_quad_spi_0_0.vhd` 그대로: standard mode, C_SCK_RATIO 16,
C_FIFO_DEPTH 16, Async_Clk 1, 8 bit, SS 1개)로 올리고, 칩 RTL(저장소 src/*.v) + fpga/common/pe_fpga_host.v(mode 2 = spi_device,
mode 3 = spi_device_pel 적재)과 xsim 으로 돌립니다.

- clock: s_axi_aclk 100 MHz, ext_spi_clk 9.375 MHz(106.667 ns, SCK = /16 = 585.9 kHz), 칩 50 MHz 별도(+PHASE_PS, +PPM).
- 패드: kd240_host_top.v 와 같이 tristate 시 SCK=0, MOSI=0, CS=1. MISO 를 칩이 놓으면 +MISO_FLOAT(기본 0).
- 드라이버 모형: linux-xlnx `drivers/spi/spi-xilinx.c`(xlnx_rebase_v5.15_LTS, ref/spi-xilinx_xlnx_v5.15.c, sha256 bc3d32dd...)의
  probe/init_hw, prepare(SPE=1), set_cs(SSR), xspi_start_transfer(CR 모드, inhibit, DTR 채우기, inhibit 해제, DGIER), TX_EMPTY ISR(IISR 읽고 지우기,
  DRR 5회, DGIER=0), set_cs(해제), unprepare(SPE=0). spi core 순서는 linux-5.15.125 drivers/spi/spi.c 로 확인.
- 거래: pe_xfer.py 와 같은 쓰기 [00 d0 d1 d2 d3] 뒤 읽기 [80 00 00 00 00], 각 ioctl 사이 +XFER_GAP(기본 30 us).
- 고장 주입: +STALE_AT/+STALE_N(ISR 이 RX 를 덜 비움), +LATE_AT/+LATE_NS(IRQ 를 timeout 전에 처리 못하고 다음 메시지 안에서 늦게 처리).
- 보드 IO 지연: +SCK_DLY_PS(host 패드 -> 칩 입력), +MISO_DLY_PS(칩 MISO -> IO1_I_REG D, clock 도착 차 반영).

실행:
```
./run.sh build
./run.sh sim t0 +MODE=2 +N=0 +REPS=2 [+TRACE=1|2]
python3 -I sweep.py --tag m2 --mode 2 --reps 2 --jobs 24 [--extra "+SCK_DLY_PS=13000 +MISO_DLY_PS=3000"]
```
산출: sweep_<tag>.csv(시행별), sweep_<tag>_byN.csv(N 별), logs_<tag>/, SHA256SUMS.

## 드라이버 수정안 시험 (+FIX)

timeout 뒤 RX FIFO 잔류를 고치는 spi-xilinx 수정안 세 가지를 같은 고장 주입(STALE_AT=3, LATE_AT=4)으로 비교했습니다
(MODE=2, N=8, 최종 RTL 02469ed2).

| +FIX | 내용 | clean | STALE_N=1 | STALE_N=5 | LATE 3 us |
|---|---|---|---|---|---|
| 0 | 원래 드라이버 | 통과 | 1/4, 이후 계속 밀림 | 1/4, 이후 00000000 | 2/5, 이후 timeout |
| 1 | 전송 시작에 RX_EMPTY 까지 DRR 읽기 + IISR 지우기 | 3/3 | 3/4 | 3/4 | 5/5 |
| 2 | TX+RX FIFO reset + IISR (첫 제안) | 0/3 | 0/4 | 0/4 | 0/5 |
| 3 | RX FIFO reset 만 + IISR | 3/3 | 3/4 | 3/4 | 5/5 |

- FIX 1, 3 의 STALE 실패는 고장을 넣은 그 거래 하나이고 다음 거래부터 회복합니다. PEL(MODE=3, N=16)도 FIX=1 에서 통과합니다.
- FIX 2 는 고장이 없어도 실패합니다. Async_Clk 구성에서 TX FIFO reset 직후 쓴 첫 DTR byte 가 사라져 SCK 가 40 번이 아니라
  32 번만 나갑니다(sim_trfix.log). 첫 제안을 보드에 넣었다면 모든 거래가 깨졌을 것입니다.
- `spi-xilinx-rx-drain.patch` 가 FIX=1 을 linux-xlnx xlnx_rebase_v5.15_LTS 의 xspi_start_transfer 에 넣은 판입니다.
  기준 소스에 patch 가 깨끗이 적용되고, 호스트 커널 헤더(6.8)로 컴파일하면 원본과 같은 오류만 나옵니다(Xilinx 전용 필드).
  KD240 커널에서 빌드하고 실기에서 시험한 것은 아닙니다.
- 늦은 ISR 모형: 실제 xilinx_spi_irq 는 TX_EMPTY 가 없으면 bytes_to_receive 가 남아 전송을 끝내지 않으므로,
  FIX 가 켜지면 그 ISR 뒤 이번 전송의 irq 를 다시 기다립니다(FIX=0 의 동작은 바뀌지 않음).

### 보드 상태(KD240 host)

- 설치된 spi-xilinx.ko 는 FIX 1(spi-xilinx-rx-drain.patch, srcversion F33634D3)입니다. 원본은 같은 폴더의 spi-xilinx.ko.orig 이고, 커널 모듈 패키지를 다시 설치하면 원본으로 덮어써집니다.
- 보드에서 확인한 것: 원본 드라이버는 첫 timeout 뒤 모든 쌍이 밀린 데이터를 받고, 수정판은 timeout 난 쌍만 실패하고 다음 쌍부터 통과합니다.
- 확인하지 못한 것: 간헐 timeout 자체의 원인(IP 는 irq 를 올리는데 CPU 가 약 200 ms 안에 ISR 을 돌리지 못함). 수정판은 원인과 무관하게 timeout 이 남기는 잔류를 지웁니다.
- 측정 기록: evidence/board_qspi_drvfix_kd240_20261105/board_log.md

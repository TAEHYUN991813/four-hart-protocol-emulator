# KD240 board log of the spi-xilinx RX drain fix (moved verbatim from cosim/axi_quad_spi/README.md)

<!-- English part: README lines 26-35; Korean part: README lines 86-175 (at commit 92fec84d) -->

**On the board** (KD240, kernel 5.15.0-1027-xilinx-zynqmp, 2026-11-05). A first attempt injected bytes into DTR through `/dev/mem` (`fpga/board/drvfix_test.py`); that put the IP into a different state (every transfer timed out, with either driver), which the co-simulation reproduced, so it could not judge the fix. Without injection, with the sweep's pattern (spidev reopened every 20 pairs, 0.5 to 1.5 s pauses), the chip's `spi_device` at N 8:

| Module | Pairs | Pass | Timeouts at | Pairs passing among the 10 after each timeout |
|---|---|---|---|---|
| with `spi-xilinx-rx-drain.patch` (srcversion `F33634D3`) | 91 | 86 | 40, 41, 71, 72, 80 | 9, 10, 8, 9, 10 |
| the board's original (srcversion `5A9EBF20`) | 357 | 142 | 142, 345, 346 | 0, 0, 0 |

With the original driver every pair after the first timeout read shifted data, as in the board fault of that morning; with the patch only the timed-out pairs failed. 1,500 pairs sent back to back gave no timeout with either module.

**The cause of the timeouts is not found.** An ftrace of the timed-out messages showed no entry into the interrupt handler (the SPI core timed out after about 215 ms), while register reads right after a timeout showed, in three of four cases, DGIER, IISR and IIER set so that the IP's interrupt line was high (in the fourth the handler had run late): the IP raised its interrupt and the CPU did not serve it in time. Tried and rejected on the Linux side: irqbalance, long interrupt-off periods on CPU0 (timerlat, at most 0.011 ms), cpuidle, console output. After 22:57 no timeout occurred in 2,300 pairs under any condition. The patch clears what such a late interrupt leaves behind, so it recovers whatever the cause. The patched module was installed on the KD240 (the original kept beside it).


### 보드 시도 (2026-11-05 18:09, 18:11, KD240 커널 5.15.0-1027-xilinx-zynqmp)

- 보드의 spi-xilinx.ko 는 Launchpad Ubuntu-xilinx-zynqmp-5.15.0-1027.31 소스로 교차 빌드한 대조군과 srcversion(5A9EBF20...)이
  같았습니다. 기준 소스(linux-xlnx)와의 차이는 ISR 의 finalize 위치와 bits_per_word 마스크뿐이고 patch 위치는 같습니다.
- 주입(fpga/board/drvfix_test.py: 드라이버가 쉬는 동안 /dev/mem 으로 DTR 에 쓰기)은 의도한 1 byte 가 아니라 3 byte(TXO=2)를 넣었고,
  그 뒤 코어가 TX_EMPTY 를 다시 세우지 않아 원본과 수정판 모두 매 전송 ETIMEDOUT 이었습니다(RX FIFO 는 계속 참).
  보드에서 실제로 났던 "밀린 데이터" 고장과 다른 상태이므로 수정판의 효과는 보드에서 판정되지 않았습니다.
- 그 상태에서 원본 모듈로 되돌리려는 rmmod 뒤 KD240 이 네트워크에 응답하지 않았습니다(JTAG 로는 A53 Running).
- 공동 시뮬레이션 재현(+INJ_TX_AT, +INJ_TX_N): 드라이버가 쉬는 동안 DTR 에 1 또는 3 byte 를 쓰면, 다음 prepare 가 SPE 를
  켜는 순간(inhibit 해제 상태) 그 byte 가 먼저 나가고 드라이버의 5 byte 와 이어져 SCK 42 회짜리 끊긴 전송이 되며 TX_EMPTY irq 가
  다시 오지 않습니다. FIX=0 과 FIX=1 모두 rep 2 부터 timeout(pass 2/5)으로 보드 결과와 같습니다(sim_injtx*_fix*.log, sim_injtr.log).
  곧 DTR 주입은 수정판을 판정하는 고장이 아닙니다. 보드 판정에는 실제 고장(timeout 뒤 RX 잔류)을 일으키는 방법이 필요하고,
  11-05 보드에서 처음 timeout 이 난 원인은 아직 모릅니다.

### 보드 판정 (2026-11-05 18:49, 06_SKEW_WORK/drvfix_1105_1849)

주입 없이, sweep 과 같은 조건(20 쌍마다 spidev 를 다시 열고 0.5~1.5 s 쉼)으로 칩 spi_device N=8 에 쓰기/읽기 쌍을 보냈습니다.
연속 전송(1,500 쌍, drvfix_1105_1847)에서는 두 모듈 모두 timeout 이 없었습니다. 쉬는 시간이 섞인 실행에서만 timeout 이 났고,
위치는 묶음 경계(40, 80)뿐 아니라 묶음 중간(71, 142, 345)에도 있었습니다.

| 모듈 | 쌍 | 통과 | timeout 위치 | timeout 뒤 10 쌍 통과 |
|---|---|---|---|---|
| spi-xilinx-rx-drain.patch 판 (srcversion F33634D3) | 91 | 86 | 40, 41, 71, 72, 80 | 9, 10, 8, 9, 10 |
| 보드 원본 (srcversion 5A9EBF20) | 357 | 142 | 142, 345, 346 | 0, 0, 0 |

원본은 첫 timeout 뒤 모든 쌍이 밀린 데이터를 받았고(11-05 오전 보드 고장과 같음), 수정판은 실패가 timeout 쌍 자신뿐이었습니다.
곧 RX drain + IISR clear 수정은 실기에서도 timeout 뒤 회복합니다. timeout 자체의 원인은 아직 모릅니다.
단서(소스): 드라이버는 메시지마다 prepare 에서 pm_runtime_get_sync, unprepare 에서 pm_runtime_put_sync 를 부르고 autosuspend 는
3,000 ms 입니다(SPI_AUTOSUSPEND_TIMEOUT). 쉬는 시간 0.5~1.5 s 는 이보다 짧아 clock 정지만으로는 설명되지 않습니다.
다음 확인 후보: host IRQ 선(ip2intc_irpt)과 DGIER/IISR 를 host ILA 로 함께 보거나, ftrace(irq_handler_entry, spi 이벤트)로
timeout 난 메시지에서 TX_EMPTY irq 가 실제로 왔는지 확인합니다. 보드 사용은 QSPI 세션에 먼저 묻습니다.

### timeout 원인 범위 (2026-11-05 22:44, ftrace, 06_SKEW_WORK/drvfix_1105_2244)

SOAK_TRACE=1 로 irq_handler_entry(irq 61, a0010000.spi)와 spi_transfer_start/stop 을 monotonic 시계로 기록했습니다.
정상 쌍은 irq 2 번(메시지마다 1 번)이고, timeout 난 메시지 7 개(수정판 3, 원본 4)는 모두 전송 start/stop 은 있는데
irq handler 진입이 0 번이었습니다(약 215 ms 뒤 spi core timeout). 곧 ISR 이 돌다 끝내지 못한 것이 아니라 인터럽트가
CPU 에 오지 않았습니다. 수정판이 다음 메시지에서 회복하므로 그 전송의 TX_EMPTY 는 IISR 에 남아 있었고,
상태 bit 는 섰는데 GIC(edge trigger, dts <0 90 1>)까지 edge 가 가지 않은 것으로 봅니다. 확정에는 host ILA 의
ip2intc_irpt 관측이 필요합니다.

### 보드 설치 (2026-11-05 22:5x, 사용자 결정 + QSPI 세션 동의)

KD240 /lib/modules/5.15.0-1027-xilinx-zynqmp/kernel/drivers/spi/spi-xilinx.ko 를 수정판(md5 3e28d7ae, srcversion F33634D3)으로
교체했습니다. 원본은 같은 폴더 spi-xilinx.ko.orig(md5 8dae5c54)입니다. depmod -a 뒤 modprobe 로 디스크 경로에서 F33634D3 이
올라오는 것을 확인했습니다. 되돌리기: `sudo cp -p spi-xilinx.ko.orig spi-xilinx.ko && sudo depmod -a`.
주의: 커널 패키지 linux-modules-5.15.0-1027-xilinx-zynqmp 를 다시 설치하거나 갱신하면 이 파일이 원본으로 덮어써집니다.

### timeout 직후 레지스터 (2026-11-05 22:50, 읽기 전용, 06_SKEW_WORK/drvfix_1105_2250)

설치된 수정판(F33634D3)으로 sweep 조건 soak 55 쌍, timeout 4 번(모두 다음 쌍부터 회복). timeout 쌍 직후 /dev/mem 읽기
(device tree spi@a0010000 reg 범위와 pe-host active 를 확인한 뒤, DRR 제외):

| timeout 쌍 | DGIER | IISR | IIER | 해석 |
|---|---|---|---|---|
| 20, 41, 44 | 0x80000000 | 0x4 | 0x4 | ip2intc_irpt = GIE & (IISR & IIER) = 1. IP 는 TX_EMPTY 를 세웠고 선은 high, ISR 은 아직 안 돔 |
| 43 | 0 | 0 | 0x4 | timeout 뒤 ISR 이 늦게 돌아 DGIER 를 내림 |

IP 선언(Vivado SENSITIVITY)과 device tree 는 둘 다 rising edge(<0 90 1>)라 어긋나지 않습니다.
곧 IP 는 인터럽트를 냈고, CPU 가 ISR 을 200 ms 안에 실행하지 못했습니다(일부는 늦게 실행).
남은 후보는 GIC/Linux 쪽 IRQ 전달입니다(/proc/interrupts 계수, smp_affinity, edge 처리). 이 단계에서 칩·IP RTL 결함은
배제됩니다. RX drain 수정은 이 지연이 남긴 잔류를 다음 메시지에서 지워 회복시킵니다.

### irqbalance 가설 기각 (2026-11-05 22:53, 06_SKEW_WORK/drvfix_1105_2253)

같은 적재에서 300 쌍씩: 기준 timeout 1, irq 61 smp_affinity=1 고정 1, irqbalance 정지 2. irq 61 의 effective_affinity 는
처음부터 CPU0 하나였고 계수도 CPU0 에만 쌓였습니다(300 쌍에 598 = 600 - timeout 1 건의 2). irqbalance 가 IRQ 를 옮겨
edge 를 잃는다는 가설은 맞지 않습니다. 남은 후보는 CPU0 의 긴 irq-off 구간(직렬 콘솔 printk, 다른 드라이버)이며
irqsoff tracer 로 볼 수 있습니다. 시험 뒤 smp_affinity 는 f, irqbalance 는 active 로 되돌렸습니다.

### timerlat (2026-11-05 22:57, 06_SKEW_WORK/drvfix_1105_2257)

CPU0 에만 timerlat(1 ms)을 켠 300 쌍: timeout 0, CPU0 irq 지연 최대 0.011 ms(1 ms 초과 0). 긴 irq-off 구간은 없었습니다.
앞선 세 조건(300 쌍당 1, 1, 2)과 달리 0 이라, timerlat 이 1 ms 마다 CPU0 을 깨워 깊은 idle 에 못 들어가게 한 효과로 보입니다
(가설: CPU0 이 깊은 idle 일 때 PL 인터럽트로 제때 깨어나지 못함). 0/300 대 4/900 은 우연일 확률 약 26% 라 미확정입니다.
tracer 값은 시험 전 값(tracing_cpumask=f, current_tracer=nop, tracing_on=0)으로 되돌렸습니다.

### cpuidle 판별과 간헐성 (2026-11-05 22:59, 06_SKEW_WORK/drvfix_1105_2259)

기준 1,000 쌍 timeout 0, cpuidle state1(cpu-sleep-0) 끔 1,000 쌍 timeout 0. 22:57 timerlat 300 쌍도 0 이었으므로
22:57 이후 2,300 쌍 동안 조건과 무관하게 timeout 이 없었습니다. 그 전(18:49, 22:44, 22:50, 22:53)에는 같은 절차에서
300 쌍당 1~5 번 났습니다. KD240 콘솔 기록(QSPI 세션 console_logger)에서 timeout 앞에 콘솔 출력 몰림은 없었습니다.
시험한 가설: irqbalance(기각), CPU0 irq-off 구간(timerlat 최대 0.011 ms, 기각), cpuidle(기각), 콘솔 printk(기각).
결론: IP 는 irq 선을 올리고 CPU 가 200 ms 안에 ISR 을 돌리지 못하는 간헐 현상이며, 오늘 확인한 범위 밖의 시간 의존 요인입니다.
원인은 미확정입니다. RX drain 수정은 이 현상이 남기는 잔류를 지워 회복시키므로 원인과 무관하게 유효합니다.
cpuidle disable 값은 시험 전 값(전부 0)으로 되돌린 뒤 다시 읽어 확인했습니다.
- QSPI 세션 관측(같은 KD240, kd_cam_daemon 체인): 22:5x 이전 두 번의 restore 직후 첫 실행에서 읽기 지연이 230~290 ms 로 튀었고,
  23:01 restore 직후에는 40 회 x 3 번 모두 최대 5.0 ms 이하였습니다. SPI timeout 이 22:57 이후 사라진 것과 시간대가 겹쳐
  같은 간헐 현상(KD240 쪽 수백 ms 정지)일 수 있습니다.
- 마감(2026-11-05 23:0x, 사용자 결정): 수정판 보드 검증과 설치로 이 변경을 마칩니다. timeout 원인은 미확정으로 남깁니다.

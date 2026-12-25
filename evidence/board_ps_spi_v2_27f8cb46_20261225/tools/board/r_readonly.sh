#!/bin/bash
# ps_hosts 0 단계(R0~R7): 보드에서 커널 설정·드라이버·DT·리셋/클럭 레지스터·clk_summary·dmesg 를 읽기만 하는 묶음(zcu_exec mmio 로 root 실행, 쓰기 없음)
cd "$(dirname "$0")"
echo "R0 boot_id $(cat /proc/sys/kernel/random/boot_id) $(uptime)"
echo "R1 $(uname -a)"
zcat /proc/config.gz 2>/dev/null | grep -E "SPI_CADENCE|SPI_SPIDEV|I2C_CADENCE|EEPROM_AT24|CAN_XILINXCAN|CAN_DEV|OF_OVERLAY|OF_CONFIGFS|ZYNQMP_FIRMWARE_DEBUG|RESET_ZYNQMP" | sed 's/^/R1 /' || echo "R1 no /proc/config.gz"
lsmod | sed 's/^/R1 lsmod /'
for d in spi i2c/busses net/can misc/eeprom; do echo "R1 modules $d: $(ls /lib/modules/$(uname -r)/kernel/drivers/$d 2>/dev/null | tr '\n' ' ')"; done
echo "R2 symbols: $(ls /proc/device-tree/__symbols__ 2>/dev/null | grep -xE 'spi0|i2c0|can0' | tr '\n' ' ')"
echo "R2 overlays dir: $(ls -d /sys/kernel/config/device-tree/overlays 2>/dev/null || echo none)"
for n in spi@ff040000 i2c@ff020000 can@ff060000; do echo "R3 $n status $(tr -d '\0' < /proc/device-tree/amba/$n/status 2>/dev/null || echo missing)"; done
echo "R3 platform devices: $(ls /sys/bus/platform/devices | grep -E 'ff0[246]0000' | tr '\n' ' ')"
python3 ps_regs.py read | sed 's/^/R4 /'
grep -iE "spi0|i2c0|can0|lsbus" /sys/kernel/debug/clk/clk_summary 2>/dev/null | sed 's/^/R5 /' || echo "R5 no clk_summary"
echo "R5 zynqmp-firmware debugfs: $(ls /sys/kernel/debug/zynqmp-firmware 2>/dev/null | tr '\n' ' ')"
echo "R6 pynq $(python3 -c 'import pynq; print(pynq.__version__)' 2>&1 | tail -1)"
dmesg | grep -iE "cdns|spi|i2c|can|zynqmp" | tail -50 | sed 's/^/R7 /'
echo "R_READONLY_DONE boot_id $(cat /proc/sys/kernel/random/boot_id)"

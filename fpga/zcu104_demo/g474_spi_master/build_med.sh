#!/bin/bash
# G474 SPI1 master 시험 펌웨어(핀 속도 medium 판)를 Vitis 2023.1 의 arm-none-eabi-gcc 로 빌드하는 스크립트
set -e; cd "$(dirname "$0")"
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
"$G/arm-none-eabi-gcc" -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra \
  -T g474.ld -Wl,--gc-sections -Wl,--build-id=none -o g474_spi_master_med.elf startup.c main_med.c -lgcc
"$G/arm-none-eabi-objcopy" -O binary g474_spi_master_med.elf g474_spi_master_med.bin
"$G/arm-none-eabi-objcopy" -O ihex g474_spi_master_med.elf g474_spi_master_med.hex
"$G/arm-none-eabi-size" g474_spi_master_med.elf
md5sum g474_spi_master_med.elf g474_spi_master_med.bin

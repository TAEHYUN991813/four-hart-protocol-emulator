#!/bin/bash
# G474 spi_master_gen 상대 SPI slave 펌웨어(main_smg.c)를 Vitis 2023.1 의 arm-none-eabi-gcc 로 .elf, .bin, .hex 로 만드는 빌드 스크립트
set -e; cd "$(dirname "$0")"
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
"$G/arm-none-eabi-gcc" -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra \
  -T g474.ld -Wl,--gc-sections -Wl,--build-id=none -o g474_smg.elf startup.c main_smg.c -lgcc
"$G/arm-none-eabi-objcopy" -O binary g474_smg.elf g474_smg.bin
"$G/arm-none-eabi-objcopy" -O ihex g474_smg.elf g474_smg.hex
"$G/arm-none-eabi-size" g474_smg.elf
sha256sum g474_smg.bin

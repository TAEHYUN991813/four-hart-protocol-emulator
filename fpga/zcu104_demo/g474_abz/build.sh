#!/bin/bash
# G474 ABZ 계수 펌웨어(main_abz.c)를 Vitis 2023.1 의 arm-none-eabi-gcc 로 .elf, .bin, .hex 로 만드는 빌드 스크립트
set -e; cd "$(dirname "$0")"
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
"$G/arm-none-eabi-gcc" -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra \
  -T g474.ld -Wl,--gc-sections -Wl,--build-id=none -o g474_abz.elf startup.c main_abz.c -lgcc
"$G/arm-none-eabi-objcopy" -O binary g474_abz.elf g474_abz.bin
"$G/arm-none-eabi-objcopy" -O ihex g474_abz.elf g474_abz.hex
"$G/arm-none-eabi-size" g474_abz.elf
sha256sum g474_abz.bin

#!/bin/bash
# G474 I2C2 SMBus target 펌웨어(main_i2c.c)를 Vitis 2023.1 의 arm-none-eabi-gcc 로 .elf, .bin, .hex 로 만드는 빌드 스크립트
set -e; cd "$(dirname "$0")"
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
"$G/arm-none-eabi-gcc" -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra \
  -T g474.ld -Wl,--gc-sections -Wl,--build-id=none -o g474_i2c.elf startup.c main_i2c.c -lgcc
"$G/arm-none-eabi-objcopy" -O binary g474_i2c.elf g474_i2c.bin
"$G/arm-none-eabi-objcopy" -O ihex g474_i2c.elf g474_i2c.hex
"$G/arm-none-eabi-size" g474_i2c.elf
sha256sum g474_i2c.bin

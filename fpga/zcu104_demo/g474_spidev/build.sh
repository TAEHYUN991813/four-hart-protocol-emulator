#!/bin/bash
# G474 SPI 장치 흉내 묶음 master 펌웨어(main_spidev.c, seq.h)를 Vitis 2023.1 의 arm-none-eabi-gcc 로 .elf, .bin, .hex 로 만드는 빌드 스크립트
set -e; cd "$(dirname "$0")"
python3 gen_seq.py >/dev/null
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
"$G/arm-none-eabi-gcc" -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra \
  -T g474.ld -Wl,--gc-sections -Wl,--build-id=none -o g474_spidev.elf startup.c main_spidev.c -lgcc
"$G/arm-none-eabi-objcopy" -O binary g474_spidev.elf g474_spidev.bin
"$G/arm-none-eabi-objcopy" -O ihex g474_spidev.elf g474_spidev.hex
"$G/arm-none-eabi-size" g474_spidev.elf
sha256sum g474_spidev.bin

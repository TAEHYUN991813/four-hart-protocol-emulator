#!/bin/bash
# G474 Microwire 93LC46B master 펌웨어(main_mw.c, seq_mw.h)를 Vitis 2023.1 의 arm-none-eabi-gcc 로 .elf, .bin, .hex 로 만드는 빌드 스크립트
set -e; cd "$(dirname "$0")"
python3 gen_mw.py >/dev/null
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
"$G/arm-none-eabi-gcc" -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra \
  -T g474.ld -Wl,--gc-sections -Wl,--build-id=none -o g474_mw.elf startup.c main_mw.c -lgcc
"$G/arm-none-eabi-objcopy" -O binary g474_mw.elf g474_mw.bin
"$G/arm-none-eabi-objcopy" -O ihex g474_mw.elf g474_mw.hex
"$G/arm-none-eabi-size" g474_mw.elf
sha256sum g474_mw.bin

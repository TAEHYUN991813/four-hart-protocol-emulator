#!/bin/bash
# G474 clkfollow 호스트 펌웨어(main_clkfollow.c)를 Vitis 2023.1 의 arm-none-eabi-gcc 로 HSE 판(기본)과 HSI 전용 판의 .elf/.bin/.hex 로 만드는 빌드 스크립트(굽지 않음)
set -e; cd "$(dirname "$0")"
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
for v in hse hsi; do
  D=""; [ $v = hsi ] && D="-DCF_FORCE_HSI"
  "$G/arm-none-eabi-gcc" -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra $D \
    -T g474.ld -Wl,--gc-sections -Wl,--build-id=none -o g474_clkfollow_$v.elf startup.c main_clkfollow.c -lgcc
  "$G/arm-none-eabi-objcopy" -O binary g474_clkfollow_$v.elf g474_clkfollow_$v.bin
  "$G/arm-none-eabi-objcopy" -O ihex g474_clkfollow_$v.elf g474_clkfollow_$v.hex
  "$G/arm-none-eabi-size" g474_clkfollow_$v.elf
done
sha256sum g474_clkfollow_hse.bin g474_clkfollow_hsi.bin

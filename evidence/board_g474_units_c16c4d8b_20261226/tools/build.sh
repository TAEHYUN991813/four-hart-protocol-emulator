#!/bin/bash
# G474 판정 프로그램(g474_<이름>_unit.c)을 플래시 이미지로 만들고 libgcc 코드·벡터·크기를 확인하는 빌드 스크립트
# usage: build.sh [<name> ...]   (names: uart can i2c smbt spi spic lin card dmx modbus; default all). ARM_GCC_BIN = the folder of arm-none-eabi-gcc.
# The images of the registration were built with GCC 12.2 of Vitis 2023.1; the same compiler gives the same bytes.
set -eu
cd "$(dirname "$0")"; mkdir -p build
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
for n in ${@:-uart can i2c smbt spi spic lin card dmx modbus}; do
  f=g474_${n}_unit
  "$G/arm-none-eabi-gcc" -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra -Werror \
    -T g474_flash.ld -Wl,--gc-sections -Wl,--build-id=none -o build/${f}_flash.elf startup_flash.c $f.c -lgcc
  "$G/arm-none-eabi-objcopy" -O binary build/${f}_flash.elf build/${f}_flash.bin
  # libgcc's 64-bit division is ARM code in this toolchain, and a Cortex-M4 stops at it
  if "$G/arm-none-eabi-nm" build/${f}_flash.elf | grep -E "__aeabi_|__udivmod|__clz"; then echo "BUILD_FAIL $n: code of libgcc is linked"; exit 1; fi
  python3 -B - build/${f}_flash.bin <<'PY'
import struct, sys
b = open(sys.argv[1], "rb").read(); sp, pc = struct.unpack("<II", b[:8])
sys.exit(0 if sp == 0x20018000 and pc & 1 and 0x08000000 <= pc < 0x08000000 + len(b) and len(b) <= 0x10000 else "BUILD_FAIL: vectors or size")
PY
  sha256sum build/${f}_flash.bin
done
echo BUILD_PASS

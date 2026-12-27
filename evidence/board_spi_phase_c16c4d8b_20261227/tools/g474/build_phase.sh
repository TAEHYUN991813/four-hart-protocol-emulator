#!/bin/bash
# clock phase 시험의 G474 호스트 펌웨어(main_phase.c)를 Vitis 2023.1 의 arm-none-eabi-gcc 로 .elf 와 .bin 으로 만들고 libgcc 코드, 벡터, 크기를 확인하는 빌드 스크립트 (굽지 않음)
set -eu; ulimit -v 6000000; cd "$(dirname "$0")"; mkdir -p build
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}; F=build/g474_phase
"$G/arm-none-eabi-gcc" -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra -Werror \
  -T g474.ld -Wl,--gc-sections -Wl,--build-id=none -o $F.elf startup.c main_phase.c -lgcc
"$G/arm-none-eabi-objcopy" -O binary $F.elf $F.bin
"$G/arm-none-eabi-size" $F.elf
# functions of libgcc (64-bit division, clz) are ARM code in this toolchain, and a Cortex-M4 stops at them
if "$G/arm-none-eabi-nm" $F.elf | grep -E "__aeabi_|__udivmod|__clz|__popcount"; then echo "BUILD_FAIL: code of libgcc is linked"; exit 1; fi
python3 -B - $F.bin <<"PY"
import struct, sys
b = open(sys.argv[1], "rb").read(); sp, pc = struct.unpack("<II", b[:8])
sys.exit(0 if sp == 0x20018000 and pc & 1 and 0x08000000 <= pc < 0x08000000 + len(b) and len(b) <= 0x10000 else "BUILD_FAIL: vectors or size")
PY
sha256sum main_phase.c startup.c g474.ld $F.bin
echo BUILD_PASS

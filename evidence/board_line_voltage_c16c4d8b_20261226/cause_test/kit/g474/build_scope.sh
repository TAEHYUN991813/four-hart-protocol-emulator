#!/bin/bash
# 진단용 G474 프로그램(g474_uart_cause_unit.c)을 등록 build.sh 와 같은 컴파일러·옵션으로 플래시 이미지로 만들고 libgcc 기호·벡터·크기·RAM 을 확인하는 빌드 스크립트
# usage: build_scope.sh   (ARM_GCC_BIN = the folder of arm-none-eabi-gcc). Same flags and checks as the registered g474/build.sh.
set -eu
cd "$(dirname "$0")"; mkdir -p build
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
f=g474_uart_cause_unit
"$G/arm-none-eabi-gcc" -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra -Werror \
  -T g474_flash.ld -Wl,--gc-sections -Wl,--build-id=none -o build/${f}_flash.elf startup_flash.c $f.c -lgcc
"$G/arm-none-eabi-objcopy" -O binary build/${f}_flash.elf build/${f}_flash.bin
# libgcc's 64-bit division is ARM code in this toolchain, and a Cortex-M4 stops at it
if "$G/arm-none-eabi-nm" build/${f}_flash.elf | grep -E "__aeabi_|__udivmod|__clz"; then echo "BUILD_FAIL: code of libgcc is linked"; exit 1; fi
python3 -B - build/${f}_flash.bin <<'PY'
import struct, sys
b = open(sys.argv[1], "rb").read(); sp, pc = struct.unpack("<II", b[:8])
sys.exit(0 if sp == 0x20018000 and pc & 1 and 0x08000000 <= pc < 0x08000000 + len(b) and len(b) <= 0x10000 else "BUILD_FAIL: vectors or size")
PY
# RAM: .data + .bss must leave at least 8 KB of the 96 KB for the stack
"$G/arm-none-eabi-size" -A build/${f}_flash.elf | awk '$1 == ".data" || $1 == ".bss" {s += $2} END {print "RAM_USED " s; exit (s <= 98304 - 8192) ? 0 : 1}' || { echo "BUILD_FAIL: RAM"; exit 1; }
sha256sum build/${f}_flash.bin
stat -c "%n %s bytes" build/${f}_flash.bin
echo BUILD_PASS

#!/bin/bash
# 되보내기 프로그램 uart_echo_moment.c 를 STM32G474 플래시 이미지(build/uart_echo_moment_flash.bin)로 만들고 벡터, 크기, libgcc 나눗셈이 없는지 확인
# usage: bash g474/build.sh          last line BUILD_PASS or BUILD_FAIL <why>       UM_BUILD=<folder>: put the results there. CORES=<cpu list>
set -u
cd "$(dirname "$0")"; OUT=${UM_BUILD:-build}; mkdir -p "$OUT"
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
P="taskset -c ${CORES:-9} nice -n 19"
F="-std=c11 -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -fno-common -nostdlib -Wall -Wextra -Werror"
n=uart_echo_moment; e=$OUT/${n}_flash
$P "$G/arm-none-eabi-gcc" $F -I. -T g474_flash.ld -Wl,--gc-sections -Wl,--build-id=none -o $e.elf startup.c $n.c -lgcc || { echo "BUILD_FAIL compiler or linker"; exit 1; }
# libgcc's 64-bit division is ARM code in this toolchain, and a Cortex-M4 stops at it
if "$G/arm-none-eabi-nm" $e.elf | /usr/bin/grep -E "__aeabi_[a-z]*div|__udivmod|__divdi|__udivdi|__aeabi_[df]|__clz|malloc"; then echo "BUILD_FAIL a 64-bit division or floating point code is linked"; exit 1; fi
$P "$G/arm-none-eabi-objcopy" -O binary $e.elf $e.bin
"$G/arm-none-eabi-size" $e.elf | tail -1 | python3 -I -c '
import struct, sys
text, data, bss = [int(x) for x in sys.stdin.read().split()[:3]]
b = open(sys.argv[1], "rb").read()
sp, pc = struct.unpack("<II", b[:8])
left = 96 * 1024 - data - bss
ok = sp == 0x20018000 and pc & 1 and 0x08000000 <= pc < 0x08000000 + len(b) and len(b) <= 0x40000 and left >= 8192
print("uart_echo_moment: %d bytes, sp 0x%08X, reset 0x%08X, RAM used %d %s" % (len(b), sp, pc, data + bss, "OK" if ok else "BAD"))
sys.exit(0 if ok else 1)' $e.bin || { echo "BUILD_FAIL vectors or size"; exit 1; }
echo "BUILD_PASS $(sha256sum $e.bin | cut -c1-16)"

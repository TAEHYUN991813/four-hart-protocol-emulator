#!/bin/bash
# 상대 장치 프로그램 g474/inv_<id>.c 를 STM32G474 플래시 이미지(build/inv_<id>_flash.bin)로 만들고 벡터, 크기, 남은 RAM, libgcc 코드가 없는지 확인
# usage: bash g474/build.sh <id> [...]          last line BUILD_PASS, or BUILD_FAIL <id>: <why>
# IW_BUILD=<folder> puts the results there instead of g474/build (co-simulation uses it to check that the file builds for the board too).
set -u
cd "$(dirname "$0")"; OUT=${IW_BUILD:-build}; mkdir -p "$OUT"
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
P="taskset -c ${CORES:-2,3} nice -n 19"
F="-std=c11 -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -fno-common -nostdlib -Wall -Wextra -Werror"
[ $# -gt 0 ] || { echo "usage: bash g474/build.sh <id> [...]"; exit 2; }
for n in "$@"; do
  f=inv_$n; [ $n != rise ] || f=rise; e=$OUT/${f}_flash
  [ -f $f.c ] || { echo "BUILD_FAIL $n: no g474/$f.c"; exit 1; }
  case $n in od|ds|fd) Q=-DWIRES_QUICK ;; *) Q= ;; esac       # the calls of wires.h inline: a call through the stack costs up to 20 clocks more
  $P "$G/arm-none-eabi-gcc" $F $Q -I. -T g474_flash.ld -Wl,--gc-sections -Wl,--build-id=none -o $e.elf startup.c $f.c -lgcc || { echo "BUILD_FAIL $n: compiler or linker"; exit 1; }
  # libgcc's 64-bit division is ARM code in this toolchain, and a Cortex-M4 stops at it: divide 32-bit numbers only
  if "$G/arm-none-eabi-nm" $e.elf | grep -E "__aeabi_[a-z]*div|__udivmod|__divdi|__udivdi|__aeabi_[df]|__clz|malloc"; then echo "BUILD_FAIL $n: a 64-bit division or floating point code is linked"; exit 1; fi
  $P "$G/arm-none-eabi-objcopy" -O binary $e.elf $e.bin
  "$G/arm-none-eabi-size" $e.elf | tail -1 | python3 -I -c '
import struct, sys
n, path = sys.argv[1:]
text, data, bss = [int(x) for x in sys.stdin.read().split()[:3]]
b = open(path, "rb").read()
sp, pc = struct.unpack("<II", b[:8])
left = 96 * 1024 - data - bss
ok = sp == 0x20018000 and pc & 1 and 0x08000000 <= pc < 0x08000000 + len(b) and len(b) <= 0x40000 and left >= 8192
print("%s: %d bytes, sp 0x%08X, reset 0x%08X, RAM used %d, left for the stack %d %s" % (n, len(b), sp, pc, data + bss, left, "OK" if ok else "BAD"))
sys.exit(0 if ok else 1)' $n $e.bin || { echo "BUILD_FAIL $n: vectors, size, or less than 8 KB left for the stack"; exit 1; }
done
echo BUILD_PASS

#!/bin/bash
# 찾기 시험용: ARM 의 CMSIS-DAP 소스(그대로)와 설정 파일(../../g474 의 것 그대로), 전달 부분(find_main.c)을 STM32G474 플래시 이미지 search/g474/build/dapfind_flash.bin 으로 만들고, ARM 파일의 sha256 과 벡터, 크기를 확인
# usage: bash search/g474/build.sh          last line BUILD_PASS or BUILD_FAIL <why>.   DAP_BUILD=<folder> puts the results there
set -u
cd "$(dirname "$0")"; OUT=${DAP_BUILD:-$PWD/build}; mkdir -p "$OUT"; cd ../../g474
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
P="taskset -c ${CORES:-8} nice -n 19"
F="-std=gnu11 -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -fno-common -nostdlib -Iarm -I."
( cd arm && sha256sum -c --quiet SHA256SUMS ) || { echo "BUILD_FAIL a file of ARM is not the released one"; exit 1; }
e=$OUT/dapfind_flash; o=
for f in startup.c ../search/g474/find_main.c; do $P "$G/arm-none-eabi-gcc" $F -Wall -Wextra -Werror -c -o "$OUT/$(basename ${f%.c}).o" $f || { echo "BUILD_FAIL $f"; exit 1; }; o="$o $OUT/$(basename ${f%.c}).o"; done
for f in DAP SW_DP JTAG_DP; do $P "$G/arm-none-eabi-gcc" $F -w -c -o "$OUT/$f.o" arm/$f.c || { echo "BUILD_FAIL $f.c"; exit 1; }; o="$o $OUT/$f.o"; done
$P "$G/arm-none-eabi-gcc" $F -T g474_flash.ld -Wl,--gc-sections -Wl,--build-id=none -o $e.elf $o -lgcc || { echo "BUILD_FAIL linker"; exit 1; }
if "$G/arm-none-eabi-nm" $e.elf | grep -E "__aeabi_[a-z]*div|__udivmod|__divdi|__udivdi|__aeabi_[df]|malloc"; then echo "BUILD_FAIL a 64-bit division or floating point code is linked"; exit 1; fi
$P "$G/arm-none-eabi-objcopy" -O binary $e.elf $e.bin; rm -f $o
"$G/arm-none-eabi-size" $e.elf | tail -1 | python3 -I -c '
import struct, sys
text, data, bss = [int(x) for x in sys.stdin.read().split()[:3]]
b = open(sys.argv[1], "rb").read()
sp, pc = struct.unpack("<II", b[:8])
left = 96 * 1024 - data - bss
ok = sp == 0x20018000 and pc & 1 and 0x08000000 <= pc < 0x08000000 + len(b) and len(b) <= 0x40000 and left >= 8192
print("dap: %d bytes, sp 0x%08X, reset 0x%08X, RAM used %d %s" % (len(b), sp, pc, data + bss, "OK" if ok else "BAD"))
sys.exit(0 if ok else 1)' $e.bin || { echo "BUILD_FAIL vectors or size"; exit 1; }
echo BUILD_PASS

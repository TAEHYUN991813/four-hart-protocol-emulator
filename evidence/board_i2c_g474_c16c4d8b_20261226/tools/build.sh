#!/bin/bash
# G474 RAM 실행 펌웨어 둘(g474_can_flood, g474_i2c_host)을 Vitis 2023.1 의 arm-none-eabi-gcc 로 .elf, .bin 으로 만들고 크기·해시·벡터를 확인하는 빌드 스크립트
# usage: build.sh [core]   (기본 코어 8, nice 19)
set -eu
cd "$(dirname "$0")"; C=${1:-8}; P="taskset -c $C nice -n 19"
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
mkdir -p build
for f in g474_can_flood g474_i2c_host; do
  $P "$G/arm-none-eabi-gcc" -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra -Werror \
    -T g474_ram.ld -Wl,--gc-sections -Wl,--build-id=none -o build/$f.elf startup_ram.c $f.c -lgcc
  $P "$G/arm-none-eabi-objcopy" -O binary build/$f.elf build/$f.bin
  "$G/arm-none-eabi-size" build/$f.elf | tail -1
  # the image starts at 0x20000000: word 0 = the stack top (0x20018000), word 1 = Reset_Handler | 1 inside the image
  python3 - build/$f.bin <<'PY'
import struct, sys
b = open(sys.argv[1], "rb").read(); sp, pc = struct.unpack("<II", b[:8])
ok = sp == 0x20018000 and pc & 1 and 0x20000000 <= pc < 0x20000000 + len(b) and len(b) <= 0x10000
print("%s: %d bytes, sp 0x%08X, reset 0x%08X %s" % (sys.argv[1], len(b), sp, pc, "OK" if ok else "BAD")); sys.exit(0 if ok else 1)
PY
done
# the same two programs as flash images (run_ka.sh way: back up the flash, write, verify, run, write the original back)
for f in g474_can_flood g474_i2c_host; do
  $P "$G/arm-none-eabi-gcc" -mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra -Werror \
    -T g474_flash.ld -Wl,--gc-sections -Wl,--build-id=none -o build/${f}_flash.elf startup_flash.c $f.c -lgcc
  $P "$G/arm-none-eabi-objcopy" -O binary build/${f}_flash.elf build/${f}_flash.bin
  python3 - build/${f}_flash.bin <<'PY'
import struct, sys
b = open(sys.argv[1], "rb").read(); sp, pc = struct.unpack("<II", b[:8])
ok = sp == 0x20018000 and pc & 1 and 0x08000000 <= pc < 0x08000000 + len(b) and len(b) <= 0x10000
print("%s: %d bytes, sp 0x%08X, reset 0x%08X %s" % (sys.argv[1], len(b), sp, pc, "OK" if ok else "BAD")); sys.exit(0 if ok else 1)
PY
done
sha256sum *.c *.h g474_ram.ld g474_flash.ld build/*.bin
echo "G474_BUILD PASS"

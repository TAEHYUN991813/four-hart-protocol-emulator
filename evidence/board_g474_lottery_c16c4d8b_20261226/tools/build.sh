#!/bin/bash
# lottery5 의 G474 판정 프로그램(g474_<이름>_unit.c)을 플래시 이미지로 만들고 libgcc 코드·벡터·크기를 확인하는 빌드 스크립트(지휘 폴더 g474/build.sh 와 같은 줄, 이름 목록과 C++ 연결 코드만 다름)
# usage: build.sh [<name> ...]   (names: ps2 mbus stk ds1302 hdq psx; default all present). ARM_GCC_BIN = the folder of arm-none-eabi-gcc.
# The images were built with GCC 12.2 of Vitis 2023.1 on core 4 (taskset -c 4 nice -n 19); the same compiler gives the same bytes.
set -eu
cd "$(dirname "$0")"; mkdir -p build
G=${ARM_GCC_BIN:-/tools/Xilinx/Vitis/2023.1/gnu/aarch32/lin/gcc-arm-none-eabi/bin}
P="taskset -c 4 nice -n 19"
F="-mcpu=cortex-m4 -mthumb -O2 -ffreestanding -nostdlib -Wall -Wextra -Werror"
for n in ${@:-ps2 mbus stk ds1302 hdq psx}; do
  f=g474_${n}_unit
  [ -f $f.c ] || continue
  X=""
  # the DS1302 unit links the public driver unchanged (third_party, not in the repository) through arduino_shim
  if [ $n = ds1302 ]; then
    T=../third_party/arduino-ds1302
    $P "$G/arm-none-eabi-g++" $F -fno-exceptions -fno-rtti -fno-threadsafe-statics -fno-use-cxa-atexit -DARDUINO=100 -I shim -c -o build/DS1302.o $T/DS1302.cpp
    $P "$G/arm-none-eabi-g++" $F -fno-exceptions -fno-rtti -fno-threadsafe-statics -fno-use-cxa-atexit -DARDUINO=100 -I shim -I $T -c -o build/ds1302_glue.o ds1302_glue.cpp
    X="build/DS1302.o build/ds1302_glue.o"
  fi
  $P "$G/arm-none-eabi-gcc" $F -T g474_flash.ld -Wl,--gc-sections -Wl,--build-id=none -o build/${f}_flash.elf startup_flash.c $f.c $X -lgcc
  $P "$G/arm-none-eabi-objcopy" -O binary build/${f}_flash.elf build/${f}_flash.bin
  # libgcc's 64-bit division is ARM code in this toolchain, and a Cortex-M4 stops at it
  if "$G/arm-none-eabi-nm" build/${f}_flash.elf | grep -E "__aeabi_|__udivmod|__clz|__cxa|_Unwind|malloc|_Znw"; then echo "BUILD_FAIL $n: code of libgcc or of the C++ run time is linked"; exit 1; fi
  python3 -B - build/${f}_flash.bin <<'PY'
import struct, sys
b = open(sys.argv[1], "rb").read(); sp, pc = struct.unpack("<II", b[:8])
ok = sp == 0x20018000 and pc & 1 and 0x08000000 <= pc < 0x08000000 + len(b) and len(b) <= 0x10000
print("%s: %d bytes, sp 0x%08X, reset 0x%08X %s" % (sys.argv[1], len(b), sp, pc, "OK" if ok else "BAD")); sys.exit(0 if ok else "BUILD_FAIL: vectors or size")
PY
  sha256sum build/${f}_flash.bin
done
echo BUILD_PASS

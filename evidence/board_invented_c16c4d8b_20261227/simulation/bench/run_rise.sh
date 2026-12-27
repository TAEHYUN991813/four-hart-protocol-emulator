#!/bin/bash
# g474/rise.c(놓아 준 선이 올라가는 시간과 wires.h 함수의 시간을 재는 프로그램)의 실제 이미지를 프로그램이 없는 칩과 함께 시뮬레이션해, 보드에서 잰 값과 견줄 줄을 찍는 스크립트
# usage: bash sim/run_rise.sh <rise ns>[,<rise ns of W1>]        prints the two RISE lines and the SPEED lines; exit 0 only when the simulation ended rightly
set -eu
[ $# = 1 ] || { sed -n 3p "$0"; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd); D=$(mktemp -d /dev/shm/jane_tmp/iw_h/rise.XXXXXX); trap 'rm -rf "$D"' EXIT; P="taskset -c ${CORES:-4,8,9} nice -n 19"
: > "$D/partner.txt"; echo "W 1" > "$D/computer.txt"
$P python3 -I "$HERE/arm2cpp.py" "${RISE_ELF:-$HERE/../g474/build/rise_flash.elf}" "$D/partner.cpp" > /dev/null
$P g++ -std=c++17 -O1 -I"$HERE" -c -o "$D/partner.o" "$D/partner.cpp"
$P g++ -o "$D/iwsim" "$D/partner.o" "$HERE/build/iwsim.o" "$HERE/build/chip/libVchip.a" "$HERE/build/chip/libverilated.a" -pthread -latomic
$P "$D/iwsim" image="$HERE/../chip/images_inv.json" key=none partner="$D/partner.txt" computer="$D/computer.txt" out="$D" id=rise seed=1 first=partner go=5 rise="$1" > "$D/out.txt" || { tail -5 "$D/out.txt"; exit 1; }
grep "^RISE" "$D/partner.log" | sed "s/$/   (given: $1 ns)/"; grep "^SPEED" "$D/partner.log"

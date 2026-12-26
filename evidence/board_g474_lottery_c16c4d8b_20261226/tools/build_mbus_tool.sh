#!/bin/bash
# libmbus 의 mbus-protocol.c(받은 그대로)와 연결 코드 mbus_tool.c 를 PC 용 실행 파일 pc/build/mbus_tool 로 만드는 빌드 스크립트
# usage: bash build_mbus_tool.sh   (third_party/libmbus at the commit of SOURCES.md; core 4). Warnings of libmbus itself are not shown; ours are errors.
set -eu
cd "$(dirname "$0")"; mkdir -p build
L=../third_party/libmbus/mbus
taskset -c 4 nice -n 19 gcc -O1 -w -I $L -c -o build/mbus-protocol.o $L/mbus-protocol.c
taskset -c 4 nice -n 19 gcc -O1 -Wall -Wextra -Werror -I $L -c -o build/mbus_tool.o mbus_tool.c
taskset -c 4 nice -n 19 gcc -o build/mbus_tool build/mbus_tool.o build/mbus-protocol.o -lm
sha256sum build/mbus_tool $L/mbus-protocol.c mbus_tool.c

#!/bin/bash
# 두 프로그램(찾는 것, 늘 -4 인 것)을 두 clock phase 와 여섯 속도에서 돌려 틀린 읽기 수를 한 줄씩 찍는 스크립트
# usage: table.sh <pairs> <mf> <mr> <early> [<hex names>]       delays in ns: falling and rising edge of the reply, moment of the read before the host's edge
cd /dev/shm/jane_tmp/spi_phase
for fw in ${5:-spi_device_selftune spi_device_fixed}; do for ph in 0 1; do
  taskset -c 1 nice -n 19 ./st_sim fw=hex/$fw.hex mhz=1.125,2.25,3.0,4.5,5.0,5.5 phase=$ph mf=$2 mr=$3 early=$4 mode=tune pairs=$1 tag=$fw |
  perl -ne '/mhz ([\d.]+) phase (\d) .*lo (-?\d+) hi (-?\d+) off (-?\d+) chip \w+ host (\w+).*wrong_reads (\d+) wrong_bits (\d+) cmd_byte_not_0 (\d+) . last change before a read (\S+) ns, next one after it (\S+) ns.* (\S+)$/ and printf "%-22s phase %d  %5.3f MHz  record %3d..%-3d off %3d  host %s  wrong %5d bits %6d cmd %d  before %6.1f after %6.1f\n", $12, $2, $1, $3, $4, $5, $6, $7, $8, $9, $10, $11'
done; done

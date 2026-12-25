#!/bin/bash
# ps_can_flood(aarch64 정적, 보드용)와 그 레지스터 모형판(aarch64 는 qemu, x86 은 그대로)을 만들고 자체 시험을 돌리는 빌드 스크립트: embeddedsw canps_v3_6 의 xcanps.c, xcanps_intr.c 를 수정 없이 shim 과 함께 컴파일 (board_ps_hosts_sub2/bm/build_can.sh 를 바탕으로)
# usage: build_flood.sh [core]   (기본 코어 9, nice 19). 마지막 줄: FLOOD_SELFTEST PASS n/n 또는 FAIL
set -u
cd "$(dirname "$0")"; mkdir -p build
C=${1:-9}; P="taskset -c $C nice -n 19"
CS=/tools/Xilinx/Vitis/2023.1/data/embeddedsw/XilinxProcessorIPLib/drivers/canps_v3_6/src; T=/tools/Xilinx/Vitis/2023.1/gnu/aarch64/lin/aarch64-linux; Q=/tools/Xilinx/Vitis/2023.1/data/emulation/qemu/comp/qemu/sysroots/x86_64-petalinux-linux/usr/bin/qemu-aarch64
SRC="ps_can_flood.c ps_bm_io.c $CS/xcanps.c $CS/xcanps_intr.c"
$P $T/bin/aarch64-linux-gnu-gcc --sysroot=$T/aarch64-xilinx-linux -O2 -Wall -Wextra -Wno-unused-parameter -static -Ishim -I. -I$CS -o build/ps_can_flood $SRC || { echo "FLOOD_SELFTEST FAIL build board"; exit 1; }
$P $T/bin/aarch64-linux-gnu-gcc --sysroot=$T/aarch64-xilinx-linux -O2 -Wall -static -DPS_BM_FAKE -Ishim -I. -I$CS -o build/ps_can_flood_fake_a64 $SRC fake_can_flood.c || { echo "FLOOD_SELFTEST FAIL build fake a64"; exit 1; }
$P gcc -O1 -Wall -DPS_BM_FAKE -Ishim -I. -I$CS -o build/ps_can_flood_fake $SRC fake_can_flood.c || { echo "FLOOD_SELFTEST FAIL build fake x86"; exit 1; }
sha256sum ps_can_flood.c ps_bm_io.c fake_can_flood.c $CS/xcanps.c $CS/xcanps_intr.c build/ps_can_flood

# 자체 시험: 명령을 시간 간격을 두고 넣어(go 뒤 0.3 s 에 stop) 답 줄을 검사
pass=0; n=0
chk() {   # chk <이름> <기대 정규식> <출력 파일>
  n=$((n + 1))
  if grep -qE "$2" "$3"; then pass=$((pass + 1)); echo "ok   $1"; else echo "FAIL $1: no line matching /$2/ in $3"; sed 's/^/     /' "$3"; fi
}
feed() { printf 'cfg 4 13 6 4\nstatus\ngo 7 8\n'; sleep 0.3; printf 'stop\nstatus\nquit\n'; }
for b in x86 a64; do
  run() { if [ $b = a64 ]; then $P $Q build/ps_can_flood_fake_a64 "$@"; else $P build/ps_can_flood_fake "$@"; fi; }
  # 1. errors never: every frame sent, FIFO empty at the end, no error counted; BRPR/BTR read back = tq - 1 (BTR: sjw 9:7, ts2 6:4, ts1 3:0)
  feed | FAKE_ACKER=0 run > build/st_$b.1.txt 2>&1
  chk "$b init" '^CF_INIT ok normal' build/st_$b.1.txt
  chk "$b cfg read back" '^CF_CFG ok brpr=0x03 btr=0x1DC$' build/st_$b.1.txt
  chk "$b go" '^CF_GO$' build/st_$b.1.txt
  chk "$b stop clean" '^CF_STOP queued=[1-9][0-9]* left=0 tec=0 rec=0 tec_max=0 rec_max=0 passive=0 busoff=0 acker=0 other_err=0 txok=[1-9][0-9]* isr_error=0 arblst=0 fifo_empty=1$' build/st_$b.1.txt
  chk "$b quit" '^CF_QUIT$' build/st_$b.1.txt
  # 2. every third attempt without ACK: TEC climbs (+8 -1 -1) through passive to bus off; frames are left in the FIFO
  #    (TEC goes back and forth over 128 on the way, so error passive is entered more than once: passive counts each entry)
  feed | FAKE_ACKER=3 run > build/st_$b.2.txt 2>&1
  chk "$b stop with ACK errors" '^CF_STOP queued=[0-9]+ left=[1-9][0-9]* tec=255 rec=0 tec_max=255 rec_max=0 passive=[1-9][0-9]* busoff=1 acker=[1-9][0-9]* other_err=0 txok=[0-9]+ isr_error=[1-9][0-9]* arblst=0 fifo_empty=[01]$' build/st_$b.2.txt
  n=$((n + 1)); l=$(sed -n 's/^CF_STOP queued=\([0-9]*\) left=\([0-9]*\) .* txok=\([0-9]*\) .*/\1 \2 \3/p' build/st_$b.2.txt)
  if [ -n "$l" ] && set -- $l && [ "$2" -le 64 ] && [ $(($1 - $3)) = "$2" ]; then pass=$((pass + 1)); echo "ok   $b left = queued - txok, at most the 64 places of the FIFO ($l)"; else echo "FAIL $b left ($l)"; fi
  chk "$b status bus off" '^CF_STATUS sr=0x[0-9A-F]+ estat=busoff ' build/st_$b.2.txt
  # 3. bad values and order: answered with FAIL, no assertion of the driver reached
  printf 'go 1 8\ncfg 0 13 6 4\ncfg 4 17 6 4\ncfg 4 13 9 4\ncfg 4 13 6 5\ncfg 4 13\nbogus\nquit\n' | run > build/st_$b.3.txt 2>&1
  chk "$b go before cfg" '^CF_GO FAIL the controller is in configuration mode' build/st_$b.3.txt
  for w in 'brp 0 outside' 'ts1 17 outside' 'ts2 9 outside' 'sjw 5 outside' 'usage: cfg'; do chk "$b cfg FAIL $w" "^CF_CFG FAIL $w" build/st_$b.3.txt; done
  chk "$b unknown" '^CF_ERR unknown command bogus' build/st_$b.3.txt
  chk "$b no assertion" '^CF_QUIT$' build/st_$b.3.txt
  # 5. cfg resets the controller (XCanPs_Reset): after bus off, a new cfg starts from TEC 0 with an empty FIFO, and
  #    stop waits until every queued frame is sent (txok == queued), although TXFEMP latched at the reset
  #    (1.2 s before the last stop: the stop before waits its 500 ms in bus off)
  { printf 'cfg 4 13 6 4\ngo 3 8\n'; sleep 0.3; printf 'stop\ncfg 4 13 6 2\nstatus\ngo 5 8\n'; sleep 1.2; printf 'stop\nquit\n'; } | FAKE_ACKER=3 run > build/st_$b.5.txt 2>&1
  chk "$b cfg after bus off: active, TEC 0" '^CF_STATUS sr=0x[0-9A-F]+ estat=active errwrn=0 tec=0 rec=0 ' build/st_$b.5.txt
  n=$((n + 1)); if [ "$(grep -c '^CF_STOP queued=[1-9]' build/st_$b.5.txt)" = 2 ]; then pass=$((pass + 1)); echo "ok   $b go after the new cfg sends again"; else echo "FAIL $b go after the new cfg"; fi
  chk "$b cfg after bus off: read back sjw 2" '^CF_CFG ok brpr=0x03 btr=0x0DC$' build/st_$b.5.txt
  feed | FAKE_ACKER=0 run > build/st_$b.6.txt 2>&1
  n=$((n + 1)); l=$(sed -n 's/^CF_STOP queued=\([0-9]*\) left=\([0-9-]*\) .* txok=\([0-9]*\) .*/\1 \2 \3/p' build/st_$b.6.txt)
  if [ -n "$l" ] && set -- $l && [ "$2" = 0 ] && [ "$1" = "$3" ] && [ "$1" -gt 64 ]; then pass=$((pass + 1)); echo "ok   $b stop waited until txok == queued ($l)"; else echo "FAIL $b stop did not wait ($l)"; fi
  # 4. loopback argument
  printf 'cfg 1 1 1 1\nquit\n' | FAKE_ACKER=0 run loopback > build/st_$b.4.txt 2>&1
  chk "$b loopback, smallest values" '^CF_CFG ok brpr=0x00 btr=0x000$' build/st_$b.4.txt
done
# 5. the board build maps CAN0 only (strings of the binary: the refusal text names CAN0 alone)
n=$((n + 1)); if strings build/ps_can_flood | grep -q 'only CAN0 0xFF060000' && ! strings build/ps_can_flood | grep -qE 'FF040000|FF020000'; then pass=$((pass + 1)); echo "ok   board binary: CAN0 only"; else echo "FAIL board binary: other page named"; fi
echo "FLOOD_SELFTEST $([ $pass = $n ] && echo PASS || echo FAIL) $pass/$n"
[ $pass = $n ]

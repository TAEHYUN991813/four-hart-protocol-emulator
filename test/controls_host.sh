#!/bin/bash
# host 라이브러리의 bring-up 이 RTL 결함을 잡는지 보는 대조군: host 인터페이스와 코어를 일부러 약하게 만든 RTL 사본에서 해당 단계가 FAIL 하는지 확인
# Usage: controls_host.sh [jobs] [name-regex]   (default 2 jobs, all controls; logs in $CTRL_LOG or a temp folder)
# Each line of the list below: name @ file in src/ @ sed script @ bring-up steps to run.
# test_host_bringup.test_bringup_all runs those steps (BRINGUP_STEPS) against the weakened
# copy. A control is "caught" when the sed changed the file, step id still passed where the
# fault is not in the ID, and the last step listed failed.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
JOBS=${1:-2}; PICK=${2:-.}
LOG=${CTRL_LOG:-$(mktemp -d -t pe_host_controls.XXXX)}; mkdir -p "$LOG"
one() {
  IFS='@' read -r name file script steps <<< "$1"
  local T; T=$(mktemp -d -p "$LOG" "$name.XXXX")
  cp -r "$ROOT/src" "$T/src"
  sed -e "$script" "$ROOT/src/$file" > "$T/src/$file"
  if cmp -s "$ROOT/src/$file" "$T/src/$file"; then echo "CONTROL $name NOT_APPLIED"; return; fi
  for d in macro firmware tools spec host; do ln -s "$ROOT/$d" "$T/$d"; done
  mkdir "$T/test"; cp "$ROOT"/test/*.py "$ROOT"/test/tb.v "$ROOT"/test/Makefile "$T/test/"
  ( cd "$T/test" && BRINGUP_STEPS="$steps" timeout 3600 make -B NODUMP=1 COCOTB_TEST_MODULES=test_host_bringup \
      COCOTB_TEST_FILTER=test_bringup_all > "$LOG/$name.log" 2>&1 )
  local last=${steps##*,} got
  got=$(grep -o "BRINGUP \[[A-Z]*\] [a-z0-9_]*" "$LOG/$name.log" | sed 's/BRINGUP \[\(.*\)\] \(.*\)/\2=\1/' | tr '\n' ' ')
  if grep -q "BRINGUP \[FAIL\] $last " "$LOG/$name.log" && { [ "$last" = id ] || grep -q "BRINGUP \[PASS\] id " "$LOG/$name.log"; }
  then echo "CONTROL $name caught ($got)"
  else echo "CONTROL $name SURVIVED ($got)"; fi
  grep "BRINGUP \[FAIL\] $last " "$LOG/$name.log" | sed 's/.*BRINGUP /    /' | cut -c1-220
}
export -f one; export ROOT LOG
grep -v '^#' <<'LIST' | grep -E "^($PICK)" | xargs -P "$JOBS" -d '\n' -I{} bash -c 'one "$1"' _ {} | tee "$LOG/summary.txt"
# host SPI
id_0x51@pe_hostif.v@s/4'd5:    tx_next = hstat2 ? 8'h51 : 8'h50;/4'd5:    tx_next = 8'h51;/@id
start1_8bit@pe_hostif.v@s/else start1 <= {start1\[1:0\], rx_byte};/else start1 <= {2'b00, rx_byte};/@id,ctrl
prog_write_no_carry@pe_hostif.v@/S_PW_LO: begin/,/end/ s/prog_addr <= prog_addr + 10'd1;/prog_addr <= {2'b00, prog_addr[7:0] + 8'd1};/@id,progmem
prog_read_no_lookahead@pe_hostif.v@s/state == S_PR_LO) ? prog_addr + 10'd1 :/state == S_PR_LO) ? prog_addr :/@id,progmem
data_map_b0@pe_hostif.v@s/(a >= 8'hA0)/(a >= 8'hB0)/@id,datamem
frame_write_on_hi@pe_hostif.v@s/wire        ew_go  = byte_valid \&\& (state == S_EW_LO) \&\& fb_ok;/wire        ew_go  = byte_valid \&\& (state == S_EW_HI) \&\& fb_ok;/@id,framebuf
fifo_pop_unsent@pe_hostif.v@s/(state == S_FIFO_R) \&\& out_sent;/(state == S_FIFO_R);/@id,fifo
cap_draddr_no_lookahead@pe_hostif.v@s/(cap_rdeep ? {cap_addr\[8\], rx_byte} : {3'd0, rx_byte\[5:0\]}) :/(cap_rdeep ? cap_addr : {3'd0, rx_byte[5:0]}) :/@id,capmem
# pins and core
gpi_rotated@project.v@s/gpi_m  <= ui_in\[7:3\];/gpi_m  <= {ui_in[3], ui_in[7:4]};/@id,gpio
shin_lsb_as_msb@pe_core.v@s/rf_wdata = lsb ? {pin_val, rd_val\[7:1\]} : {rd_val\[6:0\], pin_val};/rf_wdata = {rd_val[6:0], pin_val};/@id,uart
no_hart1_oe@pe_core.v@s/assign own_oe   = oeA_n | oeB_n;/assign own_oe   = slot ? oeB_n : oeA_n;/@id,i2c
LIST

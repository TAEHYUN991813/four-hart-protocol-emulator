#!/bin/bash
# ps_hosts 래퍼가 preset 0~6 에서 지금 래퍼와 같은지 블랙박스 등가로 증명하는 스크립트(yosys 0.9, PS·칩·ILA·Xilinx 원시 셀은 경계로 펼쳐 포트로 만듦, 플립플롭도 D/Q 포트로)
# 대조군: preset < 8 로 가정을 넓히면(preset 7 허용) FAIL 이어야 함
set -u
E=$(cd "$(dirname "$0")" && pwd); P=$(dirname $E)
# 등가 검사 전용 변환(두 쪽에 똑같이): inout -> input(블랙박스 IOBUF 의 IO 를 입력으로), 비동기 리셋 플립플롭 두 개를 동기로
for v in old new; do
  [ $v = old ] && T=$P/wrapper_base/zcu104_demo/rtl/zcu104_demo_top.v || T=$P/zcu104_demo_ps/rtl/zcu104_demo_top.v
  sed 's/^\(\s*\)inout  wire/\1input  wire/; s/always @(posedge clk or negedge locked)/always @(posedge clk)/; s/always @(posedge clk or negedge aresetn)/always @(posedge clk)/' $T > $E/top_$v.v
  yosys -q -l $E/prep_$v.log $E/prep_$v.ys > /dev/null 2>&1 || { echo "PREP_FAIL $v"; exit 1; }
done
for h in 7 8; do
  python3 $E/make_harness.py $E/flat_old.v $E/flat_new.v $h $E/harness$h.v
  (cd $E && yosys -q -l sat$h.log sat$h.ys > /dev/null 2>&1)
  echo "EQUIV preset<$h $(grep -m1 -oE 'SUCCESS!|FAIL!' $E/sat$h.log)"
done
# 헤더 핀(모든 IOBUF/IBUF 입력과 CAN TXD)만 비교하면 preset 0~15 전부에서 같아야 함(새 preset 은 헤더 핀을 몰지 않음)
python3 $E/make_harness.py $E/flat_old.v $E/flat_new.v 16 $E/harness_pins.v pins
(cd $E && yosys -q -l sat_pins.log sat_pins.ys > /dev/null 2>&1)
echo "EQUIV header pins, every preset 0..15: $(grep -m1 -oE 'SUCCESS!|FAIL!' $E/sat_pins.log)"
